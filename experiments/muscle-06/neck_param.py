"""MUSCLE-06 neck group (later in the Trainer order, slots now known: C1-C7 120-126, skull 134, sternum 159,
clavicle 129/131, rib1/rib2): experimental sternocleidomastoid, scalenes and splenius. Reconstruction, attachments
not_confirmed; occipital/mastoid zones live on skull 134 (jaw 133 forbidden). Textbook topology only:
StatPearls (neck/back muscles, see build_registry.SOURCES). Synthetic-tested; real anchors from masks. Fan contract as elsewhere: origins listed in order and the insertion
polyline running the matching way; otherwise the fan folds and is rejected (tested), never re-sorted."""
from ql_param import BandInvalid
from spine_param import key, path_band
from fan_param import fan

FANS = [
    dict(name='sternocleidomastoid.sternal', origins=[('sternum', 'manubrium_anterior')], insertion=('skull', 'mastoid'), per_point=True),
    dict(name='sternocleidomastoid.clavicular', origins=[('clavicle', 'medial_third')], insertion=('skull', 'superior_nuchal_lateral'), per_point=True),
    dict(name='scalenus_anterior', origins=[(f'C{i}', 'tp_anterior') for i in (3, 4, 5, 6)], insertion=('rib1', 'scalene_tubercle')),
    dict(name='scalenus_medius', origins=[(f'C{i}', 'tp_posterior') for i in (2, 3, 4, 5, 6, 7)], insertion=('rib1', 'upper_surface_posterior')),
    dict(name='scalenus_posterior', origins=[(f'C{i}', 'tp_posterior') for i in (4, 5, 6)], insertion=('rib2', 'outer_surface')),
    dict(name='splenius_capitis', origins=[('C7', 'spinous'), ('T1', 'spinous'), ('T2', 'spinous'), ('T3', 'spinous')], insertion=('skull', 'mastoid_superior_nuchal')),
    dict(name='splenius_cervicis', origins=[(f'T{i}', 'spinous') for i in (3, 4, 5, 6)], insertion=('C1', 'tp')),
]

def required_keys(side):
    ks = set()
    for sp in FANS: ks |= {key(b, r, side) for b, r in sp['origins']}; ks.add(key(*sp['insertion'], side))
    return sorted(ks, key=str)

def build_neck(binding, patches, side):
    out, bad = {}, []
    for sp in FANS:
        need = [key(b, r, side) for b, r in sp['origins']] + [key(*sp['insertion'], side)]
        if any(k not in patches for k in need): bad.append(sp['name']); continue
        try:
            if sp.get('per_point'):   # one origin polyline: rows k -> insertion fraction k/(K-1) (two-headed SCM as two sheets)
                (ob, orr), = sp['origins']
                out[sp['name']] = path_band(binding, [(ob, orr), sp['insertion']], side, patches, h_mid=0.008)
            else:
                out[sp['name']] = fan(binding, sp['origins'], sp['insertion'], side, patches, thickness=0.005)
        except BandInvalid as e: bad.append(f"{sp['name']} INVALID: {e}")
    return out, bad
