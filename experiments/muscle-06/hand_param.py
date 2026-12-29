"""MUSCLE-06 group 5c: forearm muscles that reach the wrist and digits (flexor and extensor compartments).
Experimental reconstruction, attachments not_confirmed. Long tendons get via points at the distal forearm
(retinaculum level: radius/ulna) and on the carpus so that wrist flexion/extension does not cut through bone; these
are display paths, not tendon-sheath models. In C the hand moves as one block with fingers fixed (Lead
#8185738930): wrist motion is tested on synthetic tracks only. Intrinsic hand muscles are not built here.
Textbook topology (StatPearls forearm muscles / compartments, NBK536975, NBK539784)."""
from ql_param import BandInvalid
from spine_param import key, path_band

DIG = {2: 'index', 3: 'middle', 4: 'ring', 5: 'little'}
FLEX_VIA = [('radius', 'distal_anterior_flexor'), ('capitate', 'palmar')]     # flexor retinaculum / carpal tunnel level
EXT_VIA = [('radius', 'distal_dorsal_extensor'), ('capitate', 'dorsal')]       # extensor retinaculum level

def specs():
    s = [
        dict(name='flexor_carpi_radialis', path=[('humerus', 'medial_epicondyle_cfo'), ('radius', 'distal_anterior_flexor'), ('trapezium', 'palmar'), ('mc2', 'base_palmar')]),
        dict(name='flexor_carpi_ulnaris', path=[('humerus', 'medial_epicondyle_cfo'), ('ulna', 'distal_anterior'), ('pisiform', 'palmar')]),
        dict(name='palmaris_longus', path=[('humerus', 'medial_epicondyle_cfo'), ('radius', 'distal_anterior_flexor'), ('capitate', 'palmar')], note='inserts into the palmar aponeurosis (soft); the carpal via point is its display end; may be absent'),
        dict(name='flexor_pollicis_longus', path=[('radius', 'anterior_mid'), ('radius', 'distal_anterior_flexor'), ('trapezium', 'palmar'), ('mc1', 'shaft_palmar'), ('dp1', 'base_palmar')]),
        dict(name='extensor_carpi_radialis_longus', path=[('humerus', 'lateral_supracondylar_lower'), ('radius', 'distal_dorsal_extensor'), ('mc2', 'base_dorsal')]),
        dict(name='extensor_carpi_radialis_brevis', path=[('humerus', 'lateral_epicondyle_ceo'), ('radius', 'distal_dorsal_extensor'), ('mc3', 'base_dorsal')]),
        dict(name='extensor_carpi_ulnaris', path=[('humerus', 'lateral_epicondyle_ceo'), ('ulna', 'distal_dorsal'), ('mc5', 'base_dorsal')]),
        dict(name='abductor_pollicis_longus', path=[('ulna', 'posterior_mid'), ('radius', 'distal_lateral'), ('mc1', 'base_lateral')]),
        dict(name='extensor_pollicis_brevis', path=[('radius', 'posterior_mid'), ('radius', 'distal_lateral'), ('pp1', 'base_dorsal')]),
        dict(name='extensor_pollicis_longus', path=[('ulna', 'posterior_mid'), ('radius', 'dorsal_tubercle'), ('mc1', 'shaft_dorsal'), ('dp1', 'base_dorsal')]),
    ]
    for d in (2, 3, 4, 5):
        s.append(dict(name=f'flexor_digitorum_superficialis.{DIG[d]}', path=[('humerus', 'medial_epicondyle_cfo')] + FLEX_VIA + [(f'mc{d}', 'head_palmar'), (f'mp{d}', 'shaft_palmar')]))
        s.append(dict(name=f'flexor_digitorum_profundus.{DIG[d]}', path=[('ulna', 'anterior_mid')] + FLEX_VIA + [(f'mc{d}', 'head_palmar'), (f'pp{d}', 'shaft_palmar'), (f'dp{d}', 'base_palmar')]))
        s.append(dict(name=f'extensor_digitorum.{DIG[d]}', path=[('humerus', 'lateral_epicondyle_ceo')] + EXT_VIA + [(f'mc{d}', 'head_dorsal'), (f'pp{d}', 'dorsal'), (f'mp{d}', 'base_dorsal')],
                      note='extensor expansion to middle/distal phalanges not modelled; ends at the middle phalanx base'))
    s.append(dict(name='extensor_digiti_minimi', path=[('humerus', 'lateral_epicondyle_ceo'), ('ulna', 'distal_dorsal'), ('capitate', 'dorsal'), ('mc5', 'head_dorsal'), ('pp5', 'dorsal')]))
    s.append(dict(name='extensor_indicis', path=[('ulna', 'posterior_distal'), ('radius', 'distal_dorsal_extensor'), ('capitate', 'dorsal'), ('mc2', 'head_dorsal'), ('pp2', 'dorsal')]))
    return s

def required_keys(side):
    ks = set()
    for sp in specs(): ks |= {key(b, r, side) for b, r in sp['path']}
    return sorted(ks, key=str)

def build_hand(binding, patches, side):
    out, bad = {}, []
    for sp in specs():
        if any(key(b, r, side) not in patches for b, r in sp['path']): bad.append(sp['name']); continue
        try: out[sp['name']] = path_band(binding, sp['path'], side, patches, h_end=0.0015, h_mid=0.004)
        except BandInvalid as e: bad.append(f"{sp['name']} INVALID: {e}")
    return out, bad
