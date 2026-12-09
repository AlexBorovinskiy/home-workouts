# Usage: unzip exact c05 ZIP (sha256 c9816dfa...) to $C05_DIR; FRAMES_DIR=out python3 -I render.py; ffmpeg -framerate 20 -i out/%04d.png -c:v libx264 -preset veryfast -crf 23 -pix_fmt yuv420p video.mp4
"""Compact side + back video of the exact c05 replay (ZIP sha256 c9816dfa...): matrices from replay-data.js, geometry from
ct-geometry-*.js, mirrorZ as in viewer.js, keyframe interpolation as in viewer.js (position lerp + quaternion slerp).
Rendering: triangle-centroid splats with a numpy z-buffer and Lambert shading (not the browser renderer)."""
import sys, os, json, hashlib, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from load import load
from scipy.spatial.transform import Rotation as Rot, Slerp
import subprocess
D, G = load(); M = D['meshes']; F = D['frames']; floorY = D['floorY']
mat = lambda v: np.array(v, float).reshape(4, 4).T
COL = {'lower': (0.86, 0.80, 0.68), 'foot': (0.80, 0.74, 0.62), 'upper': (0.78, 0.82, 0.86), 'spine': (0.84, 0.76, 0.70), 'arm': (0.74, 0.80, 0.72)}
# local centroids + normals per mesh (mirrorZ: z negated, winding reversed -> normal flips z and sign)
LOC = []
for m in M:
    T = G[m['geometry']].copy()
    if m['mirrorZ']: T[..., 2] *= -1; T = T[:, ::-1]
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); area = 0.5 * np.linalg.norm(n, axis=1); n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-15
    k = np.clip(np.ceil(area / 1.0e-6), 1, 40).astype(int)          # ~1 sample per mm^2 so coarse meshes (arms) render solid
    rep = np.repeat(np.arange(len(T)), k); u = np.random.default_rng(0).random((len(rep), 2)); f = u.sum(1) > 1; u[f] = 1 - u[f]
    c = T[rep, 0] + u[:, :1] * (T[rep, 1] - T[rep, 0]) + u[:, 1:] * (T[rep, 2] - T[rep, 0]); n = n[rep]
    LOC.append((c, n, COL.get(m['group'], (0.8, 0.8, 0.8))))
times = np.array([f['t'] for f in F])
def pose(t):
    i = int(np.clip(np.searchsorted(times, t, side='right') - 1, 0, len(F) - 2)); a = (t - times[i]) / (times[i + 1] - times[i]); a = min(max(a, 0), 1)
    out = []
    for j in range(len(M)):
        A, B = mat(F[i]['matrices'][j]), mat(F[i + 1]['matrices'][j])
        R = Slerp([0, 1], Rot.from_matrix([A[:3, :3], B[:3, :3]]))([a]).as_matrix()[0]; p = (1 - a) * A[:3, 3] + a * B[:3, 3]
        out.append((R, p))
    return out
W, H = 560, 760
def view(P, N, C, axis_h, axis_v, depth_dir, box):
    (h0, h1), (v0, v1) = box; s = min((W - 20) / (h1 - h0), (H - 20) / (v1 - v0))
    x = ((P @ axis_h - h0) * s + 10).astype(int); y = (H - 10 - (P @ axis_v - v0) * s).astype(int); d = P @ depth_dir
    ok = (x >= 0) & (x < W) & (y >= 0) & (y < H); x, y, d, N2, C2 = x[ok], y[ok], d[ok], N[ok], C[ok]
    o = np.argsort(-d)                                         # nearest last (overwrites)
    img = np.ones((H, W, 3)); light = -depth_dir + np.array([0, 0.6, 0]); light /= np.linalg.norm(light)
    sh = 0.35 + 0.65 * np.abs(N2[o] @ light)
    img[y[o], x[o]] = C2[o] * sh[:, None]
    fy = int(H - 10 - (floorY - v0) * s); img[max(fy, 0):min(fy + 2, H)] = 0.55
    return img
# fixed framing from all keyframes
allP = []
for f in F[::12]:
    for j, (c, n, col) in enumerate(LOC):
        A = mat(f['matrices'][j]); allP.append((c[::50] @ A[:3, :3].T + A[:3, 3]))
allP = np.vstack(allP); pad = 0.05
bx = (allP[:, 0].min() - pad, allP[:, 0].max() + pad); bz = (allP[:, 2].min() - pad, allP[:, 2].max() + pad); by = (min(allP[:, 1].min(), floorY) - pad, allP[:, 1].max() + pad)
os.makedirs(os.environ.get('FRAMES_DIR','/tmp/c05r/fr'), exist_ok=True); FPS = 20; ts = np.arange(0, times[-1] + 1e-9, 1 / FPS)
for k, t in enumerate(ts):
    Ps, Ns, Cs = [], [], []
    for (R, p), (c, n, col) in zip(pose(t), LOC):
        Ps.append(c @ R.T + p); Ns.append(n @ R.T); Cs.append(np.broadcast_to(col, (len(c), 3)))
    P = np.vstack(Ps); N = np.vstack(Ns); C = np.vstack(Cs)
    side = view(P, N, C, np.array([1.0, 0, 0]), np.array([0, 1.0, 0]), np.array([0, 0, -1.0]), (bx, by))     # camera on +z (right side)
    back = view(P, N, C, np.array([0, 0, 1.0]), np.array([0, 1.0, 0]), np.array([1.0, 0, 0]), (bz, by))      # camera behind (-x), right = +z
    img = np.concatenate([side, np.ones((H, 8, 3)), back], 1)
    import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    plt.imsave(os.path.join(os.environ.get('FRAMES_DIR', '/tmp/c05r/fr'), '%04d.png' % k), np.clip(img, 0, 1))
print('frames', len(ts))
