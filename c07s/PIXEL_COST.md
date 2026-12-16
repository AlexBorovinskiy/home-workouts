# c07s · Does a smaller WebGL buffer shorten one Bottom update?

**No improvement in either pair on SwiftShader.** Cutting the buffer from
137,368 to 34,342 pixels (−75%) left a roughly three-second stall. These
observations give no reason to prioritize lower resolution for this stall
before a hardware test. Two pairs cannot establish a general slowdown or
apportion time between geometry, shaders, transfers and waits.

## Matched results

One trusted **Нижняя точка** click from standing per row, in execution order.
Times are ms from click capture. Render is Three.js entry → return. The rAF
bounds are consecutive callback arrivals around the largest gap. Each run
had exactly one gap above 250 ms. Subtract the left bound from the right.

| Run | Actual GL buffer | Render | First rAF | rAF gap bounds | Gap | rAF count |
|---|---:|---:|---:|---:|---:|---:|
| 1 A | 446 × 308 | 2.0 → 6.3 | 10.1 | 26.2 → 2677.5 | 2651.3 | 1344 |
| 2 B | 223 × 154 | 1.3 → 3.6 | 11.7 | 28.2 → 3059.1 | 3030.9 | 1322 |
| 3 B | 223 × 154 | 1.1 → 4.9 | 11.5 | 28.1 → 2997.3 | 2969.2 | 1324 |
| 4 A | 446 × 308 | 0.8 → 3.2 | 10.2 | 26.7 → 2829.1 | 2802.4 | 1334 |

CDP times use the click's `pose-start` mark. Each trace had one
`Display::FrameDisplayed` event after that mark. Its timestamp does not
identify the pose or prove physical presentation. The long
`Scheduler::RunTask` on CrGpuMain overlapped 99.9–100% of the rAF gap.
It may include waiting.

| Run | DrawFrame | SkiaRenderer::SwapBuffers | CrGpuMain task bounds | Display::FrameDisplayed |
|---|---:|---:|---:|---:|
| 1 A | 12.352 | 13.359 | 17.282 → 2676.792 | 2676.689 |
| 2 B | 16.422 | 17.153 | 18.653 → 3057.694 | 3057.341 |
| 3 B | 13.645 | 14.244 | 15.016 → 2995.345 | 2995.241 |
| 4 A | 17.025 | 17.607 | 17.650 → 2827.364 | 2827.141 |

* A/B, run 2 minus 1 — gap **+379.6 ms** (+14.32%), display +380.652 ms.
* B/A, run 3 minus 4 — gap **+166.8 ms** (+5.95%), display +168.100 ms.

## Isolation checks

All four runs had one pose update, one viewer render request, one actual
renderer invocation and one Three.js frame increment. Before and after
each click, 160 visible meshes, 161 draw calls, 4,523,166 triangles and
50 lines matched. All 165 scene visibility flags matched. Floor visible,
guides hidden, page visible with zero visibility changes. The canvas was
partly scrolled above the window in every trial at the same CSS rectangle
(x 17, y −114.3125, width 446, height 308). The GL viewport filled its buffer.

The final state was stopped at key 240, 2.0 s, depth 425.944553 mm. Maximum
absolute error against the standing and Bottom source keys was zero for all
2,560 world-matrix scalars per endpoint. Maximum differences across runs
were zero for both poses, 98 camera values including projection, 38 sampled
OrbitControls values and four preset indicators. Framing stayed fixed
through each click. Vertical FOV 36°, aspect 223/154, zoom 1. No page
errors, lost contexts or external page requests.

## Reproduction with the private archive

Build `e2ff8610f7ae7a05cd8df418d4fe26fcaa8c7ca2`. Verify the untouched
ZIP SHA-256 `4ed958ad87af63d93f3b952bd9983042b554972ccf9127e204ef995b795ccc35`
and the [manifest](manifest.json) SHA-256
`797af5b24fbc2a721998a72946dedf3d27822133eebc33c97f35683d3cd4544f`.

1. Use the [isolated setup](QA_REPRO.md) and observers at
   `1e4dc598cf4483660144a9d509022a67a9078a6f`. Start four fresh processes
   sequentially, A/B then B/A, each with a separate temporary extraction.
   Linux x86-64, two CPUs of quota, Python 3.12.14, Playwright 1.62.0,
   headless Chromium 156.0.8078.79, ANGLE Vulkan SwiftShader (Subzero),
   WebGL 2, antialiasing on, four samples, viewport 480 × 480, DPR 1.
2. Use [render_batch.instrument](render_batch.py) in `original` mode for
   both arms. Keep renderer pixel ratio 1 and CSS updates off. Only in B,
   halve both dimensions passed to `renderer.setSize` during resize.
   Use full CSS dimensions for camera aspect in both. Serve the original
   `index.html` on loopback and compare its response with the ZIP entry.
3. Click the canvas at (24, 55) without dragging. Verify that the camera
   stayed put and `activeView` is null. Scroll `#bottom` into view. Settle
   for 25 s. Check [CONTEXT](pose_play.py), GL viewport, scene counts and
   `__batchState()`. Attach `observer()` for Bottom and start `Recorder`.
   Click `#bottom` once and observe for 25 s with native clocks. Stop the
   observers, check `__batchEnd()` and repeat the state and context reads.
   Skip the default multi-action runner. No Play or render batching.
4. Use [pose_summary](pose_summary.py) timing rules, including click to
   first rAF. Compare B minus A within each pair. Reject mismatched counts,
   visibility, camera, keys or incomplete traces. Keep raw data private.

All four original journals, CDP completion flags and the ABBA completion
marker survived interruption. Recalculation from the saved timestamps
reproduced the pre-interruption scalar summary byte for byte. No trial was
repeated. This engineering check leaves hardware, iPhone and independent
QA unverified.
