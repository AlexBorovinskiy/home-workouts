# Native Play after scene startup and reset

Use the private c07s ZIP and isolated environment in [QA_REPRO.md](QA_REPRO.md).
This is a scalar diagnostic extending [CADENCE.md](CADENCE.md) at
`668400e40e67fb942c218c85a181a63ef55a10b0`. No viewer, geometry, clock or
animation callback is replaced. Run sequentially from the repository root.
Each process has an external timeout and flushes a private event journal.

```bash
D=$(mktemp -d)
for name in pair1 settled1 settled2 pair2 immediate1 immediate2; do
  timeout -k 5 245 python c07s/warm.py "$ZIP" "$D/$name" "${name%?}" || echo "incomplete $name"
done
python c07s/warm_report.py "$D"/{pair1,settled1,settled2,pair2,immediate1,immediate2} > "$D/report.json"
```

The pair runs each use a fresh Chromium process, page, WebGL context and
loopback server. Cold means first Play with no deliberate delay after the
player becomes available. The inherited observer reads WebGL context
information before Play. This may itself synchronize with pending startup
work. The additional immediate control defers this context query until after
playback and tracing. Compare actual load-to-click times in the report.
Neither mode flushes the system file cache.

For repeat, the first run ends, tracing continues for 1.2 seconds and stops,
then the same page receives a real Standing click. We check index 0, time
zero and stopped playback. We wait 25 seconds from that readiness check
before installing the observer and clicking Play again. Settled is the first
Play in a fresh process with the same 25 second delay after readiness.
This wait allows work to drain without guaranteeing an empty GPU queue.
No concurrent render jobs were started. The viewport is 480 × 480 CSS pixels.

## Interpreting warm-results.json

* navigationMs is measured from navigation start. initialSubmittedMs is
  the first DOM mutation callback observing nonzero renderer draw calls after
  synchronous show(0). The load marker is loadEventEnd. Neither records
  physical visibility. The repeat keeps the same navigation origin.
* readyToProbeInstalledMs includes any deliberate wait plus observer setup.
  beforeClickMs uses negative times relative to the click, starting at
  initial submission or reset readiness. DrawFrame and Display::FrameDisplayed
  are Chromium compositor events and cannot identify specific poses.
* clickToEndMs is measured by performance.now() from trusted click capture to
  the Play button reverting. The independent receipt interval uses host
  monotonic time. The primary signal is the sequence of observed show()
  updates. See CADENCE.md for column order, skipped keys and native observer
  semantics. A hold can have no changed poses while playbackTime advances.
  Check both holdRafSamples and the simulation jump across that interval.
* This is an engineering observation on one software renderer, with no
  conclusions about physical display timing, hardware GPUs or phones.

## Findings

[Scalar evidence](warm-results.json) in execution order. Times in ms. Longest
gap includes the interval from click to the first observed application update.
Hold counts refer to observer callbacks with a playhead between 2 and 2.5 s.

| Session | Ready to click | Click to end | Updates | Longest gap | Hold |
|---|---:|---:|---:|---:|---:|
| First 1 | 12447 | 9958.1 | 4 | 9849.3 | 0 |
| Repeat 1 | 25046 | 9865.4 | 3 | 9837.2 | 0 |
| Settled 1 | 25080.8 | 9746.5 | 3 | 9717.9 | 0 |
| Settled 2 | 25102 | 9529.9 | 3 | 9498.0 | 0 |
| First 2 | 13022.8 | 9485.8 | 4 | 7380.9 | 1 |
| Repeat 2 | 25050.1 | 10555.9 | 3 | 10525.0 | 0 |
| Immediate 1 | 9951.3 | 13072.8 | 4 | 9550.2 | 0 |
| Immediate 2 | 13060.4 | 9623.9 | 4 | 9467.8 | 0 |

The second click was 92.7 ms faster in one pair and 1070.1 ms slower in
the other. All four repeat and settled runs submitted two early updates
then the final pose. First 2 reached 2.09 s once before jumping to 4.5 s.
No sustained hold was observed. All eight runs used Chromium 156.0.8078.79,
ANGLE Vulkan SwiftShader, WebGL 2 with a 446 × 308 buffer and antialiasing.
The observed scene reported 161 draw calls and 4,523,166 triangles per update.

The observer installation step took 12.37–12.95 s on fresh pages. Deferring
GL queries reduced that step to 4.5–34.2 ms, but the interval between probe
installation and the trusted click became 9.95–13.03 s. This includes
Playwright actionability and browser scheduling. The earliest actual click
was 9.99 s after load. No claim about an instantaneous post-load click.

Startup alone cannot explain these observations. The repeat and settled
runs still stalled after substantial idle time. This supports recurring
scene work or queue pressure, without isolating the GPU, compositor or
main thread. As a next experiment compare the same warmed page's ordinary
single-pose commands and Play. Trace main-thread tasks and browser GPU
queue events around each, keeping the buffer and scene fixed. This can
separate the cost of one draw burst from repeated playback scheduling.
