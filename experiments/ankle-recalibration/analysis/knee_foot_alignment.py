"""RELEASE-03 follow-up (TRAINER 7627786706: 'knee/foot alignment visually questionable, not proven 3D defect'): 3D knee-over-foot
numbers for c05's lower limb (results/squat_frames_v5d_r5.json, sha256 52d81a4d = c05 bent.inputs r5.json). Right side (left = mirror).
Foot line (horizontal projection): heel point = posterior-most calcaneus vertex along the line, toe point = distal end of the 2nd
metatarsal (data_sym/foot/metatarsal_2_r.npy, forefoot frame); both fixed in c05 (planted foot). Signed lateral offset (+ = lateral,
toward +Z for the right leg) of: knee centre (frames 'knee_centre_right'), talus centroid (ankle), from the vertical plane through the
foot line; and the angle between the horizontal shank projection (talus -> knee) and the foot line. Geometry only, no valgus diagnosis.
Run: python3 analysis/knee_foot_alignment.py -> results/c05_knee_foot_alignment.json"""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); ROOT = os.path.join(HERE, '..')
import numpy as np
mat = lambda v: np.array(v, float).reshape(4, 4).T
tf = lambda M, P: P @ M[:3, :3].T + M[:3, 3]
F = json.load(open(os.path.join(ROOT, 'results', 'squat_frames_v5d_r5.json')))['frames']
mt2 = np.load(os.path.join(ROOT, 'data_sym', 'foot', 'metatarsal_2_r.npy')).astype(float).reshape(-1, 3)
cal = np.load(os.path.join(ROOT, 'data_sym', 'calcaneus_r.npy')).astype(float).reshape(-1, 3)
tal = np.load(os.path.join(ROOT, 'data_sym', 'talus_r.npy')).astype(float).reshape(-1, 3).mean(0)
B0 = F[0]['bones_right']; M2 = tf(mat(B0['forefoot']), mt2); C0 = tf(mat(B0['calcaneus']), cal)
c2 = M2.mean(0); d0 = c2 - C0.mean(0); d0[1] = 0; d0 /= np.linalg.norm(d0)
toe = M2[np.argmax(M2 @ d0)]; heel = C0[np.argmin(C0 @ d0)]
fwd = toe - heel; fwd[1] = 0; fwd /= np.linalg.norm(fwd); lat = np.cross(fwd, [0, 1.0, 0]); lat = lat if lat[2] > 0 else -lat
ang = lambda v: float(np.degrees(np.arctan2(v @ lat, v @ fwd)))
rows = []
for i, f in enumerate(F):
    K = np.array(f['knee_centre_right']); A = tf(mat(f['bones_right']['talus']), tal[None])[0]
    sh = K - A; sh[1] = 0
    rows.append(dict(frame=i, t=f['t'], pelvis_drop_mm=f['pelvis_drop_mm'], knee_lateral_of_foot_line_mm=float((K - heel) @ lat * 1000),
                     ankle_lateral_of_foot_line_mm=float((A - heel) @ lat * 1000), knee_minus_ankle_lateral_mm=float((K - A) @ lat * 1000),
                     shank_horizontal_dir_vs_foot_deg=ang(sh) if np.linalg.norm(sh) > 1e-4 else None, knee_forward_of_toe_mm=float((K - toe) @ fwd * 1000)))
for t in (0.0, 1.0, 1.5, 2.0):
    r = min(rows, key=lambda q: abs(q['t'] - t)); print({k: (round(v, 1) if isinstance(v, float) else v) for k, v in r.items()})
mx = max(rows, key=lambda q: q['knee_lateral_of_foot_line_mm'])
toe_out = float(np.degrees(np.arctan2(fwd[2], fwd[0])))
print('foot line toe-out vs +X %.1f deg; max knee lateral %.1f mm at t %.2f' % (toe_out, mx['knee_lateral_of_foot_line_mm'], mx['t']))
json.dump(dict(schema='claude-knee-foot-alignment/1', source='results/squat_frames_v5d_r5.json (c05 lower limb)', side='right (left mirror)',
               foot_line=dict(heel=heel.tolist(), toe_mt2=toe.tolist(), toe_out_deg_vs_plusX=toe_out), rows=rows,
               note='geometry only; + lateral; knee centre = solver rig knee centre; no valgus/varus diagnosis'),
          open(os.path.join(ROOT, 'results', 'c05_knee_foot_alignment.json'), 'w'), indent=1)
