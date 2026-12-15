# One pose change and normal Play on the same settled c07s page

Use the exact private build `e2ff8610f7ae7a05cd8df418d4fe26fcaa8c7ca2`
with ZIP SHA-256 `4ed958ad87af63d93f3b952bd9983042b554972ccf9127e204ef995b795ccc35`.
The observer extends [the previous harness](WARM.md) at
`75fcfafa9f9dbea30bb5729a5ee10d5f885e96c1`. This experiment concerns
rendering on one software environment. It does not assess the motion or
accept the build for release.

## Reproduction

Follow the isolation requirements in [QA_REPRO.md](QA_REPRO.md). In an
approved environment set `ZIP` to the private archive. The harness checks
the pinned archive and manifest before extracting the verified bytes to
temporary storage. Run sequentially at the repository root. Keep the
temporary directory local. The outer timeout bounds each pair, including
navigation, reset, observer setup and trace collection.

```bash
umask 077
D=$(mktemp -d)
for first in bottom play; do
  timeout -k 5 260 python c07s/pose_play.py "$ZIP" "$D/auto-$first" "$first" || echo "incomplete auto-$first"
done
for first in bottom play; do
  timeout -k 5 260 python c07s/pose_play.py "$ZIP" "$D/manual-$first" "$first" --manual || echo "incomplete manual-$first"
done
python c07s/pose_summary.py "$D"/{auto-bottom,auto-play,manual-bottom,manual-play} > "$D/report.json"
```

Each pair starts a fresh headless Chromium process on loopback `index.html`.
Both measured clicks in a pair use the same page and WebGL context. A trusted
**Стойка** click resets the second trial. Each trial starts stopped at
index 0 and time 0, waits 25 seconds and records context information before
clicking **Нижняя точка** or **Воспроизвести**. The wait and context query
allow prior work to drain without proving an empty queue. A second 25
second window after each click includes work after the Play button resets.
Reversing the action order in the second pair checks for a simple order
effect. No other browser jobs were launched concurrently.

The only differential uses a no-drag click on the viewer canvas before
the first trial. We check that camera position is unchanged by this click
and `activeView` is null before each measured action. This selects the
viewer's existing manual-camera path. It preserves the buffer and objects
but skips automatic reframing, so the final framing can differ.

In the delivered `viewer.js`, lines 211–250 implement `show` with one
synchronous call to `render`. Lines 270–280 route Bottom through `seek`
and start Play through a native animation callback. With a preset active,
both also call `setView`, which renders directly and calls `orbit.update`.
An OrbitControls change can trigger another render (lines 168–188).
In manual mode the isolated Bottom path calls only `show`. A single
counter update in preset mode cannot establish the number of render passes.

## Measurements

* All times are in ms from trusted click capture unless stated otherwise.
  The JS clock is `performance.now()`. A capture mark aligns the CDP
  timeline. A passive listener registered after the viewer measures
  handler return. A MutationObserver on the counter samples the state
  after the synchronous pose submission. This is an upper bound on when
  that JS work returned. No viewer, clock, animation or GL method is replaced.
* `updates` rows contain elapsed ms, playhead seconds, zero-based index,
  depth in mm, calls and triangles in the **last** Three.js render and
  playing status. Play stop is the button label reverting. The independent
  host interval uses monotonic console receipt times. A hold update counts
  a changed pose in [2, 2.5] seconds. These counts do not measure time
  spent in a stationary pose.
* A separate native rAF observer and 100 ms timer run throughout the window.
  Intervals include the delay from click to the first callback. Gap rows
  and task rows give start, end and duration. The 250 ms cutoff selects
  events for reporting only. CDP main-thread animation callback duration
  includes all observed callbacks, including the observer itself.
* CDP records Chromium `DrawFrame`, `DirectRenderer::DrawFrame`,
  `SkiaRenderer::SwapBuffers` and `Display::FrameDisplayed` event starts.
  `mainTasksAtLeast10Ms` uses `ThreadControllerImpl::RunTask` on
  `CrRendererMain`, including the task spanning click capture.
  `gpuSchedulerAtLeast1Ms` uses complete `Scheduler::RunTask` events on
  `CrGpuMain`. Enclosing tasks are excluded to avoid double counting.
  Elapsed spans can include waiting and preemption. These events do not
  separate execution from synchronization or identify a particular pose.
  The last display event is a proxy for subsequent browser work. No GPU
  fences, readback or physical presentation measurements were used.
* Local journals flush each action marker and mutation, then clock batches
  every 60 callbacks or 10 timer ticks. Trace events arrive at trace stop.
  On interruption the reducer keeps complete journal lines. Check for
  four pairs, two records per pair, trusted clicks, complete traces, valid
  end states and successful process exits before interpreting a full run.
  End fields are index, playhead seconds, playing and WebGL context lost.
  `traceComplete` records receipt of the CDP completion notification.
  `webGLAtLeast1Ms` covers named WebGL trace spans only. They can be
  nested inside scheduler tasks. `rafGapGpuTaskOverlapPct` gives, in
  rAF gap order, the percentage of each long gap overlapping the union
  of scheduler spans of at least 250 ms. The JS and CDP zero points
  differ by the short delay between click capture and its trace mark.
  Percentages are approximate. `timerTicksInsideRafGaps` follows the same order.

