import assert from "node:assert/strict";
import {mkdtemp,mkdir,writeFile,rm,symlink,realpath} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {stageHostAssets} from "./asset_dirs.mjs";
const temp=await realpath(await mkdtemp(join(tmpdir(),"pe-assets-")));
function fs(){
    const items=new Map([["/","dir"]]);
    return {items,analyzePath:p=>({exists:items.has(p)}),mkdir:p=>items.set(p,"dir"),writeFile:(p,b)=>items.set(p,Buffer.from(b))};
}
try{
    const project=join(temp,"project"), external=join(temp,"outside");
    await mkdir(join(project,"assets","nested","empty"),{recursive:true});
    await mkdir(external);
    await writeFile(join(project,"main.py"),"pass");
    await writeFile(join(project,"assets","nested","a.bin"),Buffer.from([0,255]));
    await writeFile(join(external,"helper.py"),"x=42");
    let v=fs();
    await stageHostAssets(v,["--asset-dir",join(project,"assets"),"--asset-dir",external],project,join(project,"main.py"));
    assert.deepEqual(v.items.get("/work/assets/nested/a.bin"),Buffer.from([0,255]));
    assert.equal(v.items.get("/work/assets/nested/empty"),"dir");
    assert.equal(v.items.get("/work/outside/helper.py").toString(),"x=42");
    v=fs();
    const out=join(project,"out");await mkdir(out);await writeFile(join(out,"ignored"),"x");
    await stageHostAssets(v,["--asset-root",project],project,join(project,"main.py"),out);
    assert(!v.items.has("/work/out/ignored"));
    assert(v.items.has("/work/assets/nested/a.bin"));
    await assert.rejects(stageHostAssets(fs(),["--asset-dir",external,"--asset-dir",external],project,join(project,"main.py")),/duplicate/);
    if(process.platform!=="win32"){
        await symlink(external,join(project,"escape"));
        await assert.rejects(stageHostAssets(fs(),["--asset-root",project],project,join(project,"main.py")),/symlink/);
    }
    console.log("PASS: nested assets, empty directories, outside folder, root, collision and symlink checks");
}finally{await rm(temp,{recursive:true,force:true});}
