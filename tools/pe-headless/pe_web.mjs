// Browser/Node/Deno compatible. Use a fresh MicroPython VM per measurement.
// For interactive web apps run bounded steps in a Worker, not a blocking main-thread loop.
export async function runPythonExtra(mp, source, {variant="plain", capture=true, graphicsOnly=false,
    assets={}, filename="main.py"}={}) {
    if (!["plain","headless","instrument"].includes(variant)) throw Error("invalid variant");
    if (variant !== "plain") {
        const rc = mp._module.ccall("pe_wasm_configure","number",["number"],
            [capture ? (graphicsOnly ? 2 : 1) : 0]);
        if (rc) throw Error("capture setup failed: "+rc);
    }
    if (!mp.FS.analyzePath("/work").exists) mp.FS.mkdir("/work");
    for (const [name, data] of Object.entries(assets)) {
        const parts = name.split("/");
        if (parts.some(p=>!p || p==="." || p===".." || p.includes("\\"))) throw Error("invalid VFS asset path");
        for (let i=1;i<parts.length;i++) {
            const dir="/work/"+parts.slice(0,i).join("/");
            if (!mp.FS.analyzePath(dir).exists) mp.FS.mkdir(dir);
        }
        mp.FS.writeFile("/work/"+name,data);
    }
    mp.FS.chdir("/work");
    const scriptDir="/work/"+filename.split("/").slice(0,-1).join("/");
    mp.runPython("import sys\nsys.path.insert(0, '/work')\nsys.path.insert(0, "+JSON.stringify(scriptDir)+")\n__file__ = "+JSON.stringify("/work/"+filename));
    const start=performance.now();
    let elapsed;
    try {
        mp.runPython(source);
        elapsed=performance.now()-start;
    } finally {
        if (variant !== "plain") {
            const rc=mp._module.ccall("pe_wasm_finish","number",[],[]);
            if (rc) throw Error("capture incomplete: "+rc);
        }
    }
    const files={};
    const names=variant==="headless"?{"graphics.draw":"/pe-graphics.draw"}:
        variant==="instrument"?{"events.bin":"/pe-events.bin","storage.bin":"/pe-storage.bin",
            "frames.rgb565":"/pe-frames.rgb565","screen.mmap":"/pe-screen.mmap"}:{};
    if(capture) for (const [name,path] of Object.entries(names)) {
        if(mp.FS.analyzePath(path).exists) files[name]=mp.FS.readFile(path);
    }
    return {execution_ms:elapsed, files};
}
export function drawRGB565(canvas, bytes) {
    if(bytes.length!==320*528*2) throw Error("expected one 320x528 RGB565 frame");
    canvas.width=320;canvas.height=528;
    const ctx=canvas.getContext("2d"), image=ctx.createImageData(320,528);
    for(let i=0;i<320*528;i++){
        const p=bytes[2*i]|bytes[2*i+1]<<8;
        image.data[4*i]=Math.floor((p>>11)*255/31);
        image.data[4*i+1]=Math.floor(((p>>5)&63)*255/63);
        image.data[4*i+2]=Math.floor((p&31)*255/31);
        image.data[4*i+3]=255;
    }
    ctx.putImageData(image,0,0);
}
