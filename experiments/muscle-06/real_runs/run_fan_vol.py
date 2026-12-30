import sys, numpy as np, time, json
import os; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import real_bones as RB, spine_param as S, fan_param as F
B = RB.Bones(os.environ['BONEHUB_DIR'], os.environ['VHM_MANIFEST'])
def GB(s): return [f'C{i}' for i in range(1, 8)] + [f'T{i}' for i in range(1, 13)] + [f'L{i}' for i in range(1, 6)] + ['sacrum', f'hip_{s}', 'sternum', f'scapula_{s}', f'clavicle_{s}', f'humerus_{s}'] + [f'rib{i}_{s}' for i in range(1, 13)]
out = {}; t0 = time.time()
for side in sys.argv[1]:
    P, _ = RB.make_patches_any(B, F.required_keys(side)); P = RB.orient_insertions(P, F.fan_specs(), side)
    for sp in F.fan_specs():
        if sp['name'] == 'latissimus_dorsi': continue
        own = {}
        for b_, r in sp['origins'] + [sp['insertion']]: own.setdefault(S.slot_of(b_, side), []).append(np.asarray(P[S.key(b_, r, side)], float).mean(0))
        S0 = RB.straight_rows(P, sp, side, 61); hb = RB.FAN_WRAP.get(sp['name'])
        S1 = S0 if hb is None else RB.hull_rows(S0, *RB.thorax_hull(B, bones_=hb))
        pre = RB.row_states(B, S1, GB(side), own)
        V, Fc, rep = RB.display_volume(B, S1, RB.fan_thickness(*S1.shape[:2]), GB(side), own, no_regress=True)
        post = RB.row_states(B, RB.lift_surface(B, S1, GB(side), own, clear=rep['clear_mm'] / 1e3, rounds=rep['lift_rounds'], no_regress=True), GB(side), own)
        rep.update(rows_pre_lift=pre, rows_post_lift=post, rows=len(S1), wrapped=hb is not None)
        out[f'{side}:{sp["name"]}'] = rep; print(side, sp['name'], rep, '%.0fs' % (time.time() - t0), flush=True)
json.dump(out, open(os.environ.get('OUT_DIR', '.') + f'/fan_volume_{sys.argv[1]}.json', 'w'), indent=1)
