"""MUSCLE-06: experimental deltoid as a fan whose fibres wrap a sphere over the humeral head.
Reconstruction, attachments not_confirmed. The sphere (centre, radius) is given in the HUMERUS local frame and
must come from Lead/Nord masks (head + rotator-cuff clearance); no sizes are taken from literature here.

Each fibre: origin O (patch point on clavicle / acromion / scapular spine, follows its bone) -> insertion I
(deltoid tuberosity polyline, follows humerus). If segment OI misses the sphere it is straight; otherwise the
shortest path in the plane (c, O, I): O -> tangent -> arc on the sphere -> tangent -> I, the arc taken on the
side where the straight segment passes (no flip between frames). Thickness for display only.
"""
import numpy as np
import geom_checks as GC
from ql_param import BandInvalid
from spine_param import key, slot_of, _closed_slab, get_patch, get_insertion
from fan_param import _interp_polyline

def wrap_path(O, I, c, r, n=15, wrap_dir=None):
    """Polyline (n,3) from O to I around sphere (c, r). Raises if O or I lies inside the sphere."""
    O, I, c = (np.asarray(x, float) for x in (O, I, c))
    if np.linalg.norm(O - c) <= r or np.linalg.norm(I - c) <= r: raise BandInvalid('endpoint inside wrap sphere')
    d = I - O; t = np.clip(np.dot(c - O, d) / np.dot(d, d), 0, 1); P = O + t * d
    if np.linalg.norm(P - c) >= r:                                   # no contact
        return O[None] + np.linspace(0, 1, n)[:, None] * d[None]
    e1 = (O - c) / np.linalg.norm(O - c)
    m = np.cross(O - c, I - c)                                       # normal of the plane (c, O, I)
    if np.linalg.norm(m) < 1e-12 * np.linalg.norm(O - c) * np.linalg.norm(I - c):
        raise BandInvalid('degenerate wrap plane (O, I, c collinear)')
    e2 = np.cross(m, e1); e2 /= np.linalg.norm(e2)                   # in-plane, perpendicular to e1
    if wrap_dir is not None:                                         # prescribed wrap side (e.g. lateral over the head)
        if np.dot(e2, wrap_dir) < 0: e2 = -e2
    elif np.dot(e2, P - c) < 0: e2 = -e2                             # otherwise the side the straight segment passes
    def ang(X): v = X - c; return np.arctan2(np.dot(v, e2), np.dot(v, e1)) % (2 * np.pi)
    # O sits at angle 0; the wrap runs in the +e2 direction from O's tangent point to I's tangent point
    dO, dI = np.arccos(r / np.linalg.norm(O - c)), np.arccos(r / np.linalg.norm(I - c))
    a0, a1 = dO, ang(I) - dI
    if a1 <= a0 + 1e-12:
        raise BandInvalid('fibre needs no wrap on the prescribed side but its straight segment hits the sphere')
    circ = lambda a: c + r * (np.cos(a) * e1 + np.sin(a) * e2)
    TO, TI = circ(a0), circ(a1)
    L1, L2, L3 = np.linalg.norm(TO - O), r * abs(a1 - a0), np.linalg.norm(I - TI)
    s = np.linspace(0, L1 + L2 + L3, n); out = []
    for x in s:
        if x <= L1: out.append(O + (TO - O) * (x / L1 if L1 else 0))
        elif x <= L1 + L2: out.append(circ(a0 + (a1 - a0) * ((x - L1) / L2 if L2 else 0)))
        else: out.append(TI + (I - TI) * ((x - L1 - L2) / L3 if L3 else 0))
    return np.array(out)

