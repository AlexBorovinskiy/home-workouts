import unittest, numpy as np, synth_helpers as H, neck_param as N, spine_param as S, ql_param as Q

Y = {**{f'C{i}': 0.57 - 0.022 * i for i in range(1, 8)}, **{f'T{i}': 0.40 - 0.025 * i for i in range(1, 13)}}

def centre(n):
    sx = -1 if n.endswith('_L') else 1; b = n.split('_')[0]
    if n in Y: return np.array([-0.02, Y[n], 0.0])
    return {'skull': [0.0, 0.66, 0.0], 'sternum': [0.08, 0.36, 0.0], 'clavicle': [0.06, 0.38, 0.07 * sx],
            'rib1': [0.03, 0.37, 0.06 * sx], 'rib2': [0.03, 0.345, 0.08 * sx]}.get(b, [0, 0, 0])

def neck_flex(deg):
    def extra(n, ph):
        b = n.split('_')[0]
        if b == 'skull' or (b.startswith('C') and b[1:].isdigit()):
            k = 1.0 if b == 'skull' else (8 - int(b[1:])) / 7.0              # upper segments rotate more
            return ([0, 0, 1.0], -np.radians(deg) * k * ph, [-0.02, Y['C7'], 0.0])   # forward flexion of the head/neck
        return None
    return extra

PTS = {('sternum', 'manubrium_anterior'): ([0.09, 0.365, 0.012], [0, 0, 0.003]),
       ('clavicle', 'medial_third'): ([0.075, 0.385, 0.04], [0, 0, 0.006]),
       ('skull', 'mastoid'): ([-0.005, 0.61, 0.05], [0, 0, 0.003]), ('skull', 'superior_nuchal_lateral'): ([-0.02, 0.62, 0.045], [0, 0, 0.006]),
       ('skull', 'mastoid_superior_nuchal'): ([-0.03, 0.615, 0.04], [0, 0.004, 0.006]),
       ('rib1', 'scalene_tubercle'): ([0.03, 0.375, 0.05], [-0.003, 0, 0]), ('rib1', 'upper_surface_posterior'): ([0.005, 0.38, 0.06], [-0.006, 0, 0]),
       ('rib2', 'outer_surface'): ([-0.005, 0.355, 0.075], [0.006, 0, 0]), ('C1', 'tp'): ([-0.005, Y['C1'], 0.04], [0, 0, 0.003])}
for i in range(2, 8):
    PTS[(f'C{i}', 'tp_anterior')] = ([0.005, Y[f'C{i}'], 0.028], [0, 0.003, 0]); PTS[(f'C{i}', 'tp_posterior')] = ([-0.008, Y[f'C{i}'], 0.03], [0, 0.003, 0])
for t in ('C7', 'T1', 'T2', 'T3', 'T4', 'T5', 'T6'): PTS[(t, 'spinous')] = ([-0.06, Y[t], 0.004], [0, 0.003, 0])

def patches(b, side):
    sx = -1 if side == 'L' else 1; P = {}
    for (bone, reg), (c, d) in PTS.items():
        k = S.key(bone, reg, side)
        if k not in N.required_keys(side): continue
        c = np.array(c) * [1, 1, sx]; d = np.array(d) * [1, 1, sx]; W = c + np.linspace(-1, 1, 3)[:, None] * d
        P[k] = np.array([b.local(S.slot_of(bone, side), q) for q in W])
    return P

class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = H.named_binding(H.articulated_track(centre, rel_deg=2.0, flex_deg=10.0, extra=neck_flex(35.0)))
        cls.out = {s: N.build_neck(cls.b, patches(cls.b, s), s) for s in 'LR'}
    def test_keys(self):
        for s in 'LR': self.assertEqual(sorted(patches(self.b, s), key=str), N.required_keys(s))
    def test_built(self):
        for s, (o, bad) in self.out.items(): self.assertEqual(bad, [], s); self.assertEqual(len(o), len(N.FANS))
    def test_closed(self):
        for s, (o, _) in self.out.items():
            for n, (v, f) in o.items():
                c = Q.mesh_checks(v, f); self.assertTrue(c['closed'] and c['finite'] and c['outward'], (s, n))
    def test_jaw_never_used(self):
        for sp in N.FANS:
            for b, _ in sp['origins'] + [sp['insertion']]: self.assertNotEqual(b, 'jaw')
    def test_insertion_order_matters(self):
        # the same scalenus anterior with the insertion polyline reversed relative to the origin order folds and is
        # rejected, not re-sorted (ordering contract for masks)
        P = patches(self.b, 'R'); k = S.key('rib1', 'scalene_tubercle', 'R'); P[k] = P[k][::-1].copy()
        o, bad = N.build_neck(self.b, P, 'R')
        self.assertTrue(any(x.startswith('scalenus_anterior INVALID') for x in bad))
    def test_scm_shortens_in_flexion(self):
        P = patches(self.b, 'R')
        a = self.b.position('sternum', P[S.key('sternum', 'manubrium_anterior', 'R')].mean(0))
        m = self.b.position('skull', P[S.key('skull', 'mastoid', 'R')].mean(0))
        L = np.linalg.norm(m - a, axis=1); self.assertLess(L[135], L[0])     # geometry only

if __name__ == '__main__':
    unittest.main()
