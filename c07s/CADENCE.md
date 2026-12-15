# Native Play cadence · c07s

Use the isolated Linux setup and private ZIP described in [QA_REPRO.md](QA_REPRO.md).
The harness verifies the same pinned manifest and ZIP. It starts a fresh
Chromium session per run, serving the extracted archive on loopback only.
No viewer code, clock, WebGL calls or animation scheduling functions are replaced.
Run from the repository root, with no concurrent rendering jobs.

```bash
D=$(mktemp -d)
for name in base record record2 base2 tail; do
  timeout -k 5 160 python c07s/cadence.py "$ZIP" "${name%2}" "$D/$name.jsonl" || echo "incomplete $name"
done
python c07s/cadence_report.py "$D"/{base,record,record2,base2,tail}.jsonl > "$D/play.json"
timeout -k 5 20 python c07s/cadence_clock.py > "$D/blank.json"
```

Only run the blank-page control once, separately. Keep journals local.
They are flushed on every console sample so that partial observations survive
stalls. The outer timeout also bounds slow startup and browser shutdown.
An interrupted run can lack a trace or end marker. A missing journal means
startup failed before observation. Do not interpret missing events as zero.

## Reading the scalar evidence

* The reference is the trusted Play click, after page load and actionability
  checks. A capture listener reads performance.now() immediately before the
  viewer handler. The end is a MutationObserver on the button reverting to
  Play after pause(). Host time.monotonic() measures receipt of the corresponding
  console events, including transport delay. Neither duration includes shutdown.
* **base** only observes the click, button changes, context loss and final
  scalar state. **record** additionally observes the counter and queues an
  independent native rAF observer alongside the existing tick. Chromium tracing
  uses user timing, timeline, timeline.frame and benchmark events. **tail**
  extends trace collection after the end from 1.2 to 25 seconds.
* Each update row contains elapsed ms, playbackTime in seconds, zero-based
  key index, depth mm, renderer draw-call count and triangle count. In the
  pinned viewer show() sets the counter, then renders synchronously before
  the mutation observer runs. These are observed application updates after
  render submission. WebGL may still be processing commands. The callback
  rows give elapsed wall ms, native rAF timestamp relative to click in ms,
  and observed playbackTime. Repeated timestamps are retained. The extra
  observer can run without a pose change, particularly in the hold.
* Wall and simulation step summaries include the initial step from zero.
  The longest-step arrays give elapsed ms, simulated delta seconds, simulated
  start and end, then count of intervening key indices. P95 is nearest rank.
  Window counts use inclusive endpoints. No pose updates in a window alone
  cannot establish that playback skipped it. Check the playhead jumps too.
* CDP times are ms relative to the click mark. FireAnimationFrame covers
  viewer and observer callbacks. DrawFrame and DirectRenderer::DrawFrame
  refer to compositor stages. Display::FrameDisplayed is a headless display
  pipeline event. None identifies a specific canvas pose or establishes
  physical presentation, GPU completion, display refresh rate or iPhone behavior.
  Events during and after playback are separated. A browser may present
  previously queued work after the script reports completion.
* The separate blank-page control runs only native rAF callbacks in Chromium.
  It helps bound scheduler stalls without scene work. It cannot isolate
  the cost of any individual WebGL operation. No physical performance,
  anatomical or independent QA acceptance is inferred.

## Observed on the Cloud computer

[Five fresh launches](cadence-play.json), in order: base, record, record,
base, tail. Linux x86_64, two CPU quota, headless Chromium 156.0.8078.79,
480 × 480 CSS viewport, 446 × 308 WebGL 2 drawing buffer, ANGLE Vulkan
SwiftShader. All runs reached simulation 4.5 s and completed without observed
context loss. The baseline durations bracketed one traced result. This
small noisy sample cannot quantify observer overhead.

| Mode | Click to stop ms | Host receipt delta ms | Counter changes | First / last change ms | Longest gap ms |
|---|---:|---:|---:|---:|---:|
| base | 9284.0 | 9315.4 | — | — | — |
| record | 9852.0 | 9854.6 | 4 | 27.7 / 9851.7 | 9809.1 |
| record | 10815.4 | 10810.6 | 4 | 24.5 / 10815.0 | 10755.2 |
| base | 10099.4 | 10101.4 | — | — | — |
| tail | 6557.5 | 6559.8 | 2 | 19.7 / 6557.3 | 6537.6 |

Every detailed run jumped from key 0 to 480. The last simulation times
before the jump were 0.0370, 0.0428 and 0.0157 s. None sampled the bottom
hold or the selected early and deep windows. The native frame timestamp
in the first tail callback predated the start sample. The playhead briefly
read −0.0009 s without a counter change; tick caps the upper bound only.

The long tail captured Display::FrameDisplayed at 6550.421, 9606.385 and
13118.239 ms from click. The latter two occurred after the 6557.5 ms stop.
We cannot assign them to individual poses. The two shorter recordings
showed display-event gaps of 9790.985 and 10777.832 ms during playback.
[Blank-page reference](cadence-blank.json) recorded 248 callbacks over
4506.5 ms with a 16.7 ms median gap and 368.3 ms maximum. The large stalls
coincide with scene playback in this configuration. Separating startup
backlog from steady rendering cost requires a matched warm-start trace.
