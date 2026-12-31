import sys, json, numpy as np, collections
import os; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); OUT = os.environ.get('OUT_DIR', '.')
import real_bones as RB, spine_param as S, wrap_param as W
B = RB.Bones2(os.environ['BONEHUB_DIR'], os.environ['VHM_MANIFEST'])
def GB(s): return [f'C{i}' for i in range(1, 8)] + [f'T{i}' for i in range(1, 9)] + ['sternum', f'scapula_{s}', f'clavicle_{s}', f'humerus_{s}'] + [f'rib{i}_{s}' for i in range(1, 9)]
rep = json.load(open(f'{OUT}/cuff_LR.json')); out = {}; agg = {}; ONLY = sys.argv[1].split(',') if len(sys.argv) > 1 else None
for side in 'LR':
    fr = RB.long_frame(B, f'humerus_{side}', side)
    axes = dict(superior_axis=-fr['ax'], posterior_axis=-fr['ant'], anterior_axis=fr['ant'], lateral_axis=fr['lat'])
    for sp in [W.DELTOID] + W.ROTATOR_CUFF:
        k = f'{side}:{sp["name"]}'; vol = rep[k]['volume']; P = {}
        if ONLY and k not in ONLY: continue
        for b, rg in sp['origins'] + [sp['insertion']]: P[S.key(b, rg, side)] = RB.make_patch_any(B, S.key(b, rg, side))
        P = RB.orient_insertions(P, [sp], side); P = RB.orient_fan_ends(B, P, sp, side)
        wk = sp.get('wrap_dir_key'); wd = None if wk is None else axes[wk[1]]
        rows = RB.cuff_rows(B, P, sp, side, RB.cuff_sphere(B, P, sp, side), wd)
        own = {}
        for b, rg in sp['origins'] + [sp['insertion']]: own.setdefault(S.slot_of(b, side), []).append(P[S.key(b, rg, side)].mean(0))
        S2 = RB.lift_surface(B, rows, GB(side), own, clear=vol['clear_mm'] / 1e3, rounds=vol['lift_rounds'], no_regress=True)
        h = RB.fan_thickness(*S2.shape[:2]); n = RB.sheet_normal(S2); R_, K_ = S2.shape[:2]; hv = np.broadcast_to(h, (R_, K_)).reshape(-1)
        near = RB.bones_near(B, np.concatenate([S2.reshape(-1, 3) - hv[:, None] * n.reshape(-1, 3), S2.reshape(-1, 3) + hv[:, None] * n.reshape(-1, 3)]), GB(side))
        out[k] = {}; agg[k] = {}
        for sg in (1, -1):
            ev = RB.orient_events(B, S2, sg * n, h, near, own); out[k][sg] = ev
            c = collections.Counter((e['kind'], e['category'], 'own' if e['own_bone'] else 'other', 'excused' if e['excused'] else 'counted') for e in ev)
            agg[k][sg] = {'|'.join(x): v for x, v in sorted(c.items())}
            agg[k][f'{sg}_bones'] = dict(collections.Counter(e['bone'] for e in ev if not e['excused']).most_common(4))
            agg[k][f'{sg}_maxdepth_mm'] = round(max([e.get('depth') or 0 for e in ev if not e['excused']] + [0]) * 1e3, 2)
        agg[k]['chosen_sign'] = vol['orient']['sign']; print(k, json.dumps(agg[k]), flush=True)
tag = sys.argv[2] if len(sys.argv) > 2 else 'all'; json.dump(out, open(f'{OUT}/cuff_events_private_{tag}.json', 'w')); json.dump(agg, open(f'{OUT}/cuff_events_agg_{tag}.json', 'w'), indent=1)
