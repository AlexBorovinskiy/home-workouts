"""PHYSICS-07d: where the negative femur-pelvis signed gap comes from. For selected B-s3 key times: pelvis vertices within
35 mm of the hip centre vs the femur surface (and femur head vertices vs pelvis), count of negative vertices, depth, radius
from the hip centre and mean direction (+X anterior, +Y up, +Z lateral) of the deepest ones; pelvis pitch from lumbopelvic
candidate. Same signed nearest-vertex rule as lumbopelvic.femur_pelvis_gap."""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); ROOT = os.path.join(HERE, '..')
os.environ.setdefault('ANKLE_DATA', os.path.join(ROOT, 'data_sym'))
import numpy as np
from scipy.spatial import cKDTree
import lumbopelvic as LP, squat_sym as Q
c = LP._ct(); F = json.load(open(os.path.join(ROOT, 'results', 'squat_frames_glideBs3.json')))['frames']
L = json.load(open(os.path.join(ROOT, 'results', 'lumbopelvic_glideBs3.json')))['rows']['candidate']
def one(X, V, N):
    d, i = cKDTree(V).query(X); sd = np.einsum('ij,ij->i', X - V[i], N[i]); return np.where(sd < 0, -d, d), i
out = []
for T in [float(x) for x in os.environ.get('TIMES', '0,0.5882069554056134,2.0').split(',')]:
    j = min(range(len(F)), key=lambda q: abs(F[q]['t'] - T)); f = F[j]; pel = L[j]['pelvis_pitch_deg']
    Hw = np.array(f['pelvis']['hip_centre_right']); Mf = np.array(f['bones_right']['femur']).reshape(4, 4).T
    a = np.radians(-pel); R = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
    A = c['unique_surface']((c['FR'].reshape(-1, 3) @ Mf[:3, :3].T + Mf[:3, 3]).reshape(c['FR'].shape))
    B = c['unique_surface'](((c['PEL0'].reshape(-1, 3) - Q.H0) @ R.T + Hw).reshape(c['PEL0'].shape))
    row = dict(t=f['t'], pelvis_pitch_deg=pel)
    for lbl, X, (V, N) in (('pelvis_vs_femur', B[0][np.linalg.norm(B[0] - Hw, axis=1) < 0.035], A), ('femur_vs_pelvis', A[0][np.linalg.norm(A[0] - Hw, axis=1) < 0.035], B)):
        g, i = one(X, V, N); k = np.argsort(g)[:10]; P = X[k]
        row[lbl] = dict(n=int(len(X)), n_negative=int((g < 0).sum()), n_below_minus_0p3mm=int((g < -3e-4).sum()), min_mm=float(g.min() * 1000),
                        deepest_radius_from_hip_mm=(np.linalg.norm(P - Hw, axis=1) * 1000).round(2).tolist()[:5],
                        deepest_mean_direction=np.round(((P - Hw) / np.linalg.norm(P - Hw, axis=1)[:, None]).mean(0), 3).tolist())
    dd, _ = cKDTree(B[0][np.linalg.norm(B[0] - Hw, axis=1) < 0.035]).query(B[0][np.linalg.norm(B[0] - Hw, axis=1) < 0.035], k=2)
    row['pelvis_vertex_spacing_median_mm'] = float(np.median(dd[:, 1]) * 1000); out.append(row); print(json.dumps(row), flush=True)
json.dump(out, open(os.path.join(ROOT, 'results', 'hip_overlap_map_glideBs3.json'), 'w'), indent=1)
