"""MUSCLE-06 group 1: experimental parametric quadratus lumborum (Anatomy #8151386312 ACCEPT as experiment).

Reconstruction, attachments UNKNOWN / not_confirmed. No donor or third-party geometry, no sizes, PCSA or force.
Inputs are anchor patches supplied in each bone's LOCAL frame (metres) by Lead/Nord from their private masks;
this module never sees world data of the donor and is tested on synthetic anchors only.

Per Anatomy: three fascicle groups (iliocostal ilium<->rib XII, iliolumbar ilium<->TP, lumbocostal TP<->rib XII),
separate local anchor for every bone end (no common centre, no rigid pelvis skin), deformable span between them.
Each band is a closed slab: a ruled sheet between origin and insertion polylines, offset +-h(s)/2 along the
sheet normal with h(s) = h_end + (h_mid - h_end) * sin(pi s). h is an illustrative display thickness only; it does not
scale with span length, so enclosed volume changes with the span (display, not a volume model).
"""
import numpy as np

def _band_frame(PA, PB, ns):
    s = np.linspace(0, 1, ns)[:, None, None]
    return (1 - s) * PA[None] + s * PB[None]                 # (ns, K, 3) ruled sheet

def _normals(S, ref):
    du = np.gradient(S, axis=1); ds = np.gradient(S, axis=0)
    n = np.cross(du, ds); n /= np.linalg.norm(n, axis=-1, keepdims=True)
    if np.dot(n.reshape(-1, 3).mean(0), ref) < 0: n = -n     # consistent side
    return n

def band_mesh(binding, slot_a, local_a, slot_b, local_b, ns=12, h_end=0.002, h_mid=0.008, ref_dir=(1.0, 0.0, 0.0)):
    """Returns verts (T, V, 3) and faces (F, 3) of one closed band. local_a/local_b: (K, 3) local polylines."""
    la, lb = np.asarray(local_a, float), np.asarray(local_b, float)
    if la.shape != lb.shape or la.ndim != 2 or la.shape[1] != 3 or la.shape[0] < 2:
        raise ValueError('origin and insertion polylines must both be (K>=2, 3)')
    K = la.shape[0]
    PA = np.stack([binding.position(slot_a, p) for p in la], 1)   # (T, K, 3), each end follows its own bone
    PB = np.stack([binding.position(slot_b, p) for p in lb], 1)
    s = np.linspace(0, 1, ns)
    h = (h_end + (h_mid - h_end) * np.sin(np.pi * s))[:, None, None]
    ref = np.asarray(ref_dir, float); prev = None; out = []
    for t in range(PA.shape[0]):
        S = _band_frame(PA[t], PB[t], ns)
        n = _normals(S, ref if prev is None else prev)
        prev = n.reshape(-1, 3).mean(0)                          # temporal continuity of the side
        top, bot = S + 0.5 * h * n, S - 0.5 * h * n
        out.append(np.concatenate([top.reshape(-1, 3), bot.reshape(-1, 3)]))
    verts = np.stack(out)
    faces = _slab_faces(ns, K)
    v0 = verts[0]; vol0 = np.einsum('fi,fi->f', v0[faces[:, 0]], np.cross(v0[faces[:, 1]], v0[faces[:, 2]])).sum()
    if vol0 < 0: faces = faces[:, ::-1].copy()                  # outward orientation, fixed for all frames
    return verts, faces

def _slab_faces(ns, K):
    idx = lambda layer, i, j: layer * ns * K + i * K + j
    f = []
    for i in range(ns - 1):
        for j in range(K - 1):
            a, b, c, d = idx(0, i, j), idx(0, i, j + 1), idx(0, i + 1, j + 1), idx(0, i + 1, j)
            f += [(a, b, c), (a, c, d)]
            a, b, c, d = idx(1, i, j), idx(1, i, j + 1), idx(1, i + 1, j + 1), idx(1, i + 1, j)
            f += [(a, c, b), (a, d, c)]
    def wall(pairs):   # pairs: ordered list of (top, bottom) along a boundary loop segment
        for (t0, b0), (t1, b1) in zip(pairs[:-1], pairs[1:]):
            f.extend([(t0, b0, b1), (t0, b1, t1)])
    wall([(idx(0, 0, j), idx(1, 0, j)) for j in range(K)])                 # origin cap
    wall([(idx(0, ns - 1, j), idx(1, ns - 1, j)) for j in range(K)][::-1])  # insertion cap
    wall([(idx(0, i, 0), idx(1, i, 0)) for i in range(ns)][::-1])           # side j=0
    wall([(idx(0, i, K - 1), idx(1, i, K - 1)) for i in range(ns)])         # side j=K-1
    return np.array(f, dtype=np.int64)

def mesh_checks(verts, faces):
    """Closed 2-manifold (each directed edge once, reversed once), finite, signed volume per frame."""
    e = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    directed = {tuple(x) for x in e.tolist()}
    closed = len(directed) == len(e) and all((b, a) in directed for a, b in directed)
    v = verts; a, b, c = v[:, faces[:, 0]], v[:, faces[:, 1]], v[:, faces[:, 2]]
    vol = np.einsum('tfi,tfi->tf', a, np.cross(b, c)).sum(1) / 6.0
    return dict(closed=closed, finite=bool(np.isfinite(v).all()), vol_min=float(vol.min()), vol_max=float(vol.max()),
                vol_rel_range=float((vol.max() - vol.min()) / abs(vol.mean())), outward=bool((vol > 0).all()))

# fascicle groups (Anatomy #8151386312); anchors are keys into a patch dict supplied by Lead/Nord
QL_BANDS = {side: [('iliocostal', f'hip_{side}', 'crest_inner_lip', f'rib12_{side}', 'rib12_inferoanterior')]
                  + [(f'iliolumbar_{L}', f'hip_{side}', 'crest_inner_lip', L, f'tp_{side}_inferolateral') for L in ('L2', 'L3', 'L4')]
                  + [(f'lumbocostal_{L}', L, f'tp_{side}_superolateral', f'rib12_{side}', 'rib12_inferoanterior') for L in ('L2', 'L3', 'L4')]
            for side in ('L', 'R')}

def build_ql(binding, patches, side, **kw):
    """patches[(bone_key, patch_name)] -> (K,3) local polyline. Missing patch -> band skipped and reported."""
    bands, missing = {}, []
    for name, ba, pa, bb, pb in QL_BANDS[side]:
        if (ba, pa) not in patches or (bb, pb) not in patches:
            missing.append(name); continue
        bands[name] = band_mesh(binding, ba, patches[(ba, pa)], bb, patches[(bb, pb)], **kw)
    return bands, missing
