import numpy as np
def subdivide(v, f, max_edge=0.002, levels=6):
    v = np.asarray(v, float); f = np.asarray(f, np.int64)
    for _ in range(levels):
        L = np.linalg.norm(v[f] - v[np.roll(f, 1, 1)], axis=2).max()
        if L <= max_edge: break
        E = np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), 1); u, inv = np.unique(E, axis=0, return_inverse=True)
        m = len(v) + inv.reshape(3, -1).T; v = np.concatenate([v, 0.5 * (v[u[:, 0]] + v[u[:, 1]])])
        a, b, c = f.T; ab, bc, ca = m.T
        f = np.concatenate([np.stack([a, ab, ca], 1), np.stack([ab, b, bc], 1), np.stack([ca, bc, c], 1), np.stack([ab, bc, ca], 1)])
    return v, f
