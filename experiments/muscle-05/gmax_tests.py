"""Differentiating tests for GMax (#8155035123 p.5, Lead #8156497810, Anatomy #8156445288, Trainer #8157698474).
Tool only: Lead/Nord run it privately on C85 with Anatomy-defined masks; only aggregates are published.

(a) origin continuity: for each ordered origin segment (bone or soft), the distance from points along the segment
    polyline (bone-local, transported by its bone) to the GMax surface, per frame; runs of points beyond a tolerance
    are reported with position (arc-length fraction) and extent. Soft segments (fascia, ligaments) without their own
    surface are UNKNOWN and never count as gaps (Lead, Anatomy). Proximity is not attachment.
(b) local normal-ray coverage: for each GMed face, cast a ray along its outward normal; record the first GMax hit
    and distance. Aggregated per local region bin along a supplied bone-local axis (no global normative fraction).
Geometry is in metres; tolerances are inputs (Anatomy sets them), several can be passed at once.
"""
import numpy as np
import hashlib

def point_tri_dist(P, A, B, C):
    """Exact distances from points P (n,3) to triangles (m,3 each) -> (n,) minimum. Ericson's closest-point method."""
    P = P[:, None]; A, B, C = A[None], B[None], C[None]
    ab, ac, ap = B - A, C - A, P - A
    d1, d2 = (ab * ap).sum(-1), (ac * ap).sum(-1)
    bp = P - B; d3, d4 = (ab * bp).sum(-1), (ac * bp).sum(-1)
    cp = P - C; d5, d6 = (ab * cp).sum(-1), (ac * cp).sum(-1)
    va = d3 * d6 - d5 * d4; vb = d5 * d2 - d1 * d6; vc = d1 * d4 - d3 * d2
    den = np.where(np.abs(va + vb + vc) > 1e-300, va + vb + vc, 1e-300)
    v, w = vb / den, vc / den
    Q = A + ab * v[..., None] + ac * w[..., None]                       # interior
    def seg(X, Y):
        d = Y - X; t = np.clip(((P - X) * d).sum(-1) / np.maximum((d * d).sum(-1), 1e-300), 0, 1)
        return X + d * t[..., None]
    cand = np.stack([Q, seg(A, B), seg(B, C), seg(C, A)], 0)
    inside = (va >= 0) & (vb >= 0) & (vc >= 0)
    dist = np.linalg.norm(cand - P[None], axis=-1)
    best = np.where(inside, dist[0], np.minimum(np.minimum(dist[1], dist[2]), dist[3]))
    return best.min(1)

def resample(poly, n):
    poly = np.asarray(poly, float); L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(poly, axis=0), axis=1))]
    s = np.linspace(0, L[-1], n)
    return np.stack([np.interp(s, L, poly[:, k]) for k in range(3)], 1), s / max(L[-1], 1e-300)

def runs(mask):
    out, i = [], 0
    while i < len(mask):
        if mask[i]:
            j = i
            while j + 1 < len(mask) and mask[j + 1]: j += 1
            out.append((i, j)); i = j + 1
        else: i += 1
    return out

def origin_continuity(binding, segments, gmax_verts, gmax_faces, frames, tolerances_m, n_per_seg=50):
    """segments: [dict(name, kind='bone'|'soft', bone=slot name, polyline=(K,3) bone-local)] in anatomical order.
    gmax_verts: (T, V, 3) world. Returns per frame and segment: distance profile summary and gap runs per tolerance."""
    F = np.asarray(gmax_faces); rep = {}
    for t in frames:
        A, B, C = gmax_verts[t][F[:, 0]], gmax_verts[t][F[:, 1]], gmax_verts[t][F[:, 2]]
        rep[t] = []
        for sg in segments:
            if sg['kind'] != 'bone':
                rep[t].append(dict(name=sg['name'], status='UNKNOWN (no own surface)')); continue
            P, u = resample(sg['polyline'], n_per_seg)
            M = binding.M[t, binding._slot(sg['bone'])]
            W = P @ M[:3, :3].T + M[:3, 3]
            d = point_tri_dist(W, A, B, C)
            g = {}
            for tol in tolerances_m:
                rr = runs(d > tol)
                g[tol] = dict(gap_fraction=float((d > tol).mean()), n_gaps=len(rr),
                              gaps=[dict(start=float(u[a]), end=float(u[b]), extent=float(u[b] - u[a])) for a, b in rr])
            rep[t].append(dict(name=sg['name'], status='measured', d_min=float(d.min()), d_median=float(np.median(d)), d_max=float(d.max()), by_tolerance=g))
    return rep

