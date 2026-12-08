"""Left shoulder girdle + arm = thorax-plane mirror of the right girdle package (exact symmetry with the MVP-08b thorax-mirror
build). Input: a right-side package from shoulder_girdle.py EXPORT (REPLAY = the thorax-mirror replay). The mirror plane is
fitted to the 12 rib pairs at row 0 and fixed in the sternum frame (same as analysis/thorax_mirror.py).
Run: REPLAY=... IN=shoulder_girdle_matrices_R.json OUT=shoulder_girdle_matrices_11403d5.json python3 analysis/girdle_mirror_left.py"""
import os, sys, json
import numpy as np
from scipy.optimize import least_squares
HERE = os.path.dirname(os.path.abspath(__file__)); RES = os.path.join(HERE, '..', 'results'); sys.path.insert(0, HERE)
import shoulder_girdle as G
RP = G.RP; ids = [m['id'] for m in RP['meshes']]
def W(fi, mid):
    m = RP['meshes'][ids.index(mid)]; P = G.local(m['geometry']).copy()
    if m['mirrorZ']: P[:, 2] *= -1
    A = G.mat(RP['frames'][fi]['matrices'][ids.index(mid)]); return P @ A[:3, :3].T + A[:3, 3]
J = lambda *k: json.dumps(list(k), separators=(',', ':'))
C = [(W(0, J('CTThorax', 'fhs', 'rib%d_R' % i, None, None, 'mesh')).mean(0), W(0, J('CTThorax', 'fhs', 'rib%d_L' % i, None, None, 'mesh')).mean(0)) for i in range(1, 13)]
def refl(n, d):
    n = n / np.linalg.norm(n); M = np.eye(4); M[:3, :3] = np.eye(3) - 2 * np.outer(n, n); M[:3, 3] = 2 * d * n; return M
x = least_squares(lambda x: np.concatenate([(refl(np.array([x[0], x[1], 1.0]), x[2])[:3, :3] @ a + refl(np.array([x[0], x[1], 1.0]), x[2])[:3, 3]) - b for a, b in C]), [0, 0, 0.016]).x
n = np.array([x[0], x[1], 1.0]); d = x[2] / np.linalg.norm(n); n /= np.linalg.norm(n)
S0 = G.Mrow(0, G.KST); Rt = np.linalg.inv(S0) @ refl(n, d) @ S0; Z = np.diag([1, 1, -1.0, 1])
pkg = json.load(open(os.path.join(RES, os.environ.get('IN', 'shoulder_girdle_matrices_R.json'))))
right_ids = [k for k in pkg['meshIds'] if '"right"' in k]
left_of = {}
for m in RP['meshes']:
    if m['mirrorZ'] and m['geometry'] in right_ids: left_of[m['geometry']] = m['id']
out_ids = right_ids + [left_of[k] for k in right_ids]; frames = []; dets = []
for fi, row in enumerate(pkg['frames']):
    Sf = G.Mrow(fi, G.KST); M = Sf @ Rt @ np.linalg.inv(Sf); new = [row[pkg['meshIds'].index(k)] for k in right_ids]
    for k in right_ids:
        AR = np.array(row[pkg['meshIds'].index(k)]).reshape(4, 4).T; AL = M @ AR @ Z; dets.append(np.linalg.det(AL[:3, :3]))
        new.append([round(float(v), 9) for v in AL.T.reshape(-1)])
    frames.append(new)
pkg.update(schema='claude-shoulder-girdle-matrices/1', meshIds=out_ids, frames=frames,
           left='thorax-plane mirror of the right package (rib-pair plane, sternum frame); left local buffers = right geometry with mirrorZ',
           mirror_plane_row0=dict(normal=n.tolist(), offset_m=float(d)), left_det=[float(min(dets)), float(max(dets))])
json.dump(pkg, open(os.path.join(RES, os.environ.get('OUT', 'shoulder_girdle_matrices_11403d5.json')), 'w'))
print('meshes', len(out_ids), 'det', min(dets), max(dets), 'plane', n.round(4), round(d, 4))
