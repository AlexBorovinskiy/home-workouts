import unittest, numpy as np, synth_helpers as H, adapter_iface as A, slots_group1 as G, fan_param as Fp, spine_param as S, ql_param as Q

def centre(name):
    sx = -1 if name.endswith('_L') else 1
    if name in Y: return np.array([-0.03, Y[name], 0.0])
    if name.startswith('rib'): n = int(name[3:].split('_')[0]); return np.array([0.03, 0.34 - 0.028 * n, 0.1 * sx])
    return {'scapula': [-0.04, 0.26, 0.12 * sx], 'humerus': [0.02, 0.2, 0.2 * sx], 'hip': [-0.02, -0.17, 0.07 * sx],
            'clavicle': [0.04, 0.33, 0.08 * sx]}.get(name.split('_')[0], [0, 0, 0])

def binding():
    names = [f's{i:03d}' for i in range(A.N_SLOTS)]
    for k, i in G.SLOTS.items(): names[i] = k
    return H.named_binding(H.articulated_track(centre))

Y = {**{f'T{i}': 0.36 - 0.03 * i for i in range(1, 13)}, **{f'L{i}': -0.03 * i for i in range(1, 6)}, 'sacrum': -0.18}

def synth_patches(side, b, K=4):
    """Coherent WORLD layout at k0 (column along +Y, scapula lateral, humerus further lateral), then local."""
    sx = -1 if side == 'L' else 1; P = {}
    def put(k, c, d):
        W = np.array(c, float) + np.linspace(-1, 1, K)[:, None] * np.array(d, float)
        bone = k[0]; P[k] = np.array([b.local(S.slot_of(bone, side) if bone in S.VERT else bone, p) for p in W])
    for k in Fp.required_keys(side):
        bone, reg = k[0], k[1]
        if bone in S.VERT: put(k, [-0.05, Y[bone], 0.004 * sx], [0, 0.003, 0]); continue
        if bone.startswith('hip'): put(k, [-0.03, -0.17, 0.07 * sx], [0, 0.004, 0]); continue
        if bone.startswith('rib'):
            n = int(bone[3:].split('_')[0]); y = 0.34 - 0.028 * n
            put(k, {'outer': [0.02, y, 0.12 * sx], 'outer_anterior': [0.06, y, 0.08 * sx], 'cartilage': [0.09, y, 0.03 * sx]}[reg], [0, 0.003, 0]); continue
        if bone.startswith('scapula'):
            c, d = {'spine_acromion': ([-0.06, 0.30, 0.16 * sx], [0, -0.01, 0.03 * sx]), 'spine_medial': ([-0.06, 0.24, 0.08 * sx], [0, -0.005, 0.01 * sx]),
                    'medial_border': ([-0.06, 0.22, 0.07 * sx], [0, -0.05, 0]), 'medial_border_costal': ([-0.04, 0.22, 0.075 * sx], [0, -0.06, 0]),
                    'coracoid': ([0.05, 0.31, 0.15 * sx], [0, -0.003, 0.003 * sx])}[reg]
            put(k, c, d); continue
        if bone.startswith('humerus'):
            put(k, {'intertubercular_floor': [0.02, 0.22, 0.2 * sx], 'lateral_lip': [0.03, 0.24, 0.205 * sx]}[reg], [0, -0.015, 0]); continue
        raise KeyError(k)
    return P

class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = binding(); cls.P = {s: synth_patches(s, cls.b) for s in 'LR'}
        cls.out = {s: Fp.build_fans(cls.b, cls.P[s], s) for s in 'LR'}
    def test_built(self):
        for s, (o, miss) in self.out.items():
            self.assertEqual(len(o) + len(miss), len(Fp.fan_specs()))
            for m in miss: self.assertIn('INVALID', m)
            self.assertEqual(miss, [], s)
    def test_closed(self):
        for s, (o, _) in self.out.items():
            for n, (v, f) in o.items():
                c = Q.mesh_checks(v, f); self.assertTrue(c['closed'] and c['finite'] and c['outward'], (s, n))
    def test_rows_follow_bones(self):
        o, _ = self.out['R']; name = 'rhomboid_major'
        v, f = o[name]; sp = next(x for x in Fp.fan_specs() if x['name'] == name); nu = 7; R = len(sp['origins'])
        for i, (bone, reg) in enumerate(sp['origins']):
            mid = 0.5 * (v[:, i * nu] + v[:, R * nu + i * nu])
            exp = self.b.position(S.slot_of(bone, 'R'), self.P['R'][S.key(bone, reg, 'R')].mean(0))
            self.assertLess(np.abs(mid - exp).max(), 1e-12)
    def test_crossed_rows_rejected(self):
        P = {k: v.copy() for k, v in self.P['R'].items()}
        a, c = S.key('T2', 'spinous', 'R'), S.key('T5', 'spinous', 'R'); P[a], P[c] = P[c], P[a]   # swap origins -> crossing fan
        o, miss = Fp.build_fans(self.b, P, 'R')
        self.assertTrue(any(m.startswith('rhomboid_major INVALID') or m.startswith('trapezius') for m in miss))
    def test_no_deltoid(self):
        self.assertFalse(any('deltoid' in sp['name'] for sp in Fp.fan_specs()))

if __name__ == '__main__':
    unittest.main()
