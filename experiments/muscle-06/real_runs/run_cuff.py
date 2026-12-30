import sys, numpy as np, time, json
import os; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import real_bones as RB, spine_param as S, wrap_param as W, geom_checks as GC
B = RB.Bones2(os.environ['BONEHUB_DIR'], os.environ['VHM_MANIFEST']); t0 = time.time(); out = {}
def GB(s): return [f'C{i}' for i in range(1, 8)] + [f'T{i}' for i in range(1, 9)] + ['sternum', f'scapula_{s}', f'clavicle_{s}', f'humerus_{s}'] + [f'rib{i}_{s}' for i in range(1, 9)]
for side in sys.argv[1]:
    c, r = RB.humeral_head_sphere(B, side); fr = RB.long_frame(B, f'humerus_{side}', side)
    axes = dict(superior_axis=-fr['ax'], posterior_axis=-fr['ant'], anterior_axis=fr['ant'], lateral_axis=fr['lat'])
    for sp in [W.DELTOID] + W.ROTATOR_CUFF:
        P = {}
        for b, rg in sp['origins'] + [sp['insertion']]: P[S.key(b, rg, side)] = RB.make_patch_any(B, S.key(b, rg, side))
        P = RB.orient_insertions(P, [sp], side); P = RB.orient_fan_ends(B, P, sp, side)
        wk = sp.get('wrap_dir_key'); wd = None if wk is None else axes[wk[1]]
        try:
            sph = RB.cuff_sphere(B, P, sp, side); rows = RB.cuff_rows(B, P, sp, side, sph, wd); val = GC.fan_validity(rows[None], [0])
        except Exception as ex: out[f'{side}:{sp["name"]}'] = f'INVALID {ex}'; print(side, sp['name'], 'INVALID', ex); continue
        own = {}
        for b, rg in sp['origins'] + [sp['insertion']]: own.setdefault(S.slot_of(b, side), []).append(P[S.key(b, rg, side)].mean(0))
        res = [(lambda r_: (r_['deep_len_mm'] + r_['unknown_len_mm'], r_['peak_mm']))(RB.polyline_deep(B, row, GB(side), own)) for row in rows]
        rep = dict(rows=len(rows), rows_deep_wrapped=sum(bool(x[0]) for x in res), max_depth_mm=round(float(max(x[1] for x in res)), 2), folds_wrapped=len(val))
        V, Fc, vol = RB.display_volume(B, rows, RB.fan_thickness(*rows.shape[:2]), 0.004), GB(side), own, no_regress=True)
        S2 = RB.lift_surface(B, rows, GB(side), own, clear=vol['clear_mm'] / 1e3, rounds=vol['lift_rounds'], no_regress=True)
        res2 = [(lambda r_: (r_['deep_len_mm'] + r_['unknown_len_mm'], r_['peak_mm']))(RB.polyline_deep(B, row, GB(side), own)) for row in S2]
        rep.update(rows_deep_lifted=sum(bool(x[0]) for x in res2), volume=vol)
        out[f'{side}:{sp["name"]}'] = rep; print(side, sp['name'], rep, 'wrap r mm %.1f' % (sph[1] * 1e3), '%.0fs' % (time.time() - t0), flush=True)
json.dump(out, open(os.environ.get('OUT_DIR', '.') + f'/cuff_{sys.argv[1]}.json', 'w'), indent=1)
