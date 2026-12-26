"""Ankle/subtalar lever diagnostic (Nord #8102891053, Trainer #8101955782). Solver-side, no export, B untouched.
Compares squat_v5 runs at matched pelvis drop: knee lateral drift from standing (solver frame C.lat, mm), subtalar angle,
knee flexion, trunk. Rows = accepted stage-1 rows before the blend start + blend rows (the exported path).
Usage (from experiments/ankle-recalibration): python3 analysis/ankle_lever_compare.py TAG1 TAG2 ...
  where results/squat_v5_A-24{TAG}.json exist (private, gitignored outputs of the solver).
Runs used on 26.12.2026 (B environment of recipe_glideBs3par.sh, but SQ_STOP_THIGH_HORIZONTAL unset -> stops at HIP_STOP_DEG=140):
  _kt_ctrl_deep (C_COUPLE=0.5, as B), _kt_c025_deep (C_COUPLE=0.25), _kt_c0_deep (C_COUPLE=0);
  negative: KNEE_DRIFT_MM=10/20 and SQ_LAT_W=10 (+C_COUPLE=0) - band not satisfiable, blend ends early.
Geometric diagnostic only: no claim about forces, loads, clinical varus/valgus or registered landmarks."""
import json, os, sys
import numpy as np
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')


def path_rows(tag):
    d = json.load(open(os.path.join(ROOT, 'results', f'squat_v5_A-24{tag}.json')))
    ok = [r for r in d['stage1'] if r['min_gap'] >= 0 and max(map(abs, r['residual'])) < 0.5 and -0.02 <= r['heel_gap_mm'] <= 0.251]
    i = d['blend_from_stage1_ok_index']
    return d['coupling'], ok[:i] + d['blend']


DROPS = (100, 200, 300, 400, 500)
for tag in sys.argv[1:]:
    cc, R = path_rows(tag)
    dr = np.array([r['pelvis_drop_mm'] for r in R])
    if np.any(np.diff(dr) < -1e-6):
        raise SystemExit(f'{tag}: pelvis drop not monotone')
    print(f'{tag}: C_COUPLE {cc}, rows {len(R)}, max drop {dr[-1]:.1f} mm, bottom hip {R[-1]["hip_flex"]:.1f}, knee {R[-1]["knee_flex"]:.1f}')
    for D in DROPS + (dr[-1],):
        f = lambda k: float(np.interp(D, dr, [r[k] for r in R]))
        print(f'  drop {D:6.1f}: knee lat {f("knee_lat_mm"):6.1f}  stj {f("stj"):5.1f}  ev {f("eversion"):4.1f}  IR {f("tibial_IR"):4.1f}  knee {f("knee_flex"):6.1f}  trunk {f("trunk"):5.1f}')
