"""Geometric validity checks for MUSCLE-06 parametric bands (Anatomy #8153031026 counterexamples).

1. endpoint correspondence: origin/insertion polylines must run the same way at every checked frame;
   an ambiguous or reversed order is REJECTED, never silently flipped.
2. ruled-sheet degeneracy: width w(s) = |(1-s) dA + s dB| per strip column is minimised analytically over
   s in [0,1] (interior included, not only sampled rows); normal sign consistency checked along the span
   including the analytic minimum.
3. finite triangle area at every checked frame.
4. self / other intersections: edge-triangle intersection between non-adjacent triangles.
5. neighbour separation on polylines by segment-segment distance (not vertex distance), with boundary
   touch reported separately from interior crossing; in face mode missing/empty face sets are UNKNOWN.
"""
import numpy as np

def correspondence(PA, PB, min_cos=0.0):
    """PA, PB: (T, K, 3) world polylines. Returns list of frames where the chord directions disagree."""
    a = PA[:, -1] - PA[:, 0]; b = PB[:, -1] - PB[:, 0]
    c = np.einsum('ti,ti->t', a, b) / (np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1) + 1e-300)
    return [int(t) for t in np.nonzero(c <= min_cos)[0]], float(c.min())

def ruled_min_width(A, B):
    """A, B: (K, 3) polylines at one frame. For each strip j: dA = A[j+1]-A[j], dB = B[j+1]-B[j];
    w(s) = |dA + s (dB - dA)|, exact minimum over [0,1]. Returns (min width, s at min, column)."""
    dA = A[1:] - A[:-1]; dB = B[1:] - B[:-1]; d = dB - dA
    dd = np.einsum('ji,ji->j', d, d)
    s = np.where(dd > 0, np.clip(-np.einsum('ji,ji->j', dA, d) / np.where(dd > 0, dd, 1), 0, 1), 0.0)
    w = np.linalg.norm(dA + s[:, None] * d, axis=1)
    j = int(np.argmin(w)); return float(w[j]), float(s[j]), j

def _min_norm_parallelogram(N0, P, Q):
    """min |N0 + s P + u Q| over s,u in [0,1]: interior stationary point, the four edges, the four corners."""
    def f(s_, u_): return float(np.linalg.norm(N0 + s_ * P + u_ * Q))
    best = min(f(a, b) for a in (0.0, 1.0) for b in (0.0, 1.0))
    G = np.array([[P @ P, P @ Q], [P @ Q, Q @ Q]]); r = -np.array([N0 @ P, N0 @ Q])
    if abs(np.linalg.det(G)) > 1e-30:
        s_, u_ = np.linalg.solve(G, r)
        if 0 <= s_ <= 1 and 0 <= u_ <= 1: best = min(best, f(s_, u_))
    for fixed, var, other in ((0.0, P, Q), (1.0, P, Q), (0.0, Q, P), (1.0, Q, P)):
        base = N0 + fixed * other; vv = var @ var
        if vv > 0:
            x = float(np.clip(-(base @ var) / vv, 0, 1)); best = min(best, float(np.linalg.norm(base + x * var)))
    return best

def normal_consistency(A, B, n_s=None):
    """Normal of the ruled mid-surface over each WHOLE bilinear cell (column j between rungs j and j+1).
    S(s,u) = (1-s)[(1-u)A_j + u A_j+1] + s[(1-u)B_j + u B_j+1];  N = dS/du x dS/ds is affine in (s,u):
    N = N0 + s P + u Q with N0 = dA x e, P = d x e, Q = dA x d  (dA = A_j+1 - A_j, d = dB - dA, e = B_j - A_j).
    flips: corners whose N has non-positive projection on the column reference (N at s=0, u=1/2) — for an affine field
    the minimum projection over the cell is at a corner (Lead #8188115634); min_norm: exact min |N| over the cell,
    interior and edges included, reported separately (a sign change alone does not prove zero area). n_s is unused,
    kept for call compatibility."""
    A = np.asarray(A, float); B = np.asarray(B, float)
    dA = A[1:] - A[:-1]; d = (B[1:] - B[:-1]) - dA; e = B[:-1] - A[:-1]
    N0 = np.cross(dA, e); P = np.cross(d, e); Q = np.cross(dA, d)
    flips, mins, refs = 0, [], []
    for j in range(len(dA)):
        ref = N0[j] + 0.5 * Q[j]; rn = np.linalg.norm(ref)
        ref = ref / rn if rn > 0 else ref
        for s_ in (0.0, 1.0):
            for u_ in (0.0, 1.0):
                if (N0[j] + s_ * P[j] + u_ * Q[j]) @ ref <= 0: flips += 1
        mins.append(_min_norm_parallelogram(N0[j], P[j], Q[j])); refs.append(ref)
    adj = sum(1 for j in range(1, len(refs)) if refs[j] @ refs[j - 1] <= 0)    # neighbouring columns turned over
    return dict(min_norm=float(min(mins)), flips=int(flips), column_flips=int(adj))

def band_validity(PA, PB, frames, min_width_m=5e-4):
    probs = []
    bad, cmin = correspondence(PA[frames], PB[frames])
    if bad: probs.append(f'endpoint order reversed/ambiguous at {len(bad)} frames (min cos {cmin:.3f})')
    for t in frames:
        w, s, j = ruled_min_width(PA[t], PB[t])
        if w < min_width_m: probs.append(f'frame {t}: sheet collapses to {w*1e3:.3f} mm at s={s:.3f}, column {j}')
        nc = normal_consistency(PA[t], PB[t])
        if nc['flips'] or nc['column_flips'] or nc['min_norm'] < 1e-12:
            probs.append(f'frame {t}: normal flips {nc["flips"]} corner / {nc["column_flips"]} column, min |n| {nc["min_norm"]:.2e}')
    return probs

