"""Portable native full-host capture; owns the two SPSC consumer cursors."""
import mmap
import os
from pathlib import Path
import struct
import subprocess
import time

SIZE = 1048576
FRAME = 320*528*2
MAX_FRAMES = 256
MAX_TRACE = 128*1024*1024

def capture_native(cmd, cwd, out, env, stdout, stderr, timeout, graphics_only=False):
    path = out / "screen.mmap"
    with path.open("w+b") as f:
        f.truncate(SIZE)
        with mmap.mmap(f.fileno(), SIZE, access=mmap.ACCESS_WRITE) as mem, \
             (out/"events.bin").open("wb") as events, \
             (out/"storage.bin").open("wb") as storage, \
             (out/"frames.rgb565").open("wb") as frames:
            def get(word):
                return struct.unpack_from("<I", mem, 4*word)[0]
            def put(word, value):
                struct.pack_into("<I", mem, 4*word, value)
            def drain(control, offset, capacity, dest):
                w, r, drops = struct.unpack_from("<III", mem, control)
                count = (w-r) & 0xffffffff
                if count > capacity:
                    raise RuntimeError("corrupt SHM ring")
                if dest.tell()+count*256 > MAX_TRACE:
                    raise RuntimeError("trace capture exceeds 128 MiB")
                for i in range(count):
                    start = offset+((r+i)%capacity)*256
                    dest.write(mem[start:start+256])
                struct.pack_into("<I", mem, control+4, w)
                return drops
            put(0, 0x50454931); put(1, 1)
            put(17, 0x100 | 2 | (0x200 if graphics_only else 0))
            put(32, os.getpid())
            env = dict(env, PE_MAP=str(path))
            process = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                                       stdout=stdout, stderr=stderr)
            deadline = time.monotonic()+timeout
            last_checkpoint = frame_count = 0
            drops = (0, 0)
            try:
                while True:
                    drops = (drain(1024, 400000, 1024, events),
                             drain(1240, 664000, 512, storage))
                    if get(6) == 2 and get(9) != last_checkpoint:
                        last_checkpoint = get(9)
                        current = get(8)
                        if current != frame_count:
                            if current != frame_count+1 or current > MAX_FRAMES:
                                raise RuntimeError("missing frame or frame capture limit")
                            assert not get(7) & 1
                            frames.write(mem[4096:4096+FRAME])
                            frame_count = current
                        # Drain again while the producer is stopped. The first drain
                        # may have observed a cursor from before the checkpoint.
                        # Releasing early can accumulate two frames and overflow
                        # the 1024-entry ring on a slow Windows consumer.
                        drops = (drain(1024,400000,1024,events),
                                 drain(1240,664000,512,storage))
                        put(15, (get(15)+1)&0xffffffff)
                    rc = process.poll()
                    if rc is not None:
                        drops = (drain(1024,400000,1024,events),
                                 drain(1240,664000,512,storage))
                        if rc == 0 and (any(drops) or get(8)!=frame_count):
                            raise RuntimeError(f"incomplete trace: drops={drops}, frames={frame_count}/{get(8)}")
                        return rc
                    if time.monotonic() >= deadline:
                        raise subprocess.TimeoutExpired(cmd, timeout)
                    time.sleep(.001)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait(timeout=5)
