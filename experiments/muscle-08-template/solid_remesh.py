"""Closed template mesh -> solid voxels by z-scanline parity (exact crossings of column centres with triangles),
minus donor bone occupancy, -> marching cubes. Used for sheets that interleave with bone (intercostals)."""
import numpy as np, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'muscle-07')); import vol_muscles as VM
from scipy import ndimage as ndi
from skimage.measure import marching_cubes


def _edge_fn(P, q, x, y):
    """Edge function of the directed edge P->q at points (x, y), computed in a CANONICAL vertex order (lexicographic)
    and negated for the reverse direction, so the two triangles sharing an edge get bitwise-opposite values."""
    swap = (P[0], P[1]) > (q[0], q[1]); A, Bq = (q, P) if swap else (P, q)
    e = (Bq[0] - A[0]) * (y - A[1]) - (Bq[1] - A[1]) * (x - A[0]); return -e if swap else e


def _owns(P, q):
    """Top-left ownership of boundary points for an edge of a CCW (winding-normalized) triangle: the two triangles
    that share an edge with consistent projected orientation traverse it in opposite directions -> exactly one owns."""
    dx, dy = q[0] - P[0], q[1] - P[1]; return dy > 0 or (dy == 0 and dx < 0)


def solid_voxels(v, f, h, pad=3):
    """Solid occupancy of a closed oriented mesh by z-column parity (QA #8305600678 / Nord #8304753418):
    triangles are winding-normalized in projection (CCW), a column centre is inside a triangle if every edge function
    is > 0, or == 0 on an edge the triangle owns by the top-left rule (complementary half-open ownership on shared edges
    and vertices). Edge functions are evaluated in canonical vertex order (bitwise-consistent signs on shared edges).
    Vertical triangles (zero projected area) contribute no events. Columns with an ODD number of events, or with two
    events at identical z that do not cancel, are UNKNOWN (fail-closed): returned in `unknown`, never filled."""
    v = np.asarray(v, float); f = np.asarray(f, np.int64); lo = v.min(0) - pad * h; shp = np.ceil((v.max(0) + pad * h - lo) / h).astype(int) + 1
    cols = {}
    for t in v[f]:
        a, b, c = t; area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        if area == 0: continue
        if area < 0: b, c = c, b; area = -area
        x0, y0 = np.floor((np.minimum(np.minimum(a, b), c)[:2] - lo[:2]) / h).astype(int); x1, y1 = np.ceil((np.maximum(np.maximum(a, b), c)[:2] - lo[:2]) / h).astype(int)
        X, Y = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1), indexing='ij'); X = X.ravel(); Y = Y.ravel(); px = lo[0] + X * h; py = lo[1] + Y * h
        ins = np.ones(len(X), bool)
        for P, q in ((a, b), (b, c), (c, a)):
            e = _edge_fn(P, q, px, py); ins &= (e > 0) | ((e == 0) & _owns(P, q))
        if not ins.any(): continue
        wa = _edge_fn(b, c, px[ins], py[ins]) / area; wb = _edge_fn(c, a, px[ins], py[ins]) / area; z = wa * a[2] + wb * b[2] + (1 - wa - wb) * c[2]
        for i, j, zz in zip(X[ins], Y[ins], z): cols.setdefault((int(i), int(j)), []).append(zz)
    M = np.zeros(shp, bool); U = np.zeros(shp[:2], bool); zc = lo[2] + np.arange(shp[2]) * h; n_unknown = 0
    for (i, j), zs in cols.items():
        if not (0 <= i < shp[0] and 0 <= j < shp[1]): continue
        zs = np.sort(zs)
        if len(zs) % 2: U[i, j] = True; n_unknown += 1; continue
        for k in range(0, len(zs) - 1, 2): M[i, j, (zc >= zs[k]) & (zc < zs[k + 1])] = True
    solid_voxels.last_unknown_columns = U; solid_voxels.last_n_unknown = n_unknown
    return M, lo


def remesh_minus_bone(v, f, occ, G, h=0.001, sigma=1.1, smooth=0):
    """Smoothness comes from the Gaussian field (sigma, voxels), not from mesh smoothing: the marching-cubes
    iso-surface of a field is embedded, Taubin on thin sheets created self-crossings (v6.4 intercostals)."""
    smooth = int(__import__('os').environ.get('RM_SMOOTH', smooth))
    M, lo = solid_voxels(np.asarray(v, float), np.asarray(f, np.int64), h); shp = M.shape; nunk = solid_voxels.last_n_unknown
    gi = np.stack(np.meshgrid(*[np.arange(n) for n in shp], indexing='ij'), -1).reshape(-1, 3); W = lo + gi * h
    J = np.round((W - G.lo) / G.h).astype(int); ok = np.all((J >= 0) & (J < np.array(G.shape)), 1); bone = np.zeros(len(gi), bool); bone[ok] = occ[tuple(J[ok].T)]; bone = bone.reshape(shp)
    M0 = int(M.sum()); M &= ~bone; lab, n = ndi.label(M); sz = np.bincount(lab.ravel()); keep = np.zeros(n + 1, bool); keep[1:] = sz[1:] >= 20; M = keep[lab]
    fld = ndi.gaussian_filter(np.pad(M.astype(np.float32), 2), sigma); fld[2:-2, 2:-2, 2:-2][bone] = 0.0
    vv, ff, _, _ = marching_cubes(fld, 0.5); vv = lo + (vv - 2) * h; vv = VM.taubin(vv, ff, smooth) if smooth else vv; vv, ff, cr = VM.clean_mesh(vv, ff, orient='global')
    return vv, ff, dict(solid_vox=M0, after_bone=int(M.sum()), vol_cm3=round(M.sum() * h ** 3 * 1e6, 2), unknown_columns=int(nunk),
                        status='UNKNOWN' if nunk else 'OK')
