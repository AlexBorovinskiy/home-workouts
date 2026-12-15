"""PHYSICS-08b (NORD #7722310616): exact triangle-triangle crossings femur vs pelvis (both BoneHub VHM Male, data/vhm) at
B-s3 stance, t~0.588 s (worst signed gap) and bottom, pelvis pose as lumbopelvic.femur_pelvis_gap (candidate pitch about
hip_centre_right). Same crossing test as tri_crossing.py (Moller-Trumbore, edges of each vs triangles of the other, KD
pruning), restricted to triangles with a vertex within R_MM of the hip centre. Reports crossing pairs, their location
(radius from hip centre, direction +X ant/+Y up/+Z lat) and penetration depth proxy (most negative signed vertex gap)."""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); ROOT = os.path.join(HERE, '..')
os.environ.setdefault('ANKLE_DATA', os.path.join(ROOT, 'data_sym'))
import numpy as np
import lumbopelvic as LP, squat_sym as Q
from tri_crossing import crossing
c = LP._ct(); F = json.load(open(os.path.join(ROOT, 'results', 'squat_frames_glideBs3.json')))['frames']
L = json.load(open(os.path.join(ROOT, 'results', 'lumbopelvic_glideBs3.json')))['rows']['candidate']
RMM = float(os.environ.get('R_MM', '35')) / 1000; out = []
for T in [float(x) for x in os.environ.get('TIMES', '0,0.5882069554056134,2.0').split(',')]:
    j = min(range(len(F)), key=lambda q: abs(F[q]['t'] - T)); f = F[j]; pel = L[j]['pelvis_pitch_deg']
    Hw = np.array(f['pelvis']['hip_centre_right']); Mf = np.array(f['bones_right']['femur']).reshape(4, 4).T
    a = np.radians(-pel); R = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
    TF = (c['FR'].reshape(-1, 3) @ Mf[:3, :3].T + Mf[:3, 3]).reshape(-1, 3, 3); TP = ((c['PEL0'].reshape(-1, 3) - Q.H0) @ R.T + Hw).reshape(-1, 3, 3)
    sf = (np.linalg.norm(TF - Hw, axis=2) < RMM).any(1); sp = (np.linalg.norm(TP - Hw, axis=2) < RMM).any(1)
    n, tested, ids, cop = crossing(TF[sf], TP[sp])
    loc = []
    if n:
        fi = np.array([p[0] for p in ids]); C = TF[sf][fi].mean(1); d = C - Hw; r = np.linalg.norm(d, axis=1)
        loc = dict(radius_mm=[float(r.min() * 1000), float(r.max() * 1000)], mean_direction=np.round((d / r[:, None]).mean(0), 3).tolist())
    row = dict(t=f['t'], pelvis_pitch_deg=pel, femur_tris=int(sf.sum()), pelvis_tris=int(sp.sum()), tested_pairs=tested, crossing_pairs=n, parallel_edge_pairs=cop, location_first50=loc)
    out.append(row); print(json.dumps(row), flush=True)
json.dump(out, open(os.path.join(ROOT, 'results', 'hip_tri_crossing_glideBs3.json'), 'w'), indent=1)
