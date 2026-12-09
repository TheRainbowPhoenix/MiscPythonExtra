#!/usr/bin/env python3
"""Same original/optimized raytracer on any actual runtime; separate timing/capture."""
import argparse
import hashlib
import json
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile

from profile_raytracer import capture_pixels, prepare

def main():
    p=argparse.ArgumentParser(description=__doc__)
    target=p.add_mutually_exclusive_group(required=True)
    target.add_argument("--exe",type=Path)
    target.add_argument("--wasm",type=Path)
    p.add_argument("--runtime",choices=("node","deno"),default="node")
    p.add_argument("--variant",choices=("headless","instrument"),required=True)
    p.add_argument("--original",type=Path,required=True)
    p.add_argument("--optimized",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--trials",type=int,default=3)
    a=p.parse_args()
    if a.trials<1: p.error("positive trials required")
    out=a.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    reference=capture_pixels(a.original)
    assert reference==capture_pixels(a.optimized), "reference render mismatch"
    runner=Path(__file__).with_name("runtime_report.py").resolve()
    target=["--exe",str(a.exe.resolve())] if a.exe else ["--wasm",str(a.wasm.resolve()),"--runtime",a.runtime]
    summary={"variant":a.variant,"backend":a.runtime if a.wasm else "native",
             "reference_frames":len(reference["frames"]),"reference_calls":reference["calls"]}
    for label,source in (("original",a.original),("optimized",a.optimized)):
        script=out/(label+".py")
        code="import time, gc, json\n_t=time.ticks_us()\n"+prepare(source)+'''
_dt=time.ticks_diff(time.ticks_us(),_t)
print("PE_METRIC "+json.dumps({"phase":"raytracer","elapsed_us":_dt,"heap_alloc":gc.mem_alloc(),"heap_free":gc.mem_free()}))
'''
        script.write_text(code,encoding="utf-8")
        def run(name,extra):
            dest=out/name
            cmd=[sys.executable,str(runner),*target,"--variant",a.variant,"--script",str(script),
                 "--out",str(dest),"--timeout","90",*extra]
            proc=subprocess.run(cmd,capture_output=True,text=True,timeout=100)
            if proc.returncode:
                raise RuntimeError(f"{name}: {proc.stderr[-2000:]}\n{proc.stdout[-2500:]}")
            return json.loads((dest/"report.json").read_text())
        timing=[]
        for trial in range(a.trials):
            r=run(label+"-timing-"+str(trial),["--no-trace"])
            metric=next(x for x in r["metrics"] if x["phase"]=="raytracer")
            timing.append(metric["elapsed_us"])
        r=run(label+"-capture",["--graphics-only"])
        g=r["graphics"]
        assert g["available"] and g["trailing_bytes"]==0 and g["completed_frames"]==len(reference["frames"]),g
        assert {k:v["calls"] for k,v in g["methods"].items()}==reference["calls"],g
        hashes=r.get("framebuffer",{}).get("hashes")
        if a.variant=="instrument":
            assert hashes and len(hashes)==len(reference["frames"]),r
        summary[label]={"median_vm_us":statistics.median(timing),"samples_vm_us":timing,
                        "calls":{k:v["calls"] for k,v in g["methods"].items()},"frames":g["completed_frames"],
                        "frame_hashes":hashes,"binary_sha256":r["binary_sha256"]}
    assert summary["original"]["calls"]==summary["optimized"]["calls"]
    assert summary["original"]["frame_hashes"]==summary["optimized"]["frame_hashes"],"actual rendered frames differ"
    a_us=summary["original"]["median_vm_us"]; b_us=summary["optimized"]["median_vm_us"]
    summary["speedup"]=a_us/b_us if b_us else None
    summary["status"]="ok"
    (out/"raytracer.json").write_text(json.dumps(summary,indent=2)+"\n")
    print(json.dumps(summary,indent=2))

if __name__=="__main__":
    main()
