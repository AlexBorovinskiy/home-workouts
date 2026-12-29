"""MUSCLE-06 group 5 (arm, Trainer #8148193616: elbow/forearm before any push-up acceptance): experimental
biceps brachii, brachialis, coracobrachialis, triceps brachii and anconeus. Reconstruction, attachments
not_confirmed (Lead #8154189636: tuberosity and olecranon points need Anatomy review).

Bands (path_band, via points follow their own bones) for tendon-led heads; fans (fan_param.fan) for broad heads.
The long head of biceps runs over the humeral head inside the joint and down the intertubercular groove: here
only via points on the humerus (groove top / bottom), not a capsule or a sliding contact. Triceps at deep elbow
flexion wraps the trochlea/olecranon: not modelled; a via point on the distal posterior humerus keeps the path off
the bone at moderate flexion and the validity checks reject anything that twists or collapses.
"""
from ql_param import BandInvalid
from spine_param import key, path_band, get_patch
from fan_param import fan
from wrap_param import cyl_wrapped_rows

BANDS = [
    dict(name='biceps.long_head', path=[('scapula', 'supraglenoid'), ('humerus', 'groove_top'), ('humerus', 'groove_bottom'), ('radius', 'tuberosity')]),
    dict(name='biceps.short_head', path=[('scapula', 'coracoid_tip'), ('humerus', 'anterior_mid'), ('radius', 'tuberosity')], note='humerus via point: display'),
    dict(name='coracobrachialis', path=[('scapula', 'coracoid_tip'), ('humerus', 'medial_mid')]),
    dict(name='anconeus', path=[('humerus', 'lateral_epicondyle'), ('ulna', 'olecranon_lateral')]),
]
FANS = []
# Elbow-crossing fans wrap a cylinder on the elbow axis (humerus frame, from masks): straight fans fold above
# ~30 deg flexion on the synthetic track, push-ups need ~90 deg. Brachialis wraps anteriorly, triceps posteriorly.
ELBOW_WRAPPED = [
    dict(name='brachialis', origins=[('humerus', f'anterior_distal_{i}') for i in 'abcd'], insertion=('ulna', 'tuberosity_coronoid'), wrap='anterior'),
    dict(name='triceps.long_head', origins=[('scapula', 'infraglenoid')], insertion=('ulna', 'olecranon'), wrap='posterior', per_point=True),
    dict(name='triceps.lateral_head', origins=[('humerus', f'posterior_upper_{i}') for i in 'abc'], insertion=('ulna', 'olecranon'), wrap='posterior'),
    dict(name='triceps.medial_head', origins=[('humerus', f'posterior_lower_{i}') for i in 'abcd'], insertion=('ulna', 'olecranon'), wrap='posterior'),
]

def required_keys(side):
    ks = set()
    for sp in BANDS: ks |= {key(b, r, side) for b, r in sp['path']}
    for sp in FANS + ELBOW_WRAPPED: ks |= {key(b, r, side) for b, r in sp['origins']}; ks.add(key(*sp['insertion'], side))
    return sorted(ks, key=str)

def _rows(sp, patches, side):
    if sp.get('per_point'):               # one origin polyline: row k = origin point k -> insertion fraction k/(K-1)
        (ob, orr), = sp['origins']; K = len(get_patch(patches, key(ob, orr, side), 2))
        return [((ob, orr, k), (*sp['insertion'], k / (K - 1))) for k in range(K)]
    n = len(sp['origins'])
    return [((ob, orr, None), (*sp['insertion'], i / (n - 1))) for i, (ob, orr) in enumerate(sp['origins'])]

def build_arm(binding, patches, side, elbow_cyl=None):
    """elbow_cyl: dict(centre, axis, radius, anterior, posterior) in the humerus frame (from masks)."""
    out, bad = {}, []
    for sp in BANDS:
        if any(key(b, r, side) not in patches for b, r in sp['path']): bad.append(sp['name']); continue
        try: out[sp['name']] = path_band(binding, sp['path'], side, patches, h_mid=0.008)
        except BandInvalid as e: bad.append(f"{sp['name']} INVALID: {e}")
    for sp in FANS:
        need = [key(b, r, side) for b, r in sp['origins']] + [key(*sp['insertion'], side)]
        if any(k not in patches for k in need): bad.append(sp['name']); continue
        try: out[sp['name']] = fan(binding, sp['origins'], sp['insertion'], side, patches, thickness=0.008)
        except BandInvalid as e: bad.append(f"{sp['name']} INVALID: {e}")
    for sp in ELBOW_WRAPPED:
        need = [key(b, r, side) for b, r in sp['origins']] + [key(*sp['insertion'], side)]
        if elbow_cyl is None or any(k not in patches for k in need): bad.append(sp['name'] + ('' if elbow_cyl else ' (no elbow cylinder)')); continue
        cyl = dict(bone='humerus', centre=elbow_cyl['centre'], axis=elbow_cyl['axis'], radius=elbow_cyl['radius'], wrap_dir=elbow_cyl[sp['wrap']])
        try: out[sp['name']] = cyl_wrapped_rows(binding, _rows(sp, patches, side), side, patches, cyl)
        except BandInvalid as e: bad.append(f"{sp['name']} INVALID: {e}")
    return out, bad
