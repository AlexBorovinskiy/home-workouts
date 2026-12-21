#!/bin/sh
# Exact recipe of the B lower-limb producer (seek2 B lower slots; ENGINE-01 / #7903045962, #7903648676).
# Reconstructed 21.12.2026 and verified: squat_v5 output == results/squat_v5_A-24_p10_soft_par_tx2.json (all scalar fields of
# stage1/stage2/blend, max |diff| 0) and export == results/squat_frames_glideBs3par.json byte-for-byte
# (SHA256 faeaa581dd84ad8caebdfa7d514c1320e2cf4888076027dd8aaae10220191443). Needs the private donor data in data_sym/ (not in git).
# Usage (from experiments/ankle-recalibration):  sh recipe_glideBs3par.sh [TAG_SUFFIX]   -> writes results/*_check outputs.
set -e
unset PYTHONOPTIMIZE   # gates must not be disabled by an inherited environment (Trainer #7911149718)
export GROUND_FILE=standing_tripod_patch025_multi.json GROUND_STAGE=P_stj-7.26 SUPPORT_FL=0.42
export STANDING_FILE=standing_v5c_tripod_patch025_stj0.json A_STAND=-24 K_STEP=0.25 F_STEP=0.5 HIPZ_W=10
export SQ_SUPPORT=1 SQ_SOFT_LAT=2
export TC_SPACE_MM=1 TC_GLIDE_MM=2 TC_AXIS=fit TC_AXIS_R0=20.924932399158468
export TC_DGLIDE_FILE=ankle_glide_B.json TC_DGLIDE_ROT0=22.64067272628008
export SQ_BLEND_W=4 SQ_BLEND_QUINTIC=1 SQ_BLEND_STEP=0.25 SQ_BLEND_SMOOTH=1 SQ_BLEND_SMOOTH_TRUNK_X=2
export SQ_STOP_THIGH_HORIZONTAL=1 HIP_STOP_DEG=140
export T_DOWN=2.0 T_HOLD=0.5 T_UP=2.0   # exporter reads these from the environment (Trainer #7905616725)
S=${1:-_check}
for f in results/squat_v5_A-24_p10_soft_par_tx2$S.json results/squat_frames_glideBs3par$S.json; do
  if [ -e "$f" ]; then echo "FAIL: $f already exists - use a fresh suffix (Trainer #7912770399)"; exit 1; fi
done
TAG=_p10_soft_par_tx2$S python3 analysis/squat_v5.py
python3 - "$S" <<'PY'
import hashlib, json, sys
s = sys.argv[1]
a = json.load(open('results/squat_v5_A-24_p10_soft_par_tx2.json')); b = json.load(open(f'results/squat_v5_A-24_p10_soft_par_tx2{s}.json'))
for sec in ('stage1', 'stage2', 'blend'):
    print(sec, len(a[sec]), len(b[sec]))
ca = json.dumps(a, sort_keys=True, allow_nan=False); cb = json.dumps(b, sort_keys=True, allow_nan=False)   # type-strict: true != 1
if ca != cb: raise SystemExit('FAIL: solver output differs (full structured equality)')   # Trainer #7905616725; explicit check, survives python -O (Trainer #7911149718)
print('solver output: full structured equality')
PY
# export from the original-named source (identical to the fresh solver output, checked above) so that mechanism.commit_source matches
SRC=squat_v5_A-24_p10_soft_par_tx2.json OUT=squat_frames_glideBs3par$S.json TIMING=path REVISION=7 python3 analysis/export_frames.py
python3 - "$S" <<'PY'
import hashlib, sys
s = sys.argv[1]
h = hashlib.sha256(open(f'results/squat_frames_glideBs3par{s}.json', 'rb').read()).hexdigest(); print('frames sha256', h)
if h != 'faeaa581dd84ad8caebdfa7d514c1320e2cf4888076027dd8aaae10220191443': raise SystemExit('FAIL: frames hash differs')
print('RECIPE OK')
PY
