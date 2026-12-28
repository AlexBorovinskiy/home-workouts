import unittest, numpy as np, synth_helpers as H, wrap_param as W, spine_param as S, ql_param as Q

def centre(name):
    sx = -1 if name.endswith('_L') else 1
    return {'scapula': [-0.05, 0.25, 0.13 * sx], 'humerus': [0.0, 0.27, 0.19 * sx]}.get(name.split('_')[0], [0, 0, 0])

C = lambda sx: np.array([0.0, 0.29, 0.19 * sx]); R = 0.03

def layout(sx):
    """WORLD k0 layout (+X anterior, +Y up, +Z lateral*side): fossae medial to the head, insertions on the head's
    far side so that the cuff paths contact the sphere. Each origin row is ordered so the fan does not fold."""
    c = C(sx); L = {}
    row = lambda p0, p1, n: [np.array(p0) + (np.array(p1) - np.array(p0)) * k / (n - 1) for k in range(n)]
    for i, p in zip('abcd', row([-0.05, 0.33, 0.10 * sx], [-0.01, 0.335, 0.12 * sx], 4)): L[('scapula', f'supraspinous_fossa_{i}')] = p
    for i, p in zip('abcde', row([-0.07, 0.31, 0.10 * sx], [-0.07, 0.21, 0.10 * sx], 5)): L[('scapula', f'infraspinous_fossa_{i}')] = p
    for i, p in zip('abc', row([-0.06, 0.24, 0.13 * sx], [-0.06, 0.20, 0.135 * sx], 3)): L[('scapula', f'lateral_border_upper_{i}')] = p
    for i, p in zip('abcde', row([0.03, 0.31, 0.10 * sx], [0.03, 0.21, 0.10 * sx], 5)): L[('scapula', f'subscapular_fossa_{i}')] = p
    for i, p in zip('abc', row([-0.05, 0.16, 0.10 * sx], [-0.04, 0.15, 0.11 * sx], 3)): L[('scapula', f'inferior_angle_{i}')] = p
    ins = {'greater_tubercle_superior': ([0.005, 0.31, 0.215 * sx], [0.004, 0, 0]),
           'greater_tubercle_middle': ([-0.012, 0.295, 0.222 * sx], [0, -0.004, 0]),
           'greater_tubercle_inferior': ([-0.015, 0.275, 0.218 * sx], [0, -0.003, 0]),
           'lesser_tubercle': ([0.025, 0.285, 0.215 * sx], [0, -0.004, 0]),
           'medial_lip_intertubercular': ([0.015, 0.21, 0.19 * sx], [0, -0.006, 0])}
    return L, ins

def patches(b, side):
    sx = -1 if side == 'L' else 1; L, ins = layout(sx); P = {}
    for (bone, reg), p in L.items():
        Wd = p + np.linspace(-1, 1, 3)[:, None] * np.array([0, 0, 0.002 * sx])
        P[S.key(bone, reg, side)] = np.array([b.local(S.slot_of(bone, side), q) for q in Wd])
    for reg, (c, d) in ins.items():
        Wd = np.array(c) + np.linspace(-1, 1, 4)[:, None] * np.array(d)
        P[S.key('humerus', reg, side)] = np.array([b.local(S.slot_of('humerus', side), q) for q in Wd])
    return P

class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = H.named_binding(H.articulated_track(centre, rel_deg=3.0)); cls.out = {}
        for side in 'LR':
            sx = -1 if side == 'L' else 1; hs = S.slot_of('humerus', side)
            R0 = cls.b.M[0, cls.b._slot(hs), :3, :3]
            axes = {'superior_axis': R0.T @ np.array([0, 1.0, 0]), 'posterior_axis': R0.T @ np.array([-1.0, 0, 0]),
                    'anterior_axis': R0.T @ np.array([1.0, 0, 0])}
            sphere = (cls.b.local(hs, C(sx)), R)
            cls.out[side] = (W.build_cuff(cls.b, patches(cls.b, side), side, sphere, axes), sphere)
    def test_all_built(self):
        for side, ((o, bad), _) in self.out.items():
            self.assertEqual(bad, [], side); self.assertEqual(len(o), len(W.ROTATOR_CUFF))
    def test_closed_and_outside(self):
        for side, ((o, _), sphere) in self.out.items():
            Cw = self.b.position(S.slot_of('humerus', side), sphere[0])
            for n, (v, f) in o.items():
                c = Q.mesh_checks(v, f); self.assertTrue(c['closed'] and c['finite'] and c['outward'], (side, n))
                half = v.shape[1] // 2; mid = 0.5 * (v[:, :half] + v[:, half:])
                self.assertGreaterEqual(np.linalg.norm(mid - Cw[:, None], axis=-1).min(), R * (1 - 1e-6), (side, n))
    def test_cuff_contacts_head(self):
        for side, ((o, _), sphere) in self.out.items():
            Cw = self.b.position(S.slot_of('humerus', side), sphere[0])
            for n in ('supraspinatus', 'infraspinatus', 'subscapularis'):
                v, f = o[n]; half = v.shape[1] // 2; mid = 0.5 * (v[:, :half] + v[:, half:])
                self.assertLess(np.linalg.norm(mid - Cw[:, None], axis=-1).min(), R * (1 + 1e-6), (side, n))

if __name__ == '__main__':
    unittest.main()
