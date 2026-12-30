import sys, numpy as np, time, json, os
import os; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import real_bones as RB, spine_param as S
B = RB.Bones(os.environ['BONEHUB_DIR'], os.environ['VHM_MANIFEST'])
SP = lambda s: [f'T{i}' for i in range(1, 13)] + [f'L{i}' for i in range(1, 6)] + ['sacrum', f'hip_{s}'] + [f'rib{i}_{s}' for i in range(6, 13)]
out = {}; t0 = time.time(); side = sys.argv[1]
e = np.array([0, 0, 1.0 if side == 'R' else -1.0]); P, _ = RB.make_patches(B, S.required_keys(side)); X = -RB.EX
dirs = [X, X + 0.5 * e, X + e, e, X + 2 * e, X + RB.EY * 0.3, X - 0.5 * e, 'normal']
for sp in S.multifidus_specs() + S.erector_specs():
    own0 = RB.anchor_mask_points(P, sp['path'], side); W0 = RB.scoring_nodes(P, sp['path'], side)[2]
    straight = RB.polyline_deep(B, W0, SP(side), own0)
    np_, add, n, rem = RB.route_exact_multi(B, P, sp['path'], side, SP(side), dirs); Q = dict(P); Q.update(add)
    own = RB.anchor_mask_points(Q, np_, side); W1 = RB.scoring_nodes(Q, np_, side)[2]; routed = RB.polyline_deep(B, W1, SP(side), own)
    S2 = RB.band_midsurface_adaptive(B, Q, np_, side, SP(side)); u = np.linspace(0, 1, S2.shape[0]); h = 0.002 + 0.004 * np.sin(np.pi * u)
    V, F, vol = RB.display_volume(B, S2, h, SP(side), own, clears=(0.0005, 0.001, 0.002), lift_rounds=(5,))
    out[sp['name']] = dict(straight=straight, routed=routed, via=n, volume=vol); print(sp['name'], out[sp['name']], '%.0fs' % (time.time() - t0), flush=True)
json.dump(out, open(os.environ.get('OUT_DIR', '.') + f'/spine33_{side}.json', 'w'), indent=1)
