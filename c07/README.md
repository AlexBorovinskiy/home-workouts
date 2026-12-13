# c07 · diagnostic Glide B

Unzip privately and open index.html. Where file navigation is disabled, run
`python -m http.server 8000 --bind 127.0.0.1` in the extracted folder and visit
http://127.0.0.1:8000/index.html. Press Play. No internet connection is required.
Do not redistribute the geometry or commit the archive, trace or movie.

From the repository root with access to the original Git objects, use Python 3.12,
NumPy 2.3.5, SciPy 1.17.0, Playwright 1.62.0, Pillow, Chromium 156, g++ and FFmpeg.

```sh
git fetch origin claude/ankle-fitaxis preview/squat-mvp-r5-standing-diagnostics
D=$(mktemp -d)
python c07/build.py "$D/c07.zip"
python c07/check_inputs.py "$D/c07.zip"
python c07/check.py "$D/c07.zip" "$D"
python c07/trace.py "$D/c07.zip" "$D"
OPENBLAS_NUM_THREADS=1 python c07/audit.py "$D/c07.zip" "$D/trace.json"
python c07/geometry.py "$D/c07.zip" "$D/trace.json" "$D/scene"
bash c07/movie.sh "$D"
python c07/video_check.py "$D/c07.mp4" "$D/manifest.json"
```

The parent commit supplies the c06 pipeline. The c05 geometry, viewer and timing
logic are byte-identical. Only replay data, report and title change. Upper meshes
use the inherited sagittal landmark retarget and timestamp interpolation from
the c05 archive and reference controls at 30e58d4082af49b1647e159bde86184be10ba068.
The new inputs are pinned in audit.json. No solver was run.

Solver k = donor rotation minus 22.64067272628008 degrees. The raw zero
failed the upstream residual test (4.152 > 0.5). The first exported row is
solver 0.25. The checks display solver k minus 0.25. Thus A ends at 25.75
(display 25.50), B at 33.25 (display 33.00). Display 25.25 has zero correction,
25.50 has about 0.011918. These labels do not change any frame or prove clearance.

## Coverage

* check_inputs compares 329 timestamps, hold, floor, all 13,818 lower matrices,
  mesh inventory and every unchanged ZIP member. The build requires exact depth
  agreement across legs, arms_forward_ramp and control_95_5.
* check uses the unpacked page and SwiftShader. Only the separate negative copy
  loses holdUntil. trace skips drawing in a temporary extraction and updates
  world matrices with the same viewer tick, using a deterministic animation clock.
* audit compares all 160 translations and 42 lower rotations at 14 keys and 10
  midpoints on both legs of the time curve. The right talus is tested against
  tibia and fibula on actual player triangles, including solver 26 at indices
  103 and 225. A boundary poses are separate sensitivity controls. Counts use
  the pinned segment test, 0.5 mm broad-phase margin and 1e-24 determinant
  epsilon. No continuous collision guarantee, left mesh test or clearance proof.
* The six-region support recount uses pinned plantar gaps for each morphology
  with the same floor and inclusive [-0.02,5] mm bounds. Only nominal passes
  all six at all 329 keys. Registered plantar.json is absent, so these are
  recounts, with no independent skin reconstruction or force validation.
* The velocity change near 1.29013 s and its reverse near 3.20987 s persist.
  See audit.json for signed interval rates. Independent QA should inspect both
  transitions on hardware WebGL before any promotion decision.
* Movie uses the trace and all player triangles with four fixed orthographic
  cameras and software shading. Samples span 0–4.5 s at 20 Hz inclusive.
  The final pose occupies the last 50 ms of the 4.55 s container. Playback
  speed in this video cannot establish real-time browser smoothness.
