# Bilateral fixed-foot CT articulation

Nine registered poses advance each shank from 0 to 2 degrees in increments
of 0.25 degrees. The same rigid pelvis closes both donor hip centres.
The calibrated patellar tendon links are recomputed while the archived
tibia, fibula and sixteen fixed foot matrices per side are retained.
The mesh placement report is a kinematic result. CT surface clearance
and whole-body support are evaluated separately.

Source commit `6106a0d08b20557a8c0f8d3992781728f64fa7c5`.

- [Planted leg source data](https://github.com/AlexBorovinskiy/home-workouts/raw/b7469b65947ae04da4583be544c36be53e134c72/ct-planted-leg.zip)
- [CT hip source data](https://github.com/AlexBorovinskiy/home-workouts/raw/169b76f07659ab42af49269371012bfa35414e73/ct-hip.zip)
- [CT knee source data](https://github.com/AlexBorovinskiy/home-workouts/raw/cb860438a6498595b1bd66e86429b87ef08df60e/ct-knee.zip)

After extracting the three archives, run the source CLI with their exact reports.

```sh
node qa/probe-ct-bilateral-articulation.mjs planted-leg.json ct-hip.json ct-knee.json > bilateral-articulation.json
sha256sum --check SHA256SUMS
```
