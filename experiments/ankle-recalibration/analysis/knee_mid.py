"""PHYSICS-07b: knee contacts (femur-tibia, femur-patella; signed nearest-vertex gap, as squat_contacts/stage3) on exported
keyframes and on player-style intermediate poses (interp_mid.py). World mesh = bone matrix (column-major) applied to the
reference mesh used by export_frames (tibia: squat_sym mesh, femur/patella: VHM reference). Right side (left = mirror).
Usage: FRAMES=... MID=... OUT=... python3 analysis/knee_mid.py"""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); ROOT = os.path.join(HERE, '..')
os.environ.setdefault('ANKLE_DATA', os.path.join(ROOT, 'data_sym'))
import numpy as np
from scipy.spatial import cKDTree
from squat_sym import mesh
from symmetric import unique_surface, sgap
VHM = os.path.join(ROOT, 'data', 'vhm'); mat = lambda v: np.array(v, float).reshape(4, 4).T
RAW = dict(tibia=mesh('tibia', 'r').reshape(-1, 3), femur=np.load(os.path.join(VHM, 'femur_right_world.npy')).astype(float).reshape(-1, 3),
           patella=np.load(os.path.join(VHM, 'patella_right_world.npy')).astype(float).reshape(-1, 3))
US = {k: unique_surface(v) for k, v in RAW.items()}
def world(n, M): V, N = US[n]; return V @ M[:3, :3].T + M[:3, 3], N @ M[:3, :3].T
def near(A, B, r=0.015):
    k = cKDTree(B[0]).query(A[0], distance_upper_bound=r)[0] < r; return (A[0][k], A[1][k])
def gap(A, B):
    a = near(A, B); b = near(B, A)
    return None if len(a[0]) == 0 or len(b[0]) == 0 else float(sgap(a, b)[0])
def pose(f):
    B = {n: mat(f['bones_right'][n]) for n in ('tibia', 'femur', 'patella')}; W = {n: world(n, B[n]) for n in B}
    return dict(femur_tibia=gap(W['femur'], W['tibia']), femur_patella=gap(W['femur'], W['patella']))
if __name__ == '__main__':
    out = {}
    for lbl, fn in (('keys', os.environ.get('FRAMES', 'squat_frames_glideBs3.json')), ('mid', os.environ.get('MID', 'squat_frames_glideBs3_mid.json'))):
        F = json.load(open(os.path.join(ROOT, 'results', fn)))['frames']
        if lbl == 'keys': F = [f for f in F if f['direction'] == 'descent' or f.get('hold_until') is not None]
        rows, seen = [], set()
        for f in F:
            k = json.dumps(f['bones_right']['femur']) + json.dumps(f['bones_right']['tibia'])
            if k in seen: continue
            seen.add(k); r = pose(f); rows.append(dict(t=f['t'], drop_mm=f['pelvis_drop_mm'], **r))
        out[lbl] = dict(file=fn, n=len(rows), min={q: min(r[q] for r in rows if r[q] is not None) for q in ('femur_tibia', 'femur_patella')},
                        argmin_t={q: min((r for r in rows if r[q] is not None), key=lambda r: r[q])['t'] for q in ('femur_tibia', 'femur_patella')}, rows=rows)
        print(lbl, fn, out[lbl]['n'], out[lbl]['min'], out[lbl]['argmin_t'], flush=True)
    json.dump(out, open(os.path.join(ROOT, 'results', os.environ.get('OUT', 'knee_mid.json')), 'w'), indent=1)
