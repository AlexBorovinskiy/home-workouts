# c07s · Triangle count and the pause after one Bottom click

**On SwiftShader the largest rAF gap fell by 67.35% and 66.53%** when
submitting 68.79% fewer triangles at the same buffer size and draw count.
Chromium's last display event came about 2.24 s and 1.96 s earlier.
Each render call returned within 6 ms of the click. The long pause
followed that return. A long CrGpuMain scheduler task overlapped
99.8–100% of the gap and can include both execution and waiting.

The reduced submissions changed the image. This isolates the effect of
shorter draw ranges in two matched pairs. It cannot separate vertex
processing from changes in coverage or other downstream work. No hardware
GPU, iPhone, visual equivalence, normal Play or independent QA result.

## Native click timing

All times are ms from trusted click capture. The rAF bounds are adjacent
callback arrival times across the largest pause. CDP uses the click’s
`pose-start` mark. Display is the last `Display::FrameDisplayed` event
in the 25 s post-click window. It does not identify a particular pose
or establish physical presentation.

| Run | Triangles | Render entry → return | First rAF | rAF gap bounds | Max gap | CDP DrawFrame | Display |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 A | 4,523,166 | 1.3 → 4.7 | 9.1 | 25.5 → 3352.7 | 3327.2 | 16.412 | 3351.805 |
| 2 B | 1,411,521 | 1.5 → 5.6 | 10.1 | 27.7 → 1113.9 | 1086.2 | 12.116 | 1111.880 |
| 3 B | 1,411,521 | 1.7 → 6.0 | 11.6 | 27.9 → 1015.9 | 988.0 | 15.562 | 1014.313 |
| 4 A | 4,523,166 | 1.2 → 5.0 | 10.5 | 27.0 → 2979.0 | 2952.0 | 15.492 | 2977.771 |

B minus A within adjacent pairs in [the measured order](triangle-cost-results.json).

* Run 2 minus 1 — max gap −2241.0 ms (−67.35%), display −2239.925 ms.
* Run 3 minus 4 — max gap −1964.0 ms (−66.53%), display −1963.458 ms.

## What changed

The [previous buffer comparison](PIXEL_COST.md) kept the complete mesh.
Here each fresh page warmed up with the full scene. A kept all triangles.
In B the [in-memory probe](triangle_probe.js) applied `setDrawRange` to
the 79 mesh geometries with at least 10,000 triangles. For each it kept
the first `floor(original triangles / 4)` complete triangles, starting at
zero. It used the index count when present and position count otherwise.
The other 81 meshes and the grid kept their full ranges. All affected
ranges were checked and restored before the page closed. This is a
diagnostic prefix cut. It changes surface coverage, occlusion and
potentially fragment work. It is unsuitable as a display substitute.

## What stayed fixed

* Each trial served the byte-checked ZIP directly from memory over
  loopback, with the original `index.html` and 16 scripts. No file was
  patched. No external page requests, page errors or lost contexts.
* Chromium 156.0.8078.79, Linux x86-64, two CPUs of quota, Python 3.12.14,
  Playwright 1.62.0. ANGLE Vulkan SwiftShader (Subzero), WebGL 2,
  antialiasing and four samples. Viewport 480 × 480, drawing buffer and
  GL viewport 446 × 308, DPR 1. The visible page kept the same partly
  scrolled canvas at (17, −114.3125) CSS px.
* One no-drag click at (24, 55) cleared the automatic preset without
  moving the camera. Each trial started in standing, settled 25 s before
  the measurement and received one trusted **Нижняя точка** click.
  It ended stopped at key 240, t = 2 s, depth 425.944553 mm. No Play.
* All 2,560 world-matrix scalars at each endpoint matched the respective
  source key and corresponding trial-1 pose exactly. Maximum differences
  were zero for 98 camera and nine OrbitControls values. Checks covered
  165 scene nodes, visibility, 160 meshes, 11 mesh materials and 380
  position, normal and index arrays. Private SHA-256 digests of array
  contents and serialized material settings matched before and after
  each click and across trials. Generated material UUIDs were excluded.
* Each trial had one renderer entry and return, one Three.js frame
  increment and one UI update. Forwarding counters on WebGL
  `drawElements` and `drawArrays` matched Three.js counts. Command order,
  primitive, method, type and starting offset matched run 1. Only the
  selected counts changed in B. All 161 draws and 50 grid lines remained.

## Reproduce privately

Use the [isolated setup](QA_REPRO.md) with build
`e2ff8610f7ae7a05cd8df418d4fe26fcaa8c7ca2` and private ZIP SHA-256
`4ed958ad87af63d93f3b952bd9983042b554972ccf9127e204ef995b795ccc35`.
The checks expect the recorded browser and context. Run sequentially from
this checkout with `ZIP` pointing to that file.

```bash
set -e
umask 077
D=$(mktemp -d)
timeout -k 8 700 python -u c07s/triangle_cost.py "$ZIP" "$D/run"
python c07s/triangle_results.py "$D/run" > "$D/result.json"
```

The [runner](triangle_cost.py) uses the existing native clock observer and
CDP recorder. The [reducer](triangle_results.py) requires all four completed
trials. Keep the local journals private. Wrong ZIP input must fail before
launch. Incomplete series and mismatched counts must fail validation.
