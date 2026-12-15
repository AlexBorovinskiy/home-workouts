"""Triangle crossing primitives copied verbatim from tri_crossing.py (importable without running its main)."""
import numpy as np
from scipy.spatial import cKDTree
MARGIN = 0.0005
def seg_tri(P0, P1, T, eps=1e-24):   # eps on det (m^3); 1e-24 ~ exact zero for mm-scale triangles, so near-parallel edges are evaluated, not skipped   # vectorised: segments P0->P1 (m,3) vs triangles T (m,3,3); True if they intersect
    d = P1 - P0; e1 = T[:, 1] - T[:, 0]; e2 = T[:, 2] - T[:, 0]; h = np.cross(d, e2); a = (e1 * h).sum(1)
    ok = np.abs(a) > eps; f = np.where(ok, 1 / np.where(ok, a, 1), 0); s = P0 - T[:, 0]; u = f * (s * h).sum(1); q = np.cross(s, e1)
    v = f * (d * q).sum(1); t = f * (e2 * q).sum(1)
    return ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t >= 0) & (t <= 1), ~ok
def crossing(TA, TB):
    cA, cB = TA.mean(1), TB.mean(1); rA = np.linalg.norm(TA - cA[:, None], axis=2).max(); rB = np.linalg.norm(TB - cB[:, None], axis=2).max()
    tB = cKDTree(cB); near = tB.query_ball_point(cA, rA + rB + MARGIN)
    ia = np.repeat(np.arange(len(cA)), [len(x) for x in near]); ib = np.concatenate([np.array(x, int) for x in near]) if len(ia) else np.zeros(0, int)
    if len(ia) == 0: return 0, 0, [], 0
    X, Y = TA[ia], TB[ib]; hit = np.zeros(len(ia), bool); cop = np.zeros(len(ia), bool)
    for (P, Q) in ((X, Y), (Y, X)):
        for k in range(3):
            h, c = seg_tri(P[:, k], P[:, (k + 1) % 3], Q); hit |= h; cop |= c
    return int(hit.sum()), int(len(ia)), [[int(a), int(b)] for a, b in zip(ia[hit], ib[hit])][:50], int(cop.sum())   # cop: pairs with at least one edge parallel to the other plane (|det|<=eps); reported, not counted as crossings
