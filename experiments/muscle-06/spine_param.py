"""MUSCLE-06 group 1 (continued): experimental parametric multifidus, erector spinae and thoracolumbar fascia.

Reconstruction only, attachments not_confirmed (Anatomy #8151386312, Lead #8151553061). No donor or third-party
geometry, sizes, PCSA or force. All anchors are LOCAL polylines in their own bone frames supplied privately by
Lead/Nord; tested here on synthetic anchors only. Thickness is for display and is not a volume model.

Patch keys: vertebrae/sacrum are shared midline slots, so the side is part of the key: (bone, region, side);
paired bones use (bone_side, region). Regions used here (candidate names, to be agreed with Lead/Nord):
  vertebra: 'spinous', 'mamillary', 'lamina', 'accessory', 'tp' (tip), 'tp_upper', 'tp_lower', 'MLF', 'psoas'
  sacrum: 'dorsal'      hip: 'psis', 'crest', 'crest_lateral'      rib: 'angle', 'rib' (XII), 'lateral' (XII)
Long fascicles get via points on intermediate bones (each via point follows its own bone) so that a straight
band does not cut through the column; this is a display path, not a muscle path model.
"""
import numpy as np
from ql_param import mesh_checks, BandInvalid
import geom_checks as GC

LUMBAR = ['L1', 'L2', 'L3', 'L4', 'L5']
THORACIC = ['T1', 'T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'T8', 'T9', 'T10', 'T11', 'T12']
CERVICAL = ['C1', 'C2', 'C3', 'C4', 'C5', 'C6', 'C7']
COLUMN = THORACIC + LUMBAR                    # cranial -> caudal
VERT = set(COLUMN) | set(CERVICAL) | {'sacrum', 'sternum', 'skull'}   # midline slots: side is part of the key

def key(bone, region, side):
    from slots_group1 import BONE_ALIASES
    bone = BONE_ALIASES.get(bone, bone)
    return (bone, region, side) if bone in VERT else (f'{bone}_{side}' if not bone.endswith(('_L', '_R')) else bone, region)

def slot_of(bone, side):
    from slots_group1 import BONE_ALIASES, FORBIDDEN_SLOTS
    bone = BONE_ALIASES.get(bone, bone)
    if bone in FORBIDDEN_SLOTS: raise ValueError(f'slot {bone!r} is forbidden as an attachment substitute (Lead #8153592363)')
    return bone if bone in VERT else (bone if bone.endswith(('_L', '_R')) else f'{bone}_{side}')

# ---------- geometry ----------
def get_patch(patches, k, min_pts=1):
    """One end polyline (n, 3), finite, n >= min_pts; otherwise BandInvalid, so only the dependent band is rejected
    (Nord #8190878700). No points are substituted."""
    try: P = np.asarray(patches[k], float)
    except (ValueError, TypeError) as ex: raise BandInvalid(f'end polyline {k} not convertible to floats: {ex}')
    if P.ndim != 2 or P.shape[1] != 3 or len(P) < min_pts: raise BandInvalid(f'malformed end polyline {k}: shape {P.shape}')
    if not np.all(np.isfinite(P)): raise BandInvalid(f'non-finite end point in {k}')
    return P

def get_insertion(patches, k, min_len_m=5e-4):
    """Insertion polyline that rows are interpolated along (fans, wrapped rows): >= 2 points and a total length of at
    least min_len_m, otherwise the interpolated rows collapse to one point and give zero-area triangles
    (Nord #8193288828). Single-point anchors stay allowed where they only give a centre (origins use the mean)."""
    P = get_patch(patches, k, 2)
    L = float(np.linalg.norm(np.diff(P, axis=0), axis=1).sum())
    if L < min_len_m: raise BandInvalid(f'insertion {k} too short for interpolated rows ({L*1e3:.3f} mm)')
    return P

def _world(binding, wps, side, patches):
    out = []
    for bone, region in wps:
        P = get_patch(patches, key(bone, region, side), 2)
        out.append(np.stack([binding.position(slot_of(bone, side), p) for p in P], 1))   # (T, K, 3)
    K = {w.shape[1] for w in out}
    if len(K) != 1: raise BandInvalid(f'point count mismatch along path: {sorted(K)} (all waypoint polylines need the same K)')
    return out

def _closed_slab(S, h, ref):
    """S: (T, R, K, 3) sheet per frame; h: (R,) thickness per row. Returns verts (T, 2RK, 3), faces."""
    T, R, K, _ = S.shape
    verts, prev = [], None
    for t in range(T):
        st = S[t]
        du = np.gradient(st, axis=1); ds = np.gradient(st, axis=0)
        n = np.cross(du, ds); n /= np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-15)
        m = n.reshape(-1, 3).mean(0); r = ref if prev is None else prev
        if np.dot(m, r) < 0: n = -n; m = -m
        prev = m
        hh = h[:, None, None]
        verts.append(np.concatenate([(st + 0.5 * hh * n).reshape(-1, 3), (st - 0.5 * hh * n).reshape(-1, 3)]))
    verts = np.stack(verts)
    idx = lambda l, i, j: l * R * K + i * K + j
    f = []
    for i in range(R - 1):
        for j in range(K - 1):
            a, b, c, d = idx(0, i, j), idx(0, i, j + 1), idx(0, i + 1, j + 1), idx(0, i + 1, j)
            f += [(a, b, c), (a, c, d)]
            a, b, c, d = idx(1, i, j), idx(1, i, j + 1), idx(1, i + 1, j + 1), idx(1, i + 1, j)
            f += [(a, c, b), (a, d, c)]
    def wall(pairs):
        for (t0, b0), (t1, b1) in zip(pairs[:-1], pairs[1:]): f.extend([(t0, b0, b1), (t0, b1, t1)])
    wall([(idx(0, 0, j), idx(1, 0, j)) for j in range(K)])
    wall([(idx(0, R - 1, j), idx(1, R - 1, j)) for j in range(K)][::-1])
    wall([(idx(0, i, 0), idx(1, i, 0)) for i in range(R)][::-1])
    wall([(idx(0, i, K - 1), idx(1, i, K - 1)) for i in range(R)])
    faces = np.array(f, dtype=np.int64)
    v0 = verts[0]
    if np.einsum('fi,fi->f', v0[faces[:, 0]], np.cross(v0[faces[:, 1]], v0[faces[:, 2]])).sum() < 0: faces = faces[:, ::-1].copy()
    return verts, faces

