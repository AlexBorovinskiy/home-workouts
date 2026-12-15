# c07s single submission experiment

Batching reduced standalone Bottom from three renderer calls to one
and cut the longest rAF gap by 6.52–6.98 s. Play still made five calls
and skipped the hold. Its last Chromium display event came later in
both matched comparisons, even though the button reset earlier.

The experiment covered the two actions from standing in
[the previous measurement](POSE_PLAY.md). The measurement base
is `ea39cf4061ebd81f0f2b5f83fe837a5dd6374eee`. No change to the delivery,
geometry, motion inputs, interpolation, playhead formula, 2–2.5 s hold,
camera calculation, OrbitControls update or acceptance criteria.

## Reproduce

Use the approved isolated local environment in [QA_REPRO.md](QA_REPRO.md).
Use the private original c07s build `e2ff8610f7ae7a05cd8df418d4fe26fcaa8c7ca2`,
ZIP SHA-256 `4ed958ad87af63d93f3b952bd9983042b554972ccf9127e204ef995b795ccc35`.
From the repository root with `ZIP` set to that file, run sequentially.

```bash
umask 077
D=$(mktemp -d)
timeout -k 8 1060 python -u c07s/render_batch.py "$ZIP" "$D/run"
python c07s/batch_results.py "$D/run" > "$D/report.json"
```

The measurement script verifies the ZIP and manifest before extraction. It
checks the viewer SHA-256 before every in-memory edit and writes the
instrumented file only to a temporary loopback server directory. Every
arm starts from the same original bytes. The browser opens the original
`index.html` with all other files unchanged. No external page requests
are allowed. The input ZIP is verified again at exit.

Keep the working directory private. Journals flush clock batches, pose
updates and completed traces. The reducer returns status 2 and a partial
report if a run is missing or interrupted. On a new run check both exit
statuses, `complete`, `matchedContext`, `counterAgreement`, `stateEqual`,
`batchSingleSubmission` and `extraRenderDetected` before interpreting
the comparison. These checks describe this experiment only.

## What was measured

* Fresh headless Chromium process for each pair. Order was original,
  batch, batch, original. Pairs 1 and 2 measured **Нижняя точка** followed
  by **Воспроизвести**. Pairs 3 and 4 reversed the buttons. The second
  action used a real **Стойка** reset on the same page. Both started at
  rest, t = 0, with the oblique preset. Each action had a 25 s settling
  wait, a pre-click context query and a 25 s post-click observation.
  These allow time for prior work without certifying an empty queue.
* Both variants used the same observation code. The instrumented
  original kept the original rendering decisions. In the batch arm
  Bottom runs the original seek and automatic framing, including
  OrbitControls change events, while deferring their draw requests.
  One synchronous render follows. Play still computes its camera
  immediately, then lets the original first changed native tick submit
  the posed scene. The experiment leaves the original animation loop
  and its timestamps in place. Both arms retain the previous passive rAF
  observer. The intermediate camera-only submission is intentionally omitted.
  The test does not cover a pause before the first changed tick, manual
  interaction, resume, replay from the final index or resizing.
* A fifth fresh process runs the batched Bottom path with one deliberate
  extra real render. It uses the same single-submission test as the other
  runs. Its timings are excluded from the paired differences.
* Counts use the viewer render helper, entries and returns from the actual
  Three.js renderer and the change in `renderer.info.render.frame`.
  They are separate from the per-render GL draw-call count. None measures
  completed GPU work, displayed poses or refresh rate.
* Initial and final states are compared in memory with the corresponding
  action in pair 1. The first original is the reference, so its self-deltas
  are zero by construction. Each endpoint's world matrices are also
  compared directly with its own source key. Endpoints include index,
  playhead, interpolation fraction, depth and playing status. Bottom is
  index 240 at 2 s, Play ends at index 480 at 4.5 s. The first changed
  update compares camera and controls only. Native ticks occur at different
  times, so intermediate poses cannot be compared by update ordinal.
* Framing covers camera position, quaternion, up, scale, lens parameters,
  local, world, view and projection matrices and projection inverse.
  The sampled OrbitControls fields include target, saved position,
  target and zoom, angles, distance, limits, mode, last position,
  quaternion and target, pan offset, spherical state, scale and deltas.
  The preset and pressed buttons are checked separately. No vectors,
  matrices or donor files are included in the report.

## Reading the scalar evidence

[Results](render-batch-results.json) use ms since trusted click capture,
except for playhead seconds, depth in mm and explicitly named fields.
The environment records the browser's WebGL context. The host was Linux
x86_64 with two CPUs of cgroup quota, Python 3.12.14 and Playwright
1.62.0. Chromium 156.0.8078.79 ran ANGLE Vulkan SwiftShader (Subzero),
WebGL 2 with antialiasing, viewport 480 × 480, DPR 1, buffer 446 × 308.

* `render.calls` rows give renderer entry ms, return ms, native tick
  ordinal (0 for the click), playhead seconds and index. `click` is the
  synchronous count. `throughUpdates` gives cumulative calls through
  each pose observation. `atFirstChangedTick` excludes click-only work.
  `suppressed` counts deferred requests, including requests replaced by
  a new combined submission. The paired differences give the net reduction.
* `ticks` rows give elapsed ms, playhead seconds and selected index for
  every native viewer tick, including ticks without a changed pose.
  `holdTicks` uses [2, 2.5] s. `updates` rows give elapsed ms, playhead
  seconds, index, depth, last render draw calls, last render triangles
  and playing flag from the DOM mutation observer. `end` gives index,
  playhead seconds, playing and context loss.