def wrapped_fan(binding, origins, insertion, side, patches, sphere, n=15, thickness=0.006, ref_dir=(0.0, 0.0, 1.0), wrap_dir_local=None):
    """origins: [(bone, region)] ordered anterior -> posterior; insertion (bone, region); sphere = (c_local, r)
    in the insertion (humerus) frame; wrap_dir_local: wrap side as a direction in the humerus frame (lateral),
    required for a consistent side across fibres. Returns verts, faces; raises BandInvalid on fold/penetration."""
    ib, ir = insertion; islot = slot_of(ib, side)
    IP = np.stack([binding.position(islot, p) for p in get_insertion(patches, key(ib, ir, side))], 1)
    C = binding.position(islot, np.asarray(sphere[0], float)); r = float(sphere[1])
    T = IP.shape[0]; R = len(origins); S = np.zeros((T, R, n, 3))
    for i, (ob, orr) in enumerate(origins):
        po = binding.position(slot_of(ob, side), get_patch(patches, key(ob, orr, side)).mean(0))
        pi = _interp_polyline(IP, i / (R - 1) if R > 1 else 0.5)
        for t in range(T):
            wd = None if wrap_dir_local is None else binding.M[t, binding._slot(islot), :3, :3] @ np.asarray(wrap_dir_local, float)
            S[t, i] = wrap_path(po[t], pi[t], C[t], r, n, wd)
    pen = np.linalg.norm(S - C[:, None, None], axis=-1).min()
    if pen < r * (1 - 1e-9): raise BandInvalid(f'fibre penetrates wrap sphere (min distance {pen:.4g} < r {r:.4g})')
    probs = GC.fan_validity(S, list(range(T)))
    if probs: raise BandInvalid('; '.join(probs[:3]))
    return _closed_slab(S, np.full(R, thickness), np.asarray(ref_dir, float))

DELTOID = dict(name='deltoid', origins=[('clavicle', 'lateral_third_a'), ('clavicle', 'lateral_third_b'), ('scapula', 'acromion_a'),
                                        ('scapula', 'acromion_b'), ('scapula', 'spine_a'), ('scapula', 'spine_b')],
               insertion=('humerus', 'deltoid_tuberosity'), sphere_key=('humerus', 'head_wrap_sphere'), wrap_dir_key=('humerus', 'lateral_axis'),
               note='clavicular, acromial and spinal parts as one wrapped fan; split into parts after Anatomy review')

# Rotator cuff + teres major (Trainer #8148193616 group 4). Each wraps the same head sphere on its own side;
# wrap side is a direction in the humerus frame supplied with the masks (superior / posterior / anterior).
ROTATOR_CUFF = [
    dict(name='supraspinatus', origins=[('scapula', f'supraspinous_fossa_{i}') for i in 'abcd'],
         insertion=('humerus', 'greater_tubercle_superior'), wrap_dir_key=('humerus', 'superior_axis')),
    dict(name='infraspinatus', origins=[('scapula', f'infraspinous_fossa_{i}') for i in 'abcde'],
         insertion=('humerus', 'greater_tubercle_middle'), wrap_dir_key=('humerus', 'posterior_axis')),
    dict(name='teres_minor', origins=[('scapula', f'lateral_border_upper_{i}') for i in 'abc'],
         insertion=('humerus', 'greater_tubercle_inferior'), wrap_dir_key=('humerus', 'posterior_axis')),
    dict(name='subscapularis', origins=[('scapula', f'subscapular_fossa_{i}') for i in 'abcde'],
         insertion=('humerus', 'lesser_tubercle'), wrap_dir_key=('humerus', 'anterior_axis')),
    dict(name='teres_major', origins=[('scapula', f'inferior_angle_{i}') for i in 'abc'],
         insertion=('humerus', 'medial_lip_intertubercular'), wrap_dir_key=None, note='usually no head contact: straight fan unless the path hits the sphere'),
]

def build_cuff(binding, patches, side, sphere, axes_local):
    """axes_local: {'superior_axis': v, 'posterior_axis': v, 'anterior_axis': v} in the humerus frame."""
    out, bad = {}, []
    for sp in ROTATOR_CUFF:
        need = [key(b, r, side) for b, r in sp['origins']] + [key(*sp['insertion'], side)]
        if any(k not in patches for k in need): bad.append(sp['name']); continue
        wd = None if sp['wrap_dir_key'] is None else axes_local[sp['wrap_dir_key'][1]]
        try: out[sp['name']] = wrapped_fan(binding, sp['origins'], sp['insertion'], side, patches, sphere, wrap_dir_local=wd)
        except BandInvalid as e: bad.append(f"{sp['name']} INVALID: {e}")
    return out, bad