def path_band(binding, wps, side, patches, ns_per_seg=6, h_end=0.002, h_mid=0.006, ref_dir=(-1.0, 0.0, 0.0)):
    """Band along waypoints [(bone, region), ...]; piecewise-linear between consecutive anchors."""
    W = _world(binding, wps, side, patches)
    for (wa, a), (wb, b) in zip(zip(wps[:-1], W[:-1]), zip(wps[1:], W[1:])):
        probs = GC.band_validity(a, b, list(range(a.shape[0])))
        if probs: raise BandInvalid(f'{wa}->{wb}: ' + '; '.join(probs[:3]))
    segs = []
    for a, b in zip(W[:-1], W[1:]):
        s = np.linspace(0, 1, ns_per_seg)[None, :, None, None]
        seg = (1 - s) * a[:, None] + s * b[:, None]
        segs.append(seg if not segs else seg[:, 1:])
    S = np.concatenate(segs, 1)
    R = S.shape[1]; u = np.linspace(0, 1, R)
    h = h_end + (h_mid - h_end) * np.sin(np.pi * u)
    return _closed_slab(S, h, np.asarray(ref_dir, float))

def sheet(binding, rows, side, patches, thickness=0.0015, ref_dir=(-1.0, 0.0, 0.0), nu=5):
    """Fascia-like sheet: rows = [((bone, region) medial, (bone, region) lateral), ...] cranial->caudal.
    Each row spans its medial and lateral anchor points (point = patch mean); nu columns across."""
    T = binding.M.shape[0]; S = []
    for (mb, mr), (lb, lr) in rows:
        pm = binding.position(slot_of(mb, side), get_patch(patches, key(mb, mr, side)).mean(0))
        pl = binding.position(slot_of(lb, side), get_patch(patches, key(lb, lr, side)).mean(0))
        u = np.linspace(0, 1, nu)[None, :, None]
        S.append((1 - u) * pm[:, None] + u * pl[:, None])            # (T, nu, 3)
    S = np.stack(S, 1)                                              # (T, R, nu, 3)
    return _closed_slab(S, np.full(S.shape[1], thickness), np.asarray(ref_dir, float))

