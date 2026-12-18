"""Strict surface crossings between two triangle meshes (edge/triangle Moller-Trumbore, both directions), for MUSCLE-04 display
contact checks. Faces touching the fixed common rim ring or caps are excluded (they meet by construction). Counts face pairs whose
edges properly pierce the other triangle's interior (barycentric and segment margin EPS); shared seams and coplanar touch ignored."""
import numpy as np
EPS = 1e-6

def _seg_tri(P0, P1, A, B, C):
    d = P1 - P0; e1 = B - A; e2 = C - A; h = np.cross(d, e2); a = (e1 * h).sum(-1)
    ok = np.abs(a) > 1e-18; f = np.where(ok, 1 / np.where(ok, a, 1), 0); s = P0 - A
    u = f * (s * h).sum(-1); q = np.cross(s, e1); v = f * (d * q).sum(-1); t = f * (e2 * q).sum(-1)
    return ok & (u > EPS) & (v > EPS) & (u + v < 1 - EPS) & (t > EPS) & (t < 1 - EPS)

def crossings(VA, FA, maskA, VB, FB, maskB):
    """maskA/maskB: boolean per face, True = include. Returns set of (faceA, faceB) properly crossing."""
    fa, fb = np.where(maskA)[0], np.where(maskB)[0]
    TA, TB = VA[FA[fa]], VB[FB[fb]]
    loA, hiA, loB, hiB = TA.min(1), TA.max(1), TB.min(1), TB.max(1)
    out = set()
    for s in range(0, len(fa), 256):
        ov = np.all((loA[s:s + 256, None] <= hiB[None]) & (hiA[s:s + 256, None] >= loB[None]), axis=2)
        ia, ib = np.nonzero(ov)
        if not len(ia): continue
        ta, tb = TA[s:s + 256][ia], TB[ib]; hit = np.zeros(len(ia), bool)
        for k in range(3):
            hit |= _seg_tri(ta[:, k], ta[:, (k + 1) % 3], tb[:, 0], tb[:, 1], tb[:, 2])
            hit |= _seg_tri(tb[:, k], tb[:, (k + 1) % 3], ta[:, 0], ta[:, 1], ta[:, 2])
        out |= set(zip(fa[s:s + 256][ia[hit]].tolist(), fb[ib[hit]].tolist()))
    return out

def _tri_tri(A, B):
    """Vectorised Moller (1997) interval test for non-coplanar triangle pairs A[k,3,3], B[k,3,3]; True = the closed triangles intersect
    along a segment of positive length (edge-aligned crossings included). Coplanar pairs return False (reported separately)."""
    def plane(T):
        n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); return n, -(n * T[:, 0]).sum(-1)
    nB, dB = plane(B); sa = (A * nB[:, None]).sum(-1) + dB[:, None]
    nA, dA = plane(A); sb = (B * nA[:, None]).sum(-1) + dA[:, None]
    sc = lambda n: np.linalg.norm(n, axis=-1)[:, None] * 1e-12
    sa = np.where(np.abs(sa) < sc(nB) * np.abs(A).max((1, 2))[:, None], 0, sa); sb = np.where(np.abs(sb) < sc(nA) * np.abs(B).max((1, 2))[:, None], 0, sb)
    straddle = ~((sa > 0).all(1) | (sa < 0).all(1) | (sb > 0).all(1) | (sb < 0).all(1))
    copl = (sa == 0).all(1) | (sb == 0).all(1)
    D = np.cross(nA, nB)
    def interval(T, s):
        p = (T * D[:, None]).sum(-1); lo = np.full(len(T), np.inf); hi = np.full(len(T), -np.inf)
        for i in range(3):
            j = (i + 1) % 3; si, sj = s[:, i], s[:, j]
            on = si == 0; lo = np.where(on, np.minimum(lo, p[:, i]), lo); hi = np.where(on, np.maximum(hi, p[:, i]), hi)
            cr = (si * sj) < 0; t = np.where(cr, si / np.where(cr, si - sj, 1), 0); x = p[:, i] + t * (p[:, j] - p[:, i])
            lo = np.where(cr, np.minimum(lo, x), lo); hi = np.where(cr, np.maximum(hi, x), hi)
        return lo, hi
    la, ha = interval(A, sa); lb, hb = interval(B, sb)
    tol = 1e-12 * np.linalg.norm(D, axis=-1)
    return straddle & ~copl & (np.minimum(ha, hb) - np.maximum(la, lb) > tol)

def self_intersections(V, F, mask=None):
    """Pairs of non-adjacent faces (no shared vertex) of one mesh that intersect (Moller interval test)."""
    f = np.arange(len(F)) if mask is None else np.where(mask)[0]; T = V[F[f]]; lo, hi = T.min(1), T.max(1); out = []
    for s in range(0, len(f), 512):
        ov = np.all((lo[s:s + 512, None] <= hi[None]) & (hi[s:s + 512, None] >= lo[None]), axis=2)
        ia, ib = np.nonzero(ov); keep = f[s:s + 512][ia] < f[ib]; ia, ib = ia[keep], ib[keep]
        if not len(ia): continue
        Fa, Fb = F[f[s:s + 512][ia]], F[f[ib]]
        share = (Fa[:, :, None] == Fb[:, None, :]).any((1, 2)); ia, ib = ia[~share], ib[~share]
        if not len(ia): continue
        hit = _tri_tri(T[s:s + 512][ia], T[ib]); out += list(zip(f[s:s + 512][ia[hit]].tolist(), f[ib[hit]].tolist()))
    return out

def pair_intersections(VA, FA, maskA, VB, FB, maskB):
    """Face pairs of two meshes that intersect (Moller interval test, edge-aligned included)."""
    fa, fb = np.where(maskA)[0], np.where(maskB)[0]; TA, TB = VA[FA[fa]], VB[FB[fb]]
    loA, hiA, loB, hiB = TA.min(1), TA.max(1), TB.min(1), TB.max(1); out = []
    for s in range(0, len(fa), 512):
        ov = np.all((loA[s:s + 512, None] <= hiB[None]) & (hiA[s:s + 512, None] >= loB[None]), axis=2); ia, ib = np.nonzero(ov)
        if not len(ia): continue
        hit = _tri_tri(TA[s:s + 512][ia], TB[ib]); out += list(zip(fa[s:s + 512][ia[hit]].tolist(), fb[ib[hit]].tolist()))
    return out
