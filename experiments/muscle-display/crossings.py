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
