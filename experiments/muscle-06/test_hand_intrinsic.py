import unittest, numpy as np, synth_helpers as H, hand_param as Hp, spine_param as S, ql_param as Q, slots_group1 as G
import test_hand as TH

DZ = {1: 0.025, 2: 0.012, 3: 0.0, 4: -0.012, 5: -0.024}
def mcp(deg):
    """synthetic MCP flexion of digits 2-5 and thumb MCP/IP; C itself keeps the fingers fixed (Lead #8185738930)."""
    def extra(n, ph):
        b = n.rsplit('_', 1)[0]; sx = -1 if n.endswith('_L') else 1
        for pre in ('pp', 'mp', 'dp'):
            if b.startswith(pre) and b[2:].isdigit():
                d = int(b[2:]); return ([0, 0, 1.0], np.radians(deg) * ph, [0, -0.335, (0.19 + DZ[d]) * sx])
        return None
    return extra

def pt(bone, reg, sx):
    c = TH.centre(f'{bone}_R'); c[2] *= sx; r = 0.006 * sx
    off = {'tubercle_palmar': [0.012, 0, 0.004 * sx], 'hook_palmar': [0.013, 0, -0.006 * sx], 'palmar': [0.012, 0, 0],
           'base_radial': [0.003, 0.012, r], 'base_ulnar': [0.003, 0.012, -r], 'base_palmar': [0.008, 0.012, 0],
           'shaft_radial': [0.003, 0, r], 'shaft_ulnar': [0.003, 0, -r], 'shaft_palmar': [0.007, 0, 0]}
    return c + np.array(off[reg])

def patches(b, side):
    """Each end gets a short rung across its band's chord (chord x palmar normal), signed toward +Z*side so both
    ends of a band are ordered the same way. Fixture only."""
    sx = -1 if side == 'L' else 1; P = {}
    for sp in Hp.intrinsic_specs():
        (ba, ra), (bb, rb) = sp['path'][0], sp['path'][-1]
        ch = pt(bb, rb, sx) - pt(ba, ra, sx); r = np.cross(ch, [1.0, 0, 0])
        if np.linalg.norm(r) < 1e-9: r = np.array([0, 0, 1.0])
        r = r / np.linalg.norm(r); r = r if r[2] * sx >= 0 else -r
        for bone, reg in sp['path']:
            k = S.key(bone, reg, side)
            if k in P: continue
            W = pt(bone, reg, sx) + np.linspace(-1, 1, 3)[:, None] * (0.0012 * r)
            P[k] = np.array([b.local(S.slot_of(k[0], side), q) for q in W])
    return P

class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = H.named_binding(H.articulated_track(TH.centre, rel_deg=0.5, flex_deg=5.0, extra=mcp(30.0)))
        cls.out = {s: Hp.build_intrinsic(cls.b, patches(cls.b, s), s) for s in 'LR'}
    def test_slots(self):
        for s in 'LR':
            for k in Hp.intrinsic_required_keys(s): self.assertIn(S.slot_of(k[0], s), G.SLOTS, k)
    def test_built(self):
        for s, (o, bad) in self.out.items(): self.assertEqual(bad, [], s); self.assertEqual(len(o), len(Hp.intrinsic_specs()))
    def test_counts(self):
        names = [x['name'] for x in Hp.intrinsic_specs()]
        self.assertEqual(sum(n.startswith('dorsal_interosseous') for n in names), 8)
        self.assertEqual(sum(n.startswith('palmar_interosseous') for n in names), 3)
        self.assertEqual(len(Hp.INTRINSIC_SKIPPED), 4)
        for sp in Hp.intrinsic_specs():
            for b_, _ in sp['path']: self.assertNotEqual(b_, 'mp1')
    def test_closed(self):
        for s, (o, _) in self.out.items():
            for n, (v, f) in o.items():
                c = Q.mesh_checks(v, f); self.assertTrue(c['closed'] and c['finite'] and c['outward'], (s, n))
    def test_dorsal_heads_face_each_other(self):
        for sp in Hp.intrinsic_specs():
            if sp['name'].startswith('dorsal_interosseous_2'):
                self.assertIn(sp['path'][0], [('mc2', 'shaft_ulnar'), ('mc3', 'shaft_radial')])

if __name__ == '__main__':
    unittest.main()
