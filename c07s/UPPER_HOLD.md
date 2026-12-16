# c07s · Upper chain at both hold boundaries

Both live hand markers moved at a secant speed of **19.715 mm/s** on
each adjacent active interval. The [Trainer calculation](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7752498339)
of **22.346 mm/s** reproduces for the ramp alone. c07s uses that ramp's
world arm direction with the LP candidate's shoulder and upper trunk.
These different shoulder trajectories explain the different hand speeds.

## Five controlled playheads

[Scalar evidence](upper-hold-results.json) comes from the original
`index.html` via loopback. Chromium 156.0.8078.79 used WebGL 2 on ANGLE
Vulkan SwiftShader (Subzero). One trusted Play click started at zero.
The [probe](upper_hold.py) set the clock origin during the click and
supplied timestamps to the viewer's own queued animation callback.
The ZIP, page, viewer methods and data were unchanged. Each playhead
equalled the requested time exactly. No other cycle samples were taken.

| Actual t (s) | Key | World arm L/R (°) | Live upper pitch = LP (°) | Ramp pitch (°) | Live arm relative to trunk L/R (°) |
|---:|---:|---:|---:|---:|---:|
| 1.912813243230413 | 239 | 89.612755 | 34.184914 | 27.819053 | 123.797669 |
| 2.000 | 240 | 90 | 34.405140 | 27.947263 | 124.405140 |
| 2.250 | 240 | 90 | 34.405140 | 27.947263 | 124.405140 |
| 2.500 | 240 | 90 | 34.405140 | 27.947263 | 124.405140 |
| 2.587186756769587 | 241 | 89.612755 | 34.184914 | 27.819053 | 123.797669 |

All six world matrices read from `getCtReplayState()` matched the
corresponding exported matrices exactly at every sample. Key 240 has
`holdUntil=2.5`, matching both inputs' `hold_until`. The end of the hold
uses the same key. The seven registered markers had **0 mm** maximum
drift across 2.0, 2.25 and 2.5 s. Repeated reads of the held state need
no fresh draw. Across the three distinct keys the largest registered
anchor or arm-vector error was 1.350 × 10⁻¹³ mm or less. The largest
angle error against the applicable reference was below 2.85 × 10⁻¹⁴°.

## Secants

Each active duration is 0.087186756769587 s. Linear values are endpoint
distance divided by time. Angular values are signed differences divided
by time. Entries give **incoming / outgoing** values. All four quantities
were zero over the 0.5 s hold.

| Source | Hand (mm/s) | Shoulder (mm/s) | World arm (°/s) | Upper pitch (°/s) |
|---|---:|---:|---:|---:|
| Live left | 19.715 / 19.715 | 31.637 / 31.637 | +4.442 / −4.442 | +2.526 / −2.526 |
| Live right | 19.715 / 19.715 | 31.637 / 31.637 | +4.442 / −4.442 | +2.526 / −2.526 |
| LP candidate | 19.715 / 19.715 | 31.637 / 31.637 | +4.442 / −4.442 | +2.526 / −2.526 |
| Ramp alone | 22.346 / 22.346 | 28.413 / 28.413 | +4.442 / −4.442 | +1.471 / −1.471 |

**Negative control, offline only.** Ignoring `hold_until` gives an outgoing
denominator of 0.587186756769587 s. Both live hand secants then fall to
2.927325 mm/s and the ramp alone to 3.318028 mm/s, a 6.734816-fold
underestimate. Over the correct active duration the wrong speed misses
the LP hand displacement by 1.463663 mm per side. The correct residual
was below 1.07 × 10⁻¹³ mm. Both sides distinguish the two cases at the
existing 10⁻⁵ mm marker check. No altered player was run.

## Reproduce privately

Use the [standing registrations and dependencies](ARM_WORLD.md) from
`8c4ff7e2046ddd152eb5fed7127e1a5d9b060ec1`. The humerus and capitate
carry virtual shoulder and hand points (left 42/45, right 72/75). The
sternum (159) carries L1 and shoulder for the upper axis. Lumbar1 (102)
cross-checks L1. These shared sagittal markers do not measure anatomical
wrist or shoulder joint centres. Ramp `trunk_pitch_deg` equals LP
`theta_target_deg`. The viewer follows LP `trunk_up_deg`.

Use build `e2ff8610f7ae7a05cd8df418d4fe26fcaa8c7ca2`, private ZIP SHA-256
`4ed958ad87af63d93f3b952bd9983042b554972ccf9127e204ef995b795ccc35`.
The source pin is `37f43f8822f8504c379a03f24c4a7acb0d34f2b9`.
The ramp blob also matches the Trainer checkpoint at `70adf0e9`.
Run from the repository root in the approved isolated environment.

```bash
timeout -k 8 230 python c07s/upper_hold.py "$ZIP" > upper-check.json
```

This engineering comparison covers five controlled states. It cannot
determine instantaneous velocity, C1 continuity, natural Play cadence,
visual smoothness, hardware performance or independent acceptance.
