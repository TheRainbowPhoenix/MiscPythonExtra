# Agent guide: building better PythonExtra apps

Work in PythonExtra first. Iterate on gameplay, GUI, input and typography at the actual 320x528 ClassPad viewport, then optimize using measurements. Only move hot paths or a finished prototype into C/C++ when there is a measured reason. Read the local [devtools README](tools/pe-headless/README.md) and the [gint type contract](https://github.com/TheRainbowPhoenix/pythonextra-template/blob/master/.typings/gint.pyi). Do not assume CPython or pygame APIs exist in MicroPython.

## 1. Choose the correct runtime

| Runtime | Use | Limits |
| --- | --- | --- |
| PythonExtra fxcp_headless Linux/Windows i386 | Actual MicroPython, native gint API, 32-bit pointer model, draw-call traces, input injection, virtual USB, asset and logic tests | Counts/geometry only: no pixel framebuffer or custom font rasterization. Host timings are not device timings. |
| Linux/Windows fxcp_instrument | Native SHM screen reader, Graphics recorder, USB bridge | custom font rasterization still limited; one consumer owns the trace ring. |
| CPython + repository gint.py (pygame) | Interactive visual iteration, screenshots, Python debugging and layout | Simulator, not proof of device compatibility or memory/performance. Keep it off calculator. |
| WASM fxcp_headless / fxcp_instrument | Native C gint, Node/Deno/browser, timed draw calls; full variant exports real RGB565 frames and VM/storage events | No native USB or blocking checkpoints. Explicit VFS asset staging. Legacy PyScript WASM remains plain. |
| Physical ClassPad | Final pixels, actual font metrics, touch/keyboard, RAM, frame/transfer timing | Required before claiming hardware performance. |

CI: [fxcp-headless](https://github.com/TheRainbowPhoenix/PythonExtra/actions/workflows/fxcp-headless.yml) builds all platforms and validates artifacts from the same run. Choose a successful main run and record commit/artifact hash. Planned rolling release: [headless-tools](https://github.com/TheRainbowPhoenix/PythonExtra/releases/tag/headless-tools). For current binaries use `gh run download RUN_ID -R TheRainbowPhoenix/PythonExtra -n ARTIFACT -D out`, where ARTIFACT is PythonExtra-fxcp-{headless,instrument}-{linux-i386,win32,wasm}. Linux artifacts contain a tar.gz preserving executable mode; on Debian/Ubuntu x86-64 install libc6-i386 if needed. No emulation of i386 on unsupported sandboxes is implied.

## 2. Repeatable agent loop

From the repository root, use a fresh output directory for each run:
```sh
python3 tools/pe-headless/runtime_report.py --exe /tmp/pe-linux/micropython \
  --script tools/pe-headless/fixtures/runtime_smoke.py --out /tmp/pe-native --timeout 15
python3 tools/pe-headless/runtime_report.py --wasm /tmp/pe-wasm/micropython.mjs \
  --runtime node --variant headless --script tools/pe-headless/fixtures/runtime_smoke.py --out /tmp/pe-wasm-node
# Same command with --runtime deno and a different --out for Deno 2.
python3 tools/pe-headless/view.py --trace /tmp/pe-native/graphics.draw \
  --source tools/pe-headless/fixtures/runtime_smoke.py
```
Read report.json, stdout.txt, stderr.txt and the raw graphics.draw. A successful process is not sufficient: assert expected state, frame count, event behavior and output. A timeout is a nonzero result and possibly a useful partial capture, not a pass. Raw traces are buffered and can lose tail records on kill. Prefer bounded scenarios (N frames/steps), scripted inputs, fixed RNG seed and clean exit. Do not alter the application's normal entry point just to make a smoke test pass; add a separate driver or a finite run function. The report's `graphics.methods` shows calls and accumulated/max nanoseconds, frame draw sums and inter-update intervals are separate, and no frame interval means no FPS estimate. For performance run a separate untraced baseline (`--no-trace`), repeat several times, discard warmup, compare median/p95 and record equivalent output. A draw call can have very little CPU cost in the headless stub; don't equate trace cost with LCD transfer.

Measure phases within the real VM using time.ticks_us(), time.ticks_diff(), gc.mem_alloc(), gc.mem_free(); gc.collect() before comparable snapshots, not every frame. For structured observations emit one line such as:
```python
import gc, json, time
gc.collect()
t = time.ticks_us()
# run a bounded workload here
print("PE_METRIC " + json.dumps({"phase": "update", "elapsed_us": time.ticks_diff(time.ticks_us(), t),
                                "heap_alloc": gc.mem_alloc(), "heap_free": gc.mem_free()}))
```
Keep this instrumentation opt-in; no per-frame console spam. Use TinyKing's bench.py (600 deterministic ticks, update vs draw+transfer, heap before/after) and diagnose.py (long memory soak) as patterns. Measure peak/transient allocation separately; sampled heap is not peak heap. Existing `profile_raytracer.py --exe ... --original tools/pe-headless/fixtures/raytracer_baseline.py --optimized render_raytracer.py --json ...` pairs native timings with a CPython RGB565 pixel oracle. Also see probe.py, audit_examples.py, test_gint_contract.py, test_draw_record.py and test_spu_client.py. Run `--help` for current flags.

## 3. Graphics, GUI and input

- Separate update/input, model and rendering. At 320x528 plan touch hit targets and physical key alternatives; test clipping, long strings, empty lists, cancellation, release/drag and repeated events. Use gint.dsize(text, font) for layout; use gint.dtext_opt with alignment and the documented byte-length argument rather than assuming it wraps.
- Draw static backgrounds once, dirty rectangles/changed cells only, batch operations and dupdate once per logical frame unless intentionally animating a wipe. Avoid repeated full-screen clears and per-pixel Python loops. Use dsubimage for sprite sheets and cached/native images; compare before/after pixel output in a renderer. Use dwindow_set/dwindow_get and restore the old clip.
- For modal UI prefer cinput.py and cinput_demo.py (both in this repo; canonical [source](https://raw.githubusercontent.com/TheRainbowPhoenix/MiscPythonExtra/refs/heads/master/cinput.py), [demo](https://raw.githubusercontent.com/TheRainbowPhoenix/MiscPythonExtra/refs/heads/master/cinput_demo.py), [wiki](https://classpad.dev/wiki/python/reference/cinput/)). Copy cinput.py beside the program on calculator; do not copy desktop gint.py. Check the source revision, as APIs evolve.
```python
import cinput
name = cinput.input("Name:", type="text", theme="dark", layout="azerty")
if name is not None:
    number = cinput.input("Amount:", type="numeric_int negative", theme="dark")
    choice = cinput.pick(["Play", "Settings", "Exit"], "Menu", theme="dark")
    if choice == "Play" and cinput.ask("Start?", "Begin the game?"):
        pass  # launch bounded application logic
```
Other examples: numeric_float, multi=True for list picker; Keyboard and ListView for custom activities; theme light/dark/grey and layouts qwerty/azerty/qwertz/abc. Handle None separately from empty/zero. Drain events at deliberate transition points, use keypressed/keydown appropriately and don't clear touch events before reading them. The demo's menu/quit paths are starting points. Test widget rendering and event handling separately; do not fake a completed dialog with a timeout. CPChat_optimized.py in tools/pe-headless/examples is a real example of only redrawing changed keyboard/list state.
- For remote interaction use spu_remote_server.py + spu_tcp.py on 127.0.0.1 only, then view.py --remote-log with usb_trace_proxy.py. This is a local arbitrary-code execution service, not a real USB device; hardware registers/SPU are deliberately unavailable. Pin compatible spu-tools commit 9719b7322a8ec01f70cb89e0c800b1f1826d26ec (EXEC protocol) until GEXEC/GCLEAR support is implemented.

## 4. Custom bitmap fonts and pixel art

Read [custom font example](https://classpad.dev/wiki/python/examples/custom-fonts/) and the linked custom font format/fxconv references. Start with a pixel font at native size, e.g. IBM VGA 8x16 or an 8x8 BIOS style from [Oldschool PC Fonts](https://int10h.org/oldschool-pc-fonts/) (CC BY-SA 4.0: retain attribution/license and satisfy redistribution terms). Convert a glyph grid PNG offline, using exact cell dimensions, matching charset ordering and no resampling/antialiasing. Example for the wiki's proportional 10x13 grid:
```sh
fxconv --font font_shmup.png -o shmup.py --py name:font_shmup charset:print \
  grid.size:10x13 grid.padding:0 grid.border:0 proportional:true title:Shmup
```
Change dimensions/proportional option to match your actual glyph sheet. Test accented text, punctuation, fallback glyphs, baseline and long strings. The generated module holds buffers and constructs gint.font(prop, line_height, data_height, block_count, glyph_count, char_spacing, line_distance, blocks, data, width, storage_size, glyph_index, glyph_width). Prefer generated metadata over hand-written tables; keep font and buffers alive. Example:
```python
import gint as g
from shmup import font_shmup
g.dfont(font_shmup)
try:
    w, h = g.dsize("PLAY", font_shmup)
    g.dtext((320-w)//2, 24, g.C_BLACK, "PLAY")
    g.dupdate()
finally:
    g.dfont(None)
```
Native/WASM headless traces only establish calls/geometry, not glyph rendering. Full instrumentation on each platform supports built-in bitmap fonts, but not custom rasterization. The pygame simulator may use its default bitmap even for custom fonts; check capability before trusting screenshots, then validate real device pixels. Alternative: bake static labels/glyph atlas as P4 RGB565 sprites offline (TinyKing build_hud.py uses Pillow ImageFont.truetype at 8/10 px; HUD labels baked once; changed digit cells use dsubimage). Do not ship desktop font builders or entire TTF files to calculator. For dynamic text use generated font or a bounded bitmap atlas, not per-character file reads.

## 5. PAK / GMPAK assets

A .pak extension alone doesn't define a format. Inspect the producer/reader before changing it. The attached TinyKing reference uses GMPK v1, documented here from its asset_tools.py, pak.py, build_hud.py, video.py, bench.py and bundle.py; it is not vendored in this repo. The public [CPyVid](https://github.com/TheRainbowPhoenix/CPyVid) uses the same container family (CPVid.py and generator_DONT_COPY_THIS_TO_CALC).

GMPK v1 on disk:
- Header `<4sHI` (10 bytes): GMPK, version 1, little-endian TOC offset.
- Payloads, then TOC `<I` count and count x `<16sBII` records (25 bytes): ASCII name NUL-padded to 16, kind byte, LE payload offset and length.
- Type 4 image payload `<BHHHBHI` (14 bytes): profile, width, height, stride, color count, palette length, data length. Palette follows then pixel data. TinyKing's P4 format IDs 5/6 (opaque/alpha) map explicitly to IMAGE_P4_RGB565/IMAGE_P4_RGB565A; don't assume wire IDs equal firmware enums. P4 uses 2 pixels/byte, high nibble first, even width, stride width//2 in TinyKing. Metadata LE, RGB565 palette words BE for SuperH. Alpha index 0 reserved. CPyVid type 1 is CPQOI delta; CPVid also supports type 5 monochrome; TinyKing instead uses entry kind 5 for collision data, so entry kinds are app-specific, not interchangeable.
- Validate magic/version/count/offset/range, short reads, duplicate names, dimensions, stride, palette/data lengths, caps and unsupported types. Use explicit endian parsing, not host-native struct layout.

Example from TinyKing: one open Pak, compact TOC, a reusable 76,800-byte 320x480 P4 background buffer + 32-byte palette + memoryview + one gint.image; use readinto() on room changes. HUD 320x48 and glyph/sprite sheets loaded once; draw changed cells only. `Pak.load_background(room)`, `Pak.read(name, limit=16384)`, `Pak.close()` in finally. Never load the entire archive into calculator heap; keep asset directory/paths portable, relative to __file__ when possible. Keep buffers alive for native images. CPyVid has META (fps/frames/width/height) and FRM_0000 etc; use bounded prefetch and deterministic keyframes/delta replay. The pack writer is offline, not runtime. Test pack parsing/truncation on host, then asset draw trace, then actual pixels/hardware memory. Ship only runtime files and .gmpak (TinyKing bundle.py lists runtime files); don't redistribute third-party game assets without permission.

## 6. Port PythonExtra to C/C++ after the prototype works

Compare [CPyVid/CPVid.py](https://github.com/TheRainbowPhoenix/CPyVid/blob/master/CPVid.py) with [CPVid](https://github.com/TheRainbowPhoenix/CPVid): src/gmpak.cpp/.hpp, src/player.cpp, src/cpqoi.c, src/perf.cpp, CMakeLists.txt. Start with the same fixture GMPAK, expected decoded frames, key/replay inputs, and timing/memory baseline.
1. Keep file format and behavior stable. Port parser to a bounded explicit LE reader (GMPak class owns FILE*, entries and cache); validate all sizes and read counts before allocating or decoding. Use fixed-width uint8_t/uint16_t/uint32_t and explicit BE RGB565 palette decode when needed. Do not memcpy unaligned packed structs or trust unchecked offsets.
2. Port pure logic/decode first; use reusable buffers, explicit ownership (RAII or matched malloc/free), no unbounded prefetch. Compare exact RGB565 frames and delta seeking/replay against Python before hardware optimizations.
3. Replace Python rendering/input with native gint calls (<gint/display.h>, <gint/keyboard.h>); translate dpoly coordinates to the native signature, preserve clipping/alpha, validate byte vs pixel stride. CPVid player.cpp decodes into a video buffer and copies rows to gint_vram; update once after full frame except deliberate first-frame wipe. Don't blindly copy existing C++ bounds/alpha handling: add regression tests.
4. Use CPVid perf.cpp's counters for file read, decode, display update and other time, not FPS alone. Measure actual ClassPad (prof_make/enter/leave/time), heap and battery-friendly pacing. Use the same input and output checks as Python.
5. Set up fxSDK/Gint, use CMakeLists.txt as reference (Gint::Gint, GenerateHH3, -Os, optional LTO, no exceptions/RTTI only if compatible). Run `fxsdk build-cp`, test MyAddin.hh3 and the runtime asset pack on ClassPad. The Python prototype remains a readable oracle.

## 7. Agent deliverables

For every optimization: provide exact commands, commit/artifact/runtime, input fixture, status/exit code, before/after timings and heap snapshots, draw stats, correctness assertion and any pixel/device validation not done. Save JSON plus raw evidence, not just screenshots or prose. Keep changes incremental and preserve human interactive workflow. Do not call host results hardware FPS, mock output real pixels, or a passing API-name check functional coverage.
### Cross-platform full-host capture

Use `runtime_report.py --exe micropython.exe --variant instrument --script app.py --out session` or the corresponding Linux executable. WASM uses `--wasm micropython.mjs --variant instrument --runtime deno`; stage each asset with `--asset`. For raytracer regression use `profile_matrix.py` (same original/optimized scripts, three untraced trials and captured draw counts; instrument compares actual RGB565 frame hashes). Open `events.bin` with `view.py --events` for offline call sites. Do not equate headless counters with pixels; browser/Node/Deno all use the compiled C backend, not a shim. Browser runs should be finite or use a Worker. See the [tool README](tools/pe-headless/README.md).

For multi-file WASM projects prefer `--asset-dir assets --asset-dir libs` or `--asset-root /path/project` together with `--cwd /path/project`. Nested directories, empty directories and script paths are retained in MEMFS; no host filesystem mount or writeback. See the README for limits and collision rules.
