"""Fold-free bone clearance: instead of moving penetrating vertices individually (which folds the surface: pec
78 -> 1797 self-crossings), build a SMOOTH displacement field by normalized Gaussian convolution of the required
per-vertex push (voxel bone SDF, to `margin`) on a 3 mm grid, apply it to all vertices, repeat. Each round is
scaled down until det(I + grad D) >= jmin_req on the grid (orientation preserving), so no new folds are created;
what cannot be cleared that way stays inside and is reported. A round whose field does not pass the check after 8
halvings is NOT applied (fail-closed, hist gets -1). Note: det > 0 at grid nodes (central differences) does not prove
injectivity of the trilinear interpolant inside cells nor absence of surface self-intersections: those are checked
separately on the mesh (topology_gate T5)."""
import numpy as np, sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'muscle-07')); import vol_muscles as VM
from scipy import ndimage as ndi
from scipy.interpolate import RegularGridInterpolator


def push_field(v, occ, G, margin=0.0005, h=0.003, sig=1.8, it=10, c0=0.25, jmin_req=0.5):
    v = np.asarray(v, float).copy(); I = G.idx(v); lo = np.maximum(I.min(0) - 8, 0); hi = np.minimum(I.max(0) + 9, G.shape); d, g = VM.sdf_local(occ, G, lo, hi)
    hist = []
    for _ in range(it):
        ph = VM.sample(d, G, lo, v); bad = ph < margin; hist.append(int(bad.sum()))
        if not bad.any(): break
        gr = VM.sample(g, G, lo, v[bad]); gn = gr / np.maximum(np.linalg.norm(gr, axis=1, keepdims=True), 1e-9); need = (margin - ph[bad])[:, None] * gn
        a = v.min(0) - 4 * h; shp = np.ceil((v.max(0) + 4 * h - a) / h).astype(int) + 1; J = np.round((v[bad] - a) / h).astype(int)
        num = np.zeros(tuple(shp) + (3,)); den = np.zeros(tuple(shp)); mx = np.zeros(tuple(shp))
        for c in range(3): np.add.at(num[..., c], tuple(J.T), need[:, c])
        np.add.at(den, tuple(J.T), 1.0)
        nd = ndi.gaussian_filter(den, sig); D = np.stack([ndi.gaussian_filter(num[..., c], sig) for c in range(3)], -1) / np.maximum(nd, 1e-12)[..., None]
        D *= np.minimum(1.0, nd / c0)[..., None] * 1.15
        ok = False
        for _h in range(9):   # each round must be orientation preserving: det(I + grad D) >= jmin_req on the grid, else halve
            Jm = np.stack([np.stack(np.gradient(D[..., c], h), -1) for c in range(3)], -2) + np.eye(3); dj = np.linalg.det(Jm)
            if np.all(np.isfinite(dj)) and dj.min() >= jmin_req: ok = True; break
            D *= 0.5
        if not ok: push_field.failed_rounds = getattr(push_field, 'failed_rounds', 0) + 1; hist.append(-1); break   # fail-closed: never apply an unchecked field
        axes = [a[c] + h * np.arange(shp[c]) for c in range(3)]; v += np.stack([RegularGridInterpolator(axes, D[..., c])(v) for c in range(3)], 1)
    ph = VM.sample(d, G, lo, v); hist.append(int((ph < margin).sum())); return v, hist
