#!/usr/bin/env python3
"""Actual guest VFS regression for either compiled WASM variant."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--wasm",type=Path,required=True)
    p.add_argument("--runtime",choices=("node","deno"),required=True)
    p.add_argument("--variant",choices=("headless","instrument"),required=True)
    a=p.parse_args()
    runner=Path(__file__).with_name("runtime_report.py")
    with tempfile.TemporaryDirectory(prefix="pe asset tree ") as temp:
        t=Path(temp);root=t/"project";root.mkdir()
        (root/"app").mkdir()
        (root/"assets"/"levels"/"empty").mkdir(parents=True)
        (root/"libs").mkdir()
        (root/"libs"/"__init__.py").write_text("value=42\n")
        (root/"app"/"helper.py").write_text("value=12\n")
        (root/"assets"/"levels"/"map.bin").write_bytes(b"\x00\xff\x01")
        source=root/"app"/"main.py"
        source.write_text("""import os, gint, helper
from libs import value
assert helper.value==12 and value==42
assert __file__=='/work/app/main.py'
assert open('assets/levels/map.bin','rb').read()==bytes([0,255,1])
assert os.listdir('assets/levels/empty')==[]
with open('assets/levels/map.bin','wb') as f: f.write(b'guest')
gint.dclear(gint.C_WHITE)
gint.dupdate()
print('ASSET TREE PASS')
""")
        for mode,extra in (("root",["--asset-root",str(root)]),
                           ("dirs",["--asset-dir","app","--asset-dir","assets","--asset-dir","libs"])):
            out=root/("out-"+mode)
            cmd=[sys.executable,str(runner),"--wasm",str(a.wasm.resolve()),"--runtime",a.runtime,
                 "--variant",a.variant,"--cwd",str(root),"--script",str(source),"--out",str(out),"--no-trace",*extra]
            # Root snapshot first: no previous reports inside root.
            subprocess.run(cmd,check=True)
            assert "ASSET TREE PASS" in (out/"stdout.txt").read_text()
            report=json.loads((out/"report.json").read_text())
            assert report["status"]=="ok"
            assert (root/"assets"/"levels"/"map.bin").read_bytes()==b"\x00\xff\x01"
        print("PASS: real guest nested roots, module imports, binary assets, empty folders, isolated writes")

if __name__=="__main__":main()
