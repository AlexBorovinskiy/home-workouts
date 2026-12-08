# Sources and licences of the bone surfaces used by the CT squat model

This applies to the surfaces that the squat builds load (replay `meshes[].geometry`) and to `results/canonical_pose_v1.json`.
The canonical pose **moves bones rigidly**. It does not reshape any surface. Every surface is therefore still the original
third-party geometry and keeps its original licence. Changes are listed at the end.

| Group in the replay | Bones | Source | Licence | Obligation |
|---|---|---|---|---|
| lower limb, foot, `femur`, `patella`, `CTPelvis … HIP_*.stl`, sacrum surface used by the leg solver | tibia, fibula, talus, calcaneus, navicular, cuboid, cuneiforms, metatarsals, phalanges, femur, patella, hip bones | Visible Human Project male CT meshes via BoneHub, `huggingface.co/datasets/BoneHub/visible-human-3d-models` (`CT/Mesh/01_Male`) | **CC BY 4.0** (stated in the data manifest) | attribution and an indication of changes; modification and any use allowed |
| `CTNeck … fhs` lumbar/thoracic vertebrae, `CTThorax … fhs` ribs and sternum, `sacrum` | L1–L5, T1–T12, 24 ribs, sternum | Framingham Heart Study musculoskeletal models updated to OpenSim 4.x, Politecnico di Torino, Zenodo record 18259702 (Bruno et al. 2015 lineage) | **not stated on the Zenodo page**: to be confirmed with the authors before any redistribution | keep the citation; do not redistribute until clarified |
| `CTNeck … masi`, `CTSkull … masi` | C1–C7, skull, mandible | MASI cervical model (2017, figshare 10.6084/m9.figshare.4249808.v2), visual geometry as distributed in MyoHub `myoconverter` (`models/osim/Neck6D/Geometry`) | MIT (MyoHub `Neck6D/license`, as recorded in `opensim-lab/assets/masi-neck-native.json`); the figshare record's own licence still needs confirming | keep the MIT notice and the citation |
| `AAH …` | humerus, radius, ulna, carpals, metacarpals, phalanges (both sides) | `github.com/nishbo/ms_arm_and_hand` (RightArmAndHand / LeftArmAndHand) | MIT | keep the copyright and MIT notice |
| `CTShoulder …` | clavicles, scapulae | registered CT shoulder surfaces from the project's upper-body assets (`preview/ct-v5d-upper-assets`, source commit a665f7c) | origin to be confirmed (most likely the same VHM CT set, CC BY 4.0) | confirm the origin |

Not used by the CT squat model: Z-Anatomy, BodyParts3D, Écorché (CC BY-SA 4.0, other parts of this repository; see
`anatomy-rigged/assets/NOTICE.md` and `opensim-lab/assets/ECORCHE-SOURCE-NOTICE.md`), and the Hegdé hand template.

## Changes made in this project (rigid placement only)

- Lower limb: symmetric model mirrored from the right leg (S·M·S), joint mechanism v5d (`STATUS.md`).
- Upper limb and shoulder girdle: left = mirror of the right, shoulder-girdle rotation (`analysis/shoulder_girdle.py`), stance arm adduction (`analysis/arm_adduct.py`).
- Spine: sagittal and frontal posture offsets (MVP-12; `analysis/frontal_alignment.py`, `analysis/frontal_chain.py`), lumbopelvic rhythm (`analysis/lumbopelvic.py`).
- Foot: forefoot pronation at the Chopart joint (`analysis/forefoot_level.py`).
- Canonical rest pose combining all of the above: `analysis/canonical_pose.py` → `results/canonical_pose_v1.json`.

Mirroring and rigid placement create adapted material under CC BY 4.0. The table above therefore applies unchanged to every build that uses these surfaces.
Only a skeleton built entirely from new geometry, or from CC0/public-domain sources, would be free of these obligations.