# ---------- candidate specs (textbook topology; spans are candidates, not fixed) ----------
def _above(v, n):
    i = COLUMN.index(v) - n
    return COLUMN[i] if i >= 0 else None

def multifidus_specs():
    """By level and layer (Anatomy: no uniform span; layers; interconnections allowed).
    deep laminar: lamina(v) -> spinous(v-2); superficial: from mamillary of v+2..v+4, sacrum dorsal, PSIS to spinous(v)."""
    specs = []
    for v in LUMBAR:
        up = _above(v, 2)
        if up: specs.append(dict(name=f'multifidus.deep.{v}->{up}', layer='deep', path=[(v, 'lamina'), (up, 'spinous')]))
    for v in ['L1', 'L2', 'L3', 'L4', 'L5']:
        i = LUMBAR.index(v)
        for n in (2, 3, 4):
            if i + n < len(LUMBAR):
                o = LUMBAR[i + n]
                specs.append(dict(name=f'multifidus.sup.{o}->{v}', layer='superficial', span=n, path=[(o, 'mamillary'), (v, 'spinous')]))
    for v in ['L3', 'L4', 'L5']:
        specs.append(dict(name=f'multifidus.sup.sacrum->{v}', layer='superficial', path=[('sacrum', 'dorsal'), (v, 'spinous')]))
    for v in ['L4', 'L5']:
        specs.append(dict(name=f'multifidus.sup.psis->{v}', layer='superficial', path=[('hip', 'psis'), (v, 'spinous')]))
    return specs

def multifidus_deep_laminar():
    """Deep (laminar) multifidus, classic pattern (Anatomy #8287597139; Macintosh & Bogduk): from the caudal edge of the
    lamina of a lumbar vertebra to the mammillary process two levels BELOW; L4 -> S1 and L5 -> upper dorsal sacrum.
    Supersedes the deep part of multifidus_specs() (which encoded caudal lamina -> cranial spinous). Footprints remain
    not_confirmed; the alternative adjacent interlaminar/facet pattern (Lonnemann 2008) is not modelled."""
    L = ['L1', 'L2', 'L3', 'L4', 'L5']; specs = []
    for i, v in enumerate(L):
        tgt = (L[i + 2], 'mamillary') if i + 2 < len(L) else ('sacrum', 'dorsal')
        specs.append(dict(name=f'multifidus.deep.{v}->{tgt[0]}', layer='deep', path=[(v, 'lamina'), tgt]))
    return specs

def erector_specs():
    """Lumbar and thoracic parts separate (Anatomy, Macintosh & Bogduk as cited there)."""
    s = []
    for v in ['L1', 'L2', 'L3', 'L4']:
        s.append(dict(name=f'longissimus.lumborum.{v}', part='lumbar', path=[(v, 'accessory'), ('hip', 'psis')]))
        s.append(dict(name=f'iliocostalis.lumborum.{v}', part='lumbar', path=[(v, 'tp'), ('hip', 'crest')]))
    for r in (8, 9, 10, 11, 12):          # thoracic part of iliocostalis lumborum: rib angles -> via aponeurosis to crest
        s.append(dict(name=f'iliocostalis.thoracic.rib{r}', part='thoracic',
                      path=[(f'rib{r}', 'angle')] + [('L1', 'tp'), ('L3', 'tp'), ('hip', 'crest')]))
    for t in ('T6', 'T8', 'T10', 'T12'):   # longissimus thoracis pars thoracis: TP T -> via lumbar column -> sacrum
        cau = [v for v in COLUMN[COLUMN.index(t) + 1:] if v in ('T10', 'T12', 'L2', 'L4')]
        s.append(dict(name=f'longissimus.thoracic.{t}', part='thoracic', path=[(t, 'tp')] + [(v, 'tp') for v in cau] + [('sacrum', 'dorsal')]))
    for lo, hi in (('T10', 'T4'), ('T11', 'T3'), ('T12', 'T2')):  # spinalis thoracis: thoracic only, no lumbar attachments
        mid = THORACIC[THORACIC.index(hi) + 1:THORACIC.index(lo)][::2]
        s.append(dict(name=f'spinalis.thoracis.{lo}->{hi}', part='thoracic',
                      path=[(lo, 'spinous')] + [(m, 'spinous') for m in mid[::-1]] + [(hi, 'spinous')]))
    return s