# ---------- cylinder wrapping (elbow) ----------
def cyl_wrap_path(O, I, c, axis, r, wrap_dir, n=15):
    """Path O -> I around an infinite cylinder (point c, unit axis, radius r): in the cross-section plane the
    tangent-arc-tangent path on the prescribed side; the axial coordinate varies linearly with the in-plane
    length (straight tangent lines in 3D, helical arc). Raises if an endpoint is inside the cylinder."""
    O, I, c, a = (np.asarray(x, float) for x in (O, I, c, axis)); a = a / np.linalg.norm(a)
    proj = lambda X: (X - c) - np.dot(X - c, a) * a
    o2, i2 = proj(O), proj(I); zo, zi = np.dot(O - c, a), np.dot(I - c, a)
    if np.linalg.norm(o2) <= r or np.linalg.norm(i2) <= r: raise BandInvalid('endpoint inside wrap cylinder')
    d2 = i2 - o2; t = np.clip(-np.dot(o2, d2) / max(np.dot(d2, d2), 1e-300), 0, 1)
    if np.linalg.norm(o2 + t * d2) >= r:
        return O[None] + np.linspace(0, 1, n)[:, None] * (I - O)[None]
    e1 = o2 / np.linalg.norm(o2); e2 = np.cross(a, e1)
    wd = np.asarray(wrap_dir, float)
    if np.dot(e2, wd - np.dot(wd, a) * a) < 0: e2 = -e2; flip = True
    else: flip = False
    ang = lambda X: np.arctan2(np.dot(X, e2), np.dot(X, e1)) % (2 * np.pi)
    dO, dI = np.arccos(r / np.linalg.norm(o2)), np.arccos(r / np.linalg.norm(i2))
    a0, a1 = dO, ang(i2) - dI
    if a1 <= a0 + 1e-12: raise BandInvalid('straight path hits the cylinder but no wrap on the prescribed side')
    circ = lambda u: r * (np.cos(u) * e1 + np.sin(u) * e2)
    T0, T1 = circ(a0), circ(a1)
    L1, L2, L3 = np.linalg.norm(T0 - o2), r * (a1 - a0), np.linalg.norm(i2 - T1); L = L1 + L2 + L3
    out = []
    for x in np.linspace(0, L, n):
        if x <= L1: p2 = o2 + (T0 - o2) * (x / L1 if L1 else 0)
        elif x <= L1 + L2: p2 = circ(a0 + (a1 - a0) * ((x - L1) / L2 if L2 else 0))
        else: p2 = T1 + (i2 - T1) * ((x - L1 - L2) / L3 if L3 else 0)
        out.append(c + p2 + (zo + (zi - zo) * x / L) * a)
    return np.array(out)

def cyl_wrapped_rows(binding, rows, side, patches, cyl, n=15, thickness=0.008, ref_dir=(1.0, 0.0, 0.0)):
    """rows: list of (origin (bone, region, k or None), insertion (bone, region, f)) where k selects a point of the
    origin polyline (None = mean) and f a fraction along the insertion polyline. cyl = dict(bone, centre, axis,
    radius, wrap_dir) in that bone's local frame. Returns closed slab; raises on penetration or folding."""
    cs = slot_of(cyl['bone'], side); T = binding.M.shape[0]
    Ms = binding.M[:, binding._slot(cs)]
    C = binding.position(cs, np.asarray(cyl['centre'], float))
    A = np.einsum('tij,j->ti', Ms[:, :3, :3], np.asarray(cyl['axis'], float))
    WD = np.einsum('tij,j->ti', Ms[:, :3, :3], np.asarray(cyl['wrap_dir'], float))
    S = np.zeros((T, len(rows), n, 3))
    for i, ((ob, orr, k), (ib, ir, f)) in enumerate(rows):
        Po = get_patch(patches, key(ob, orr, side)); Pi = get_insertion(patches, key(ib, ir, side))
        po = binding.position(slot_of(ob, side), Po.mean(0) if k is None else Po[k])
        IP = np.stack([binding.position(slot_of(ib, side), p) for p in Pi], 1); pi = _interp_polyline(IP, f)
        for t in range(T): S[t, i] = cyl_wrap_path(po[t], pi[t], C[t], A[t], cyl['radius'], WD[t], n)
    rad = np.linalg.norm(np.cross(S - C[:, None, None], A[:, None, None]), axis=-1)   # distance to the axis
    if rad.min() < cyl['radius'] * (1 - 1e-9): raise BandInvalid(f'path penetrates wrap cylinder (min {rad.min():.4g})')
    probs = GC.fan_validity(S, list(range(T)))
    if probs: raise BandInvalid('; '.join(probs[:3]))
    return _closed_slab(S, np.full(len(rows), thickness), np.asarray(ref_dir, float))
