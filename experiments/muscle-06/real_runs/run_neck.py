import sys, numpy as np, time, json
import os; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import real_bones as RB, spine_param as S, neck_param as N, geom_checks as GC
from fan_param import _interp_polyline
B = RB.Bones2(os.environ['BONEHUB_DIR'], os.environ['VHM_MANIFEST']); t0 = time.time(); out = {}
def NB(s): return [f'C{i}' for i in range(1, 8)] + [f'T{i}' for i in range(1, 7)] + ['skull', 'sternum', f'clavicle_{s}', f'rib1_{s}', f'rib2_{s}', f'scapula_{s}']
for side in sys.argv[1]:
    for sp in N.FANS:
        P = {S.key(b, r, side): RB.make_patch_any(B, S.key(b, r, side)) for b, r in sp['origins'] + [sp['insertion']]}
        P = RB.orient_insertions(P, [sp], side); P = RB.orient_fan_ends(B, P, sp, side)
        own = {}
        for b, r in sp['origins'] + [sp['insertion']]: own.setdefault(S.slot_of(b, side), []).append(P[S.key(b, r, side)].mean(0))
        if sp.get('per_point'):
            O = P[S.key(*sp['origins'][0], side)]; I = P[S.key(*sp['insertion'], side)]; K = len(O); u = np.linspace(0, 1, 61)[:, None]
            rows = np.array([(1 - u) * O[k] + u * _interp_polyline(I[None], k / (K - 1))[0] for k in range(K)])
        else: rows = RB.straight_rows(P, sp, side, 61)
        r0 = sum(bool((lambda r_: r_['deep_len_mm'] + r_['unknown_len_mm'])(RB.polyline_deep(B, row, NB(side), own))) for row in rows)
        V, Fc, vol = RB.display_volume(B, rows, RB.fan_thickness(*rows.shape[:2], h_mid=0.005), NB(side), own, no_regress=True)
        S2 = RB.lift_surface(B, rows, NB(side), own, clear=vol['clear_mm'] / 1e3, rounds=vol['lift_rounds'], no_regress=True)
        r1 = sum(bool((lambda r_: r_['deep_len_mm'] + r_['unknown_len_mm'])(RB.polyline_deep(B, row, NB(side), own))) for row in S2)
        rep = dict(rows=len(rows), rows_deep_straight=r0, rows_deep_lifted=r1, volume=vol); out[f'{side}:{sp["name"]}'] = rep
        print(side, sp['name'], rep, '%.0fs' % (time.time() - t0), flush=True)
json.dump(out, open(os.environ.get('OUT_DIR', '.') + f'/neck_{sys.argv[1]}.json', 'w'), indent=1)
