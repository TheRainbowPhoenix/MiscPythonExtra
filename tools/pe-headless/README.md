# pe-headless — local inspector & USB remote

## Headless reports for agents and humans

Start with [AGENTS.md](../../AGENTS.md) for runtime selection, GUI/fonts, cinput, asset packs, optimization and C++ porting. No Tk or pygame is required for the CLI:

```sh
python3 tools/pe-headless/runtime_report.py --exe /path/to/micropython \
  --script tools/pe-headless/fixtures/runtime_smoke.py --out /tmp/pe-native
python3 tools/pe-headless/runtime_report.py --wasm /path/to/micropython.mjs \
  --runtime deno --script tools/pe-headless/fixtures/runtime_smoke.py --out /tmp/pe-deno
```

Use a new output directory each run. Each report includes artifact hashes, runtime status, elapsed host time, app-emitted PE_METRIC JSON, draw-call/frame summaries and raw logs/traces. Use --no-trace for a separate native timing baseline. Only trusted scripts; a timeout is not a security sandbox. The new fxcp_headless and fxcp_instrument WASM variants include native C gint; the legacy PyScript variant remains plain. Explicitly select --variant headless or instrument. See [verified CI artifact execution](https://github.com/TheRainbowPhoenix/PythonExtra/actions/runs/48398424893) and [raw evidence](https://github.com/TheRainbowPhoenix/PythonExtra/actions/runs/48398424893/artifacts/16331761929).


```sh
# Linux: capture a game without a framebuffer
PE_DRAW_TRACE=/tmp/graphics.draw /path/to/micropython render_raytracer.py
python3 tools/pe-headless/view.py --trace /tmp/graphics.draw --source render_raytracer.py

# Windows full instrumentation: read screen.mmap and click Record
python3 tools/pe-headless/view.py --shm /path/to/session/screen.mmap

# Linux: start a virtual calculator USB server, then use a second terminal
PE_USB_PORT=8765 /path/to/micropython tools/pe-headless/spu_remote_server.py
python3 tools/pe-headless/spu_tcp.py --port 8765 ping
python3 tools/pe-headless/spu_tcp.py --port 8765 exec "print(6 * 7)"
python3 tools/pe-headless/spu_tcp.py --port 8765 stop

# Profile and compare the raytracer in a native headless build
python3 tools/pe-headless/profile_raytracer.py --exe /path/to/micropython \
  --original tools/pe-headless/fixtures/raytracer_baseline.py --optimized render_raytracer.py \
  --json /tmp/raytracer-profile.json

# Preview the Tk inspector without an instrumented process
python3 tools/pe-headless/view.py --demo
```

# USB traffic inspector: start a localhost proxy between client and VM
python3 tools/pe-headless/usb_trace_proxy.py --port 8766 --target 8765 --log /tmp/usb.jsonl
python3 tools/pe-headless/spu_tcp.py --port 8766 exec "print(6 * 7)"
python3 tools/pe-headless/view.py --remote-log /tmp/usb.jsonl --demo

The native Linux USB server binds to **127.0.0.1 only**. It accepts Python code execution for local development; never expose its port publicly. It supports spu-tools `PING`, `EXEC`, `STATUS` and `STOP` but intentionally rejects raw SPU registers and DSP memory operations. For original spu-tools scripts, `spu_tcp.py --run /path/to/spu-tools/script.py ...` patches `USBClient.connect()` to use TCP (requires pyusb).

Recordings are opt-in, batched, and read on a background thread. Windows and Linux full instrumentation use the same 1 MiB SHM screen and trace ring; small native variants use `PE_DRAW_TRACE` files and approximate geometry, not raster playback. The Graphics inspector is an inspired UI, not a complete WebKit debugger. Pillow is optional for showing full-host RGB565 screen pixels.

The inspector retains the original **Performance, Console, Sources, Storage, Timelines, Remote** icon tabs and adds **Graphics**. Remote displays logged USB packets, direction, sizes, and hex previews; serial remains unimplemented. Unlike the archived full native debugger, this standalone recording viewer currently provides a static source view and Graphics/USB recordings rather than active VM stepping or storage instrumentation.


## Lower-allocation CPChat

```bat
py -3 view.py examples\CPChat_optimized.py --exe bin\micropython.exe --debug --usb-demo
```

The new `examples/CPChat_optimized.py` keeps `cinput.Keyboard` and
`cinput.ListView` unchanged, but stops redrawing them every 10 ms when the
visible state has not changed. USB polling continues once per second; on-screen
chat history is limited to the most recent 96 rows.

## spu-tools RemoteScreen demo (no SPU hardware)

Use the real `comm.draw.RemoteScreen` from
[mergmann/spu-tools](https://github.com/mergmann/spu-tools); install that
repository alongside MiscPythonExtra (Python 3.14, `pip install pyusb`).

```sh
# Linux: terminal 1 (Micropython virtual USB listener)
PE_USB_PORT=8765 ./micropython tools/pe-headless/spu_remote_server.py

# Linux or Windows: terminal 2 (genuine upstream RemoteScreen API)
python tools/pe-headless/run_spu_remote_screen.py --spu-tools ../spu-tools --port 8765

# Windows: instead launch the MicroPython server through the instrumented
# view.py with --usb-bridge, then use the same demo command above.
# When a USB capture proxy is attached, change --port to 8766.
```

The demo draws and updates animated boxes, lines, and text through upstream
`USBClient` and `RemoteScreen.push()`; it does not attempt to emulate the
SPU coprocessor. Linux native CI executes eight real USB-backed frames.

## Native/WASM parity and release

Use `runtime_report.py --exe ./micropython --variant instrument --script app.py --out report` on Linux or `--exe micropython.exe` on Windows. The same runner accepts `--wasm ./micropython.mjs --variant instrument --runtime deno`; add `--asset data.gmpak` (relative to script cwd) for explicit VFS staging. Full captures save `events.bin`, `storage.bin`, `frames.rgb565` and `screen.mmap`. Open recorded Graphics events with `view.py --events report/events.bin --source app.py`. The viewer reads the corresponding historical frames from `frames.rgb565` and storage events from `storage.bin` beside it (Pillow needed for pixel preview). Use `--graphics-only` for busy drawing workloads and `--no-trace` for timing. The native capture owns the SHM rings, so don't attach another consumer. Full capture is bounded to 256 frames; timeouts/incomplete traces are failures. WASM has no native USB transport or blocking debugger checkpoint. The browser preview is a finite-script demo; use a Worker for longer jobs. `pe_web.mjs` has no Node dependencies and returns raw capture buffers.

```sh
python tools/pe-headless/profile_matrix.py --wasm ./micropython.mjs --runtime deno --variant instrument --original tools/pe-headless/fixtures/raytracer_baseline.py --optimized render_raytracer.py --out /tmp/pe-ray
```
Switch to `--exe` for Windows/Linux and `--variant headless` for lightweight runtimes. The comparison checks the original CPython reference oracle, real native drawing counts and all actual RGB565 frame hashes for full hosts; VM timings use separate untraced runs. Find current validated artifacts in [fxcp-headless Actions](https://github.com/TheRainbowPhoenix/PythonExtra/actions/workflows/fxcp-headless.yml). The planned rolling release is `headless-tools`.

### Project filesystem staging

`--asset-dir assets --asset-dir libs` recursively copies folders into `/work/assets` and `/work/libs` (including empty directories). Paths inside `--cwd` retain their relative path; external folders use their basename. For a full project, use `--cwd /path/project --asset-root /path/project --script /path/project/main.py`. The root contents go directly into `/work`, with the entry script's nested path available as `__file__`. Multiple explicit directories are supported; conflicting file destinations and symlinks are rejected. The output folder is excluded from a recursive snapshot. Limits: 10,000 files, 256 MiB staged data. MEMFS is a copy, not a live host mount; guest writes do not modify host assets. `--asset` remains compatible for individual files. Native executables use the real `--cwd` instead.