def tlf_specs():
    """Posterior layer behind paraspinals (spinous -> raphe), middle layer between QL and paraspinals (TP tip -> raphe).
    Raphe line = lateral edge, shared by both layers; anterior QL fascia deferred (not built).
    The lateral raphe is soft tissue: 'raphe' anchors on L2/L4 are DISPLAY anchors in vertebra frames so the seam
    follows the column; they are not attachments and must not be read as such."""
    raphe = [('rib12', 'lateral'), ('L2', 'raphe'), ('L4', 'raphe'), ('hip', 'crest_lateral')]
    post_med = [('L1', 'spinous'), ('L2', 'spinous'), ('L4', 'spinous'), ('L5', 'spinous')]
    mid_med = [('L1', 'MLF'), ('L2', 'MLF'), ('L4', 'MLF'), ('L5', 'MLF')]
    return [dict(name='tlf.posterior', rows=list(zip(post_med, raphe))),
            dict(name='tlf.middle', rows=list(zip(mid_med, raphe)))]

def required_keys(side):
    ks = set()
    for sp in multifidus_specs() + erector_specs():
        ks |= {key(b, r, side) for b, r in sp['path']}
    for sp in tlf_specs():
        for a, b in sp['rows']: ks |= {key(*a, side), key(*b, side)}
    return sorted(ks, key=str)

def build_group(binding, patches, side):
    out, missing = {}, []
    for sp in multifidus_specs() + erector_specs():
        need = [key(b, r, side) for b, r in sp['path']]
        if any(k not in patches for k in need): missing.append(sp['name']); continue
        try: out[sp['name']] = path_band(binding, sp['path'], side, patches)
        except BandInvalid as e: missing.append(f"{sp['name']} INVALID: {e}")
    for sp in tlf_specs():
        need = [key(*a, side) for a, _ in sp['rows']] + [key(*b, side) for _, b in sp['rows']]
        if any(k not in patches for k in need): missing.append(sp['name']); continue
        try: out[sp['name']] = sheet(binding, sp['rows'], side, patches)
        except BandInvalid as e: missing.append(f"{sp['name']} INVALID: {e}")
    return out, missing

def layer_order(binding, patches, side, bone, regions_in_order, axis_local=(1.0, 0.0, 0.0), frames=None):
    """Check that patch centroids keep the given order along a bone-local axis (e.g. anterior->posterior on a TP)
    at every frame: tests that a binding/motion does not swap neighbouring zones. Returns list of problems."""
    ax = np.asarray(axis_local, float); ax /= np.linalg.norm(ax); probs = []
    slot = slot_of(bone, side); Ms = binding.M[:, binding._slot(slot)]
    frames = range(Ms.shape[0]) if frames is None else frames
    cents = [binding.position(slot, get_patch(patches, key(bone, r, side)).mean(0)) for r in regions_in_order]
    for t in frames:
        a = Ms[t, :3, :3] @ ax
        proj = [float(c[t] @ a) for c in cents]
        if any(p1 <= p0 for p0, p1 in zip(proj, proj[1:])): probs.append((t, proj))
    return probs
