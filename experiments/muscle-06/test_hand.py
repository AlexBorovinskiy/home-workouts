import unittest, numpy as np, synth_helpers as H, hand_param as Hp, spine_param as S, ql_param as Q
import slots_group1 as G

# WORLD k0: forearm hangs along -Y, palm faces +X (anterior), thumb lateral (+Z*side); wrist at y = -0.25
CARP = ['capitate', 'hamate', 'lunate', 'trapezoid', 'pisiform', 'triquetrum', 'scaphoid', 'trapezium']
def centre(n):
    sx = -1 if n.endswith('_L') else 1; b = n.rsplit('_', 1)[0]
    if b in ('humerus',): return np.array([0, 0.15, 0.19 * sx])
    if b in ('radius', 'ulna'): return np.array([0, -0.12, (0.205 if b == 'radius' else 0.18) * sx])
    if b in CARP: return np.array([0, -0.27, 0.19 * sx])
    dz = {1: 0.025, 2: 0.012, 3: 0.0, 4: -0.012, 5: -0.024}
    for pre, y in (('mc', -0.31), ('pp', -0.36), ('mp', -0.39), ('dp', -0.41)):
        if b.startswith(pre) and b[len(pre):].isdigit(): return np.array([0, y, (0.19 + dz[int(b[len(pre):])]) * sx])
    return np.zeros(3)

def wrist(deg):
    hand = set(CARP) | {f'{p}{i}' for p in ('mc', 'pp', 'mp', 'dp') for i in range(1, 6)}
    def extra(n, ph):
        b = n.rsplit('_', 1)[0]; sx = -1 if n.endswith('_L') else 1
        if b in hand: return ([0, 0, 1.0], np.radians(deg) * ph, [0, -0.25, 0.19 * sx])     # wrist flexion (palm toward +X)
        return None
    return extra

def pt(bone, reg, sx):
    c = centre(f'{bone}_R') * np.array([1, 1, 1]); c[2] *= sx
    off = {'palmar': [0.012, 0, 0], 'dorsal': [-0.012, 0, 0], 'base_palmar': [0.008, 0.012, 0], 'base_dorsal': [-0.008, 0.012, 0],
           'head_palmar': [0.009, -0.012, 0], 'head_dorsal': [-0.009, -0.012, 0], 'shaft_palmar': [0.007, 0, 0], 'shaft_dorsal': [-0.007, 0, 0],
           'base_lateral': [0, 0.012, 0.008 * sx],
           'medial_epicondyle_cfo': [0.01, -0.13, -0.035 * sx], 'lateral_epicondyle_ceo': [-0.008, -0.13, 0.035 * sx],
           'lateral_supracondylar_lower': [-0.008, -0.1, 0.036 * sx],
           'distal_anterior_flexor': [0.012, -0.12, -0.012 * sx], 'distal_dorsal_extensor': [-0.012, -0.12, -0.012 * sx],
           'distal_lateral': [0, -0.115, 0.01 * sx], 'dorsal_tubercle': [-0.013, -0.11, -0.004 * sx], 'anterior_mid': [0.01, 0, 0],
           'posterior_mid': [-0.01, 0, 0], 'distal_anterior': [0.011, -0.11, 0], 'distal_dorsal': [-0.011, -0.11, 0], 'posterior_distal': [-0.01, -0.07, 0]}[reg]
    return c + np.array(off)

def patches(b, side):
    sx = -1 if side == 'L' else 1; P = {}
    for k in Hp.required_keys(side):
        bone, reg = (k[0], k[1]) if len(k) == 2 else (k[0], k[1])
        bname = bone.rsplit('_', 1)[0]
        c = pt(bname, reg, sx); W = c + np.linspace(-1, 1, 3)[:, None] * np.array([0, 0, 0.0015 * sx])
        P[k] = np.array([b.local(S.slot_of(bone, side), q) for q in W])
    return P

class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = H.named_binding(H.articulated_track(centre, rel_deg=1.0, flex_deg=5.0, extra=wrist(40.0)))
        cls.out = {s: Hp.build_hand(cls.b, patches(cls.b, s), s) for s in 'LR'}
    def test_slots_exist(self):
        for s in 'LR':
            for k in Hp.required_keys(s): self.assertIn(S.slot_of(k[0], s), G.SLOTS, k)
    def test_built(self):
        for s, (o, bad) in self.out.items(): self.assertEqual(bad, [], s); self.assertEqual(len(o), len(Hp.specs()))
    def test_closed(self):
        for s, (o, _) in self.out.items():
            for n, (v, f) in o.items():
                c = Q.mesh_checks(v, f); self.assertTrue(c['closed'] and c['finite'] and c['outward'], (s, n))
    def test_thumb_has_no_middle_phalanx(self):
        for sp in Hp.specs():
            for b, _ in sp['path']: self.assertNotEqual(b, 'mp1')
    def test_flexor_path_shortens_in_wrist_flexion(self):
        P = patches(self.b, 'R'); sp = next(x for x in Hp.specs() if x['name'] == 'flexor_digitorum_profundus.middle')
        pts = [self.b.position(S.slot_of(bn, 'R'), P[S.key(bn, rg, 'R')].mean(0)) for bn, rg in sp['path']]
        L = sum(np.linalg.norm(b_ - a_, axis=1) for a_, b_ in zip(pts[:-1], pts[1:]))
        self.assertLess(L[135], L[0])
        sp = next(x for x in Hp.specs() if x['name'] == 'extensor_digitorum.middle')
        pts = [self.b.position(S.slot_of(bn, 'R'), P[S.key(bn, rg, 'R')].mean(0)) for bn, rg in sp['path']]
        L = sum(np.linalg.norm(b_ - a_, axis=1) for a_, b_ in zip(pts[:-1], pts[1:]))
        self.assertGreater(L[135], L[0])

if __name__ == '__main__':
    unittest.main()
