"""ANATOMY-FOOT-01 stage 2: full-cycle check of a midfoot stance solution (results/midfoot_stance_<TAG>.json).
The metatarsals/toes are planted (constant world, as in the control), the navicular/cuboid/cuneiforms keep their
stance pose relative to the planted forefoot (no per-frame re-solve needed if the gaps stay in tolerance), and the leg,
talus and calcaneus follow the control frames unchanged. Per row (every STEP-th of 337, descent + ascent): all midfoot
pair gaps vs the control at the same row, heel bone above the stance floor, any bone below the floor.
Left foot = S.M.S mirror of the right (identical gaps by construction). Writes results/midfoot_cycle_<TAG>.json with
per-bone right/left matrices for the planted block and the floor shift vs control.
Run: TAG=A_w3 python3 analysis/midfoot_cycle.py"""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); ROOT = os.path.join(HERE, '..')
os.environ['MODE'] = 'none'
import numpy as np, midfoot_chain as MC
TAG = os.environ.get('TAG', 'A_w3'); STEP = int(os.environ.get('STEP', '12'))
R = json.load(open(os.path.join(ROOT, 'results', 'midfoot_stance_%s.json' % TAG))); Ms = {n: MC.mat(v) for n, v in R['matrices_right'].items()}
_, fl_ctrl = MC.heights(MC.W0); fl_new = R['floor_y']
rows = []
for fi in list(range(0, len(MC.FR), STEP)) + [168]:
    B = MC.bones_at(fi); M = dict(B); M.update(Ms)
    gc = {MC.pname(a, b): MC.gap(a, b, B) for a, b in MC.PAIRS}; gn = {MC.pname(a, b): MC.gap(a, b, M) for a, b in MC.PAIRS}
    low = {n: MC.world(n, M[n])[:, 1].min() for n in ['talus', 'calcaneus'] + MC.FBLOCK}
    rows.append(dict(row=fi, t=MC.FR[fi]['t'], gaps=gn, control=gc, dev={k: gn[k] - gc[k] for k in gn},
                     heel_above_floor_mm=(low['calcaneus'] - fl_new) * 1000, heel_above_floor_control_mm=(MC.world('calcaneus', B['calcaneus'])[:, 1].min() - fl_ctrl) * 1000,
                     min_bone_above_floor_mm=min(low.values()) * 1000 - fl_new * 1000))
keys = rows[0]['gaps'].keys()
summ = {k: dict(dev_min=min(r['dev'][k] for r in rows), dev_max=max(r['dev'][k] for r in rows), gap_min=min(r['gaps'][k] for r in rows), ctrl_min=min(r['control'][k] for r in rows)) for k in keys}
viol = {k: v for k, v in summ.items() if k not in ('C-N', 'T-C') and (v['dev_max'] > 1.0 or v['dev_min'] < -1.0)}
pen = {k: v for k, v in summ.items() if v['gap_min'] < -0.5 and v['gap_min'] < v['ctrl_min'] - 0.05}
cc = dict(max_dev=summ['C-U']['dev_max'], at_depth=rows[-1]['gaps']['C-U'], control_at_depth=rows[-1]['control']['C-U'])
heel = [r['heel_above_floor_mm'] for r in rows]; flo = min(r['min_bone_above_floor_mm'] for r in rows)
S = MC.S
out = dict(schema='claude-midfoot-cycle/1', tag=TAG, stance=R['x'], stance_above_floor_mm=R['above_floor_mm'], floor_shift_vs_control_mm=(fl_new - fl_ctrl) * 1000,
           cc=cc, heel_above_floor_mm=[min(heel), max(heel)], floor_penetration_min_mm=flo, violations=viol, new_penetration=pen, summary=summ, rows=rows,
           leg_path_change='none: tibia, fibula, femur, patella, talus, calcaneus matrices = control (e91dccb / squat_frames_v5d_r5) for every row',
           contract='per-bone constant world matrices for the planted midfoot+forefoot (replaces the single forefoot block matrix): M_bone_right; left = S.M.S, S=diag(1,1,-1,1); floorY += floor_shift_vs_control_mm',
           matrices_right=R['matrices_right'], matrices_left={n: MC.cm(S @ Ms[n] @ S) for n in Ms})
json.dump(out, open(os.path.join(ROOT, 'results', 'midfoot_cycle_%s.json' % TAG), 'w'), indent=1, default=float)
print(TAG, 'floor shift %.1f mm | CC depth %.2f (ctrl %.2f) max dev %.2f | heel %.1f..%.1f | floor pen %.2f' % (out['floor_shift_vs_control_mm'], cc['at_depth'], cc['control_at_depth'], cc['max_dev'], min(heel), max(heel), flo))
print(' dev range', {k: (round(v['dev_min'], 2), round(v['dev_max'], 2)) for k, v in summ.items()})
print(' violations', list(viol), 'new penetration', {k: round(v['gap_min'], 2) for k, v in pen.items()})
