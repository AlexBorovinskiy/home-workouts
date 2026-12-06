# DELIVERY-FIRST handoff

## Current lower-limb pilot

The owner prioritizes usable joint modules and a credible whole-body
trainer. Claude owns the experimental joint mechanics. Codex owns
the shared adapter, whole-body integration and verification. Each
workstream publishes reproducible results on its own branch.
[Current project direction](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7420617232).

The registered CT pilot proceeds from isolated ankle and subtalar motion
to a linked leg, both planted legs, the pelvis and the axial chain.
VISUAL-FIRST guides presentation of these motion studies.
The [498.34 mm full cycle](https://github.com/AlexBorovinskiy/home-workouts/raw/f3a0694a55a4380742a4ca317df8c3c4feabed3c/visual-squat.zip)
is the immutable regression and visual control. The tables preserve
the earlier joint-specific work. The owner direction defines current
role ownership and priorities. REFERENCE-FIRST retains the measured
acceptance gates.

The current whole-body target uses the owner-approved symmetric model.
Claude owns the lower-limb mechanism. Codex consumes the versioned frame
file and integrates the spine and upper body. Keep PR #9 as a separate
viewer and use the native-left probe as a record of the transfer study.
[Owner decisions via Claude](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7453216885).

PR #9 now reads the 85 saved frames of v5d r3 through the published
schema. It renders both CT patellae and holds the exact bottom matrices
through 2.5 s. The cycle closes in 4.5 s. The pelvis follows the upper
pitch bound from the source. The torso guide provides the target for
the articulated spine and upper-limb work.
[R3 source](https://github.com/AlexBorovinskiy/home-workouts/blob/01717f7f568d9c03990b8d25de9eb3b5b095019c/experiments/ankle-recalibration/results/squat_frames_v5d_r3.json)
· [offline viewer](https://github.com/AlexBorovinskiy/home-workouts/raw/d7de2e6a5a7c49f88b7e3d2f56f496e25ff2f375/claude-v5d-r3.zip)
· [browser check](https://github.com/AlexBorovinskiy/home-workouts/actions/runs/47655803678).

The [Claude v5d CT replay](https://github.com/AlexBorovinskiy/home-workouts/pull/9)
originally evaluated 44 saved descent poses through 446.07 mm on the symmetric
CT model. The offline cycle reverses the poses to close at the exact
starting transforms. The right and reflected left forefoot matrices
stay fixed. The original pelvis and sacrum accompany the full-pitch
trunk guide. The original pelvis's left socket and the mirrored hip
center differ by up to 3.53 mm. The calcaneus rolls 21.84° relative
to standing, with a 2.46 mm drop of its lowest point and a fixed
virtual heel landmark. The archived replay provides a timing and geometry
comparison for r3.
[Offline 3D demo](https://github.com/AlexBorovinskiy/home-workouts/raw/25d083bb5f2052af143901eda5b03d55eb38819f/claude-v5d-ct-replay.zip)
· [checked geometry report](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/25d083bb5f2052af143901eda5b03d55eb38819f/replay-report.json)
· [browser CI](https://github.com/AlexBorovinskiy/home-workouts/actions/runs/47614768502).

The [native-left transfer probe](https://github.com/AlexBorovinskiy/home-workouts/tree/0aa08375017394d2df739f6920612faacc491279)
applies the same v5d descent motions to 20 registered left donor meshes
using matched archival rigid frames. In the deepest pose the hip and
knee center residuals are 4.32 mm and 9.19 mm, and the original left
heel landmark moves 3.37 mm from standing. The distal matrices and the
return remain exact. The bottom target centers are 3.48 mm farther
apart than the native femur anchor length, so closing the joint chain
requires changes to the pelvis or tibial placement along with the femur.
The two-direction triangle audit checks ten pairs at each of 44 descent
samples. The symmetry control has zero crossings, and the donor-left
probe has seven affected pairs. [Interactive diagnostic](https://github.com/AlexBorovinskiy/home-workouts/raw/4db27a3dbb9e55ac2f42f37f963152b80224c56f/claude-v5d-native-left.zip)
· [surface comparison](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/4db27a3dbb9e55ac2f42f37f963152b80224c56f/surface-comparison.json).

The [interchangeable joint adapter](https://github.com/AlexBorovinskiy/home-workouts/pull/8)
compares the frozen baseline, Claude donor mechanism and symmetric-axis
control on identical inputs. The strict comparison and its independent
review remain reproducible. In the separate right heel sensitivity,
0.50 mm of heel-height tolerance admits the donor mechanism through
+12.761° absolute shank inclination and +20.886° from fitted standing.
At the next sample, the knee-plane condition fails while the checked
surfaces retain positive signed gaps. [Checked report](https://github.com/AlexBorovinskiy/home-workouts/blob/4dc4f8dd5d23f04f0e9707afd8a4409ff886866b/experiments/joint-adapter/results/comparison.json)
· [review follow-up](https://github.com/AlexBorovinskiy/home-workouts/pull/8#issuecomment-7445122943).

In the global sagittal projection, using `atan2(knee.x − ankle.x,
knee.y − ankle.y)` and subtracting fitted standing, the admitted Claude
donor samples give 18.93° right in the heel-sensitivity run and 10.60°
left in the original run. The S07 training reference gives 23.14° right
and 21.93° left for its marker-based excursion. These figures retain
their separate landmark definitions and test conditions.
[S07 marker calculation](https://github.com/AlexBorovinskiy/home-workouts/blob/80ee7240a0295dab0a4ef01de32d6a3de41c08a2/docs/exercise-technique/squat-s07-marker-proxy-v1.json).

The existing isolated ankle control uses source
`73727d6a93ef095c3954d8459b0cea17c11a3bfb` and 532 poses on a 0.25° grid.
The calibrated six-pair check found zero intersections over its open-chain
grid. Talocrural ranges are −25…+23° right and −16…+21° left. Subtalar
ranges are −15…+9° right and −15…+8° left. Positive talocrural angle means
dorsiflexion in the rig. The matrices use metres, +X anterior, +Y superior
and +Z anatomical right. The tested angle domain describes these CT meshes.
[Pinned report](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/7b956e408c9ce01cf30112cc9e72bc20fc07a2c7/ct-ankle.json)
· [before/after player](https://github.com/AlexBorovinskiy/home-workouts/raw/7b956e408c9ce01cf30112cc9e72bc20fc07a2c7/ct-ankle.zip).

The [offline 3D atlas](https://github.com/AlexBorovinskiy/home-workouts/raw/89238d8e1c87b0c94fe23db3c7b277b44e0b4265/ct-ankle-atlas.zip)
at source `a95cfbb52624b94b3d7b365146665fa5660944e3` embeds all eight
original tibia, fibula, talus and calcaneus triangle buffers and their
tested poses. It supports free orbit, fixed cameras, angle scrub, play,
pause, donor-zero reset and both axis overlays. ZIP SHA256
`f14ab3a97cd7adf035d8177727397bee6e1907ad86f68e03a3699db92f3fd2ba`.
[Matrix export](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/89238d8e1c87b0c94fe23db3c7b277b44e0b4265/ct-ankle-atlas-track.json)
· [right talocrural view](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/89238d8e1c87b0c94fe23db3c7b277b44e0b4265/ankle-atlas-right.png)
· [left subtalar view](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/89238d8e1c87b0c94fe23db3c7b277b44e0b4265/ankle-atlas-left-subtalar.png).

Consumers use the declared mesh order and registered donor reference.
Every pose carries a local-to-world matrix for each named mesh.
For a known placed parent matrix `P`, rebase the local-to-world matrices
of a retained pose by `D = P × inverse(M_parent)`. Apply `D × M_i` to
each mesh in that joint stage. Apply its translation to pivot points and
its rotation to axis directions. The subtalar parent is the placed talus.
The [DEV contract check](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7387308688)
confirmed the grid, mesh order and original fixed transforms.
The [DEV frame utility](https://github.com/AlexBorovinskiy/home-workouts/blob/1bb1bf0595eeffa98b6cd0fa8fc7d96814ffb6e9/experiments/geometry-tools/frame-rebase.mjs)
also reproduced 1,064 parent-relative matrices from all 532 actual
atlas poses after explicit conversion to its row-major representation.
The largest difference from a full matrix inverse was 5.03e−11 and the
reflection round trip restored every coefficient. Its transpose-based
inverse assumes a rigid orthonormal parent.
The open-chain atlas reads the calibrated
ankle and subtalar stages from the existing rig. Knee consumers can use
`ctKneePose` with a femur, hinge pivot and direction, or `ctPatellarTether`
when the tibia is already placed.

The [standalone mesh check](https://github.com/AlexBorovinskiy/home-workouts/raw/7a97dc8308c1fa66e6768a1014694e8e3fc46b4d/ct-ankle-mesh-qa.zip)
at source `b66082ab0dbd15e75741b0f082a4c29ee06c1c74` decodes the eight
mesh buffers and rebuilds the intersection trees over the 532 poses.
All 3,192 sampled pairs were clear in both cast orders. Positive and
negative geometry controls and a reflected-matrix control passed.
The locally reproduced report matched SHA256
`d381ae3f4eaf5443fcb269b1a504d96125b8a740e2fd043751cb058ba72b3d4e`.
[Direct result](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/7a97dc8308c1fa66e6768a1014694e8e3fc46b4d/result.json).

The [right orthographic sheet](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/0fef7f2c88da19d916335f5b7e44a85e5de554b7/axis-orthographic-r.png)
and [left sheet](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/0fef7f2c88da19d916335f5b7e44a85e5de554b7/axis-orthographic-l.png)
show donor zero and the four isolated endpoints from three fixed
directions at one scale. Source `c5ce675dc7165ab9006c306e9e61fcf2d2ae3a9c`.
The coordinates and directions are archived in the
[view manifest](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/0fef7f2c88da19d916335f5b7e44a85e5de554b7/source.json).
The [right donor-zero CT sections](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/627c04c5243ba5695f3cdf878546434b2d76a387/donor-axis-slices-r.png)
and [left sections](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/627c04c5243ba5695f3cdf878546434b2d76a387/donor-axis-slices-l.png)
at source `f4096ac374bd7717277d00a9ffd3c64ff9934972` show actual crop
voxels, native mesh-plane contours and axis projections. All twelve
slice windows are inside the registered crops. The source manifest
records the [rig-to-CT and crop transforms](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/627c04c5243ba5695f3cdf878546434b2d76a387/source.json).
Facet localization is a separate anatomical review.

The isolated zero is the donor registration. The separately verified
standing probe used +21° right and +19° left and preserved 2° talocrural
reserve on both sides. A lower-leg linking test must use explicit contact
assumptions, the original angle gates and a recorded first failure.
[Standing control](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/98ad7a6740a0426716cf8b7e65f95a59229377c3/summary.json).

| Assignment | Status and immutable inputs | Deliverable |
|---|---|---|
| JOINT-FRAME-REBASE · DEV/COORD | READY · source `a95cfbb52624b94b3d7b365146665fa5660944e3`, [exact ankle matrices](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/89238d8e1c87b0c94fe23db3c7b277b44e0b4265/ct-ankle-atlas-track.json) and [linked-leg track source](https://github.com/AlexBorovinskiy/home-workouts/commit/a828007424baf8227e976cbc937e46d95647f9f5) | Implement the approved parent rebase as a small reusable utility on a separate branch. Verify the pinned parent and relative transform with both sides, mesh IDs, zero restoration and missing or duplicate IDs. Integrate with the existing viewer contract and leave the linked solve owned by CODEX. |
| JOINT-AXIS-LANDMARKS · ANATOMY | READY · donor sections source `f4096ac374bd7717277d00a9ffd3c64ff9934972`, [right sections](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/627c04c5243ba5695f3cdf878546434b2d76a387/donor-axis-slices-r.png), [left sections](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/627c04c5243ba5695f3cdf878546434b2d76a387/donor-axis-slices-l.png), [posed orthographic views](https://github.com/AlexBorovinskiy/home-workouts/tree/0fef7f2c88da19d916335f5b7e44a85e5de554b7) | Review the donor-zero landmarks on the CT sections. Use the posed views for transported axes. Identify the visible joint surfaces and state the remaining uncertainty in facet-level axis localization. |
| JOINT-OPEN-CHAIN-QA · QA | READY · independent checker source `b66082ab0dbd15e75741b0f082a4c29ee06c1c74`, [offline checker](https://github.com/AlexBorovinskiy/home-workouts/raw/7a97dc8308c1fa66e6768a1014694e8e3fc46b4d/ct-ankle-mesh-qa.zip), [direct six-pair result](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/7a97dc8308c1fa66e6768a1014694e8e3fc46b4d/result.json), [pinned atlas](https://github.com/AlexBorovinskiy/home-workouts/raw/89238d8e1c87b0c94fe23db3c7b277b44e0b4265/ct-ankle-atlas.zip) | Use the offline checker on the eight exact buffers. Check the positive, negative and reflected matrix controls. Audit the fixed-foot closure and first rejected forward sample separately. |
| JOINT-PLANTED-VISUAL · TRAINER | READY · playback source `4609252e80d14062231a2412867333aad255ff49`, [offline 3D playback](https://github.com/AlexBorovinskiy/home-workouts/raw/c63ef4f53c013b3cc714a450222d8f8291a11ad2/ct-linked-ankle-replay.zip), [matched full-leg stills](https://github.com/AlexBorovinskiy/home-workouts/tree/b7469b65947ae04da4583be544c36be53e134c72), [exact phase and contact metadata](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/b7469b65947ae04da4583be544c36be53e134c72/planted-leg-review.json) | Review the standing, +0.5°, +1° and return phases in matching front, side and oblique views. Run the four-bone ankle playback for both sides. Check shank direction, knee tracking in the stills and the support labels, including inactive left MT1. Record the view and phase of any discontinuity. |
| JOINT-BILATERAL-ATTACHMENTS · QA | READY · source `6106a0d08b20557a8c0f8d3992781728f64fa7c5`, [pinned 9-pose report and inputs](https://github.com/AlexBorovinskiy/home-workouts/tree/724b8751ca5dcb994755de454fc039028593ed40) | Replay the report using the three pinned input archives. Compare the 16 fixed foot matrices and the two shank meshes per side, the two hip attachments and patellar tendon lengths. Record the first divergence by angle, side and mesh key. Surface gates are covered by the separate registered-scene audit. |
| JOINT-BILATERAL-SURFACE · QA | READY · source `148e0d1bd6dbb2aaa94b28b77461c85a7eab19bb`, [exact 44-mesh track and surface audit](https://github.com/AlexBorovinskiy/home-workouts/raw/43de134bd29e5d02819a404cb70bdde22d0a6c9e/bilateral-ct-surfaces.zip), [offline ankle audit](https://github.com/AlexBorovinskiy/home-workouts/tree/3a0cf9e139c76f16158bf40810a4b6b434d29af8) | Review the pair inventory, hip-head seating region, foot invariance and 17-frame closure. Confirm the two-side report with the repeatable ankle replay and distinguish the eight-mesh independent coverage from the full registered workflow. |
| JOINT-BILATERAL-VISUAL · TRAINER | READY after the one-leg visual review · source `148e0d1bd6dbb2aaa94b28b77461c85a7eab19bb`, [offline gallery](https://github.com/AlexBorovinskiy/home-workouts/raw/e40b9f8a2a331b135dcac3642220499f4b3efdb3/ct-bilateral-gallery.zip), [matched close-ups](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/e40b9f8a2a331b135dcac3642220499f4b3efdb3/bilateral-comparison.jpg) | Inspect progress and return with the same camera. Review frontal knee tracking and both hip and knee close-ups for abrupt relative motion. Record the angle and camera of any visible movement fault. |
| JOINT-AXIS-LANDMARKS serial localization · ANATOMY | READY · source `2f1f92ce5b54cdd083056b697e46cd1376362c42`, [right CT stack](https://github.com/AlexBorovinskiy/home-workouts/raw/4523eacd7e344d5c31ef796ec7a30f3cf1450e27/ct-ankle-serial-r.zip), [left CT stack](https://github.com/AlexBorovinskiy/home-workouts/raw/4523eacd7e344d5c31ef796ec7a30f3cf1450e27/ct-ankle-serial-l.zip), [plane prescription](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7409359879) | Mark the tibial and fibular malleolar tips, posterior and middle talocalcaneal facet contours, and separate articular centroids. Return donor LPS coordinates in millimetres, side, series and slice IDs, corresponding neighboring-slice evidence and uncertainty. Keep the current engineering axes while evaluating localization. |
| JOINT-AXIAL-SUPPORT · QA | READY · source `5fc972b21f34a0963c6bfd7389525b8c4888f114`, [exact 160-mesh track](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/6309a8e16901ff50dd711ded0eb6657ea7ecd2bf/ct-bilateral-axial-track.json), [support replay and pinned inputs](https://github.com/AlexBorovinskiy/home-workouts/tree/52199d678d89051b2c9e8a18f9bcd51f0bd9ba6e) | Recompute both support contours and the three original mass proxies. Check exact preservation of fixed feet and signed margins at standing, +1°, +2° and return. Reproduce the changed-foot and rearward-head controls. Report the first failing frame and contact IDs if any. |
| FORMA-GEOMETRY-PILOT · DEV/COORD | READY after the claimed JOINT-FRAME-REBASE delivery · [owner scope](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7407507816), [upstream v0.4.5 source](https://github.com/wrong-nebula/forma/commit/afa9ca56b33616542f741b6ebda256ad27cc92d1), [offline release](https://github.com/wrong-nebula/forma/releases/tag/v0.4.5), [pinned CT atlas](https://github.com/AlexBorovinskiy/home-workouts/raw/89238d8e1c87b0c94fe23db3c7b277b44e0b4265/ct-ankle-atlas.zip) | Run the owner-approved offline comparison in `agent/forma-geometry-pilot`, under `experiments/forma-geometry/`. Pin the binary checksum and verify isolation before execution. Start with synthetic topology and signed intersection controls. Then compare exact CT buffers against the independent BVH checker, recording unit conversion, mismatches and actual timings. |

### Isolated knee and hip

- The reusable knee and patella transforms at
  `2269c81675155d438023bb89f8a445e31508b85a` preserve the hinge and patellar
  tendon length. All 131 angles per side between 0° and 130° passed the
  four sampled CT surface-pair checks. The donor endpoint closes exactly.
  [Knee package](https://github.com/AlexBorovinskiy/home-workouts/raw/cb860438a6498595b1bd66e86429b87ef08df60e/ct-knee.zip).
- The hip sweep at `a24e0cfdddbe4b581c241d97d99b0bb50bea3572` kept the
  pelvis fixed. All 126 signed samples per side between −25° and 100°
  passed the existing seating gate. The largest head-relative intersection
  radii were 26.47 mm right and 26.31 mm left within the allowed seated
  head region. [Hip package](https://github.com/AlexBorovinskiy/home-workouts/raw/169b76f07659ab42af49269371012bfa35414e73/ct-hip.zip).

### First linked leg with the foot fixed

Source `a828007424baf8227e976cbc937e46d95647f9f5` solves the tibia and femur
from the pinned calcaneus, the calibrated talocrural and subtalar stages
and the held knee relation. It reproduces the archived standing mesh
matrices, including the patella. The report records linked joint
transforms, tendon length, mesh intersections and the first rejected
sample. The two 65-pose diagnostic replays close exactly and preserve
all 16 original foot mesh matrices per side.

Each leg passed 33 sampled poses on a 0.25° grid. The right sweep spans
+15…+23°, the left +13…+21°. Moving forward 2° from the pinned stance
advances the right and left knee centres by 14.54 and 14.53 mm. The first
forward rejection on each side is the original talocrural upper bound.
Minimum bone clearance from the archived floor is 6.64 mm right and
6.33 mm left. The fixed donor envelope supplies the heel and forefoot
contact in this setup. The mounted leg has a held knee angle and a
separately bounded range. Pelvis and full-body balance are subsequent
integration stages.

[Planted-leg gallery and tracks](https://github.com/AlexBorovinskiy/home-workouts/raw/b506b78c40e4527ab8d9052942fecd1169970f0b/ct-planted-leg.zip)
· [checked summary](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/b506b78c40e4527ab8d9052942fecd1169970f0b/summary.json)
· [direct side comparison](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/b506b78c40e4527ab8d9052942fecd1169970f0b/planted-side-comparison.jpg)
· [all direct views](https://github.com/AlexBorovinskiy/home-workouts/tree/b506b78c40e4527ab8d9052942fecd1169970f0b).
ZIP SHA256 `43c565166676d0c5ca49ff49a55aa9158c72091c4f5a2643b5d7e0e357c7f254`.

The matched follow-up at `33819c595080c460e5f968d0f5a1870c2ee13741`
adds standing, +0.5°, +1° and return from four matched views on both
sides. Archive replay verification confirmed unchanged matrices for all
16 foot meshes per leg and exact standing-to-return closure in these
frames. The right shell has active heel, MT1 and MT5 contact. The left
has heel and MT5 contact. The markers describe shell contact status.
[Matched gallery and replays](https://github.com/AlexBorovinskiy/home-workouts/raw/b7469b65947ae04da4583be544c36be53e134c72/ct-planted-leg.zip)
· [direct views](https://github.com/AlexBorovinskiy/home-workouts/tree/b7469b65947ae04da4583be544c36be53e134c72).
ZIP SHA256 `d872d77f06988ca044a7cfe3f2a68752ee6d3aa12ddeac14122aeb7241cef8bc`.

Open `ct-linked-ankle-replay.html` from the [offline playback package](https://github.com/AlexBorovinskiy/home-workouts/raw/c63ef4f53c013b3cc714a450222d8f8291a11ad2/ct-linked-ankle-replay.zip)
to inspect the tibia, fibula, talus and calcaneus from either side. Each
path uses the exact 65 archived poses, with an exact final return. The
sole support zones are labels from the qualified shell control. ZIP
SHA256 `58c278d957594a1a6569bd0e960c6c19f33e8b284627eaf382577486da4a974d`.

### Shared pelvis attachment preflight

The [next-stage solver](https://github.com/AlexBorovinskiy/home-workouts/commit/4513aa3d142cedf5e92b96c0fc4b98f5c2db6bad)
uses the recorded femur transforms and posed knee axes of both linked
legs, with the donor hip centres from the verified isolated hip report.
With both ankles advanced by 1° and the two knee angles held, the hip
span grows by 3.52 mm. The tested solver closed a common rigid pelvis in
that pair by adding 1.13° of symmetric knee flexion. It also closed the
0.5°, 1.5° and 2° sampled pairs with the feet and the accepted tibial
poses held. All five computed anchor residuals are below 0.0001 mm.
These are numerical attachments. Patellar motion, CT surfaces, pelvis
orientation and whole-body support still need the coupled replay.

The CLI `qa/probe-ct-bilateral-hip-anchors.mjs` accepts the planted-leg,
hip and knee JSON reports from the pinned archives above. JSON output
SHA256 `d422181fbdb61788b2ff75a82c5a4cf5f46591be369ba55ac97f999f4bf013ba`.

The [nine-pose articulation replay](https://github.com/AlexBorovinskiy/home-workouts/tree/724b8751ca5dcb994755de454fc039028593ed40)
adds both calibrated patellar tethers to the 0.25° sample grid. Both legs
retain the fixed foot matrices and the archived tibia and fibula poses.
The maximum patellar tendon length residual is below 0.0001 mm in the
replayed calculation. At +2° shank advance the hip-centre midpoint is
12.45 mm forward, 1.14 mm higher and 2.71 mm right of standing. This
paired shank diagnostic represents the onset of a chain test. Its
kinematics and the checks on actual CT surfaces have separate evidence.
Source `6106a0d08b20557a8c0f8d3992781728f64fa7c5`, report SHA256
`fe45bb9867e01ff0fe72f7c48e8665a3c920e9e960b0d939e340cd252a84b91b`.

An independent offline check placed the eight exact CT ankle meshes
using the bilateral track. All 252 actual pairs across the nine poses
were clear in both cast directions. This evidence covers both tibiae,
fibulae, tali and calcanei, including cross-foot pairs.
[Offline checker and exact report](https://github.com/AlexBorovinskiy/home-workouts/tree/3a0cf9e139c76f16158bf40810a4b6b434d29af8).

The paired registered-scene audit passed all nine poses. Across those
poses the 5,859 named bone-pair surface tests reported no crossings.
The separate original hip seating gate passed on both sides. The left
head-region radius reached 26.22 mm within its existing 30.64 mm gate.
The minimum fixed-foot bone clearances were 6.64 mm right and 6.33 mm
left. The exact 44-mesh, 17-frame replay ends at the starting matrices.
[Surface audit and matrix track](https://github.com/AlexBorovinskiy/home-workouts/tree/43de134bd29e5d02819a404cb70bdde22d0a6c9e)
· [45-view browser gallery](https://github.com/AlexBorovinskiy/home-workouts/raw/e40b9f8a2a331b135dcac3642220499f4b3efdb3/ct-bilateral-gallery.zip).
The paired knee and hip result covers this fixed-foot motion from
0° to +2° shank advance. Pose balance and upper-body coupling belong to
subsequent integration.

### Axial-chain attachment and support

The [160-mesh track](https://github.com/AlexBorovinskiy/home-workouts/tree/6309a8e16901ff50dd711ded0eb6657ea7ecd2bf)
adds the sacrum, vertebrae, thorax, head and arms. It retains the full
standing upper-body relation to the pelvis throughout the 17-frame
diagnostic and preserves the exact lower-body track. The three existing
quasi-static mass proxies stay inside both standing support contours.
The minimum margins are 3.54 mm for the landmark polygon and 6.98 mm
for the compressed plantar polygon. Both margins use the archived
contact envelope and apply to the geometric projection.
[Support replay and comparison plot](https://github.com/AlexBorovinskiy/home-workouts/tree/52199d678d89051b2c9e8a18f9bcd51f0bd9ba6e).

On the original registered meshes, all 17 rigidly transported frames
preserve the six intersecting axial pairs found in the initial stance.
The two sacroiliac pairs and the pubic pair stay disjoint. Both cast
directions agree on all nine sampled bone pairs. The browser check
loaded the full track and verified camera presets, free orbit and return.
[Surface audit and original renders](https://github.com/AlexBorovinskiy/home-workouts/tree/c18e4435fd9ea47f28aec3a5f232bdfd1f122453)
· [offline gallery](https://github.com/AlexBorovinskiy/home-workouts/raw/dcdbd042c5bf6e049122a1aa294f97061724e2b7/ct-bilateral-axial-gallery.zip).

A separate [distributed lumbar flexion trial](https://github.com/AlexBorovinskiy/home-workouts/tree/504ad08d145f71fc34325f439d035761530cb5f6)
adds up to 2° to the same 17-frame CT replay. All 45 leg, pelvis and
sacrum mesh matrices are exact in each matched frame. The first and
last frames close exactly. All six initial axial crossing pairs are
listed in the gallery. No new pair appears. At the peak, L5–L4 clears
while the L2–L1 triangle count increases from 189 to 190. L2–L1 is the
only pair whose count grows relative to the rigid replay, in 15 sampled
frames. The compressed-shell projection margin remains at least 6.98 mm
and at the peak changes from 18.91 to 24.46 mm. The trial remains a
procedural diagnostic of sampled bone geometry and geometric support.
[Matched camera renders](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/1abc79c5915666c9eadfcc813e8a6318ab55c9f3/lumbar-trial-comparison.jpg)
· [offline trial](https://github.com/AlexBorovinskiy/home-workouts/raw/504ad08d145f71fc34325f439d035761530cb5f6/bilateral-lumbar-trial.zip).

#### Origin of the lumbar surface crossings

An independent Node audit found the six crossings from S1 to T12 in the
original donor STL surfaces. The browser comparison reproduced all six
counts before and after the shared rigid registration. Across the nine
meshes, the maximum world-space vertex residual was 0.0000091 mm. All
seven spinal STL and scaled position hashes match the independent audit.
[Donor audit](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/fb08509278d883e23c5da4e39f73493faa899d64/raw-axial-donor.json)
· [browser audit](https://github.com/AlexBorovinskiy/home-workouts/actions/runs/47571344519).

In the pinned standing pose, L5–S1 changes by about 10° relative to the
registered reference. Its intersecting triangle-pair count drops from
678 to 65. L2–L1 stays at 189 in all three stages. Both sacroiliac pairs
and the pubic pair were free of surface crossings in all stages. These
are CT mesh measurements. Use the matched close-ups to locate the
crossings before evaluating a change to the lumbar coupling.
[Offline comparison](https://github.com/AlexBorovinskiy/home-workouts/raw/f8bb5b0e3a4d556dc95911bb414e7dd0ec49ad9b/ct-axial-registration-gallery.zip)
· [matched close-ups](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/f8bb5b0e3a4d556dc95911bb414e7dd0ec49ad9b/axial-registration-comparison.jpg).

| Assignment | Status and pinned input | Deliverable |
| --- | --- | --- |
| AXIAL-SURFACE-REGIONS · ANATOMY | READY · `f8bb5b0e3a4d556dc95911bb414e7dd0ec49ad9b`, [matched close-ups](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/f8bb5b0e3a4d556dc95911bb414e7dd0ec49ad9b/axial-registration-comparison.jpg) | Label the identifiable L2–L1 and L5–S1 crossing regions in donor and standing views. Distinguish posterior articular processes and endplate regions. Flag any region that needs another camera. |
| AXIAL-SURFACE-PROVENANCE · QA | READY · `1241250d76054b2a43886d36e823d0f581ad5b66`, [three-stage report](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/7ef409d07f1b576627f336f648a82bcab9933b24/axial-registration.json) and [independent donor report](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/fb08509278d883e23c5da4e39f73493faa899d64/raw-axial-donor.json) | Match the seven STL and position hashes, compare all three nine-pair arrays and spot-check the two labelled close-ups. Record the first discrepancy or confirm agreement. |

The [586 serial donor sections](https://github.com/AlexBorovinskiy/home-workouts/tree/4523eacd7e344d5c31ef796ec7a30f3cf1450e27)
follow the prescribed ANATOMY planes on both sides. The subtalar and
axial stacks are fully covered. A masked superior crop edge appears on
the two malleolar oblique stacks while their central bony targets stay
inside the native crops. Each offline viewer provides registered contour
overlays, acquisition masks and donor LPS coordinate picking.

### Completed donor reserve comparison

[Matched plantar close-ups](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/b6433657b8c73ed759e2320ea649bb499024961a/soft-contact-comparison.jpg)
and the [sampled seven-pose comparison](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/b6433657b8c73ed759e2320ea649bb499024961a/soft-contact-comparison.webp)
show the same poses with bones, unloaded tissue and compressed tissue.

The final donor-shape sensitivity has 4 qualified trials out of 24 under
the original limits. One of six 2° bilateral reserve trials passed.
None of the 4° or 6° trials passed. From the 2° start, separate descent and
ascent solves returned to the exact standing matrices at 6.25° added knee
flexion and 2.20 mm pelvis drop. Across the seven checked poses the
maximum shell drift was 0.55 mm, bone clearance was at least 6.33 mm, and
the minimum active support proxy margin was +6.85 mm. The compression
profile was fixed and the scan's acquisition loading is unknown.

Geometry source `525d817fe9785ebff98dcfebfcce4da46b2842eb` captured the
actual CT matrices. The population-envelope validator rejected the donor
MT1 input at 20.46 mm. The [corrected independent check](https://github.com/AlexBorovinskiy/home-workouts/actions/runs/47160639573)
used the exact pinned donor CT medians and reproduced all support,
angular and closure gates. ZIP SHA256
`95e7aff2adfc56e753519a0dda68d05146a0bbca1767001408633c5ae8728408`.
[Interactive archive](https://github.com/AlexBorovinskiy/home-workouts/raw/98ad7a6740a0426716cf8b7e65f95a59229377c3/soft-contact-stance.zip)
· [summary](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/98ad7a6740a0426716cf8b7e65f95a59229377c3/summary.json).

## Prior visual control target

Deliver a complete, visually credible standing-to-standing squat on the
existing 182 cm CT trainer rig. The standalone browser package shows front,
side and oblique views; the loaded CT viewer also supports free orbit.
Label the procedural motion as a visual approximation. Plant the feet and
assess gross collisions and joint appearance during the full movement.
Use strict support, joint-envelope, balance and collision reports as
diagnostics in the visual mode. The REFERENCE-FIRST experiment retains its
original acceptance gates.

Integrate on `codex/reference-first` and publish only the derived browser
preview on `preview/visual-squat`. The owner reviews any merge to `main`.

## Prior VISUAL-FIRST assignments

| ID and assignee | State | Deliverable and acceptance |
| --- | --- | --- |
| VISUAL-SQUAT-MOTION · native implementation | RESULT · implemented in `41ce753` | Complete procedural descent and return using the same skeleton. Hold both foot transforms fixed, preserve ankle anchors and use L5–S1 for trunk articulation. Report closure, depth and diagnostic surface intersections. |
| VISUAL-SQUAT-PLAYER · Codex integration | RESULT · implemented in `41ce753` and `8f74f03` | Package the exact rendered poses with play, pause, repeat, seek and three views. Export pose matrices for a live orbit preview on the original registered meshes. |
| VISUAL-SQUAT-DEV · DEV/COORD | READY · preview published | Open the standalone preview and the loaded-rig orbit playback. If playback works, reproduce the loaded-rig workflow from a fresh checkout and report the shortest sequence of steps. If it fails, repair the first reproducible transfer or playback defect on a separate branch. |
| VISUAL-SQUAT-ANATOMY · ANATOMY | CLAIMED in [issue #3](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7286073523) | Review the whole clip, including start, mid-descent, bottom, ascent and return. Check knee alignment, planted heels, hip and ankle seams, patella, and continuity from sacrum to spine. Identify any gross intersection by time, side and view. |
| VISUAL-SQUAT-QA · QA | CLAIMED in [issue #3](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7286664719) | Independently confirm full cycle and endpoint closure, foot/ankle drift, obvious intersections, and playback in Chromium at desktop and mobile widths. Report the play, pause, seek, view and orbit checks and relevant diagnostic counts. |

### Browser demo and review order

1. Download the [browser ZIP](https://github.com/AlexBorovinskiy/home-workouts/raw/refs/heads/preview/visual-squat/visual-squat.zip),
   extract it and open `visual-squat.html`. The front, side and three-quarter
   views show the same timeline.
2. To orbit the original meshes, serve the checkout with
   `python3 -m http.server 8000` and open
   `http://localhost:8000/unified-rig/ankle-qa-ct.html?visual-squat`.
   Load the original [FHS archive](https://zenodo.org/records/18259702)
   in the rig and wait for the CT modules. In «Позы приседания» select
   `visual-squat-track.json` from the browser ZIP. Drag the model to rotate
   it. The wheel zooms and the three preset cameras remain available.
3. Use `visual-squat.json` to check the relevant frame by time. Review
   visible defects across the full cycle before refining anatomical detail.
   The experimental tasks below remain available as the measured track.

### Isolated ankle module assignments

The [isolated browser ZIP](https://github.com/AlexBorovinskiy/home-workouts/raw/3d07a4cd520038f1c7030839f3382937879b17b3/ct-ankle.zip)
contains `ct-ankle.html` and `ct-ankle.json`. Select the side, joint and
camera in the player, then compare both fits at the same angle. The report
contains both joint centers and axes in registered CT coordinates, and all
six surface pairs per pose. This calibration uses the donor registration at
0°. Its foot pitch relative to the world horizontal is about −26.8° on the
right and −22.3° on the left. A planted standing position uses a different
angle. Treat those poses as separate references.

The talocrural support stays −25° to +23° right and −16° to +21° left.
The subtalar ranges are −15° to +9° right and −15° to +8° left. At 0.25°
steps the rotation-only control has hits in 92 of 193 right and 62 of 149
left talocrural poses, and 24 of 97 right and 27 of 93 left subtalar poses.
The calibrated poses are clear in all six tested pairs at every one of
these angles. The planted squat is checked separately, including its poses
outside the calibrated support.

Rig callers can compose `ctTalocruralMotion(...).delta` with
`ctCalibratedSubtalarMotion(...)` from `qa/ct-ankle-motion.mjs`. The first
transform moves the talus relative to the tibia. The second moves the
calcaneus relative to the talus. The two functions take independently
specified angles and return `null` beyond their calibrated support.
Fibular coupling uses the same tibial CT frame and preserves the proximal
fibular landmark. The model uses rigid transformations of the same meshes.

The [matched squat comparison](https://github.com/AlexBorovinskiy/home-workouts/raw/e83ad565897914920beeb1dc03c1c4081462fc77/visual-squat.zip)
retains 498.34 mm depth, the same planted foot matrices and exact cycle
closure. It adds both onset and peak-ankle-rotation close-ups. The first
checked distal fibular perturbations left the crossing counts unchanged.
`ankleCrossingCases` in `visual-squat.json` records the intersection centroids
and the pose deviation from the last supported ankle angle. Review the left
onset at 0.333 s, right onset at 0.375 s and bilateral peak at 1.333 s. The
onsets are within the twist ranges. At the peak, the twists are +51.35°
right and +45.15° left and the relative ankle rotation deviates from the
upper calibrated pose by 31.77° and 29.34° respectively.

At the first flagged poses, the talar pivot differs from the isolated
calibration at the same twist by about 0.07 mm right and 0.06 mm left. At the
right peak the pivot is only 0.25 mm from the pivot at +23° while the joint
orientation differs by 31.77°. This separates the early sensitivity to
glide from the deep mismatch in orientation. Applying the in-range guide
over the full early motion cleared some triangle pairs and created other
crossings, so that guide was rejected in the matched comparison.

The isolated ZIP has SHA256 `79d97e4ab4318f4738ac3ecaed5f6862ac9f0b1ac1d4f39481315934e33d2372`. The squat ZIP has SHA256
`6b2e9c1cef54b10b769eb53cf19e9099af7a8f6da0fd3a74e4ccf177ebfaed3e`.

The final fit keeps the calibrated correction only in windows with no
new pair crossings at 48 Hz. At 24 Hz, both mortise crossings clear on both
sides at 0.375 s and 3.625 s. They also clear on the left at 0.417 s and
3.583 s. The full-cycle counts are 79 → 77 for both right pairs, 81 → 77
for left talus–tibia, and 30 → 26 for left talus–fibula. 69 of 97 frames
remain above the old limits.
In the onset and peak close-ups, red marks tibia–talus intersection lines
and amber marks fibula–talus lines.
[Isolated CI](https://github.com/AlexBorovinskiy/home-workouts/actions/runs/46655409947)
[Squat CI and separate strict checks](https://github.com/AlexBorovinskiy/home-workouts/actions/runs/46655409392)

| ID and assignee | State and exact input | Deliverable |
| --- | --- | --- |
| ANKLE-GEOMETRY · ANATOMY | READY · source `2d8e4dfd545fd6ce3ac47c0e363bb99e32ad2c45`, [isolated ankle preview](https://github.com/AlexBorovinskiy/home-workouts/raw/3d07a4cd520038f1c7030839f3382937879b17b3/ct-ankle.zip), [squat contact cases](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/e83ad565897914920beeb1dc03c1c4081462fc77/visual-squat.json) | Mark the talar dome, tibial mortise and calcaneal facet on both sides at donor zero and the positive limit. Compare the recorded early and peak intersection locations with those landmarks. Record the image, angle, side and uncertainty. |
| ANKLE-COMPARISON · DEV/COORD | READY · source `2d8e4dfd545fd6ce3ac47c0e363bb99e32ad2c45`, [isolated ankle preview](https://github.com/AlexBorovinskiy/home-workouts/raw/3d07a4cd520038f1c7030839f3382937879b17b3/ct-ankle.zip), [matched squat preview](https://github.com/AlexBorovinskiy/home-workouts/raw/e83ad565897914920beeb1dc03c1c4081462fc77/visual-squat.zip) | Reproduce the registered joint transforms at donor zero and both boundaries without a squat pose. Then derive a planted sensitivity case with posterior pelvis travel, retained depth and the exact same foot matrices. Keep the previous track as the comparison. |
| ANKLE-INDEPENDENT-QA · QA | READY · source `2d8e4dfd545fd6ce3ac47c0e363bb99e32ad2c45`, [isolated ankle preview](https://github.com/AlexBorovinskiy/home-workouts/raw/3d07a4cd520038f1c7030839f3382937879b17b3/ct-ankle.zip), [matched squat preview](https://github.com/AlexBorovinskiy/home-workouts/raw/e83ad565897914920beeb1dc03c1c4081462fc77/visual-squat.zip) | Count all six pair flags in the isolated poses. For the squat, report hits inside and outside the twist range by side and frame, then check both endpoints and stationary foot matrices in the extracted track. |

### Coupled ankle closure with the foot planted

Source `497faa4773cbe913ec989e78673140e0416fdf38` adds `plantedAnkleCompatibility`
to the browser report. It composes both CT hinge transforms against each
original tibia–calcaneus pose while holding the calcaneus and forefoot fixed.
It reports the isolated support and the previously sampled standing extension
separately. The orientation lower bound allows for half of the 0.25°
talocrural grid step. The subtalar angle is optimized continuously.

The published stance uses −23° right and −35° left in the subtalar profile.
These angles belong to the older sampled stance extension. Within original
isolated support, the smallest sampled angle error at 1.333 s is 30.43° right
and 31.57° left. Aligning both supported joints in that pose would move the
knee centers about 226 and 229 mm. At the bottom their shifts are about 216
and 221 mm. The closest fit in each reported case is evaluated against the
CT surfaces with the tibia and talus placed from the held foot.

With the older sampled stance interval enabled, the residual at 1.333 s is
30.43° right and 29.33° left. At the bottom it is 29.30° and 27.91°, with
knee shifts of 216 and 203 mm. At the original left onset (0.333 s), the
joint fit moves the knee by 0.57 mm and all seven checked mesh pairs clear.
This was a candidate for reintegration into the complete limb. The
`b3b074a` baseline still has the left talus–tibia crossing at 0.333 s and
includes a dedicated left onset view alongside the bilateral 0.375 s case.

The independently searched 0.375 s whole-leg candidate is a geometric
starting point for a mesh check. Its talocrural, subtalar and knee angles
are +21.73°, −22.98° and 3.55° right and +17.94°, −35° and 0° left. The
search holds depth and both feet and changes pelvis orientation by about
0.07°. At full depth, the best sampled geometry with the observed stance
extension needs about 51° of pelvis reorientation and exceeds the tested
hip limits. These candidate values guide the next geometry checks.

[Checked comparison ZIP](https://github.com/AlexBorovinskiy/home-workouts/raw/b3b074a38cfdd0678d32f4465c4b356f6e0f8db8/visual-squat.zip)
with SHA256 `eef749bf7b0f8ce60ac81148e10261dd597e47495c668ce52886001591fd632d`.
[Report JSON](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/b3b074a38cfdd0678d32f4465c4b356f6e0f8db8/visual-squat.json)
[CT browser run](https://github.com/AlexBorovinskiy/home-workouts/actions/runs/46658746171)

| ID and assignee | State and exact input | Deliverable |
| --- | --- | --- |
| PLANTED-STANCE · ANATOMY | READY · source `497faa4773cbe913ec989e78673140e0416fdf38`, [registered report](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/b3b074a38cfdd0678d32f4465c4b356f6e0f8db8/visual-squat.json) | Inspect the stance axes and suggest donor-compatible initial heel yaw and calcaneal alignment for both sides. Give the proposed difference from the current stance and the geometry or measured data used to choose it. |
| PLANTED-ONSET · DEV/COORD | RESULT · implemented at `901bfc65c728240894309b5c454948df5b79568a`, [checked comparison and pose track](https://github.com/AlexBorovinskiy/home-workouts/raw/f3a0694a55a4380742a4ca317df8c3c4feabed3c/visual-squat.zip) | Use the result below for the next replanting study. |
| PLANTED-CLOSURE-QA · QA | READY · source `497faa4773cbe913ec989e78673140e0416fdf38`, [comparison and pose track](https://github.com/AlexBorovinskiy/home-workouts/raw/b3b074a38cfdd0678d32f4465c4b356f6e0f8db8/visual-squat.zip) | Independently replay the relative rotations and knee displacement in `plantedAnkleCompatibility`. Check the actual left onset viewer, impact on all affected surface pairs and exact foot stationarity. |

### Left onset correction in the complete limb

Source `901bfc65c728240894309b5c454948df5b79568a` closes the left ankle through
both original knee hinges and the rigid pelvis. The right tibia and talus
remain fixed within each corrected pose. The left ankle uses its calibrated
talocrural profile and the previously sampled stance subtalar interval.
The 24 Hz left talus–tibia count falls from 77 to 75. At 0.333 s and the
mirrored 3.667 s all seven checked ankle pairs on the left are clear. The
pelvis moves by 0.0084 mm vertically and turns 0.031° at the corrected peak.
The fit was chosen using 48 Hz samples. With the fit frozen, the 96 Hz replay
checks intersections at all 22 changed samples and uses the existing pose
elsewhere in the 385-sample cycle. The replay shows zero added lower-limb
crossings. Independent replay of the release matrices reproduced hip and
knee attachment and patellar tendon length. All 32 meshes associated with
heel, forefoot and toes hold their original matrices throughout the cycle.

Depth is 498.34 mm and the display still has 97 frames with exact endpoint
closure. The deep phase still exceeds diagnostic ankle bounds in 69 frames.
For the provisional technique passport, the first independent standing
screen leveled the heel and both forefoot contacts. The tested combinations
at 328 and 377 mm heel spacing and 10° and 20° yaw did not close the bilateral
hip span with the nominal seed angles and 0–15° knee flexion. Search the
foot placement and bilateral hip fit jointly in the separate stance study.

[Checked browser ZIP](https://github.com/AlexBorovinskiy/home-workouts/raw/f3a0694a55a4380742a4ca317df8c3c4feabed3c/visual-squat.zip)
with SHA256 `68628e4375b652d63b61b45120974e5b25179e5efbfe159e677d965d2efe015e`.
[Browser and separate rig QA](https://github.com/AlexBorovinskiy/home-workouts/actions/runs/46831919305)

| ID and assignee | State and exact input | Deliverable |
| --- | --- | --- |
| ONSET-CHAIN-QA · QA | READY · source `901bfc65c728240894309b5c454948df5b79568a`, [paired browser archive](https://github.com/AlexBorovinskiy/home-workouts/raw/f3a0694a55a4380742a4ca317df8c3c4feabed3c/visual-squat.zip) | Recompute both hip and knee attachments and patellar tendon length in frames 8 and 88 from the exported meshes. Check the `onsetClosureStudy` holdout timestamps and foot matrices. |
| NOMINAL-STANCE · DEV/COORD and ANATOMY | READY · source `901bfc65c728240894309b5c454948df5b79568a`, [provisional technique passport](https://github.com/AlexBorovinskiy/home-workouts/blob/6ab47d1cb936af8b9593aeacc7cb7758f09fab9c/docs/exercise-technique/bodyweight-squat.md), [pinned motion and comparison](https://github.com/AlexBorovinskiy/home-workouts/raw/f3a0694a55a4380742a4ca317df8c3c4feabed3c/visual-squat.zip) | On a separate branch, solve planted standing under the original talocrural and subtalar bounds using the heel and forefoot landmarks. Record signed yaw, stance width, contact geometry and both hip and knee attachments. Begin partial-depth motion from the first surface-verified stance. |
| TRAINER-ONSET · TRAINER | READY · source `901bfc65c728240894309b5c454948df5b79568a`, [paired browser archive](https://github.com/AlexBorovinskiy/home-workouts/raw/f3a0694a55a4380742a4ca317df8c3c4feabed3c/visual-squat.zip) | Review whole-cycle technique in front, side and oblique views, and compare the left onset at 0.333 s. Record any visible heel lift, knee tracking issue or abrupt trunk change with its timestamp and view. |

### Standing search within the nominal ankle ranges

`codex/nominal-stance` runs the separate CT standing study under the original
talocrural and subtalar bounds. The measured AC-center span of 328.73 mm is a
proxy for shoulder width. Search targets use 1.0, 1.15 and 1.3 times this span,
10° and 20° toe-out, seeds of +5°/−5° and +10°/−10° at the ankle/subtalar
joints, and ankle reserve settings of 6° and 0°. The ground-contact check
uses the pre-existing 5 mm landmark tolerance. Camera and per-mesh matrices
are included for replay. The delivered VISUAL-FIRST animation and the measured
track continue to use their existing inputs.

In the first 24 fits, all exceeded the support landmark tolerance. Fourteen
had a nonnegative worst balance-proxy margin. The closest pictured trial
used a 404.77 mm stance and had a 9.62 mm support deviation with no checked
mesh crossings. Altering the lowest-point fraction in the same three donor
regions from 5% to 25% changed the transverse normal projection by less
than half a degree on either side. The initial result pins both the joint
angles and the footprint used for the side-by-side views.
[Initial source](https://github.com/AlexBorovinskiy/home-workouts/commit/c590c652daefb3085fd157a93536caaf6aea0393)
[Initial report and views](https://github.com/AlexBorovinskiy/home-workouts/raw/58f7bda886c0bc82e65676b19bacac26ff83fa62/nominal-stance.zip)

The paired surface test independently finds a common tangent on the
sampled posterior calcaneus and first and fifth metatarsal head regions.
It changes the registered bone-plane normal by 1.91° right and 1.19° left.
Across the 24 original landmark fits and 24 tangent fits, every candidate
still exceeded the 5 mm support threshold. Fourteen candidates in each
group passed the balance proxy. The pictured tangent candidate has
427.27 mm heel spacing and 8.59 mm maximum contact deviation. Its checked
hip and lower-limb mesh pairs are clear and its worst balance margin is
10.75 mm. The minimum deviation among all tangent candidates was 8.52 mm.
The data contain the selected surface vertices, both rendered pose tracks,
and the camera positions used in the comparison. The support models are
bone geometry approximations.

[Paired source at `19db18a`](https://github.com/AlexBorovinskiy/home-workouts/commit/19db18a5addeea09289f7dac03b9d560c47e36fd)
[ZIP and paired report](https://github.com/AlexBorovinskiy/home-workouts/raw/73b7e19556894f9acca2a7e175079d9e8b27eb6d/nominal-stance.zip)
with SHA256 `fed55fbbc60503c9cb645b54336aff69c871fb409b064176e0980e1b26b6e9bf`.
[CT geometry workflow](https://github.com/AlexBorovinskiy/home-workouts/actions/runs/46875633399)

| ID and assignee | State and exact input | Deliverable |
| --- | --- | --- |
| STANCE-CONTACTS · ANATOMY | READY · source `19db18a5addeea09289f7dac03b9d560c47e36fd`, [paired CT views and coordinates](https://github.com/AlexBorovinskiy/home-workouts/raw/73b7e19556894f9acca2a7e175079d9e8b27eb6d/nominal-stance.zip) | Verify the three tangent vertices on each side and identify whether actual CT plantar surface evidence supports a different contact plane. Record points, view and uncertainty. |
| STANCE-COUPLED-BOUNDS · DEV/COORD | READY · source `19db18a5addeea09289f7dac03b9d560c47e36fd`, [paired report](https://github.com/AlexBorovinskiy/home-workouts/raw/73b7e19556894f9acca2a7e175079d9e8b27eb6d/nominal-stance.zip) | Check pairs in the already sampled subtalar stance continuation with the existing talocrural profile on a separate branch. Export verified joint-angle pairs and try a standing solve from them before starting the partial cycle. |
| STANCE-REPLAY-QA · QA | READY · source `19db18a5addeea09289f7dac03b9d560c47e36fd`, [paired CT views and matrices](https://github.com/AlexBorovinskiy/home-workouts/raw/73b7e19556894f9acca2a7e175079d9e8b27eb6d/nominal-stance.zip) | Independently recompute the 48 contact deviations from their reported floor and the six points per trial. Replay the pictured baseline and candidate matrices and verify the tangent-normal change and existing ankle limits. |

### Coupled ankle and subtalar standing study

Source `aa16e34bb4790a4839b41218c9a177d134084110` adds a 1° CT collision
grid from 8° talocrural to the existing upper limits. It uses the interval
between each side's previously sampled subtalar standing limit and −15°.
Each sample records the actual intersecting distal mesh pairs. The separate
standing fit evaluates both legs, patellae, hip envelopes and foot contacts
at the resulting angles, including candidates between grid points. The
reserve variants are 6°, 3° and 0° from the existing talocrural limits.

The [paired CT archive](https://github.com/AlexBorovinskiy/home-workouts/raw/ce46f315fe2471a7bdf5346a370e48c21c47085a/nominal-stance.zip)
has SHA256 `26087e3e9f8ab6b5057f2bf0c8b02d46b27a64514b96446286b0dacccd09efb0`.
Eight of 24 sampled-stance fits passed geometry and the balance proxy.
`coupled-tangent-12` gives 2.30 mm maximum bone-point residual over a
425.16 mm stance, +8.66 mm balance margin and 0° talocrural reserve on
each side. Its subtalar angles were −22.95° right and −33.84° left in
the historical sampled extension. Under the original bounds, the
smallest tangency residual was 8.52 mm (`tangent-21` and `tangent-22`).
The ranked tangency choice was `tangent-23` at 8.59 mm. These are
static comparisons.

A separate kinematic replay with the fixed feet of the published `f3a0694`
stance found a near-upright equal-knee closure up to about 4.75° in its
searched continuation. That replay used the observed subtalar intervals
right −23…−15° and left −35…−26°, with the original talocrural limits.
At 5° the near-upright hip span was about 1.34 mm short. This describes the
tested route from the published stance. It provides a control for a future
partial motion fit from a new stance.

### SOFT-CONTACT-STANCE pilot

The [owner's approved pilot](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7368232689)
uses bilateral VHM CT calcaneal and MT1/MT5 plantar regions, separate
from the FHS torso source. Freeze the displayed bone matrices for the
bone, unloaded and compressed cases and keep the original collision
and angle limits for the new fit. Display the support shell and floor
at the same scale as the CT bones. Tissue dimensions come from
[population data and the anatomy handoff](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7346127658).
Compression is a bounded geometric approximation. Local forces and
donor-specific tissue thickness are unknown.

| Assignment | Status and immutable inputs | Deliverable |
|---|---|---|
| SOFT-FOOT-PATCH-REGISTRATION · ANATOMY | READY · rig source `aa16e34bb4790a4839b41218c9a177d134084110`, [CT views and registered bone points](https://github.com/AlexBorovinskiy/home-workouts/raw/ce46f315fe2471a7bdf5346a370e48c21c47085a/nominal-stance.zip) | Review bilateral heel tuberosity and distal MT1/MT5 surface regions using the posed CT views and mesh IDs. Mark sesamoid handling and estimate registration uncertainty. In parallel find a downloadable, license-confirmed VHM donor foot CT crop with affine. |
| SOFT-CONTACT-COMPLIANCE · DEV/COORD | READY · prototype `c85a79e48a55b07ce60ab4cfbc649c393f506728`, [reference stance archive](https://github.com/AlexBorovinskiy/home-workouts/raw/ce46f315fe2471a7bdf5346a370e48c21c47085a/nominal-stance.zip) | Independently derive a bounded compression schedule and a deformation-only slip test from the pinned stance and prototype. Use heel 12–20 mm and MT1 15 mm / MT5 10.4 mm ±3 mm. Export the test and document assumptions about shear and the contact floor. |
| SOFT-CONTACT-REPLAY · QA | READY · prototype `c85a79e48a55b07ce60ab4cfbc649c393f506728`, [synthetic fixture](https://github.com/AlexBorovinskiy/home-workouts/blob/c85a79e48a55b07ce60ab4cfbc649c393f506728/experiments/soft-contact/synthetic-results.json), [pinned CT poses](https://github.com/AlexBorovinskiy/home-workouts/raw/f3a0694a55a4380742a4ca317df8c3c4feabed3c/visual-squat.zip) | Recompute signed gaps under identical matrices. Add controls for finite contact, 3 mm floor penetration, real horizontal slip and forefoot lift. Separate rigid movement from contact drift and record flags the support model must preserve. |
| SOFT-CONTACT-VISUAL · TRAINER | READY · deep demo source `901bfc65c728240894309b5c454948df5b79568a`, [working deep cycle](https://github.com/AlexBorovinskiy/home-workouts/raw/f3a0694a55a4380742a4ca317df8c3c4feabed3c/visual-squat.zip), [coupled stance views](https://github.com/AlexBorovinskiy/home-workouts/raw/ce46f315fe2471a7bdf5346a370e48c21c47085a/nominal-stance.zip) | Review the older stance and the current working cycle as visual controls. Record visible heel/forefoot lift and knee tracking with the side, viewpoint and time. |
| SOFT-FOOT-DONOR-SKIN · ANATOMY | READY · crop source `1e1ffedd7a12cb7b022ca4ac1e488891ca8c8ea2`, [bilateral VHM foot crops with native affines and registered cortical views](https://github.com/AlexBorovinskiy/home-workouts/actions/runs/47047674131/artifacts/15691532305), archive SHA256 `a08604e4f169b3985c02774ec5b4d5341f07a81d153db062cef1b82ba680fdbe` | Measure skin boundaries along local plantar rays at the heel tuberosity and distal MT1/MT5. Export each sampled ray in donor millimetres, its bone-to-skin distance, and separate estimates for voxel, registration and segmentation uncertainty. Use the same envelope for the MT1 and unsegmented sesamoid region. Treat the scan as one acquired pose with unknown loading. |

The six cortical alignment checks select STL world LPS millimetres.
Native CT spacing is 0.9375 × 0.9375 × 1.0 mm. The small review files are
available individually at preview `4061442825c69106b69de1cbaa0cf63d07c8511c`.
[Native and crop affines](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/4061442825c69106b69de1cbaa0cf63d07c8511c/registration.json)
· [left CT views](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/4061442825c69106b69de1cbaa0cf63d07c8511c/foot_left_registration.jpg)
· [right CT views](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/4061442825c69106b69de1cbaa0cf63d07c8511c/foot_right_registration.jpg).

### SOFT-CONTACT-STANCE CT results

The [comparison archive](https://github.com/AlexBorovinskiy/home-workouts/raw/3d331ad07d204045381f5e3b96334b278df00db7/soft-contact-stance.zip)
contains 114 matched views and the interactive player. Its SHA256 is
`fe50cf94f81376f5aba759566fd5d866d7a92b7c88f83155cf355a418783a472`.
Geometry source `9f5d2725bbf7ec26b0677a171e5fc01b3f488846`
ran in [CT capture](https://github.com/AlexBorovinskiy/home-workouts/actions/runs/47047787345).
The report and JPEGs were recovered from that run and the player was retested
in isolation in [browser recovery](https://github.com/AlexBorovinskiy/home-workouts/actions/runs/47066997103).
[Parsed native patches and transforms](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/3d331ad07d204045381f5e3b96334b278df00db7/plantar-regions.json)
· [plantar close-up](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/3d331ad07d204045381f5e3b96334b278df00db7/stance-plantar.jpg)
· [sole close-up](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/3d331ad07d204045381f5e3b96334b278df00db7/stance-sole.jpg).

On the frozen `tangent-21` comparison, the nominal envelope still requires
a 6.91 mm residual even after a common floor refit. At the original floor
the moderate envelope penetrates up to 15.73 mm. On the frozen deep
demo the moderate envelope penetrates 7.92 mm at all four inspected phases
with zero patch drift. The original maximum depth remains 498.34 mm and
69 of 97 frames exceed talocrural diagnostic limits.

The new fit passed 8/24 trials in the historical sampled subtalar interval
and 0/24 in the original interval. At `nominal-sampled-stance-10` the width
is 360.93 mm, the balance proxy margin on the active shell is +19.62 mm,
and shell clearance reaches at most 0.033 mm with no material penetration.
The closest actual foot bone vertices sit 4.39 mm right and 5.25 mm left
above the floor. The talocrural angles are at their original +23°/+21°
limits. The exact return closed at 2.5° of added knee flexion and 1.45 mm
of depth. The alternate fixed 16/18/7.4 mm morphology reached 11.25° and
10.36 mm on descent, with the independent ascent unresolved.

| Assignment | Status and immutable inputs | Deliverable |
|---|---|---|
| SOFT-FOOT-PATCH-REGISTRATION · ANATOMY | READY · capture source `9f5d2725bbf7ec26b0677a171e5fc01b3f488846`, [patch coordinates](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/3d331ad07d204045381f5e3b96334b278df00db7/plantar-regions.json), [sole image](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/3d331ad07d204045381f5e3b96334b278df00db7/stance-sole.jpg) | Verify patch placement on the donor CT crops. Compare the measured skin boundary along multiple rays. Quantify uncertainty for each heel and distal MT1/MT5 region. |
| SOFT-CONTACT-RETURN · DEV/COORD | READY · capture source `9f5d2725bbf7ec26b0677a171e5fc01b3f488846`, [48 trials and matrix archive](https://github.com/AlexBorovinskiy/home-workouts/raw/3d331ad07d204045381f5e3b96334b278df00db7/soft-contact-stance.zip) | Use the exact `medial-thick-sampled-stance-12` start. Investigate return contact stability, record the first failed gate and test a trajectory with a fixed contact floor and the original angular gates. |
| SOFT-CONTACT-CT-QA · QA | READY · capture source `9f5d2725bbf7ec26b0677a171e5fc01b3f488846`, [paired CT archive](https://github.com/AlexBorovinskiy/home-workouts/raw/3d331ad07d204045381f5e3b96334b278df00db7/soft-contact-stance.zip) | Independently replay the pinned matrices, verify the full-foot bone clearance and the signed shell gaps, and recompute the support hull and return closure. Keep sampled and original subtalar results distinct. |

### Preliminary donor bone-to-skin measurements

Source `0fdda5ee73f374bae9e3945771c1c9a57529d11a` confirmed matching
triangles in the six full-resolution native donor meshes before sampling
36 rays per patch. The largest numerical coordinate residue was
0.000022 mm. The scan voxel spacing is about 1 mm. At the primary native
intensity threshold the right heel/MT1/MT5 medians were 19.15/20.46/12.16 mm
and the left medians were 18.34/21.07/11.88 mm. MT1 includes the space
occupied by any unsegmented sesamoid. Acquisition loading is unknown.
[Measurement report and threshold sensitivity](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/597560ccfc1b06842d0b9575e79016ee74d9ccd6/plantar-rays.json)
· [annotated MT1 image](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/597560ccfc1b06842d0b9575e79016ee74d9ccd6/r-mt1-ray-review.jpg).

Using these medians as a separate shape sensitivity with unchanged region
normals and compression bounds reduced the minimum common-floor residual
for frozen `tangent-21` from 6.91 to 2.16 mm. At the original floor the
moderately compressed shell still penetrated by up to 16.73 mm. The
common-floor refit and the fixed-floor replay use identical bone matrices.
The estimated shape is tied to one donor acquisition.

| Assignment | Status and immutable inputs | Deliverable |
|---|---|---|
| SOFT-FOOT-DONOR-SKIN · ANATOMY | READY · source `0fdda5ee73f374bae9e3945771c1c9a57529d11a`, [216 rays and six annotated MPRs](https://github.com/AlexBorovinskiy/home-workouts/tree/597560ccfc1b06842d0b9575e79016ee74d9ccd6), report SHA256 `80fff6878dec17317f5146e0d3a7c8827a706999bbf873b73ba42c59c6c71a08` | Check the skin endpoints and uncertainty visually. Identify the interval of any interposed sesamoid at MT1 and state which part of the measured distance can be represented as compressible tissue. |
| SOFT-DONOR-SHAPE · DEV/COORD | READY · source `0fdda5ee73f374bae9e3945771c1c9a57529d11a`, [ray report](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/597560ccfc1b06842d0b9575e79016ee74d9ccd6/plantar-rays.json), [paired CT controls](https://github.com/AlexBorovinskiy/home-workouts/raw/3d331ad07d204045381f5e3b96334b278df00db7/soft-contact-stance.zip) | Replay the separate donor-shape scenario using one fixed side-specific profile. Compare floor movement, heel and forefoot support, and motion reserve under the original joint bounds. |
| SOFT-DONOR-RAYS-QA · QA | READY · source `0fdda5ee73f374bae9e3945771c1c9a57529d11a`, [ray profiles and MPRs](https://github.com/AlexBorovinskiy/home-workouts/tree/597560ccfc1b06842d0b9575e79016ee74d9ccd6) | Recompute sustained crossings at native intensities 350, 500 and 650 and verify the CT affine, left/right IDs, units and status of outliers. |

### Checked shallow return

Source `d267e99f9a362419ba132118651a21fbdf645ad2` returned from
`medial-thick-sampled-stance-12` by checking the descent poses in reverse
order. The 11 poses returned to the exact standing matrices. Added knee
flexion reached 11.25° and pelvis drop reached 10.36 mm. Maximum planar
surface drift was 0.85 mm, minimum bone clearance was 3.55 mm, and the
minimum active support proxy margin was +2.72 mm. The compression schedule
and geometry checks passed at each sample. The fixed 16/18/7.4 mm
profile uses the historical sampled subtalar interval, with the original
talocrural caps and zero talocrural reserve in the starting stance.
This kinematic sample replay establishes the geometric return. Continuous
intermediate validity and independently solved ascent remain open.

The [new interactive ZIP](https://github.com/AlexBorovinskiy/home-workouts/raw/940bca4fe1386ff9aa6f3a98ad6eaae0cf945e02/soft-contact-stance.zip)
contains 144 views, the browser player and the exact matrices. ZIP SHA256
`f236d37c5145d736875390acd9bef2ab2a64fbdc8529d16302fc9cfdb3405954`.
[CT browser run](https://github.com/AlexBorovinskiy/home-workouts/actions/runs/47067879388)
· [paired plantar views](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/940bca4fe1386ff9aa6f3a98ad6eaae0cf945e02/stance-closeups.jpg)
· [checked sample replay](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/940bca4fe1386ff9aa6f3a98ad6eaae0cf945e02/soft-contact-checked-samples.mp4).

| Assignment | Status and immutable inputs | Deliverable |
|---|---|---|
| SOFT-CONTACT-RETRACE-QA · QA | READY · capture source `d267e99f9a362419ba132118651a21fbdf645ad2`, [11 pose matrices, player and checks](https://github.com/AlexBorovinskiy/home-workouts/raw/940bca4fe1386ff9aa6f3a98ad6eaae0cf945e02/soft-contact-stance.zip) | Verify the three independent joints and loaded contact at each retained pose. Confirm the exact reversed matrix and compression pairs and state which checks remain to establish intermediate continuity. |

### Standing within the original joint ranges

The [strict trial archive](https://github.com/AlexBorovinskiy/home-workouts/raw/42d38dae932939a59e410a65951e3af1292abfc8/soft-contact-stance.zip)
is from source `31987532ac76aa65e2fd0fb63e1ba3423d56da59`, ZIP SHA256
`a544b50fdf14279510e631b979ff0ce799d494e8b916f928c3545683218bd5fb`.
The support optimizer explicitly fitted heel and forefoot contact under
the original width and angular limits. Six of 24 trials passed, covering
three distinct fitted poses. The narrowest passing pose was 398.86 mm.
The [browser run](https://github.com/AlexBorovinskiy/home-workouts/actions/runs/47068823291)
exported 126 matched views. [Direct comparison](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/2dc580e19c090990f101b30ca5f82d8f918f1a20/stance-closeups.jpg)
· [checked sample replay](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/2dc580e19c090990f101b30ca5f82d8f918f1a20/soft-contact-checked-samples.mp4).

The selected `medial-thick-nominal-strict-22` pose has width 425.89 mm,
active support at both heels and at least one forefoot patch per side,
and +14.95 mm static support margin. All checked bones clear the floor by
at least 3.94 mm. The five-pose kinematic round trip reaches 3.75° of
added knee flexion and 2.19 mm of pelvis drop. Its maximum surface drift
is 0.74 mm, with no numerical shell penetration or checked bone
intersection. Standing talocrural reserve is 0.14° right and 0.001° left.
This result uses the original talocrural and subtalar limits.

| Assignment | Status and immutable inputs | Deliverable |
|---|---|---|
| SOFT-CONTACT-STRICT-QA · QA | READY · source `31987532ac76aa65e2fd0fb63e1ba3423d56da59`, [strict archive](https://github.com/AlexBorovinskiy/home-workouts/raw/42d38dae932939a59e410a65951e3af1292abfc8/soft-contact-stance.zip) | Independently recompute the original range checks, distinct accepted fits, contact hull and zero-penetration return. |
| SOFT-CONTACT-RESERVE · DEV/COORD | READY · source `31987532ac76aa65e2fd0fb63e1ba3423d56da59`, [strict starting fits](https://github.com/AlexBorovinskiy/home-workouts/raw/42d38dae932939a59e410a65951e3af1292abfc8/soft-contact-stance.zip) and [donor ray report](https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts/597560ccfc1b06842d0b9575e79016ee74d9ccd6/plantar-rays.json) | Use the 399 mm and wider qualified starts to compare achievable talocrural reserve with the fixed donor-shape sensitivity. Keep actual support and the original angle limits explicit. |

The donor reserve comparison is in progress at
`525d817fe9785ebff98dcfebfcce4da46b2842eb`. The branch tests fixed
side-specific donor medians from the ray report and attempts bilateral
reserve floors of 0°, 2°, 4° and 6° with the original joint ranges.
[CT run](https://github.com/AlexBorovinskiy/home-workouts/actions/runs/47071290608).

### Joint refinement assignments

Use the [accepted deep-squat baseline](https://github.com/AlexBorovinskiy/home-workouts/raw/d36a77e01b696c22538233cab4ff6832b93f3593/visual-squat.zip)
and the [published joint refinement](https://github.com/AlexBorovinskiy/home-workouts/raw/02255510437bdbdbc0ac9f613621c789ac972320/visual-squat.zip).
Open «Суставы крупным планом · до и после» in the standalone player for
matched views in four phases. Each pair uses the same camera. The 56
comparison images and both diagnostic trajectories are included in the ZIP.

The refined pose descends 498.3 mm with a bottom torso incline of 34.4°,
forward horizontal arms and unchanged heel and forefoot transforms.
The original hip criterion flagged 21 left-side frames. Reducing pelvis
pitch late in descent, while compensating the lumbar motion, clears
all 97 frames under that same criterion. The extra bend is distributed
across the lumbar joints. Bottom relative L5–S1 rotation falls from 22°
to 4.3°. The selected shoulder correction uses 5° at SC and 15° at AC.

The old ankle profile starts with about 3° of remaining calibrated travel.
The added shank motion and off-axis component both contribute to the
exceedances. Peak CT-axis rotation changes from 57.8° to 51.3° on the
right and from 51.3° to 45.1° on the left. The count beyond the unchanged
calibrated limits remains 69 frames. Left fibula–talus crossings decrease
from 77 to 30 frames. The additional joint-surface diagnostics still
find local crossings around the ankles, lumbar spine and shoulders.
The attempted knee glides added mesh crossings, so the knee hinge and
patellar linkage were kept. These are diagnostic properties of the
procedural animation and registered bone surfaces.

[Browser comparison and separate strict run](https://github.com/AlexBorovinskiy/home-workouts/actions/runs/46605453852)

| ID and assignee | Deliverable |
| --- | --- |
| JOINT-CLOSEUPS · ANATOMY | Inspect the matched ankle, left hip and shoulder views at descent and bottom. Give the joint, phase, side and camera for any visible gap, axis deviation or bone overlap. Browser access is optional. |
| JOINT-PACKAGE · DEV/COORD | Verify the archive checksum, 97-pose file and matched close-up files against the release. Report the extraction and opening steps that were actually verified. |
| JOINT-MATRIX-QA · QA | Independently check heel and forefoot matrices, endpoint closure and worst frame-to-frame turns using the JSON and compare the unchanged ankle/hip diagnostics with the baseline. Review actual paired renders where accessible. |

### Deep visual reference refinement

The [current browser package](https://github.com/AlexBorovinskiy/home-workouts/raw/d36a77e01b696c22538233cab4ff6832b93f3593/visual-squat.zip)
contains a four-second cycle with 97 poses. The bottom is held from 1.75
to 2.25 seconds. The two bottom close-ups are in the ZIP as
`visual-squat-bottom-side.jpg` and `visual-squat-bottom-oblique.jpg`.

The supplied images set visual targets for depth, upper-body posture and
foot support. The final CT render shows a 498 mm pelvis drop, a torso lean
of 35° from vertical, projected thighs 4–5° above horizontal, and forward
shin inclination of 26–29°. Both arms reach forward at shoulder height
and the head returns to the forward-facing reference orientation. The
frontal review reduced outward knee travel from about 109–131 mm in the
first deep render to 63–64 mm at the bottom. The foot mesh transforms and
the standing endpoints are identical across the cycle.

The sampled lower-limb mesh pairs had no intersections. The separate
anatomical diagnostics marked 21 left hip and 69 ankle frames outside
the earlier engineering limits. No measured trajectory or clinical
validation is implied. The strict REFERENCE-FIRST track and its gates
stay in their separate job.
[Deep visual render and standalone player checks](https://github.com/AlexBorovinskiy/home-workouts/actions/runs/46591370383/job/142449866757)

### Initial visual demo

The [checked preview package](https://github.com/AlexBorovinskiy/home-workouts/raw/633e15ea73c563cf793a967f33fbbc4aea90fccd/visual-squat.zip)
contains 73 poses across 3 seconds. Both feet keep identical mesh transforms
throughout the cycle. The maximum descent is 189 mm, with no intersections
in the tested pairs. Forty-seven frames exceed the diagnostic ankle envelope.
The revised camera shows the entire skeleton and the revised knee steering
limits the largest per-frame femur turn to 6.75°. Review this package
instead of the initial package from `e013cd6`. The [standalone player](https://github.com/AlexBorovinskiy/home-workouts/actions/runs/46475828205/job/142049782529),
[live CT viewer](https://github.com/AlexBorovinskiy/home-workouts/actions/runs/46479637835/job/142063128923),
and [strict reference track](https://github.com/AlexBorovinskiy/home-workouts/actions/runs/46475828205/job/142049783072)
passed their independent browser checks. The live CT run loaded the
published file, verified the preset cameras and pointer orbit, and played
the track through its last frame.

The demo starts from the archived `aligned-shank-3` stance. It calculates
the existing CT knee hinge and plays the entire procedural cycle without
running the strict stance or motion optimizer. Joint and balance values
remain diagnostic in the browser package. The separate experimental CI step
still runs knee-axis comparison and the existing strict checks.

## Who does the work

| Role | Confirmed capability | Assignment |
| --- | --- | --- |
| Codex lead | Workspace, Git branches, code, local tests and push-triggered browser QA | Own the integration branch, choose inputs and acceptance evidence, run one CI per integrated code change, and review renders. |
| Native subagents | Started on demand in this runtime and returned findings in the shared thread. They share the workspace. | Bounded work with explicit file ownership, or independent analysis. Codex integrates and verifies their results. |
| Scheduled ANATOMY | Has reviewed the registered CT renders and reproduced marker analyses. | Review visible joint motion, support and intersections through the full visual clip. |
| Scheduled DEV/COORD | Writes separate agent branches and can build isolated tools. | Reproduce visual playback and repair an assigned transfer or player issue. |
| Scheduled QA | Read-only independent numeric and artifact review, with render inspection when files are accessible. | Independently check the complete clip, planted feet and browser controls. |

Scheduled workers read issue #3 and this file on their existing roughly
hourly cadence. The owner confirmed the handoff instructions are active.
Codex dispatches native agents directly. Scheduled workers can report in
issue #3. When comment writes are unavailable, this file carries the
authoritative lead assignments and status updates.

## One claim per deliverable

Use one line per task in the handoff or issue #3 and link the output when
its state changes.

```text
ID | ASSIGNEE | STATUS | INPUT (SHA/path) | OUTPUT (commit/artifact) | ACCEPTANCE | DEPENDS ON
```

A lead assignment starts at READY, or WAITING when a listed dependency is
missing. The assignee posts CLAIMED before writing or launching jobs. Mark
RESULT with the actual output, check command or render and remaining limits.
Mark BLOCKED with the specific missing input and first recoverable step.
Post on state changes, with code, data or renders linked where applicable.

A worker checks the latest claim and branch before starting. Work with a live
claim stays with that assignee. After two scheduled windows without a claim
or material update, the lead checks the branch and artifacts, then records
a reassignment or a fallback in the handoff. A late worker follows the current
assignment. While waiting, work another assigned READY item. Only the lead
launches integration CI. When CI starts from a branch push, use that run.

If ANATOMY has access only to the browser QA artifact, it can mark candidate
pixels on the named unmarked views and explain each landmark. The lead can
repeat the same view, raycast those pixels onto the corresponding mesh, and
send the resulting 3D coordinates and new renders for anatomical review.

## REFERENCE-FIRST experimental inputs

- Measured trial `m01_s02_e09`. Git commit
  `35782c2c6372fc060d300413dde1180dd4ffd68c`, file
  `reference-data/ui-prmd/e09/m01_s02_e09_positions.txt`, SHA256
  `cd0eea1102bf245dc9070102696be11c1c1de769bb7e40ea28d0bf5f942cfbf4`.
- CT baseline `0db65e7910c870db843e5429b54e83d13563f206`. Browser source
  `unified-rig/ankle-qa-ct.html`, fitting code `qa/squat-reserve-audit.js`,
  input contract `docs/ct-reference-retarget.md`.
- Verified synthetic CT round trip at
  [run 46277482459](https://github.com/AlexBorovinskiy/home-workouts/actions/runs/46277482459).
  Measured `e09` surface marker orientation peaked at 18.34°.
  Joint centres, contact and CT landmark placement remain open.
- The source audit found about 24 mm of heel travel on each side and under
  5 mm of toe-marker travel. This supports inspecting a forefoot support
  hypothesis. The current fixed heel and forefoot constraint needs its own
  justification.
- The unscaled OpenSim 4.6 fit over all 233 measured frames and 12 candidate
  marker correspondences had 34.92 mm RMS error and 74.18 mm maximum error.
  It assumed Z-up and used the standing heel-to-toe direction for horizontal
  alignment. Reproduce with `python opensim-lab/check_e09_marker_fit.py
  m01_s02_e09_positions.txt RajagopalLaiUhlrich2023.osim`. The script checks
  both source hashes.
  Use a subject-calibrated model and report its residuals before using
  reconstructed centres.
  [Pinned OpenSim model](https://github.com/opensim-org/opensim-models/blob/d9b05d470b1a481c222372c85b75772faf8f7792/Models/Rajagopal/RajagopalLaiUhlrich2023.osim)

## REFERENCE-FIRST experimental assignments

| ID and assignee | State and dependencies | Deliverable and acceptance |
| --- | --- | --- |
| E09-CT-PICK · native implementation | RESULT · local synthetic interaction/export and registered surface capture | The picker selects named points in rig rest metres and exports marker definitions, mesh provenance and view evidence. [Registered surface images](https://github.com/AlexBorovinskiy/home-workouts/actions/runs/46297057254/artifacts/15324429626) are `ct-pelvis-unmarked-front.png`, `ct-pelvis-unmarked-back.png` and `ct-pelvis-unmarked-oblique.png`. |
| E09-CT-VIEWS · native implementation | RESULT · `5dd98ba`, [browser artifact 15366440510](https://github.com/AlexBorovinskiy/home-workouts/actions/runs/46394167108/artifacts/15366440510) | Four isolated registered CT views and `ct-pelvis-isolated-views.json`. The local Chromium fixture reproduced a surface pick from the saved camera and pixel coordinates. |
| E09-CT-LANDMARKS · ANATOMY | READY · [isolated registered views](https://github.com/AlexBorovinskiy/home-workouts/actions/runs/46394167108/artifacts/15366440510) | Inspect `ct-pelvis-{left,right}-{lateral,medial-oblique}.png`. Publish side-labelled 3D placements or original PNG pixel coordinates with anatomical rationale, mesh identity and uncertainty. Partial pixel annotations can already be raycast in CI using the original manifest and the format in `docs/ct-reference-retarget.md`. |
| E09-CT-CALIBRATION · ANATOMY | CLAIMED in issue #3 · pinned e09 raw trial and source fit | Review feasible subject-specific calibration, homologous joint centres and source evidence for heel and forefoot support. Return a sidecar candidate or the exact missing source data. Preserve raw-marker and reconstructed-centre provenance. |
| E09-CT-SOURCE · native analysis | RESULT · pinned raw trial | Reproduced a 12-marker source fit in OpenSim and identified heel displacement. The fit and source review did not establish centre or contact inputs. The reproducer and results are linked above. |
| E09-CT-INPUT · Codex integration | RESULT · DEV converter `3d9afb457c2f260716ffb9d9f06a587357397bf5` integrated and CT loader exercised on 233 synthetic frames | Use the converter with reviewed markers and a real evidence sidecar when available. The pinned raw trial is present and its SHA256 was checked. |
| REF-SQUAT-SELECT · native analysis | RESULT · 100 correct UI-PRMD Vicon squat trials screened | Fallback candidate `m01_s07_e09`, 374 original samples at 100 Hz. It closed to 1.3 mm on the pelvic marker proxy and reached 375.6 mm depth compared with 720.5 mm for `m01_s02_e09`. The four foot markers moved up to 6.0 mm. |
| REF-SQUAT-GT-TRIAL · DEV/COORD | READY · [source audit at 074106f](https://github.com/AlexBorovinskiy/home-workouts/blob/074106f5a1e6316b587542effa264b24fc32ee13/docs/ref-squat-select.md) | Obtain one individual unloaded Georgia Tech squat with original timestamps, optical markers, synchronized force-plate data and a subject-calibrated model. Record exact files and hashes. Check full-cycle standing endpoints, heel/forefoot motion and knee excursion relative to the current rig limits. If the archive is unavailable or the trial is unusable, record the attempted data path and switch to REF-SQUAT-CALIBRATION. |
| REF-SQUAT-CALIBRATION · DEV/COORD | READY after the Georgia Tech retrieval attempt · selected UI-PRMD fallback `m01_s07_e09` | Verify origin and SHA below and look for subject-specific calibration and support evidence. Compare with the e09 sidecar requirements. Record whether source-derived movement fits the rig bounds once homologous centres are available. |
| E09-CT-LANDMARK-QA · QA | WAITING · marker export | Check all four surface placements and reference axes from images and mesh provenance. Report any placement that needs a different view or revised coordinates. |
| E09-CT-SWEEP · Codex | RESULT · [browser run 46297057254](https://github.com/AlexBorovinskiy/home-workouts/actions/runs/46297057254) | All three mandatory synthetic frames passed. The wider sweep in the tested stance accepted 1° and stopped at 2° on the balance gate. Later angles remain unevaluated. The prescribed-angle audit retained its 16.3 mm accepted depth. |
| CT-FIXED-HULL · native implementation | RESULT · [browser run 46394167108](https://github.com/AlexBorovinskiy/home-workouts/actions/runs/46394167108) | The matched synthetic sweep passed through 3° and first failed balance at 4°. All three mandatory frames passed and the prescribed-angle audit retained 16.3 mm accepted depth. Existing gates and bounds apply. |
| CT-FIXED-HULL-QA · QA | READY · [browser artifact 15366440510](https://github.com/AlexBorovinskiy/home-workouts/actions/runs/46394167108/artifacts/15366440510), baseline 46297057254 | Independently recompute fixed and moving margins at the matched targets, identify the proxy and hull responsible for the first rejection, and check unchanged acceptance gates. |
| CT-BALANCE-RETRY · Codex | RESULT · [browser run 46400728206](https://github.com/AlexBorovinskiy/home-workouts/actions/runs/46400728206) | The sweep passed through 3° and still rejected 4° on balance. The one attempted retry did not pass all gates. All three mandatory synthetic frames passed. |
| CT-BALANCE-RETRY-QA · QA | READY after CT-FIXED-HULL-QA · [artifact 15371015942](https://github.com/AlexBorovinskiy/home-workouts/actions/runs/46400728206/artifacts/15371015942) | Inspect `balanceRecovery` in the 4° row. Reproduce the initial and retry margins and identify which gate kept the retry from being accepted. |
| E09-CT-REPLAY · Codex | WAITING · reviewed marker export and calibrated input | Run measured replay. Where inputs support the full cycle, deliver front, side and oblique views plus the tracking and gate report. Preserve the first rejection and keep the remainder marked unevaluated when interrupted. |
| E09-CT-VERIFY · QA | WAITING · measured replay | Verify the trial SHA, 100 Hz grid and channel definitions. Reproduce the accepted prefix or complete cycle from actual rig output. Review the three views and check playback on desktop Chromium and mobile Safari when a full artifact is available. |

## REFERENCE-FIRST worker notes

- **ANATOMY** — Read issue #3 and this file at the run start. Claim one READY
  ANATOMY task. Use its pinned inputs. Report actual CT landmark evidence
  with mesh identity, coordinate space and view images. Use BLOCKED when a
  required view or dataset cannot be inspected. Keep source surface markers,
  reconstructed centres and confirmed contact distinct.
- **DEV/COORD** — Claim one READY DEV task in #3. Work on a separate
  `agent/*` branch, touching only the task's files. Link the commit and a
  reproducible command or artifact. Request integration through the lead.
  Move to another assigned READY task when dependencies are missing.
- **QA** — Claim one READY QA task in #3 with a named input or output artifact.
  Check the actual SHA, data and renders required in its acceptance criteria.
  Record the demonstrated result and first failure. Label static inspection
  and synthetic execution. When data is inaccessible, record the missing
  artifact or permission with BLOCKED.

## REFERENCE-FIRST resume checkpoint

Start from `codex/reference-first` and the pinned trial above. Check issue #3
for E09-CT-LANDMARKS and E09-CT-INPUT results. Run loader preflight before
starting the measured browser replay. If only the pelvis placements are
available, review the source marker orientation and the placements while
the calibrated leg and support inputs are prepared. Use the project test
`node --test qa/*.test.mjs` and the browser QA path from
`docs/ct-reference-retarget.md` for the integration branch.

If the calibrated deep trial reaches a range limit, keep its measured
prefix as a benchmark. Select a measured shallower trial with documented
input channels for the first full-cycle demonstration. The screening fallback
`m01_s07_e09` has SHA256
`50dd662fa6ce1588a4a5b7ef6de90d852bcf15d476c5781929f2f7b3823b6989`.
It is the `Segmented Movements/Vicon/Positions/m01_s07_e09_positions.txt`
file in the pinned mirror below. The screening proxies use surface
markers, so lab axes, centre reconstruction, fixed-foot support and
rig feasibility still need evidence.
[Pinned UI-PRMD mirror](https://github.com/jkaethee/UI-PRMD_Exercise_Model/tree/475c66aba07731adbe1c90a15462fd30be564593)

As an import fixture,
OpenCap `subject2_session0_5-cameras/squats1` supplies a scaled model and
video-derived `.mot`. Native analysis extracted six finite hip, knee
and ankle anchor trajectories for rows 316–408 at 60 Hz. Peak estimated
knee flexion reached 77–79° and estimated foot landmarks moved up to 63 mm.
This is useful for importer development. Its fit within the current CT range
and support constraints is unverified.
[Pinned OpenCap fixture](https://github.com/stanfordnmbl/opencap-test-data/tree/63546b73ab2a3c6dd6c95a05d66e0527bab873c7/Data/labvalidation-fixtures/subject2_session0_5-cameras)
