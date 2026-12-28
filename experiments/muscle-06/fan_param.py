"""MUSCLE-06 groups 2-3: experimental fan-shaped sheets for broad muscles (trapezius, latissimus dorsi, rhomboids,
serratus anterior, pectoralis minor; pectoralis major costal part). Reconstruction, attachments not_confirmed.

A fan = rows from a series of origin anchors (each on its own bone: vertebrae, ribs, hip) to points distributed
along one insertion polyline (scapula / clavicle / humerus). Row i joins origin anchor i (patch mean, follows its
bone) with the insertion polyline sampled at fraction i/(n-1) (follows the insertion bone). Consecutive rows must
keep their order (checked with the same analytic validity checks as the bands). Deltoid is NOT built: it wraps the
humeral head and needs a wrapping surface, not a straight fan. Thickness is for display only.
"""
import numpy as np
import geom_checks as GC
from ql_param import BandInvalid
from spine_param import key, slot_of, _closed_slab

def _interp_polyline(P, f):
    """P: (T, K, 3); f in [0,1] by index parameter."""
    x = f * (P.shape[1] - 1); i = min(int(np.floor(x)), P.shape[1] - 2); a = x - i
    return (1 - a) * P[:, i] + a * P[:, i + 1]

def fan(binding, origins, insertion, side, patches, nu=7, thickness=0.004, ref_dir=(-1.0, 0.0, 0.0), min_width_m=5e-4):
    T = binding.M.shape[0]
    ib, ir = insertion
    IP = np.stack([binding.position(slot_of(ib, side), p) for p in np.asarray(patches[key(ib, ir, side)], float)], 1)
    rows = []
    n = len(origins)
    for i, (ob, orr) in enumerate(origins):
        po = binding.position(slot_of(ob, side), np.asarray(patches[key(ob, orr, side)], float).mean(0))
        pi = _interp_polyline(IP, i / (n - 1) if n > 1 else 0.5)
        u = np.linspace(0, 1, nu)[None, :, None]
        rows.append((1 - u) * po[:, None] + u * pi[:, None])
    S = np.stack(rows, 1)                                  # (T, R, nu, 3), rows ordered along origins
    probs = GC.fan_validity(S, list(range(T)))               # folding and row crossing, all frames
    if probs: raise BandInvalid('; '.join(probs[:3]) + (f' (+{len(probs)-3} more)' if len(probs) > 3 else ''))
    return _closed_slab(S, np.full(S.shape[1], thickness), np.asarray(ref_dir, float))

def fan_specs():
    T = [f'T{i}' for i in range(1, 13)]
    return [
      dict(name='trapezius.transverse', origins=[(t, 'spinous') for t in T[0:3]], insertion=('scapula', 'spine_acromion'), note='C7 slot missing'),
      dict(name='trapezius.ascending', origins=[(t, 'spinous') for t in T[3:12]], insertion=('scapula', 'spine_medial')),
      dict(name='latissimus_dorsi', origins=[(t, 'spinous') for t in T[6:12]] + [(l, 'spinous') for l in ('L1', 'L2', 'L3', 'L4', 'L5')]
           + [('sacrum', 'dorsal'), ('hip', 'crest')], insertion=('humerus', 'intertubercular_floor'), note='lumbar/sacral part via TLF; rib slips and scapular slip optional'),
      dict(name='rhomboid_major', origins=[(t, 'spinous') for t in T[1:5]], insertion=('scapula', 'medial_border')),
      dict(name='serratus_anterior', origins=[(f'rib{i}', 'outer') for i in range(1, 10)], insertion=('scapula', 'medial_border_costal'), note='rib count variable'),
      dict(name='pectoralis_minor', origins=[(f'rib{i}', 'outer_anterior') for i in (3, 4, 5)], insertion=('scapula', 'coracoid')),
      dict(name='pectoralis_major.costal', origins=[(f'rib{i}', 'cartilage') for i in range(1, 7)], insertion=('humerus', 'lateral_lip'),
           note='sternal origin missing (no sternum slot); clavicular part separate; abdominal part = Lead interface'),
    ]

def required_keys(side):
    ks = set()
    for sp in fan_specs():
        ks |= {key(b, r, side) for b, r in sp['origins']}; ks.add(key(*sp['insertion'], side))
    return sorted(ks, key=str)

def build_fans(binding, patches, side):
    out, missing = {}, []
    for sp in fan_specs():
        need = [key(b, r, side) for b, r in sp['origins']] + [key(*sp['insertion'], side)]
        if any(k not in patches for k in need): missing.append(sp['name']); continue
        try: out[sp['name']] = fan(binding, sp['origins'], sp['insertion'], side, patches)
        except BandInvalid as e: missing.append(f"{sp['name']} INVALID: {e}")
    return out, missing
