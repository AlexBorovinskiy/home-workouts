# Fixed-foot CT support projections

Seventeen exact sampled poses retain the archived skull-relative whole-body
track and all lower-chain mesh matrices. The three established engineering
body-mass proxies remain within both the fixed landmarks hull and the
compressed plantar shell hull throughout the sampled return cycle.

The minimum margins are 3.5404 mm and 6.9800 mm, respectively.
The largest sample of shank advance at +2° gives 15.4662 mm and 18.9147 mm.
The active compressed shell patches are right heel, MT1 and MT5, and
left heel and MT5. The existing diagnostic threshold is 0.25 mm.
The report records a replay of the archived standing proxies and the
independently rebuilt shell hull.

These are quasi-static projections over the archived contact envelope.
Pressure, friction, dynamic balance and clinical stability require
independent evidence.

## Reproduce

Use the [source at 5fc972b21f34a0963c6bfd7389525b8c4888f114](https://github.com/AlexBorovinskiy/home-workouts/tree/5fc972b21f34a0963c6bfd7389525b8c4888f114).
The exact input hashes are under `inputsSha256` in the report.

- [Bilateral track and articulation](https://github.com/AlexBorovinskiy/home-workouts/raw/43de134bd29e5d02819a404cb70bdde22d0a6c9e/bilateral-ct-surfaces.zip)
- [Planted knee and ankle joint samples](https://github.com/AlexBorovinskiy/home-workouts/raw/b7469b65947ae04da4583be544c36be53e134c72/ct-planted-leg.zip)
- [Registered hip centres](https://github.com/AlexBorovinskiy/home-workouts/raw/169b76f07659ab42af49269371012bfa35414e73/ct-hip.zip)
- [Archived compressed envelope and standing projections](https://github.com/AlexBorovinskiy/home-workouts/raw/98ad7a6740a0426716cf8b7e65f95a59229377c3/soft-contact-stance.zip)

Run from the source checkout after extracting the reports. The last
argument is the archived-skull whole-body track, SHA256
`461f115e40c6066153e9171d3c9138d8641121de6adcaa41edd646352a89c701`.
If omitted, the tool uses the shared pelvis to rebase the archived skull.

```sh
node qa/probe-ct-bilateral-support.mjs bilateral-track.json bilateral-articulation.json \
  planted-leg.json ct-hip.json soft-contact-stance.json ct-bilateral-axial-track.json
```
