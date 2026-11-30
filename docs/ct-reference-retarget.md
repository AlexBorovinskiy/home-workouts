# Reference-first CT squat adapter

This isolated QA entry point uses the [exercise-reference-v1 format, draft 0.1](https://github.com/AlexBorovinskiy/home-workouts/blob/581991978d8a1d7b3ad6e7f722efdc8d22a8df35/docs/exercise-reference-v1.md).
Use a calibrated input whose points have been converted to metres. The
loader applies its declared source-to-canonical transform. The CT adapter
uses one standing offset and one explicit scale for pelvis displacement.
It compares lower-limb segment directions on the CT segment lengths.
Knee angles are solved internally in the CT coordinate systems.

## Run locally

Use the CT browser QA dependencies and FHS archive expected by
`.github/workflows/ct-rig-qa.yml`. Provide an input JSON alongside a
configuration file that points to it. The configuration expects these keys.

- `referenceFile` is a path relative to the configuration file.
- `channelMap` maps each rig role to a source marker name. Map `pelvis` to the hip-centre midpoint and `hipR`, `kneeR`, `ankleR`, `hipL`, `kneeL`, `ankleL` to homologous centres. For the signed shank metric, map `heelR`, `toeR`, `heelL`, `toeL` to the posterior and anterior foot landmarks. The anterior CT landmark is the midpoint of the first and fifth metatarsal-head proxies. Check that the source definitions match.
- `displacementScale` is the documented conversion from source to rig translation after conversion to metres. `scaleMethod` records how this factor was obtained.
- `stepDurationS` is the time interval corresponding to one full step of the existing CT continuity budget. Shorter time intervals receive proportionally smaller bounds. Longer gaps receive at most one step budget. Record this engineering setting when comparing runs.

```sh
node qa/ct-reference-input.mjs ./local-trial-config.json
EXERCISE_REFERENCE_CONFIG=./local-trial-config.json node qa/run-ct-browser.mjs
```

Run the first command to check the file before loading Chromium or CT assets.
It verifies the declared provenance for observed or video-derived inputs,
requires distinct source channels for the pelvis and six joint centres,
and reports missing standing foot channels and the first timestamp with
unavailable required markers or unconfirmed contact. A valid prefix can
still be fitted up to a later interruption. An invalid standing frame
stops the run before the assets are loaded.

For the pinned `m01_s02_e09` source, generate the trial and loader config
after the source sidecar and CT landmarks have been reviewed.

```sh
node tools/e09-ct-input.mjs raw.txt sidecar.json trial.json --ct-config settings.json config.json
node qa/ct-reference-input.mjs config.json
```

`settings.json` supplies `displacementScale`, `scaleMethod`, `stepDurationS`,
`markerExportFile` relative to settings, its `markerExportSha256`, and
`landmarkReview` linking the checked placement. Add `footLandmarkReview`
after review of the source foot channels and their CT correspondence if
they will be used for the shank comparison. The sidecar documents axes,
phases, centres and per-frame support. The converter keeps original 100 Hz
timestamps and the supplied reconstruction provenance.

The first frame must be labelled standing. The current lower-body adapter
expects both feet to be marked in contact throughout the input. It holds
the calibrated CT standing targets, including heel and metatarsal points.
For unconfirmed contact, missing required markers, or a failed rig gate,
it records the first interruption and leaves later timestamps untested.
The source standing foot direction stays fixed for each side's shank
comparison. No per-frame registration is performed. Toe and heel are
needed for that metric even when the hip-to-ankle fit is available.

The output `qa-results/reference-retarget.json` records source timestamps,
signed errors in shank inclination changes, segment direction residuals,
pelvis residuals, and the existing support, joint and collision checks.
It also records the mass proxy relative to the fixed support footprint.
A gate pass says the geometry checks passed at a frame; assess the actual
tracking residuals and renders separately. The adapter fits legs and pelvis
translation, with optional source-driven pelvis orientation. Upper-body
joints inherit the resulting root motion and have no reference correspondence yet.
The report includes selected front, side and oblique renders and retains
the previous prescribed-angle audit alongside the retargeted result.

For observed-marker and video-reconstructed trials, the runner writes each
evaluated sample to `reference-checkpoint.ndjson` as fitting proceeds.
A complete-cycle result requires the original timestamps, ordered
standing, descent, bottom, ascent and return-to-standing phases, and a
pass at every frame. The runner saves `reference-playback.html` and
three render sequences for a complete result. Unzip the full artifact
before opening the playback page. This mechanical result is the input
to independent anatomy and visual review.

Keep the config and its cleared inputs under
`qa/fixtures/measured-squat/` on the integration branch to opt into the
measured CI step. It uses the existing runner after the synthetic
regression and writes its own outputs under `qa-results/measured/`.

`REFERENCE_CT_SMOKE=1` runs a synthetic CT round trip for integration
testing with three mandatory frames of pelvis rotation and knee motion.
It then probes 1° to 20° of combined pelvis rotation around a primarily
sagittal axis, while targeting standing leg directions and fixed foot
support. The sweep reports the accepted prefix and first failed rig gate.
Both exercises use synthetic trajectories.

When balance alone rejects a fitted reference frame, the runner tries
one more fit with an additional penalty for small margins in both support
contours. It keeps the same source target and per-frame motion bounds.
Both candidates are checked against the existing gates. The report
retains the initial and retry margins where recovery was attempted.
Measured markers and video-estimated landmarks use the same mapping path.
An estimator must first supply documented spatial calibration, timestamps
and matching landmark definitions. For each mapped pelvis, hip, knee and ankle
channel, non-synthetic trials must provide a `channelDefinitions` entry keyed
by channel name. Set `kind` to `pelvis_origin` for the pelvis or `joint_center`
for the other roles, describe the target point in `anatomicalDefinition`, and
record how its coordinates were obtained in `derivation`. A surface marker
cannot be declared as a surface marker and used as a joint center. Review
the reconstruction evidence independently of the loader's metadata check.
Frames with unknown scale are rejected
for the metric fit. The CT support and balance measurements remain proxies.

## Verified integration result

The CT browser run at `c028d14` passed the existing rig gates in all three
synthetic frames with independent pelvis rotation. Maximum pelvis
orientation residual was below 0.000001°, maximum lower-limb segment
direction error was 0.53°, and maximum foot landmark error was 1.52 mm.
The prescribed-angle audit in the same run retained its 16.3 mm accepted
depth. These results describe a synthetic round trip.
[Run and annotation](https://github.com/AlexBorovinskiy/home-workouts/actions/runs/46277482459)

The CT browser run at `896d363` passed support, hip, collision, balance
and continuity checks in all three synthetic frames. Maximum direction
error was 0.24° and maximum foot landmark error was 1.52 mm. The legacy
squat audit in the same run retained its 16.3 mm accepted depth.
These numbers only describe the synthetic integration run. No measured
trial was available for retargeting. The run produced screenshots, but
the archive could not be downloaded through the task environment.
[Run and annotation](https://github.com/AlexBorovinskiy/home-workouts/actions/runs/46192994969)

## Measured pelvis marker comparison

Open `unified-rig/ankle-qa-ct.html?pelvis-landmarks` with the registered
CT pelvis loaded. Expand the marker panel and open the reference meshes.
Use the names to mark the corresponding surfaces and enter the anatomical
placement method. The export includes rest-space points, the source STL
hashes, hit triangles and front, back and oblique images for review.
Browser QA also saves unmarked views of those same registered surfaces.
The four isolated views are named `ct-pelvis-{left,right}-{lateral,medial-oblique}.png`.
Use `ct-pelvis-isolated-views.json` to identify the mesh, SHA256, camera
and pickable rectangle for each PNG. Record coordinates on the original
PNG. In the opt-in viewer with those same meshes loaded, call
`window.__unifiedSurfaceQA.raycastIsolatedPelvisPixel(view, {x,y}, label)`
using the full view entry from that manifest. The returned point is a
candidate for anatomy review.

For batch raycasting in CI, put the original manifest and
`pelvis-pixel-picks.json` under `qa/fixtures/e09/`. The input JSON supplies
`manifestFile` relative to itself, the exact `manifestSha256`, and a `picks`
object. Key it by the available landmark names. Each pick has `file`,
integer `x` and `y` in the original PNG, and `evidence` describing the
placement. The synthetic browser step writes `ct-pelvis-pixel-candidates.json`
with the ray hits, any rejected annotations, and the missing labels.
The candidate report requires anatomical review before CT trial import.

Run `python qa/compare-e09-pelvis.py m01_s02_e09_positions.txt ct-pelvis-markers.json`
with NumPy installed. The JSON contains `markerOrder` (LASI, RASI, LPSI, RPSI),
`landmarkDefinition` (the CT placement method), and `frames` (rows with `t`
in seconds and `markers` containing four XYZ triples in that order).
Export the markers on the original 100 Hz grid, starting at time zero.
A contiguous prefix is supported and remaining timestamps are reported.
Set `virtualPelvisMarkers` in the CT trial config to enable browser QA export.
Provide `landmarkDefinition` and `restPoints`, an object keyed by marker
name with XYZ coordinates in the CT mesh's rest coordinate system and units.
The runner writes `ct-pelvis-markers.json` for the frames that pass rig gates.

To drive pelvis rotation, also set `trackPelvisOrientation: true` and map
`LASI`, `RASI`, `LPSI` and `RPSI` in `channelMap` to four homologous
source markers. The adapter expresses each source rotation relative to
the standing marker frame and applies it about the CT hip centre midpoint
in the corresponding CT standing axes. The legs inherit the pelvis transform
before solving against the fixed foot targets. The spine inherits it through
the sacrum, with separate sagittal trunk lean pivoting at the CT L5–S1 anchor.
The report records target and actual relative pelvis quaternions in CT axes
and the geodesic orientation residual for each accepted frame.
An unavailable or degenerate orientation sample interrupts the fit at its
timestamp. The default remains translation-only pelvis tracking.

The comparison computes each trajectory's relative rotations from its
own standing marker frame and reports framewise geodesic error. The CT
input needs homologous virtual marker placements. The result describes
marker-frame agreement and does not validate hip centers or joint motion.