def _ray_first_hit(O, D, A, B, C, eps=1e-12):
    e1, e2 = B - A, C - A
    p = np.cross(D[:, None], e2[None]); det = (p * e1[None]).sum(-1)
    ok = np.abs(det) > eps; inv = np.where(ok, 1 / np.where(ok, det, 1), 0)
    tv = O[:, None] - A[None]; u = (tv * p).sum(-1) * inv
    q = np.cross(tv, e1[None]); v = (D[:, None] * q).sum(-1) * inv; tt = (e2[None] * q).sum(-1) * inv
    hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (tt > eps)
    tt = np.where(hit, tt, np.inf); return tt.min(1)

def reference_groups(gmed_verts, gmed_faces, axis_world, n_bins=3):
    """Fixed face groups from ONE reference pose/version (Lead #8160215797: per-pose equal ranges move part of the
    faces between bands across poses and versions). Returns (groups (F,), edges); pass groups= to normal_coverage
    for every other pose/version with the SAME face topology.
    Also returns faces_sha (SHA-256 of the int64 LE face array): pass it as ref_faces_sha so that a reordered or
    renumbered face array with the same face count is REJECTED (Nord #8162024217). Equal index arrays do not prove
    that the vertices are the same anatomical points; that continuity must be checked separately."""
    Fm = np.asarray(gmed_faces); cen = (gmed_verts[Fm[:, 0]] + gmed_verts[Fm[:, 1]] + gmed_verts[Fm[:, 2]]) / 3
    ax = np.asarray(axis_world, float); ax /= np.linalg.norm(ax); x = cen @ ax
    edges = np.linspace(x.min(), x.max(), n_bins + 1)
    return np.clip(np.searchsorted(edges, x, 'right') - 1, 0, n_bins - 1), [float(e) for e in edges], faces_sha(Fm)

def faces_sha(faces):
    return hashlib.sha256(np.ascontiguousarray(np.asarray(faces, dtype='<i8')).tobytes()).hexdigest()

def normal_coverage(gmed_verts, gmed_faces, gmax_verts, gmax_faces, axis_world=None, n_bins=3, max_dist_m=None, chunk=256,
                    groups=None, weights=None, ref_faces_sha=None):
    """Per GMed face: outward normal ray, first GMax hit distance (inf = none). Bins faces by their centroid
    projection on axis_world (e.g. the pelvis-local anterior->posterior axis at this frame) into n_bins equal bins.
    Returns per-bin area fraction covered (optionally within max_dist_m) and the bin edges; no global verdict."""
    Fm, Fx = np.asarray(gmed_faces), np.asarray(gmax_faces)
    a, b, c = gmed_verts[Fm[:, 0]], gmed_verts[Fm[:, 1]], gmed_verts[Fm[:, 2]]
    n = np.cross(b - a, c - a); area = 0.5 * np.linalg.norm(n, axis=1); n = n / np.maximum(2 * area[:, None], 1e-300)
    cen = (a + b + c) / 3
    A, B, C = gmax_verts[Fx[:, 0]], gmax_verts[Fx[:, 1]], gmax_verts[Fx[:, 2]]
    dist = np.concatenate([_ray_first_hit(cen[i:i + chunk] + 1e-9 * n[i:i + chunk], n[i:i + chunk], A, B, C) for i in range(0, len(cen), chunk)])
    cov = np.isfinite(dist) if max_dist_m is None else dist <= max_dist_m
    if groups is not None:                                            # fixed membership from a reference pose
        k = np.asarray(groups); n_bins = int(k.max()) + 1; edges = None
        if len(k) != len(Fm): raise ValueError('groups must have one entry per GMed face (same topology as the reference)')
        if ref_faces_sha is None: raise ValueError('fixed groups need ref_faces_sha from reference_groups (face order identity)')
        if faces_sha(Fm) != ref_faces_sha: raise ValueError('GMed face array differs from the reference (reordered/renumbered): fixed groups refused')
    else:
        ax = np.asarray(axis_world, float); ax /= np.linalg.norm(ax); x = cen @ ax
        edges = np.linspace(x.min(), x.max(), n_bins + 1); k = np.clip(np.searchsorted(edges, x, 'right') - 1, 0, n_bins - 1)
        edges = [float(e) for e in edges]
    w = area if weights is None else np.asarray(weights, float)      # weights: e.g. reference-pose areas (fixed weights)
    bins = [dict(bin=i, area=float(w[k == i].sum()), covered_fraction=float(w[(k == i) & cov].sum() / max(w[k == i].sum(), 1e-300))) for i in range(n_bins)]
    return dict(bins=bins, edges=edges, faces_hit=int(cov.sum()), faces=int(len(cov)), fixed_groups=groups is not None, fixed_weights=weights is not None)
