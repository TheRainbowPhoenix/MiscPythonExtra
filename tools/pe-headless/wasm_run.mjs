// Trusted finite scripts. No fake gint. CLI bridge for Node or Deno.
import { readFile, writeFile } from "node:fs/promises";
import { stageHostAssets } from "./asset_dirs.mjs";
import { basename, relative, resolve, sep } from "node:path";
import { pathToFileURL } from "node:url";
import process from "node:process";
import { performance } from "node:perf_hooks";
import { runPythonExtra } from "./pe_web.mjs";

globalThis.process ??= process;
const [modulePath, scriptPath, out, variant="plain", mode="trace", ...assetPaths] = process.argv.slice(2);
if (!modulePath || !scriptPath) {
    console.error("usage: wasm_run.mjs micropython.mjs script.py [out variant mode assets...]");
    process.exit(2);
}
try {
    const start=performance.now();
    const {loadMicroPython}=await import(pathToFileURL(resolve(modulePath)).href);
    const mp=await loadMicroPython({heapsize:1024*1024,
        stdout:line=>console.log(line),stderr:line=>console.error(line)});
    const source=await readFile(scriptPath,"utf8");
    const staged=await stageHostAssets(mp.FS, assetPaths, process.cwd(), scriptPath, out);
    const ready=performance.now();
    const result=await runPythonExtra(mp,source,{variant,capture:mode!=="off",
        graphicsOnly:mode==="graphics",filename:staged.filename});
    if(out) for(const [name,data] of Object.entries(result.files)) await writeFile(resolve(out,name),data);
    console.log("PE_METRIC "+JSON.stringify({phase:"wasm_host",startup_ms:ready-start,execution_ms:result.execution_ms, staged_files:staged.files, staged_dirs:staged.dirs, staged_bytes:staged.bytes}));
} catch(error) {
    console.error(error);
    process.exitCode=1;
}