def tri_areas(V, F):
    return 0.5 * np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1)

def _edge_tri_hits(V1, E, V2, F, eps=1e-12):
    """Möller-Trumbore for all edges E (in V1) against all triangles F (in V2). Returns bool (nE, nF)."""
    O = V1[E[:, 0]]; D = V1[E[:, 1]] - O
    v0, v1, v2 = V2[F[:, 0]], V2[F[:, 1]], V2[F[:, 2]]
    e1, e2 = v1 - v0, v2 - v0
    p = np.cross(D[:, None], e2[None]); det = np.einsum('efi,fi->ef', p, e1)
    ok = np.abs(det) > eps; inv = np.where(ok, 1 / np.where(ok, det, 1), 0)
    tv = O[:, None] - v0[None]
    u = np.einsum('efi,efi->ef', tv, p) * inv
    q = np.cross(tv, e1[None]); v = np.einsum('ei,efi->ef', D, q) * inv
    t = np.einsum('fi,efi->ef', e2, q) * inv
    return ok & (u > eps) & (v > eps) & (u + v < 1 - eps) & (t > eps) & (t < 1 - eps)

def _edges(F):
    e = np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), axis=1)
    return np.unique(e, axis=0)

def self_intersections(V, F):
    E = _edges(F); hits = _edge_tri_hits(V, E, V, F)
    shared = (E[:, None, 0:1] == F[None]).any(-1) | (E[:, None, 1:2] == F[None]).any(-1)
    return int((hits & ~shared).sum())

def mutual_intersections(V1, F1, V2, F2):
    return int(_edge_tri_hits(V1, _edges(F1), V2, F2).sum() + _edge_tri_hits(V2, _edges(F2), V1, F1).sum())

def seg_seg(p0, p1, q0, q1):
    """Closest distance between segments, with parameters (s, t) in [0,1]."""
    u, v, w = p1 - p0, q1 - q0, p0 - q0
    a, b, c, d, e = u @ u, u @ v, v @ v, u @ w, v @ w
    D = a * c - b * b; cands = []
    if D > 1e-30:
        s_ = (b * e - c * d) / D; t_ = (a * e - b * d) / D
        if 0 <= s_ <= 1 and 0 <= t_ <= 1: cands.append((s_, t_))
    for s_ in (0.0, 1.0):
        t_ = np.clip((b * s_ + e) / c, 0, 1) if c > 0 else 0.0; cands.append((s_, t_))
    for t_ in (0.0, 1.0):
        s_ = np.clip((b * t_ - d) / a, 0, 1) if a > 0 else 0.0; cands.append((s_, t_))
    best = min(cands, key=lambda st: np.linalg.norm((p0 + st[0] * u) - (q0 + st[1] * v)))
    return float(np.linalg.norm((p0 + best[0] * u) - (q0 + best[1] * v))), best

def polyline_separation(P, Q, tol=1e-9):
    """Returns (distance, kind) with kind in {'separate', 'boundary_touch', 'interior_cross'}."""
    best = (np.inf, None, None)
    for i in range(len(P) - 1):
        for j in range(len(Q) - 1):
            d, (s, t) = seg_seg(P[i], P[i + 1], Q[j], Q[j + 1])
            if d < best[0]: best = (d, (i, s), (j, t))
    d, (i, s), (j, t) = best
    if d > tol: return d, 'separate'
    # touching: overlap if an interior point of either polyline lies on the other (collinear overlap included)
    def interior_on(Pa, Qb):
        for k in range(len(Pa) - 1):
            for x in (0.25, 0.5, 0.75):
                m = Pa[k] + x * (Pa[k + 1] - Pa[k])
                if min(seg_seg(m, m, Qb[l], Qb[l + 1])[0] for l in range(len(Qb) - 1)) <= tol: return True
        return False
    if interior_on(P, Q) or interior_on(Q, P): return d, 'interior_cross'
    at_end = lambda k, x, n: (k == 0 and x <= tol) or (k == n - 2 and x >= 1 - tol)
    return d, ('boundary_touch' if at_end(i, s, len(P)) or at_end(j, t, len(Q)) else 'interior_cross')


def fan_validity(S, frames, rel_mag=1e-2):
    """S: (T, R, U, 3) fan rows (origin->insertion). A fan converges, so neighbouring rows may nearly meet at
    the insertion: instead of per-pair width we test (a) folding: no normal reversal between adjacent cells
    wherever |n| is not degenerate (> rel_mag x median), and (b) rows r and r+1 never cross in
    their interior (segment test along the row direction, excluding the shared insertion end)."""
    probs = []
    for t in frames:
        st = S[t]; du = np.gradient(st, axis=1); dr = np.gradient(st, axis=0)
        n = np.cross(du, dr); mag = np.linalg.norm(n, axis=-1)
        ok = mag > rel_mag * np.median(mag)
        # local test: a fold reverses the normal between adjacent cells (curved sheets that wrap a surface are
        # allowed to turn their normal gradually, so no comparison with a global mean normal)
        f1 = (np.einsum('rui,rui->ru', n[1:], n[:-1]) <= 0) & ok[1:] & ok[:-1]
        f2 = (np.einsum('rui,rui->ru', n[:, 1:], n[:, :-1]) <= 0) & ok[:, 1:] & ok[:, :-1]
        flips = int(f1.sum() + f2.sum())
        if flips: probs.append(f'frame {t}: fan folds ({flips} normals flipped)')
        for r in range(st.shape[0] - 1):
            P, Q = st[r, :-1], st[r + 1, :-1]                     # drop insertion end
            d, kind = polyline_separation(P, Q)
            if kind == 'interior_cross': probs.append(f'frame {t}: rows {r}/{r+1} cross'); break
    return probs
