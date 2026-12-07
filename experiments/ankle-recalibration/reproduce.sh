#!/usr/bin/env bash
# Full reproduction. QUICK=1 skips the axis-family grid (about 10 min per side) and the optimiser.
set -euo pipefail
cd "$(dirname "$0")"
[ -f data/atlas-data.json ] || ./fetch-inputs.sh
python3 analysis/clinical.py | tee results/clinical.txt
if [ "${QUICK:-0}" != 1 ]; then
  python3 analysis/family.py r & python3 analysis/family.py l & wait
fi
python3 analysis/final.py
python3 analysis/planted.py
python3 analysis/planted2.py
python3 analysis/render2.py
python3 analysis/render_planted.py
# v2: subtalar, midtarsal and closed chain
if [ "${QUICK:-0}" != 1 ]; then
  python3 analysis/subtalar_search.py r 5 & python3 analysis/subtalar_search.py l 5 & wait
  python3 analysis/tcn_search.py r & python3 analysis/tcn_search.py l & wait
  python3 analysis/tcn_select.py r & python3 analysis/tcn_select.py l & wait
  python3 analysis/chopart.py r & python3 analysis/chopart.py l & wait
fi
python3 analysis/chain4.py r 6 & python3 analysis/chain4.py l 6 & wait
MORTISE_MM=1.0 python3 analysis/chain4.py r 6 & MORTISE_MM=1.0 python3 analysis/chain4.py l 6 & wait
python3 analysis/mortise.py
# v3: symmetric lower limbs from the right side
python3 analysis/symplane.py
python3 analysis/build_sym.py
python3 analysis/symmetric_check.py
python3 analysis/symmetric_pelvis_check.py
python3 analysis/render_sym.py
# v4: bilateral heels-down squat on the symmetric model
python3 analysis/run_squat.py
python3 analysis/render_squat.py
python3 analysis/squat_depth.py
python3 analysis/squat_contacts.py
python3 analysis/knee_axis_check.py
python3 analysis/run_squat_coupled.py
python3 analysis/foot_alignment.py
python3 analysis/stj_axis_standing.py
python3 analysis/export_frames.py
if [ "${QUICK:-0}" != 1 ]; then
  STANDING_FILE=standing_v5c_knee2.json TAG=_knee2_dense K_STEP=0.25 F_STEP=0.5 A_STAND=-24 python3 analysis/squat_v5.py
  SRC=squat_v5_A-24_knee2_dense.json OUT=squat_frames_v5d_r4.json REVISION=4 python3 analysis/export_frames.py
  HIPZ_W=10 STANDING_FILE=standing_v5c_knee2.json TAG=_knee2_dense_hz K_STEP=0.25 F_STEP=0.5 A_STAND=-24 python3 analysis/squat_v5.py
  SRC=squat_v5_A-24_knee2_dense_hz.json OUT=squat_frames_v5d_r5.json REVISION=5 python3 analysis/export_frames.py
  FRAMES=squat_frames_v5d_r5.json OUT=trunk_arms_r5.json python3 analysis/trunk_arms.py
  # MVP-12 review: balance vs standing shoulder offset (results/trunk_arms_r5_mvp12.json is assembled from these three runs)
  for d in 0 71.58 19.91; do FRAMES=squat_frames_v5d_r5.json OUT=/tmp/ta_$d.json SH_DX_MM=$d python3 analysis/trunk_arms.py; done
  # MVP-11 lumbopelvic rhythm (candidate + 95/5 control + tests; CT femur-pelvis contacts, ~10 min)
  python3 analysis/lumbopelvic.py
fi
# v4b: closed-chain envelope over the free subtalar/midtarsal split (slow: ~3 min per side)
if [ "${QUICK:-0}" != 1 ]; then
  python3 analysis/envelope.py r & python3 analysis/envelope.py l & wait
  # v4e: talocrural yaw sensitivity (slow)
  python3 analysis/yaw_sensitivity.py r 0 5 10 15 20 25
  TAG=_fine python3 analysis/yaw_sensitivity.py r 6 7 8 9
  MORTISE_MM=1 TAG=_mortise python3 analysis/yaw_sensitivity.py r 0 5 8 10 15
  for d in 10 15 20; do python3 analysis/fibula_mobility.py r $d; done
  python3 analysis/neutral_foot.py r -27 -24 -21 -18 -15
  python3 analysis/stj_reselect.py
  STJ_AXIS='[-0.866,-0.5,0.0]' TAG=_stjA python3 analysis/neutral_foot.py r -27 -22 -17 -12
  STJ_AXIS='[-0.862,-0.5,0.088]' TAG=_stjB python3 analysis/neutral_foot.py r -27 -22 -17 -12
  B='[-0.862,-0.5,0.088]'
  TAG=_stjB STJ_AXIS=$B OUT=_subtalar_held ROM_S=25 ROM_M=1e9 WREG=0.5 python3 analysis/rearfoot_path.py r -22
  TAG=_stjB STJ_AXIS=$B OUT=_share python3 analysis/rearfoot_path.py r -22
  TAG=_stjB STJ_AXIS=$B OUT=_share_s20m10 ROM_S=20 ROM_M=10 python3 analysis/rearfoot_path.py r -22
  for c in 0.5 1.0 1.5; do TAG=_stjB STJ_AXIS=$B OUT=_couple$c COUPLE_C=$c python3 analysis/rearfoot_path.py r -22; done
  python3 analysis/standing_v5.py
  WMAX=5 python3 analysis/standing_v5b.py; WMAX=8 python3 analysis/standing_v5b.py
  python3 analysis/standing_v5c.py
  A_STAND=-24 python3 analysis/squat_v5.py; A_STAND=-22 python3 analysis/squat_v5.py
  KNEE_STAND=2 A_LIST=-24,-22,-20 python3 analysis/standing_v5c.py
  STANDING_FILE=standing_v5c_knee2.json TAG=_knee2 A_STAND=-24 python3 analysis/squat_v5.py
  STANDING_FILE=standing_v5c_knee2.json TAG=_knee2 A_STAND=-24 python3 analysis/squat_v6.py
  for d in 0 20 40 60; do TAG=_stjB STJ_AXIS=$B OUT=_couple0.5_drift$d COUPLE_C=0.5 KNEE_DRIFT_MM=$d python3 analysis/rearfoot_path.py r -22; done
fi
node --test module/ct-ankle-anatomical.test.mjs
# Shoulder girdle (WORKSTREAM item 2). Needs the published artifacts extracted outside the repo:
#   b57fb9a squat-mvp-r5-upper-clearance.zip -> REPLAY=.../replay-data.js ; preview/ct-v5d-upper-assets v5d-upper-assets.zip -> UPPER=.../
if [ -n "${REPLAY:-}" ] && [ -n "${UPPER:-}" ]; then
  SIDES=R OUT=sg_R.json python3 analysis/shoulder_girdle.py & SIDES=L OUT=sg_L.json python3 analysis/shoulder_girdle.py & wait
  MERGE=sg_R.json,sg_L.json python3 analysis/shoulder_girdle.py && rm -f results/sg_R.json results/sg_L.json
  # humerus contacts (winding number); per-side outputs merged into results/shoulder_girdle_humerus_b57.json
  SIDES=R OUT=sgh_R.json HUMERUS=1 python3 analysis/shoulder_girdle.py; SIDES=L OUT=sgh_L.json HUMERUS=1 python3 analysis/shoulder_girdle.py
fi
