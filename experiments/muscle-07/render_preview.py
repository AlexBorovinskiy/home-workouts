import os
import sys, pickle, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vol_muscles as VM
from scipy import ndimage as ndi
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
def bone_mesh(occ, lo, h, step=1):
    from skimage.measure import marching_cubes
    f = ndi.gaussian_filter(occ.astype(np.float32), 0.7); v, fc, _, _ = marching_cubes(f, 0.5, step_size=step)
    return lo + v * h, fc
def splat(objs, view, up, px=0.0015, size=None, light=None):
    """objs: list of (v, f, rgb). Orthographic z-buffer splat of vertices + face centroids, two-sided Lambert shading."""
    view = np.asarray(view, float); view /= np.linalg.norm(view); up = np.asarray(up, float); up -= view * (up @ view); up /= np.linalg.norm(up); rt = np.cross(up, view)
    pts, nrm, col = [], [], []
    for v, f, c in objs:
        n = VM.vertex_normals(v, f); fc = v[f].mean(1); fn = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]); fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)
        pts += [v, fc]; nrm += [n, fn]; col += [np.tile(c, (len(v) + len(fc), 1))]
    P = np.concatenate(pts); N = np.concatenate(nrm); C = np.concatenate(col)
    x = P @ rt; y = P @ up; z = P @ view
    x0, y0 = x.min(), y.min(); W = int((x.max() - x0) / px) + 4; Hh = int((y.max() - y0) / px) + 4
    ix = ((x - x0) / px).astype(int) + 2; iy = Hh - 1 - (((y - y0) / px).astype(int) + 2)
    zb = np.full((Hh, W), np.inf); order = np.argsort(-z)      # far first, nearer overwrite
    img = np.ones((Hh, W, 3))
    L = -view if light is None else np.asarray(light) / np.linalg.norm(light)
    sh = 0.3 + 0.7 * np.abs(N @ L)
    for dx in (0, 1):
        for dy in (0, 1):
            jx = np.clip(ix + dx, 0, W - 1); jy = np.clip(iy + dy, 0, Hh - 1)
            for k in np.array_split(order, 8):
                pass
            # painter's order: write far to near
            img[jy[order], jx[order]] = (C[order] * sh[order, None])
    return img
if __name__ == '__main__':
    d = pickle.load(open(sys.argv[1], 'rb')); lo, shape, h = d['G']; occ = np.load(os.environ.get('OUT_DIR', '.') + '/bone_occ.npy')
    bv, bf = bone_mesh(occ, lo, h)
    objs = [(bv, bf, np.array([0.90, 0.86, 0.76]))]
    rng = np.random.default_rng(3)
    for k, m in d['res'].items():
        if len(m['f']) and not m.get('hidden'): objs.append((m['v'].astype(float), m['f'], np.array([0.75, 0.22, 0.2]) * (0.85 + 0.3 * rng.random())))
    views = {'front': ([-1, 0, 0], [0, 1, 0]), 'back': ([1, 0, 0], [0, 1, 0]), 'left': ([0, 0, 1], [0, 1, 0]), 'right': ([0, 0, -1], [0, 1, 0])}
    for nm in sys.argv[2].split(','):
        img = splat(objs, *views[nm]); plt.imsave(os.environ.get('OUT_DIR', '.') + f'/render_{nm}.png', np.clip(img, 0, 1)); print(nm, img.shape)
