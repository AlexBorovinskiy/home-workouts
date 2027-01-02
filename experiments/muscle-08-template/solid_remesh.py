"""Closed template mesh -> solid voxels by z-scanline parity (exact crossings of column centres with triangles),
minus donor bone occupancy, -> marching cubes. Used for sheets that interleave with bone (intercostals)."""
import numpy as np, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'muscle-07')); import vol_muscles as VM
from scipy import ndimage as ndi
from skimage.measure import marching_cubes


def solid_voxels(v, f, h, pad=3):
    lo = v.min(0) - pad * h; shp = np.ceil((v.max(0) + pad * h - lo) / h).astype(int) + 1; T = v[f]
    cols = {}
    for t in T:
        a, b, c = t; x0, y0 = np.floor((np.minimum(np.minimum(a, b), c)[:2] - lo[:2]) / h).astype(int); x1, y1 = np.ceil((np.maximum(np.maximum(a, b), c)[:2] - lo[:2]) / h).astype(int)
        if x1 < x0 or y1 < y0: continue
        X, Y = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1), indexing='ij'); P = lo[:2] + np.stack([X.ravel(), Y.ravel()], 1) * h
        d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(d) < 1e-18: continue
        l1 = ((b[1] - c[1]) * (P[:, 0] - c[0]) + (c[0] - b[0]) * (P[:, 1] - c[1])) / d; l2 = ((c[1] - a[1]) * (P[:, 0] - c[0]) + (a[0] - c[0]) * (P[:, 1] - c[1])) / d; l3 = 1 - l1 - l2
        ins = (l1 >= 0) & (l2 >= 0) & (l3 > 0) | (l1 > 0) & (l2 > 0) & (l3 >= 0)   # half-open rule against double counting on edges
        for i, j, z in zip(X.ravel()[ins], Y.ravel()[ins], (l1 * a[2] + l2 * b[2] + l3 * c[2])[ins]): cols.setdefault((i, j), []).append(z)
    M = np.zeros(shp, bool); zc = lo[2] + np.arange(shp[2]) * h
    for (i, j), zs in cols.items():
        zs = np.sort(zs)
        for k in range(0, len(zs) - 1, 2): M[i, j, (zc >= zs[k]) & (zc < zs[k + 1])] = True
    return M, lo


def remesh_minus_bone(v, f, occ, G, h=0.001, sigma=0.8, smooth=10):
    M, lo = solid_voxels(np.asarray(v, float), np.asarray(f, np.int64), h); shp = M.shape
    gi = np.stack(np.meshgrid(*[np.arange(n) for n in shp], indexing='ij'), -1).reshape(-1, 3); W = lo + gi * h
    J = np.round((W - G.lo) / G.h).astype(int); ok = np.all((J >= 0) & (J < np.array(G.shape)), 1); bone = np.zeros(len(gi), bool); bone[ok] = occ[tuple(J[ok].T)]; bone = bone.reshape(shp)
    M0 = int(M.sum()); M &= ~bone; lab, n = ndi.label(M); sz = np.bincount(lab.ravel()); keep = np.zeros(n + 1, bool); keep[1:] = sz[1:] >= 20; M = keep[lab]
    fld = ndi.gaussian_filter(np.pad(M.astype(np.float32), 2), sigma); fld[2:-2, 2:-2, 2:-2][bone] = 0.0
    vv, ff, _, _ = marching_cubes(fld, 0.5); vv = lo + (vv - 2) * h; vv = VM.taubin(vv, ff, smooth); vv, ff, cr = VM.clean_mesh(vv, ff)
    return vv, ff, dict(solid_vox=M0, after_bone=int(M.sum()), vol_cm3=round(M.sum() * h ** 3 * 1e6, 2))
