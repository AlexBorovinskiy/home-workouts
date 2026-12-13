# MUSCLE-01A · PARTIAL · synthetic only

Run `python serve.py` here and open http://127.0.0.1:8061/index.html .
No network assets. Chromium policy blocked file:// (ERR_BLOCKED_BY_ADMINISTRATOR).
The HTML contains only derived test paths, timing and lengths, no CT surfaces.
Use the slider or playback and toggle each line. The two head curves nearly coincide.
Point labels can overlap in projection. White is the shared join → heel edge,
included once per member, never a sixth actuator.

## Reproduce

From this branch with Python 3, NumPy, Playwright and /usr/bin/chromium.
If the trajectory object is absent, fetch it once before offline work.

    git fetch --depth=1 origin 30e58d4082af49b1647e159bde86184be10ba068
    python build.py
    python test.py

Keep assertions enabled. manifest.json identifies the immutable git inputs and
boundary mesh references. Source frame i is used directly, without resampling,
retiming or applying the phone player world transform. The c06 manifest checks
trajectory identity, frame count and depth. No edits to the player or solver.

## Interpretation

Registry paths are ordered origin, via, insertion. GRID is an arbitrary software
fixture in first-pose world axes, scaled in twentieths of knee height over floor.
Each point is inverse-transformed once to its declared body. The frame-zero
reference is standing (knee 2.68°), not anatomical zero. At each pose use
M_body × [local,1] and sum Euclidean segment lengths. CSV values after the two
source angles are MTU path lengths and differences from frame zero in metres.
The angles always describe the input, including during isolation.

Each isolation replays 309 relative transforms in tibia coordinates. Knee moves
femur and patella only. Ankle complex moves talus, calcaneus and forefoot only,
including coupled foot rotations. Other bodies stay at their first relative pose.
These are transform tests with no claim of stance feasibility or pure TC motion.

## Executed checks

- Matrix rigidity, increasing times, finite positive lengths, inverse point
  transport and endpoint return for all three series. Sampled maxima in
  synthetic-results.json. Largest c06 length step 0.4194 mm, point step
  2.342 mm or less. No continuous guarantee between samples.
- Knee ranges for medial and lateral fixtures 76.62 and 73.28 mm, soleus
  and both tibialis zero. All five vary in the ankle complex replay.
- Rejected swapped valid body, mm metadata, world point stored as local and
  1 mm local shift. The oracle checks the fixture, not anatomical validity.
- Chromium loopback, external requests blocked, all 309 displayed length
  vectors compared with Python, five visibility switches and four full replays.
  Screenshot samples and numeric traces reviewed instead of native video.
  No real-device performance check.

## Registration handoff

Decision #7672130104, Claude #7673284869 and #7675045965 in issue 3.
READY_MODELS_AUDIT covers Rajagopal 2016/2023 assembly, not homologous
attachment landmarks in these data_sym buffers. Rajagopal geometry license
not established by that audit. ANATOMICAL_REFERENCE_AUDIT describes Écorché
mesh CC BY-SA 4.0, with no verified donor mapping. Neither imported.
The boundary references identify buffers but provide no reviewed muscle
footprints, via surfaces or shared tendon coordinates. No third-party point,
volume, activation or physiological parameter was transferred.

Next obtain right-side origin/insertion regions and wrap constraints from
ANATOMY with mesh hashes, landmark correspondences, transform residuals,
license and uncertainty. Resolve soleus multi-origin and tibialis posterior
branches before replacing this single-path fixture. Claude to review mechanics
and routing. QA reproduction remains independent.
Bone crossings, wrapping, registered volume and heel raise NOT RUN without
registered geometry and a supported heel-raise trajectory. Signed moment arms
NOT RUN without a differentiable registered path and defined independent
coordinate perturbations. No forces or release acceptance.
