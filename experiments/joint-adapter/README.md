# Joint mechanism comparison

This experiment implements the interchangeable ankle adapter requested in
[PR #7](https://github.com/AlexBorovinskiy/home-workouts/pull/7). Each mechanism
returns donor-zero-relative, column-major rigid deltas in metres. Angles are in
degrees, with the original sign convention and bounds of each mechanism. Use
`mechanism.range(side, joint)` and `mechanism.describe()` to inspect them.
The production rig is outside this experiment.

## Identical-input result

Shank inclination is the absolute projected knee-to-ankle angle relative to
the floor normal. `advance` gives the change in talocrural input from the fitted
stance, sampled in 1° steps. The table uses the last contiguous pose that met
geometric closure and had nonnegative signed gaps in all seven tested pairs.

| Mechanism | Right donor side | Left donor side |
|---|---|---|
| Baseline | No admitted starting pose. Minimum signed gap −0.326 mm with 0 triangle crossings | −8.314° shank at 0° advance. At +1°, the knee shifts 1.685 mm laterally |
| Claude donor | No admitted starting pose. Right heel height residual −0.176 mm | **+2.892°** shank at +12° advance. At +13°, talus–navicular gap −0.259 mm and 8 triangle-pair crossings |
| Claude symmetric axes on the same donor bones | No admitted starting pose. Right heel height residual −0.176 mm | No admitted starting pose. Tibia–talus gap −2.269 mm with 805 triangle-pair crossings across all pairs |

The common run retains the exact archived forefoot matrices on each donor side.
The closure test uses a numerical residual of 0.00001 mm for the archived heel
height and the fitted stance's lateral knee offset. Standing fit also matches
the archived shank direction and knee offset. The JSON includes the signed
absolute knee offset from the foot plane as well as its change from standing.

The clinical angle implements the ANATOMY formula using the common registered
knee and ankle anchors and heel-to-mid-metatarsal line. The report lists each
sign convention separately. Negative nearest-vertex gaps use the pinned
normal-based estimator. The independent BVH count uses the original triangles.
Both columns of evidence are retained, including the right baseline discrepancy.
The historical relative criterion appears separately as `fittedStandingSigned`.
[ANATOMY definition](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7421595961)

## Claude reference and symmetric control

The pinned Python solver reproduced **14.711205°** on both sides without mortise
widening. Maximum error against the saved result was under 0.00000004°. Minimum
signed gap at the accepted endpoint was +0.142 mm. This solver uses the
calcaneus matrix as its virtual forefoot anchor and accepts −1.504° subtalar
rotation. The public JS profile has a 0° subtalar lower bound and rejects that
endpoint. In the actual right standing frame the forefoot origin is 5.708 mm
from the calcaneus origin. With the actual forefoot pinned, the Claude
midtarsal axis passes through the donor heel marker, leaving the measured heel
height residual independent of midtarsal rotation.

In a separate control, the right geometry and landmarks are mirrored, with
reversed triangle winding and proper reflected pose matrices. Left and right
signed gaps, shank inclination and directional lateral quantities agree to
the 1e-6 threshold. Reflected triangles without winding reversal are rejected
by the signed-penetration geometry check.

TRAINER's peak target is **35.52° left / 37.24° right**. These are marker-proxy
angles and use a separate measurement definition.
[TRAINER reference](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7422625289)

## Reproduce

Run in `experiments/joint-adapter` with Node.js 24 and Python 3.12.

```sh
python3 -m pip install numpy==2.3.5 scipy==1.17.0
npm ci --ignore-scripts
bash fetch-inputs.sh
node --test ./*.test.mjs
bash run-reference.sh
node harness.mjs > .inputs/replayed.json
node check-comparison.mjs results/comparison.json .inputs/replayed.json
```

The staging script executes the original Claude input verifier and checks the
frozen source files, extracted CT reports and every staged data-branch file.
The published mesh manifests describe the coordinate registration. The
additional lock pins the exact NPY bytes, including registered upper meshes.
The ankle and foot comparison uses the original atlas lower-leg buffers and
the named registered foot buffers. The experiment keeps downloaded source,
meshes and dependencies in ignored directories. [Machine-readable comparison](results/comparison.json)
