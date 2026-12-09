#!/usr/bin/env python3
"""Run trusted PythonExtra programs without a GUI; save machine-readable evidence."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import statistics
import subprocess
import sys
import time

from drawtrace import EVENT, METHODS, TRACE_HEADER, InstrumentFileReader
from native_capture import capture_native


def summarize_trace(path, instrument=False):
    if not path.is_file():
        return {"available": False, "reason": "no drawing trace"}
    methods = {}
    frames = []
    calls = draw_ns = events = 0
    prev_update = None
    if instrument:
        reader = InstrumentFileReader(path)
        records = []
        while reader.offset < path.stat().st_size:
            before = reader.offset
            records.extend(reader.read())
            if before == reader.offset: break
        raw_events = [(e.when_ns, e.method_id, e.duration_ns) for e in records]
        trailing = path.stat().st_size % 256
    else:
        raw_events = []
        with path.open('rb') as f:
            if f.read(len(TRACE_HEADER)) != TRACE_HEADER:
                raise ValueError('invalid PEDRAW1 trace header')
            while True:
                raw = f.read(EVENT.size)
                if len(raw) != EVENT.size:
                    trailing = len(raw)
                    break
                raw_events.append(EVENT.unpack(raw)[:3])
    for stamp, kind, duration in raw_events:
        name = METHODS.get(kind, 'method_%d' % kind)
        item = methods.setdefault(name, {'calls': 0, 'total_ns': 0, 'max_ns': 0})
        item['calls'] += 1
        item['total_ns'] += duration
        item['max_ns'] = max(item['max_ns'], duration)
        events += 1
        calls += 1
        draw_ns += duration
        if name == 'dupdate':
            frames.append({'calls': calls, 'draw_ns': draw_ns, 'interval_ns': None if prev_update is None else stamp-prev_update})
            prev_update=stamp
            calls=draw_ns=0
    def stats(values):
        if not values:
            return None
        values = sorted(values)
        return {"min": values[0], "median": statistics.median(values),
                "p95": values[math.ceil(.95*len(values))-1], "max": values[-1],
                "mean": sum(values)/len(values)}
    return {"available": True, "format": "PEI1-events" if instrument else "PEDRAW1", "events": events,
            "completed_frames": len(frames), "unfinished_calls": calls,
            "trailing_bytes": trailing, "methods": methods,
            "frame_draw_ns": stats([f["draw_ns"] for f in frames]),
            "frame_interval_ns": stats([f["interval_ns"] for f in frames if f["interval_ns"] is not None]),
            "calls_per_frame": stats([f["calls"] for f in frames])}


def sha256(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    target = p.add_mutually_exclusive_group(required=True)
    target.add_argument("--exe", type=Path, help="native fxcp_headless executable")
    target.add_argument("--wasm", type=Path, help="CI micropython.mjs (wasm beside it)")
    p.add_argument("--variant", choices=("plain", "headless", "instrument"), help="default: native headless or plain WASM")
    p.add_argument("--graphics-only", action="store_true", help="full host: omit VM/storage/GC events for high-volume graphics workloads")
    p.add_argument("--asset", action="append", default=[], type=Path, help="stage file relative to cwd in WASM VFS")
    p.add_argument("--asset-dir", action="append", default=[], type=Path, help="recursively stage a folder, retaining its relative path or basename")
    p.add_argument("--asset-root", type=Path, help="stage entire project root into /work, retaining nested paths and empty directories")
    p.add_argument("--runtime", choices=("node", "deno"), default="node")
    p.add_argument("--script", type=Path, required=True)
    p.add_argument("--cwd", type=Path, help="defaults to script directory")
    p.add_argument("--out", type=Path, required=True, help="new directory for report and raw data")
    p.add_argument("--timeout", type=float, default=15)
    p.add_argument("--no-trace", action="store_true", help="baseline without draw recording")
    a = p.parse_args()
    if not math.isfinite(a.timeout) or a.timeout <= 0:
        p.error("--timeout must be positive and finite")
    script, out = a.script.resolve(strict=True), a.out.resolve()
    cwd = a.cwd.resolve(strict=True) if a.cwd else script.parent
    binary = (a.exe or a.wasm).resolve(strict=True)
    if a.exe and (a.asset or a.asset_dir or a.asset_root):
        p.error("asset staging is WASM-only; native programs use --cwd")
    out.mkdir(parents=True, exist_ok=False)
    variant = a.variant or ("headless" if a.exe else "plain")
    trace = out / ("events.bin" if variant == "instrument" else "graphics.draw")
    env = dict(os.environ)
    for key in ("PE_DRAW_TRACE", "PE_MAP", "PE_RUN_EVENT", "PE_READY_EVENT"):
        env.pop(key, None)
    if a.exe:
        cmd = [str(binary), str(script)]
        if not a.no_trace and variant == 'headless':
            env["PE_DRAW_TRACE"] = str(trace)
    else:
        runner = Path(__file__).with_name("wasm_run.mjs").resolve()
        cmd = ([a.runtime] if a.runtime == "node" else
               ["deno", "run", "--allow-read", "--allow-env", "--allow-sys", "--allow-write="+str(out)])
        cmd += [str(runner), str(binary), str(script), str(out), variant,
                "off" if a.no_trace else ("graphics" if a.graphics_only else "trace")]
        if a.asset_root:
            cmd += ["--asset-root", str(cwd / a.asset_root)]
        for path in a.asset_dir:
            cmd += ["--asset-dir", str(cwd / path)]
        for path in a.asset:
            cmd += ["--asset", str(cwd / path)]
    start = time.monotonic_ns()
    status, rc, error = "ok", None, None
    with (out / "stdout.txt").open("wb") as stdout, (out / "stderr.txt").open("wb") as stderr:
        try:
            if a.exe and variant == "instrument" and not a.no_trace:
                rc = capture_native(cmd, cwd, out, env, stdout, stderr, a.timeout, a.graphics_only)
            else:
                result = subprocess.run(cmd, cwd=cwd, env=env, stdout=stdout, stderr=stderr,
                                        stdin=subprocess.DEVNULL, timeout=a.timeout)
                rc = result.returncode
            if rc:
                status = "error"
        except subprocess.TimeoutExpired:
            status = "timeout"
        except OSError as exc:
            status, error = "launch_error", str(exc)
        except (RuntimeError, AssertionError) as exc:
            status, error = "capture_error", str(exc)
    elapsed = time.monotonic_ns() - start
    metrics = []
    with (out / "stdout.txt").open("r", encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith("PE_METRIC "):
                try:
                    value = json.loads(line[len("PE_METRIC "):])
                    if isinstance(value, dict):
                        metrics.append(value)
                except ValueError:
                    pass
    try:
        graphics = summarize_trace(trace, variant == "instrument")
    except ValueError as exc:
        graphics = {"available": False, "reason": str(exc)}
        if status == "ok":
            status = "invalid_trace"
    report = {"schema": 1, "backend": "native" if a.exe else a.runtime + "-wasm",
              "variant": variant, "status": status, "exit_code": rc, "error": error, "wall_ns": elapsed,
              "timeout_s": a.timeout, "script": str(script), "script_sha256": sha256(script),
              "binary": str(binary), "binary_sha256": sha256(binary),
              "cwd": str(cwd), "command": cmd, "graphics": graphics, "metrics": metrics,
              "trace_requested": bool(variant != "plain" and not a.no_trace),
              "limitations": ["host timing, not calculator timing",
                              "headless geometry trace is not a framebuffer",
                              "killed runs can lose buffered trace records"]}
    frame_file = out / "frames.rgb565"
    if status == "ok" and variant != "plain" and not a.no_trace and not graphics["available"]:
        report["status"] = status = "missing_trace"
    if frame_file.is_file():
        frame_bytes = 320*528*2
        hashes = []
        with frame_file.open("rb") as f:
            while True:
                pixels = f.read(frame_bytes)
                if not pixels: break
                if len(pixels) != frame_bytes:
                    report["status"] = status = "invalid_framebuffer"
                    break
                hashes.append(hashlib.sha256(pixels).hexdigest())
        report["framebuffer"] = {"width": 320, "height": 528, "format": "RGB565LE", "hashes": hashes}
        if status == "ok" and graphics["available"] and len(hashes) != graphics["completed_frames"]:
            report["status"] = status = "frame_count_mismatch"
    if a.wasm:
        report["wasm_sha256"] = sha256(binary.with_name("micropython.wasm"))
    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report))
    return 0 if status == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