* `rafIntervalsMs` includes click to first observer callback. Gap and
  long scheduler rows give start, end and duration. The maximum includes
  the whole window. Each Play `longGapPartsMs` row splits the matching
  gap over 250 ms into elapsed parts before and after the button reset.
  The split adds no callback. CDP event names and the timer follow
  [the earlier observer](POSE_PLAY.md).
  `playStopMs` observes the button label reverting, with a separate
  host monotonic receipt interval. The last `Display::FrameDisplayed`
  is the last such Chromium event in the window. It cannot identify
  a particular pose or a physical display time. CDP cannot separate
  software execution from waits. `batchMinusOriginal` matches the same
  action in the same order within each pair. A negative time difference
  means an earlier event or shorter interval.

## Results

The table follows execution order. All times are ms. The count column
gives synchronous renderer calls, calls through the first changed pose
and calls over the whole window, in that order. Updates count the pose
observer events. The final row is a deliberately duplicated render.

| Pair | Arm | Button | Click / through first / total | Updates | Max rAF gap | Stop | Last display event | After stop |
|---:|:---|:---|---:|---:|---:|---:|---:|---:|
| 1 | Original | Bottom | 3 / 3 / 3 | 1 | 9978.3 | — | 10001.2 | — |
| 1 | Original | Play | 2 / 3 / 5 | 3 | 10424.2 | 10452.0 | 17099.3 | 6647.3 |
| 2 | Batch | Bottom | 1 / 1 / 1 | 1 | 3455.8 | — | 3476.3 | — |
| 2 | Batch | Play | 0 / 1 / 5 | 5 | 3720.4 | 6983.8 | 17910.1 | 10926.3 |
| 3 | Batch | Play | 0 / 1 / 5 | 5 | 3552.3 | 6422.0 | 16746.2 | 10324.2 |
| 3 | Batch | Bottom | 1 / 1 / 1 | 1 | 2993.8 | — | 3021.7 | — |
| 4 | Original | Play | 2 / 3 / 5 | 3 | 9814.7 | 9850.4 | 16438.0 | 6587.6 |
| 4 | Original | Bottom | 3 / 3 / 3 | 1 | 9978.7 | — | 10005.7 | — |
| 5 | Extra | Bottom | 2 / 2 / 2 | 1 | 7025.8 | — | 7047.1 | — |

### Isolated Bottom

All three counters fell from three submissions to one in both orders.
The longest observer gap decreased by 6,522.5 and 6,984.9 ms. The last
Chromium display event moved earlier by 6,524.840 and 6,984.020 ms.
A single submission still left a roughly three-second gap. This result
applies to the isolated button in the measured software environment.

### Play

Both originals submitted two camera-only renders on click and one
render on the first changed tick. Both batches submitted zero on click
and one on that tick. The first changed tick itself always took one
render. The difference is the two prior submissions. Across a full run
the total stayed at **five**. The original submitted three changed poses
and the batch submitted five. Neither sampled the hold.

* Original playheads jumped from 0.0245 and 0.0263 s to 4.5 s.
* Batched playheads jumped from 0.0278 to 3.2944 s and from 0.0249
  to 3.2248 s. No native tick landed in [2, 2.5] in any of the four runs.
* The button reverted 3,468.2 and 3,428.4 ms earlier. Despite that, the
  last Chromium display event occurred **810.784 and 308.207 ms later**
  in the corresponding windows. Events continued for 10.93 and 10.32 s
  after button reset in the batch arm, compared with 6.65 and 6.59 s
  in the original arm. This provides no evidence that Play finished its
  browser display activity sooner. Two runs cannot establish a general
  slowdown.
* In both batched runs the largest rAF gap in the window occurred after
  button reset. The largest portions before reset were 3,664.9 and
  3,209.0 ms. The original gaps before reset were 10,424.2 and 9,814.7 ms.

### Controls, state and recovery

The two original and two batch pairs used identical measured contexts.
All three submission counters agreed for every action. In the extra
Bottom trial the detector correctly rejected two actual renders despite
only one counter update and an unchanged final state. Both ordinary
batched Bottom actions satisfied the single-render check. Both batched
Play actions satisfied it through their first changed pose.

Maximum absolute differences were zero for every compared state group.
This covered 2,560 world-matrix scalars across 160 objects at each
endpoint, 98 camera values, 38 sampled OrbitControls values and four
preset indicators. Camera, controls and preset indicators were also
compared at the first changed pose. The endpoint comparisons to each
source key were exact. All nine actions ended stopped at the intended
index and playhead with the WebGL context intact.

This report was recovered after an interruption before publication.
All nine journals and all nine completion markers survived. Each journal
had one trusted click, an observation end, a CDP completion notification,
a filtered trace, render counts, numeric state checks and a final state.
The traces were checked against the capture marks, button events and raw
observer intervals. A second reduction produced byte-identical JSON.
The private ZIP SHA-256 was verified again. No browser measurement was
repeated. The original shell exit status was unavailable. The numerical
comparisons were made live and only their errors and sizes were saved.
The journals alone cannot reconstruct the original camera and pose arrays.

This is a two-repetition engineering diagnostic with observer and trace
overhead. It does not establish a hardware or phone result, physical
presentation timing, independent QA or readiness for release.
