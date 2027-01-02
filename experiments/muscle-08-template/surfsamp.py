import numpy as np
def surface_points(v, f, px=0.0012, seed=0):
    """Area-weighted sample points on triangles (for the point-splat renderer); returns pseudo-mesh (points, faces)
    where each sample is a degenerate 'triangle' carrying its face normal via a tiny right triangle."""
    v = np.asarray(v, float); f = np.asarray(f, np.int64); T = v[f]; n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); A = 0.5 * np.linalg.norm(n, axis=1)
    k = np.maximum(1, np.ceil(A / px ** 2 * 1.5)).astype(int); fi = np.repeat(np.arange(len(f)), k); rng = np.random.default_rng(seed)
    r1 = np.sqrt(rng.random(len(fi))); r2 = rng.random(len(fi)); P = (1 - r1)[:, None] * T[fi, 0] + (r1 * (1 - r2))[:, None] * T[fi, 1] + (r1 * r2)[:, None] * T[fi, 2]
    nn = n[fi] / np.maximum(np.linalg.norm(n[fi], axis=1, keepdims=True), 1e-18)
    a = np.cross(nn, [0.577, 0.577, 0.577]); a /= np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1e-12); b = np.cross(nn, a); e = 1e-5
    V = np.concatenate([P, P + e * a, P + e * b]); m = len(P); F = np.stack([np.arange(m), np.arange(m) + m, np.arange(m) + 2 * m], 1)
    return V, F
