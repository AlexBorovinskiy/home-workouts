"""Whole-mesh triangle-triangle crossing test (ANATOMY 7618456617: sampled positive clearance cannot certify absence).
Pairs: every triangle of A whose bounding sphere comes within MARGIN of a triangle bounding sphere of B (KD-tree on centroids,
radius rA_max + rB_max + MARGIN) is tested exactly: two triangles cross iff an edge of one intersects the other (segment-triangle,
Moller-Trumbore with inclusive bounds; coplanar pairs counted separately). Controls: ANKLE-01D fit k=26.00 (8 crossing
talus-fibula pairs reported by NORD/FCL+VTK 7617542802) must be detected; k=25.75 must give 0. Then all 137 unique c05 ankle
poses (squat_frames_v5d_r5.json = c05 lower limb), talus vs tibia and talus vs fibula, right side (left = exact mirror).
Run: python3 analysis/tri_crossing.py -> results/c05_tri_crossing.json"""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); ROOT = os.path.join(HERE, '..')
os.environ.setdefault('ANKLE_DATA', os.path.join(ROOT, 'data_sym'))
import numpy as np
from scipy.spatial import cKDTree
from geom import surf
from common import tf
from stance import Leg
A0 = Leg('r').A0
S = {n: surf(n, 'r') for n in ('tibia', 'fibula', 'talus')}
MARGIN = 0.0005
def tris(n, M): V, N, F = S[n]; return tf(M, V)[F]
def seg_tri(P0, P1, T, eps=1e-24):   # eps on det (m^3); 1e-24 ~ exact zero for mm-scale triangles, so near-parallel edges are evaluated, not skipped   # vectorised: segments P0->P1 (m,3) vs triangles T (m,3,3); True if they intersect
    d = P1 - P0; e1 = T[:, 1] - T[:, 0]; e2 = T[:, 2] - T[:, 0]; h = np.cross(d, e2); a = (e1 * h).sum(1)
    ok = np.abs(a) > eps; f = np.where(ok, 1 / np.where(ok, a, 1), 0); s = P0 - T[:, 0]; u = f * (s * h).sum(1); q = np.cross(s, e1)
    v = f * (d * q).sum(1); t = f * (e2 * q).sum(1)
    return ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t >= 0) & (t <= 1), ~ok
def crossing(TA, TB):
    cA, cB = TA.mean(1), TB.mean(1); rA = np.linalg.norm(TA - cA[:, None], axis=2).max(); rB = np.linalg.norm(TB - cB[:, None], axis=2).max()
    tB = cKDTree(cB); near = tB.query_ball_point(cA, rA + rB + MARGIN)
    ia = np.repeat(np.arange(len(cA)), [len(x) for x in near]); ib = np.concatenate([np.array(x, int) for x in near]) if len(ia) else np.zeros(0, int)
    if len(ia) == 0: return 0, 0, [], 0
    X, Y = TA[ia], TB[ib]; hit = np.zeros(len(ia), bool); cop = np.zeros(len(ia), bool)
    for (P, Q) in ((X, Y), (Y, X)):
        for k in range(3):
            h, c = seg_tri(P[:, k], P[:, (k + 1) % 3], Q); hit |= h; cop |= c
    return int(hit.sum()), int(len(ia)), [[int(a), int(b)] for a, b in zip(ia[hit], ib[hit])][:50], int(cop.sum())   # cop: pairs with at least one edge parallel to the other plane (|det|<=eps); reported, not counted as crossings
mat = lambda v: np.array(v, float).reshape(4, 4).T
def pose_check(Tt, Ta, Tf):
    tal = A0[0] @ np.linalg.inv(Tt) @ Ta; fib = A0[0] @ np.linalg.inv(Tt) @ Tf
    TT = tris('talus', tal); out = {}
    for n, M in (('tibia', A0[0]), ('fibula', fib)):
        c, npairs, ids, cop = crossing(TT, tris(n, M)); out[n] = dict(crossing_pairs=c, tested_pairs=npairs, parallel_edge_pairs=cop, pair_ids_talus_other=ids)
    return out
res = dict(controls={})
for lbl, fn in (('fit', 'boundary_poses_tripod_sup.json'), ('fit_ML1', 'boundary_poses_tripod_sup_fib1.json')):
    for p in json.load(open(os.path.join(ROOT, 'results', fn)))['poses']:
        B = p['bones_world_colmajor']; r = pose_check(mat(B['tibia']), mat(B['talus']), mat(B['fibula']))
        res['controls']['%s_k%.2f' % (lbl, p['k_deg'])] = r; print('control', lbl, p['k_deg'], {n: (v['crossing_pairs'], v['tested_pairs']) for n, v in r.items()}, flush=True)
FRAMES = os.environ.get('FRAMES', 'squat_frames_v5d_r5.json'); F = json.load(open(os.path.join(ROOT, 'results', FRAMES)))['frames']; rows = []; seen = {}
for i, f in enumerate(F):
    B = f['bones_right']; key = tuple(np.round(np.r_[np.array(B['talus']) - np.array(B['tibia']), np.array(B['fibula']) - np.array(B['tibia'])], 12))   # dedup on talus AND fibula (relative to the tibia world matrix entries)
    if key in seen: rows.append(dict(frame=i, t=f['t'], duplicate_of=seen[key])); continue
    r = pose_check(mat(B['tibia']), mat(B['talus']), mat(B['fibula'])); seen[key] = i
    rows.append(dict(frame=i, t=f['t'], pelvis_drop_mm=f['pelvis_drop_mm'], **r))
    if i % 20 == 0 or r['tibia']['crossing_pairs'] or r['fibula']['crossing_pairs']: print('c05 frame', i, {n: (v['crossing_pairs'], v['tested_pairs']) for n, v in r.items()}, flush=True)
tot = {n: sum(r[n]['crossing_pairs'] for r in rows if n in r) for n in ('tibia', 'fibula')}
print('c05 unique poses', len(seen), 'total crossing pairs', tot)
res.update(schema='claude-tri-crossing/1', frames_file=FRAMES, margin_m=MARGIN, unique_poses=len(seen), total_crossing_pairs=tot, rows=rows,
           method='exact segment-triangle crossing on all triangle pairs whose bounding spheres are within MARGIN; whole meshes (no ROI, no sampling)')
json.dump(res, open(os.path.join(ROOT, 'results', os.environ.get('OUT', 'c05_tri_crossing.json')), 'w'), indent=1)
