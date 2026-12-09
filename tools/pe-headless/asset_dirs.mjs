// Host-only recursive snapshot into MEMFS. Never mounts the host FS.
import { lstat, readdir, readFile, realpath } from "node:fs/promises";
import { basename, relative, resolve, sep, isAbsolute } from "node:path";
const MAX_FILES=10000, MAX_BYTES=256*1024*1024;
const inside=(root,p)=>{const r=relative(root,p);return r===""||(!isAbsolute(r)&&r!==".."&&!r.startsWith(".."+sep));};
const posix=p=>p.split(sep).join("/");
export async function stageHostAssets(fs,args,cwd,script,out) {
    cwd=await realpath(cwd);
    script=await realpath(script);
    const plan=[], seen=new Map(), reserved=out?resolve(out):null;
    let root=null, bytes=0, files=0, dirs=0;
    for(let i=0;i<args.length;i++){
        const option=args[i].startsWith("--")?args[i]:"--asset";
        const path=resolve(cwd,option===args[i]?args[++i]??"":args[i]);
        if(!["--asset","--asset-dir","--asset-root"].includes(option)||!args[i])throw Error("invalid asset argument");
        if(option==="--asset-root"){if(root)throw Error("only one --asset-root");root=path;}
        plan.push({option,path});
    }
    function guest(path){
        if(!path)return "/work";
        if(path.split("/").some(p=>!p||p==="."||p===".."||p.includes("\\")||p.includes("\0")))throw Error("invalid guest path: "+path);
        return "/work/"+path;
    }
    function directory(name){
        const path=guest(name);
        if(seen.get(path)==="file")throw Error("asset path conflict: "+path);
        if(!fs.analyzePath(path).exists)fs.mkdir(path);
        if(!seen.has(path)){seen.set(path,"dir");dirs++;}
    }
    function parents(name){const parts=name.split("/");for(let i=1;i<parts.length;i++)directory(parts.slice(0,i).join("/"));}
    async function walk(path,name,expectDir){
        if(reserved&&inside(reserved,path))return;
        const st=await lstat(path);
        if(st.isSymbolicLink()||await realpath(path)!==path)throw Error("symlink assets are not supported: "+path);
        if(expectDir&&!st.isDirectory())throw Error("expected asset directory: "+path);
        if(st.isDirectory()){
            if(!expectDir&&name&&plan.some(x=>x.path===path&&x.option==="--asset"))throw Error("use --asset-dir for directories");
            parents(name);directory(name);
            for(const child of (await readdir(path)).sort())await walk(resolve(path,child),name?name+"/"+child:child,false);
            return;
        }
        if(!st.isFile())throw Error("not a regular asset file: "+path);
        const dst=guest(name);
        if(seen.has(dst)||fs.analyzePath(dst).exists)throw Error("duplicate asset destination: "+dst);
        if(++files>MAX_FILES||(bytes+=st.size)>MAX_BYTES)throw Error("asset snapshot exceeds file/byte limit");
        parents(name);
        const data=await readFile(path);
        if(data.length!==st.size)throw Error("asset changed while reading: "+path);
        fs.writeFile(dst,data);seen.set(dst,"file");
    }
    directory("");
    for(const {option,path} of plan){
        let name=option==="--asset-root"?"":inside(cwd,path)&&path!==cwd?posix(relative(cwd,path)):basename(path);
        if(option==="--asset"&&!inside(cwd,path))throw Error("individual asset must be inside cwd");
        await walk(path,name,option!=="--asset");
    }
    const filename=root&&inside(root,script)?posix(relative(root,script)):inside(cwd,script)?posix(relative(cwd,script)):basename(script);
    // __file__ points at a real staged script even when only external folders were supplied.
    parents(filename);
    if(!fs.analyzePath(guest(filename)).exists)fs.writeFile(guest(filename),await readFile(script));
    return {filename,files,dirs,bytes};
}
