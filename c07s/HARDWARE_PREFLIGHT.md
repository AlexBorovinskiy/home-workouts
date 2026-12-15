# c07s hardware preflight · 2026-12-15 UTC

**BLOCKED on this host.** No identifiable hardware WebGL 2 backend was
available. The default headless browser created a SwiftShader context even
with `failIfMajorPerformanceCaveat: true`. No playback measurements were run.

* Build `e2ff8610f7ae7a05cd8df418d4fe26fcaa8c7ca2`
* Local ZIP 49,923,915 bytes, SHA-256 `4ed958ad87af63d93f3b952bd9983042b554972ccf9127e204ef995b795ccc35`
* Manifest SHA-256 `797af5b24fbc2a721998a72946dedf3d27822133eebc33c97f35683d3cd4544f`

## Backend evidence

Linux x86-64 exposed no DRM render nodes, NVIDIA, KFD or DXG device nodes,
and zero PCI display controllers among eight visible functions. No X11 or
Wayland display was configured. This describes the isolated environment.

Each row groups fresh launches of system Chromium 156.0.8078.79, headless,
via Python Playwright 1.62.0. The isolated runner used `--no-sandbox` and
excluded Playwright's `--enable-unsafe-swiftshader` default. On a blank page
at 480×480, try two separate 446×308 canvases with WebGL 2 and antialiasing,
setting `failIfMajorPerformanceCaveat` to false then true. Read
`WEBGL_debug_renderer_info` and browser CDP `SystemInfo.getInfo` (effective
command line, devices, GL, feature status) and `SystemInfo.getProcessInfo`.

| Requested graphics options | Launches | WebGL 2 successes, false / true | CDP WebGL status |
|---|---:|---:|---|
| Automatic | 1 | 1 / 1 | `unavailable_software` |
| Disable software rasterizer, with and without enabling GPU | 2 | 0 / 0 | `disabled_off` |
| Same pair for each ANGLE backend request (gl, gles, vulkan) | 6 | 0 / 0 | `disabled_off` |
| Disable software rasterizer and enable GPU, request ANGLE default, desktop GL or EGL | 3 | 0 / 0 | `disabled_off` |

Options were `--disable-software-rasterizer`, `--enable-gpu`,
`--use-gl=angle --use-angle=<backend>` or `--use-gl=desktop|egl`.
All 12 launches had one GPU process. Automatic selection added
`--use-angle=swiftshader-webgl`. CDP reported `ANGLE_SWIFTSHADER`, SwANGLE
5.0.0, vendor/device 65535/65535 and `gpu_compositing=disabled_software`.
Both contexts identified
`ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero) (0x0000C0DE)), SwiftShader driver)`.
All 11 other launches reported `(gl=disabled,angle=none)`, IDs 0/0 and
an empty (8) or disabled (3) GL renderer. None established a hardware device.

## Original UI and handoff

One further launch used `--enable-gpu --disable-software-rasterizer`.
The [documented loopback entry](README.md) served the verified ZIP contents
directly from memory. `index.html` returned HTTP 200 and matched the archive
byte for byte. All 16 scripts were served, with zero external page requests.
GL stayed disabled before and after navigation. The page showed a WebGL
error, had zero canvases and no replay API, and disabled both Play and
Bottom. Zero clicks. No hardware rAF, hold, reset or display events measured.

* **Independent QA** needs private access to the original ZIP. In an approved
  environment use the [QA checkout](https://github.com/AlexBorovinskiy/home-workouts/blob/94c12440230a9cd6a9b6fbc571b8c3ef1a08dda9/c07s/QA_REPRO.md)
  and run `python c07s/repro.py "$ZIP" > report.json` there. It verifies both
  hashes before launch and uses SwiftShader. Keep files local.
* **Hardware timing** requires a host where the OS adapter, Chrome GPU
  diagnostics and the viewer's unmasked renderer identify the same real
  device. Reject SwiftShader, llvmpipe, other software or unknown devices.
  The [existing observer](https://github.com/AlexBorovinskiy/home-workouts/blob/ea39cf4061ebd81f0f2b5f83fe837a5dd6374eee/c07s/pose_play.py)
  forces SwiftShader in its launcher. Reuse its `WATCH`, `CONTEXT` and
  `Recorder` with a verified hardware session and normal UI clicks, two
  Plays and one Bottom from standing. Separate rAF, playhead samples during
  2.0–2.5 s, button reset and browser display events. Physical presentation,
  iPhone behavior and independent acceptance remain unverified.
