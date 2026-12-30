import sys, numpy as np, time, json
import os; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import real_bones as RB, spine_param as S, fan_param as F, geom_checks as GC
B = RB.Bones2(os.environ['BONEHUB_DIR'], os.environ['VHM_MANIFEST']); t0 = time.time(); out = {}
def GB(s): return [f'C{i}' for i in range(1, 8)] + [f'T{i}' for i in range(1, 13)] + [f'L{i}' for i in range(1, 6)] + ['sacrum', f'hip_{s}', 'sternum', f'scapula_{s}', f'clavicle_{s}', f'humerus_{s}'] + [f'rib{i}_{s}' for i in range(1, 13)]
hulls = {'ribs+spine': RB.RIBCAGE + [f'T{i}' for i in range(1, 13)] + [f'L{i}' for i in range(1, 6)],
         'ribs+spine+scap': RB.RIBCAGE + [f'T{i}' for i in range(1, 13)] + [f'L{i}' for i in range(1, 6)] + ['scapula_L', 'scapula_R']}
for side in sys.argv[1]:
    P, _ = RB.make_patches_any(B, F.required_keys(side)); P = RB.orient_insertions(P, F.fan_specs(), side)
    sp = [x for x in F.fan_specs() if x['name'] == 'latissimus_dorsi'][0]
    own = {}
    for b_, r in sp['origins'] + [sp['insertion']]: own.setdefault(S.slot_of(b_, side), []).append(np.asarray(P[S.key(b_, r, side)], float).mean(0))
    S0 = RB.straight_rows(P, sp, side, 61); best = None; cands = []
    for hn, hb in hulls.items():
        S1 = RB.hull_rows(S0, *RB.thorax_hull(B, bones_=hb))
        V, Fc, vol = RB.display_volume(B, S1, np.full(len(S1), 0.004), GB(side), own, no_regress=True)
        S2 = RB.lift_surface(B, S1, GB(side), own, clear=vol['clear_mm'] / 1e3, rounds=vol['lift_rounds'], no_regress=True)
        pre = RB.row_states(B, S1, GB(side), own); post = RB.row_states(B, S2, GB(side), own)
        rep = dict(hull=hn, rows=len(S2), rows_pre_lift=pre, rows_post_lift=post, volume=vol); print(side, rep, '%.0fs' % (time.time() - t0), flush=True)
        sc = RB.candidate_score(vol, post)
        cands.append(rep)
        if best is None or sc < best[0]: best = (sc, rep)
    out[side] = dict(selected=best[1], candidates=cands)
json.dump(out, open(os.environ.get('OUT_DIR', '.') + f'/lat_{sys.argv[1]}.json', 'w'), indent=1)
