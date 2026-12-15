# c07s · rotation diagnostic for #7737940573

Use the same isolated Chromium environment and private ZIP as
[QA_REPRO.md](QA_REPRO.md), plus NumPy. Run from the repository root.

```sh
python c07s/rotation.py "$ZIP" > rotation-local.json
```

Add `--all` after the ZIP for all 480 live midpoints when GPU capacity permits.
Only scalar diagnostics go to stdout. The wrapper verifies the manifest and
ZIP before launching the existing browser harness. Keep temporary files and
stderr local. No need to rebuild the player or the motion.

## What is measured

* **keys** uses the first 42 mesh slots in replay-data.js. Each side has tibia,
  fibula, talus, calcaneus, 15 meshes with the same forefoot matrix, femur
  and patella. All 15 forefoot copies are checked for equality before counting
  that transform once. The 14 unique bone slots match the source convention.
* **live** is the unchanged index.html started by Play. After the native-clock
  playback, controlled animation timestamps drive the viewer. The check reads
  getCtReplayState().matrices (viewer.js lines 290–295, world transforms).
  **liveMidpoints** is the midpoint subset. No pixel capture or movie.
* **isolatedJS** evaluates lines 204–230 of the authenticated viewer.js with
  its bundled three-offline.js in a separate blank Chromium page. It uses
  standalone matrix holders for the 42 slots, calling the original transform
  block with alpha 0.5 at all intervals. This tests calculation only.
  maxLiveVsIsolatedElement compares all 42 slots at common midpoints.
* **elementwiseControl** averages the two raw endpoint matrices in each
  interval. It never runs inside the player. The count above 1e-8 uses the
  diagnostic level in the QA hypothesis and introduces no acceptance criterion.

The viewer checks adjacent matrix equality, then copies unchanged matrices
and exact keys directly. Otherwise it decomposes position, quaternion and scale,
uses position/scale lerp and rotation slerp, then composes the transform.
tick() uses holdUntil if present (lines 257–265). Interval 240 starts moving
at 2.5 s. The 2.0–2.5 s hold is checked separately against all 42 lower slots.

Gram = max absolute entry of RᵀR − I. Det = |det(R) − 1|. R is the upper
3×3 block read in column-major order with no normalization or repair. The
per-bone arrays contain [maximum Gram, maximum Det]. Peak ties use the first
time then the first bone in slot order. Focus interval indices are zero-based
left keys. Probe rows follow probeColumns. Focus rows, boundary samples and
off-grid probes are retained in the compact report.

These residuals do not test collisions, motion smoothness, anatomical correctness,
GPU precision after shader upload, hardware throughput or independent acceptance.

## Recorded coverage

[rotation-summary.json](rotation-summary.json) records the bounded run.
56 browser timestamps × 14 bone transforms, including 14 live midpoints.
All 480 midpoints were evaluated with the isolated JS path and the synthetic
control. A separate optional --all live pass was stopped after the software
renderer stalled for over 90 seconds at 0.815904864 s. No partial results
from that pass are included.
