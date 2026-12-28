"""Synthetic test tracks for MUSCLE-06 generators (tests only, no donor data)."""
import numpy as np
import adapter_iface as A
import slots_group1 as G

def rot(axis, a):
    x = np.asarray(axis, float); x /= np.linalg.norm(x)
    K = np.array([[0, -x[2], x[1]], [x[2], 0, -x[0]], [-x[1], x[0], 0]])
    return np.eye(3) + np.sin(a) * K + (1 - np.cos(a)) * K @ K

def articulated_track(centre, seed=9, rel_deg=3.0, flex_deg=30.0, drop_m=0.2):
    """Common trunk motion (flexion about +Z, descent) composed with a small per-bone rotation about the bone's
    own centre (<= rel_deg). centre(name) -> (3,) world centre at k0 for named slots; others at origin."""
    rng = np.random.default_rng(seed); Tn, N = A.T_SAMPLES, A.N_SLOTS
    tr = np.zeros((Tn, N, 4, 4)); tr[..., 3, 3] = 1
    inv = {i: k for k, i in G.SLOTS.items()}
    axes = rng.normal(size=(N, 3)); phase = rng.uniform(0, np.pi, N)
    C = np.array([centre(inv[j]) if j in inv else np.zeros(3) for j in range(N)], float)
    for t in range(Tn):
        ph = np.sin(np.pi * t / (Tn - 1))
        Rg = rot([0, 0, 1], np.radians(flex_deg) * ph); pg = np.array([0, -drop_m * ph, 0])
        for j in range(N):
            Rj = rot(axes[j], np.radians(rel_deg) * np.sin(np.pi * t / (Tn - 1) + phase[j]) * ph)
            tr[t, j, :3, :3] = Rg @ Rj; tr[t, j, :3, 3] = Rg @ (C[j] - Rj @ C[j]) + pg
    return tr

def named_binding(track):
    names = [f's{i:03d}' for i in range(A.N_SLOTS)]
    for k, i in G.SLOTS.items(): names[i] = k
    return A.Binding(track, names)
