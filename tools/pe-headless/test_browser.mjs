// Real browser artifact regression; no fake gint and no Node APIs in the guest.
import {chromium} from "playwright";
import {readFile, mkdir, writeFile} from "node:fs/promises";
import assert from "node:assert/strict";
const base="http://127.0.0.1:8765";
const original=await readFile("tools/pe-headless/fixtures/raytracer_baseline.py","utf8");
const optimized=await readFile("render_raytracer.py","utf8");
const prepare=s=>{const i=s.lastIndexOf("\nrun()\n");assert(i>=0);return s.slice(0,i)+"\nrun()\n";};
const methods={1:"dclear",2:"drect",3:"dpixel",4:"dtext",5:"dline",6:"dtext_opt",7:"drect_border",8:"dcircle",9:"dupdate",10:"dellipse",11:"dsubimage",12:"dhline",13:"dvline",14:"dimage",15:"dpoly"};
const browser=await chromium.launch({headless:true});
try {
    for(const variant of ["headless","instrument"]) {
        const summary={variant,backend:"chromium",reference_frames:18,reference_calls:{dclear:1,drect:4097,dpixel:4096,dtext:2,dupdate:18}};
        for(const [label,source] of [["original",original],["optimized",optimized]]) {
            const run=async(capture)=>{
                const page=await browser.newPage();
                try {
                    await page.goto(base);
                    return await page.evaluate(async({variant,source,capture,methods})=>{
                        const {loadMicroPython}=await import("/build/wasm-"+variant+"/micropython.mjs");
                        const {runPythonExtra,drawRGB565}=await import("/tools/pe-headless/pe_web.mjs");
                        const mp=await loadMicroPython({heapsize:1024*1024});
                        const {execution_ms,files}=await runPythonExtra(mp,source,{variant,capture,graphicsOnly:true});
                        if(!capture) return execution_ms;
                        const instrument=variant==="instrument";
                        const raw=files[instrument?"events.bin":"graphics.draw"];
                        const size=instrument?256:32, start=instrument?0:8;
                        if(!raw||(raw.length-start)%size) throw Error("missing or partial trace");
                        const view=new DataView(raw.buffer,raw.byteOffset,raw.byteLength),calls={};
                        for(let i=start;i<raw.length;i+=size){
                            const kind=view.getUint32(i+8,true)-(instrument?40:0),name=methods[kind];
                            if(name) calls[name]=(calls[name]||0)+1;
                        }
                        let hashes=null;
                        if(instrument){
                            const pixels=files["frames.rgb565"],stride=320*528*2;
                            if(!pixels||pixels.length!==18*stride) throw Error("frame count mismatch");
                            hashes=[];
                            for(let i=0;i<pixels.length;i+=stride){
                                const digest=new Uint8Array(await crypto.subtle.digest("SHA-256",pixels.subarray(i,i+stride)));
                                hashes.push(Array.from(digest,x=>x.toString(16).padStart(2,"0")).join(""));
                            }
                            const canvas=document.createElement("canvas");
                            drawRGB565(canvas,pixels.subarray(pixels.length-stride));
                            if(canvas.width!==320||canvas.height!==528) throw Error("canvas preview failed");
                        }
                        return {calls,frames:calls.dupdate,frame_hashes:hashes};
                    },{variant,source:prepare(source),capture,methods});
                } finally {await page.close();}
            };
            const timing=[];
            for(let i=0;i<3;i++)timing.push(await run(false)*1000);
            timing.sort((a,b)=>a-b);
            const result=await run(true);
            assert.deepEqual(result.calls,summary.reference_calls);
            assert.equal(result.frames,18);
            summary[label]={...result,samples_vm_us:timing,median_vm_us:timing[1]};
        }
        assert.deepEqual(summary.original.frame_hashes,summary.optimized.frame_hashes);
        summary.speedup=summary.original.median_vm_us/summary.optimized.median_vm_us;
        summary.status="ok";
        const out="build/browser-"+variant;
        await mkdir(out,{recursive:true});
        await writeFile(out+"/raytracer.json",JSON.stringify(summary,null,2)+"\n");
        console.log(JSON.stringify(summary));
    }
}finally{await browser.close();}
