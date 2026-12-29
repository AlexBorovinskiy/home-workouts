"""MUSCLE-06 group 5b (forearm, within humerus/radius/ulna only): experimental pronator teres, pronator
quadratus, supinator and brachioradialis. Hand/carpal slots are not yet in the registry, so wrist and finger
muscles are not built. Reconstruction, attachments not_confirmed.

In C the radius is fixed relative to the ulna on all 271 samples (Lead #8154652940), so pronation/supination is
tested on synthetic motion only. Supinator and pronator quadratus wrap the radius/ulna: modelled with a cylinder
on the radius axis (radius frame), wrap side from masks.
Fan row order matters: origins are listed proximal -> distal and the insertion polyline must run the same way
a reversed order is rejected as a fold, never re-sorted. Supinator is split into its humeral (superficial) and
ulnar (deep, wrapping) parts: as one fan the two layers fold into each other.
"""
from ql_param import BandInvalid
from spine_param import key, path_band, get_patch
from fan_param import fan
from wrap_param import cyl_wrapped_rows

BANDS = [
    dict(name='brachioradialis', path=[('humerus', 'lateral_supracondylar'), ('radius', 'mid_lateral'), ('radius', 'styloid')],
         note='radius mid via point: display'),
    dict(name='pronator_teres.humeral', path=[('humerus', 'medial_epicondyle'), ('radius', 'lateral_mid')]),
]
RADIUS_WRAPPED = [
    dict(name='supinator.ulnar', origins=[('ulna', f'supinator_crest_{i}') for i in 'abc'],
         insertion=('radius', 'proximal_shaft'), wrap='posterior_lateral', note='deep (ulnar) part wraps the radius'),
    dict(name='supinator.humeral', origins=[('humerus', 'lateral_epicondyle_sup')], insertion=('radius', 'proximal_lateral'),
         wrap='posterior_lateral', per_point=True, note='superficial part, separate layer; winds round the radius in pronation'),
    dict(name='pronator_quadratus', origins=[('ulna', f'distal_anterior_{i}') for i in 'abc'], insertion=('radius', 'distal_anterior'),
         wrap='anterior'),
]

def required_keys(side):
    ks = set()
    for sp in BANDS: ks |= {key(b, r, side) for b, r in sp['path']}
    for sp in RADIUS_WRAPPED: ks |= {key(b, r, side) for b, r in sp['origins']}; ks.add(key(*sp['insertion'], side))
    return sorted(ks, key=str)

def build_forearm(binding, patches, side, radius_cyl=None):
    """radius_cyl: dict(centre, axis, radius, anterior, posterior_lateral) in the radius frame (from masks)."""
    out, bad = {}, []
    for sp in BANDS:
        if any(key(b, r, side) not in patches for b, r in sp['path']): bad.append(sp['name']); continue
        try: out[sp['name']] = path_band(binding, sp['path'], side, patches, h_mid=0.006)
        except BandInvalid as e: bad.append(f"{sp['name']} INVALID: {e}")
    for sp in RADIUS_WRAPPED:
        need = [key(b, r, side) for b, r in sp['origins']] + [key(*sp['insertion'], side)]
        if radius_cyl is None or any(k not in patches for k in need): bad.append(sp['name'] + ('' if radius_cyl else ' (no radius cylinder)')); continue
        cyl = dict(bone='radius', centre=radius_cyl['centre'], axis=radius_cyl['axis'], radius=radius_cyl['radius'], wrap_dir=radius_cyl[sp['wrap']])
        try:
            if sp.get('per_point'):
                (ob, orr), = sp['origins']; K = len(get_patch(patches, key(ob, orr, side), 2))
                rows = [((ob, orr, k), (*sp['insertion'], k / (K - 1))) for k in range(K)]
            else:
                n = len(sp['origins'])
                rows = [((ob, orr, None), (*sp['insertion'], i / (n - 1))) for i, (ob, orr) in enumerate(sp['origins'])]
            out[sp['name']] = cyl_wrapped_rows(binding, rows, side, patches, cyl, thickness=0.005)
        except BandInvalid as e: bad.append(f"{sp['name']} INVALID: {e}")
    return out, bad
