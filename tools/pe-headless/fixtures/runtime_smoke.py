"""Finite smoke test shared by native fxcp_headless and upstream WASM."""
import gc
import json
import struct
import sys
import time

def sample(label):
    gc.collect()
    print("PE_METRIC " + json.dumps({"phase": label, "heap_alloc": gc.mem_alloc(),
                                     "heap_free": gc.mem_free()}))

assert struct.calcsize("P") == 4
try:
    import gint
except ImportError:
    gint = None
print("PE_METRIC " + json.dumps({"phase": "capabilities", "gint": gint is not None,
                                 "pointer_bytes": struct.calcsize("P"),
                                 "version": sys.version}))
sample("before")
start = time.ticks_us()
value = 0
for i in range(1000):
    value += i*i
assert value == 332833500
print("PE_METRIC " + json.dumps({"phase": "compute", "checksum": value,
                                 "elapsed_us": time.ticks_diff(time.ticks_us(), start)}))
if gint is not None:
    if hasattr(gint, "trace_reset"): gint.trace_reset()
    for i in range(3):
        gint.dclear(gint.C_WHITE)
        gint.drect(10+i, 20, 40+i, 50, gint.C_BLUE)
        gint.dtext(10, 60, gint.C_BLACK, "PythonExtra")
        gint.dupdate()
    if hasattr(gint, "trace_stats"):
        print("PE_METRIC " + json.dumps({"phase": "graphics", "trace_stats": gint.trace_stats()}))
    else:
        assert gint.dgetpixel(12, 20) == gint.C_BLUE
        print("PE_METRIC " + json.dumps({"phase": "graphics", "instrument": True}))
sample("after")
