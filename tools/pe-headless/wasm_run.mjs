// Trusted, finite single-file Python scripts. No gint shim is injected.
// Use runtime_report.py for a process-level timeout.
import { readFile } from "node:fs/promises";
import { pathToFileURL } from "node:url";
import process from "node:process";
import { performance } from "node:perf_hooks";

globalThis.process ??= process;
const [modulePath, scriptPath] = process.argv.slice(2);
if (!modulePath || !scriptPath) {
    console.error("usage: node|deno run wasm_run.mjs micropython.mjs script.py");
    process.exit(2);
}
try {
    const start = performance.now();
    const { loadMicroPython } = await import(pathToFileURL(modulePath).href);
    const mp = await loadMicroPython({
        heapsize: 1024 * 1024,
        stdout: line => console.log(line),
        stderr: line => console.error(line),
    });
    const source = await readFile(scriptPath, "utf8");
    const ready = performance.now();
    mp.runPython(source);
    console.log("PE_METRIC " + JSON.stringify({
        phase: "wasm_host", startup_ms: ready - start,
        execution_ms: performance.now() - ready,
    }));
} catch (error) {
    console.error(error);
    process.exitCode = 1;
}
