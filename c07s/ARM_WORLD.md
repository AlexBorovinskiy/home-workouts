# c07s shoulder-to-hand direction at two UI poses

The unchanged c07s player reproduced the **world** direction from
`arms_forward_ramp` on both sides. Its upper trunk follows the LP
`candidate`. At the bottom the arm is horizontal, 90° from world down.
The measured angle from the downward upper-trunk axis is **124.405140°**.

[Per-side results and source identifiers](arm-world-results.json) are
from trusted clicks on **Стойка** and **Нижняя точка** in the original
`index.html`. Vectors below are rounded in mm, angles are in degrees.

| Time (key) | Side | Hand minus shoulder (X, Y, Z) | World | Measured trunk pitch | Relative to c07s trunk | Relative in ramp alone |
|---|---|---|---:|---:|---:|---:|
| 0 s (0) | Left | (0, −620, 0) | 0 | −0.105848 | −0.105848 | 0.197892 |
| 0 s (0) | Right | (0, −620, 0) | 0 | −0.105848 | −0.105848 | 0.197892 |
| 2 s (240) | Left | (620, 0, 0) | 90 | 34.405140 | 124.405140 | 117.947263 |
| 2 s (240) | Right | (620, 0, 0) | 90 | 34.405140 | 124.405140 | 117.947263 |

## Why the two relative angles differ

The ramp's `trunk_pitch_deg` is the LP target `theta_target_deg`.
The upper rigid segment in [the build](build.py#L54-L80) uses LP
`trunk_up_deg`. At 2 s these pitches are 27.947263° and 34.405140°.
Their 6.457877° difference accounts for the entire difference in relative
angle. At 0 s the corresponding difference is −0.303740°. The ramp and LP
give the same arm vector, while their shoulder positions differ by 2.791
and 14.220 mm respectively. The runtime shoulder matches LP.

The original [Trainer observation](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7746196136),
[author clarification](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7746670550)
and [v2 field descriptions](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7748365375)
explain the convention. No v2 row was used.

## Marker provenance and calculation

* Inputs are the original `trunk_arms_glideBs3.json` ramp and
  `lumbopelvic_glideBs3.json` candidate at
  `37f43f8822f8504c379a03f24c4a7acb0d34f2b9`. Their blob IDs are checked
  against the build. The ramp supplies the world angle and 0.62 m length.
  LP supplies the world shoulder and hand positions and upper trunk pitch.
* [The original registration](audit.py#L50-L67) uses the standing
  `lumbopelvic_r5.json` row `control_95_5[0]` at
  `30e58d4082af49b1647e159bde86184be10ba068`, with c05 standing matrices
  from `3b8ebf3f0bc864300eb6eed2d1e644ac2e5d598c`. For each explicit
  reference marker solve `M_c05 · local = [x, y, 0, 1]` once.
  Transform that fixed point by the live column-major world matrix from
  `getCtReplayState()`. No mesh origin is used as a landmark.
* Shoulder and hand use the humerus and capitate, slots 42 and 45 on
  the left, 72 and 75 on the right. Both use the same sagittal model
  markers. This measures the model's projected axis, with no anatomical
  side separation, surface, joint-centre or clinical interpretation.
* The sternum (159) carries two virtual upper-segment markers, L1 and
  shoulder. Their difference gives the runtime up axis. The separate
  L1 marker on lumbar1 (102) and each humerus marker cross-check that
  axis. Both marker pairs are registered from the explicit standing
  L1 and shoulder coordinates. All six live matrices matched their
  exported keys exactly at both poses.
* X is forward and Y is up. For arm vector `v`, world angle is
  `atan2(v.x, −v.y)`. For upper-trunk up vector `u`, pitch is
  `atan2(u.x, u.y)`. The relative angle is measured independently by
  the signed planar cross and dot products from `−u` to `v`, then
  compared with world angle plus LP pitch. All angles are signed.

The largest absolute angle residual was 1.43 × 10⁻¹⁴° or less. The largest
anchor or vector residual was below 1.31 × 10⁻¹³ mm. These differences
describe floating-point agreement of the registered model.

**Negative control.** Offline, treat the scheduled world angle as a
trunk-relative angle. Subtract the measured pitch to obtain the implied
world direction and project 620 mm from the measured LP shoulder.
The predicted world angle becomes 0.105848° at stance and 55.594860°
at the bottom. Each side misses the LP hand by 1.145385 and 366.731115 mm
respectively. All four cases exceed the existing 10⁻⁵ mm marker check.
The counterfactual never changes the player.

## Reproduce

Use the private ZIP of `e2ff8610f7ae7a05cd8df418d4fe26fcaa8c7ca2`
with SHA-256 `4ed958ad87af63d93f3b952bd9983042b554972ccf9127e204ef995b795ccc35`.
Use the three Git objects above and the Python dependencies in
[README.md](README.md) in an approved isolated Linux environment with
Playwright and /usr/bin/chromium. The headless harness uses SwiftShader
and --no-sandbox. With ZIP pointing to the private file, run from the
repository root.

```bash
timeout -k 8 250 python c07s/arm_world.py "$ZIP" > arm-check.json
```

Chromium 156.0.8078.79 blocked direct file navigation on this host.
The measurement used the documented loopback HTTP entry with the
unchanged extracted files and zero external requests. No clock or
viewer method was replaced. The two static keys do not establish
intermediate motion, physical display or independent QA acceptance.
