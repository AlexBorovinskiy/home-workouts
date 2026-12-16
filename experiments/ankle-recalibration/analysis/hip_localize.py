"""Localisation of the femur-pelvis minima (ANATOMY #7762315261) for selected keyframe indices and two pelvis schedules:
articular signed gap (lumbopelvic.femur_pelvis_gap rule) and extra-articular clearance (femoral vertices beyond NECK_R from
the hip centre vs pelvis). For each minimum: value, radius from hip centre and direction (+X ant, +Y up, +Z lat) of the
femoral point, and whether it lies within NECK_R (articular head) or beyond (neck/trochanter)."""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); ROOT = os.path.join(HERE, '..')
os.environ.setdefault('ANKLE_DATA', os.path.join(ROOT, 'data_sym'))
import numpy as np
from scipy.spatial import cKDTree
import lumbopelvic as LP, squat_sym as Q
c = LP._ct(); F = json.load(open(os.path.join(ROOT, 'results', 'squat_frames_glideBs3.json')))['frames']
KEYS = [int(k) for k in os.environ.get('KEYS', '18,19,105,106,161,181,239,240,241').split(',')]
out = {}
for lab, fn in (('LP', 'lumbopelvic_glideBs3.json'), ('lp2', 'lumbopelvic_glideBs3_lp2.json')):
    L = json.load(open(os.path.join(ROOT, 'results', fn)))['rows']['candidate']; rows = []
    for j in KEYS:
        f = F[j]; pel = L[j]['pelvis_pitch_deg']; Hw = np.array(f['pelvis']['hip_centre_right']); Mf = np.array(f['bones_right']['femur']).reshape(4, 4).T
        a = np.radians(-pel); R = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
        A = c['unique_surface']((c['FR'].reshape(-1, 3) @ Mf[:3, :3].T + Mf[:3, 3]).reshape(c['FR'].shape))
        B = c['unique_surface'](((c['PEL0'].reshape(-1, 3) - Q.H0) @ R.T + Hw).reshape(c['PEL0'].shape))
        nearA = np.linalg.norm(A[0] - Hw, axis=1) < 0.04; X = A[0][nearA]; NX = A[1][nearA]
        d, i = cKDTree(B[0]).query(X); sd = np.einsum('ij,ij->i', X - B[0][i], B[1][i]); g = np.where(sd < 0, -d, d)
        nearB = np.linalg.norm(B[0] - Hw, axis=1) < 0.04; Y = B[0][nearB]
        d2, i2 = cKDTree(A[0]).query(Y); sd2 = np.einsum('ij,ij->i', Y - A[0][i2], A[1][i2]); g2 = np.where(sd2 < 0, -d2, d2)   # both directions, as sgap
        r = np.linalg.norm(X - Hw, axis=1)
        if g2.min() < g.min(): Pm, gm, side = Y[int(np.argmin(g2))], float(g2.min()), 'pelvis vertex vs femur surface'
        else: Pm, gm, side = X[int(np.argmin(g))], float(g.min()), 'femur vertex vs pelvis surface'
        rk = float(np.linalg.norm(Pm - Hw)); u = (Pm - Hw) / rk
        ne = r > LP.NECK_R; dn, _ = cKDTree(B[0]).query(X[ne]); kn = int(np.argmin(dn)); Xn = X[ne][kn]; un = (Xn - Hw) / np.linalg.norm(Xn - Hw)
        rows.append(dict(key=j, t=f['t'], drop_mm=f['pelvis_drop_mm'], pelvis_pitch_deg=pel,
                         signed_min_mm=gm * 1000, signed_min_side=side, signed_min_radius_mm=rk * 1000, signed_min_region='head (<= NECK_R)' if rk <= LP.NECK_R else 'beyond NECK_R (head-neck junction/rim/neck)', signed_min_dir=np.round(u, 3).tolist(),
                         extra_articular_clearance_mm=float(dn[kn] * 1000), extra_min_radius_mm=float(np.linalg.norm(Xn - Hw) * 1000), extra_min_dir=np.round(un, 3).tolist()))
        print(lab, json.dumps(rows[-1]), flush=True)
    out[lab] = rows
json.dump(out, open(os.path.join(ROOT, 'results', 'hip_localize_glideBs3_LP_vs_lp2.json'), 'w'), indent=1)
