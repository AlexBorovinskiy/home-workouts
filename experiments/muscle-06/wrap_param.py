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
from spine_param import key, slot_of, _closed_slab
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
    IP = np.stack([binding.position(islot, p) for p in np.asarray(patches[key(ib, ir, side)], float)], 1)
    C = binding.position(islot, np.asarray(sphere[0], float)); r = float(sphere[1])
    T = IP.shape[0]; R = len(origins); S = np.zeros((T, R, n, 3))
    for i, (ob, orr) in enumerate(origins):
        po = binding.position(slot_of(ob, side), np.asarray(patches[key(ob, orr, side)], float).mean(0))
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