## Observations

[Scalar results](pose-play-results.json) in run order. Linux x86_64,
two CPUs of cgroup quota, Python 3.12.14, Playwright 1.62.0 and Chromium
156.0.8078.79. The renderer was ANGLE Vulkan 1.3.0 SwiftShader Device
(Subzero), WebGL 2 with antialiasing, viewport 480 × 480 CSS pixels, DPR 1
and drawing buffer 446 × 308. Each observed pose reported 161 draw calls
and 4,523,166 triangles for its last render. All times below are ms.

| Pair | Camera | Action | Handler | First pose | First DrawFrame | Max rAF gap | Longest CrGpuMain task | Play stop | First / last display event |
|---:|:---|:---|---:|---:|---:|---:|---:|---:|---:|
| 1 | Preset | Bottom | 12.6 | 11.9 | 20.0 | 9932.2 | 9931.9 | — | 9954.5 / 9954.5 |
| 1 | Preset | Play | 4.3 | 14.3 | 18.0 | 9391.6 | 9399.9 | 9424.2 | 9418.7 / 15746.6 |
| 2 | Preset | Play | 8.7 | 13.4 | 25.2 | 10450.6 | 10451.8 | 10485.8 | 10479.9 / 17527.8 |
| 2 | Preset | Bottom | 4.5 | 4.1 | 12.9 | 10095.7 | 10104.6 | — | 10118.8 / 10118.8 |
| 3 | Manual | Bottom | 4.5 | 4.1 | 13.6 | 2938.7 | 2945.8 | — | 2963.9 / 2963.9 |
| 3 | Manual | Play | 0.6 | 16.3 | 19.6 | 3314.6 | 3321.5 | 6586.9 | 3342.8 / 15692.9 |
| 4 | Manual | Play | 1.1 | 13.5 | 21.0 | 3232.9 | 3236.6 | 6352.2 | 3260.7 / 12433.0 |
| 4 | Manual | Bottom | 2.6 | 2.5 | 16.4 | 3119.2 | 3130.4 | — | 3147.5 / 3147.5 |

All four processes exited successfully. All eight trusted actions
reached their expected final states with the WebGL context intact.
Every trace returned a completion notification. Each observation
contained 250 timer ticks with a maximum interval of 129.7 ms across
the eight runs. All Play durations agreed with the independent host
receipt intervals to within 1.8 ms. An invalid archive was rejected
before browser startup. The reducer was also checked with eight
interrupted journals.

The preset Bottom click submitted one counter change at 2 s, index 240.
The main thread kept servicing its timer 99 and 101 times within the two
long rAF gaps. One preset action is enough to reproduce a roughly ten
second rAF gap without starting playback. The first preset Play gap is
similar, followed by two more gaps of about three seconds each. In these
two Play runs the last display event occurred 6.32 and 7.04 seconds after
the button reset.

Preset Play advanced from 0.0281 and 0.0227 s to 4.5 s with three pose
updates per trial. Manual Play produced five and four updates. It
advanced from 0.0282 to 3.328 s and from 0.0237 to 3.2568 s.
All four traces jumped across the 2–2.5 s hold. Manual Play continued to
produce browser display events 9.11 and 6.08 seconds after the button
reset. An earlier button reset alone would overstate the improvement.

In manual mode the isolated Bottom path still had rAF gaps of 2.94 and
3.12 seconds. The corresponding preset gaps were 9.93 and 10.10 seconds.
Across all eight action windows there were 19 rAF gaps over 250 ms.
Each overlapped long scheduler tasks on CrGpuMain for more than 99% of
its duration. The timer kept running within every gap. The longest
captured renderer main-thread task was 17.2 ms and the longest recorded
animation callback was 8.1 ms. There is no sign of a continuous
multi-second main-thread JS task explaining the stalls.

This pattern supports a substantial cost in the software rendering path
even for a single isolated pose. The manual-camera differential is
consistent with extra work from automatic framing. The trace cannot
attribute the difference to an exact number of passes, camera framing,
SwiftShader execution or synchronization individually. Observers and
tracing add overhead. Two runs per condition on this host do not predict
hardware GPU, phone or physical display performance.

## Proposed next experiment

On a separate, authorized experimental copy, keep the **same final preset
camera** and compare the current handler to one that batches pose, camera
and OrbitControls changes into one submission per visible state. Count
actual render invocations there and compare both the longest rAF gap and
the last browser display event using this protocol. Preserve the shipped
artifact as the control. A multi-second single-pass interval would still
require separate work on per-render cost. This experiment made no
player changes.
