import unittest, numpy as np, real_bones as RB, test_bonehub_landmarks as TB

class FakeBones:
    def __init__(self, d): self.d = {k: RB.BL.facets(TB.refine(v, 3)) for k, v in d.items()}
    def get(self, b): return self.d[b]

class T(unittest.TestCase):
    def test_inside(self):
        B = FakeBones({'L3': TB.box([0, 0, 0], [0.02, 0.02, 0.02])})
        self.assertTrue(RB.inside(B, np.array([[0.01, 0.01, 0.01]]), 'L3')[0])
        self.assertFalse(RB.inside(B, np.array([[0.01, 0.01, 0.05]]), 'L3')[0])
    def test_clear_route_pushes_out_and_keeps_anchors(self):
        # anchors on L1 (top) and L5 (bottom); an obstacle 'L3' sits on the straight line between them
        B = FakeBones({'L1': TB.box([-0.01, 0.10, -0.01], [0.01, 0.12, 0.01]), 'L5': TB.box([-0.01, -0.02, -0.01], [0.01, 0.0, 0.01]),
                       'L3': TB.box([-0.03, 0.04, -0.03], [0.012, 0.07, 0.03])})
        P = {('L1', 'spinous', 'R'): np.array([[-0.011, 0.11, z] for z in (-0.0025, 0, 0.0025)]),
             ('L5', 'spinous', 'R'): np.array([[-0.011, -0.01, z] for z in (-0.0025, 0, 0.0025)])}
        path = [('L1', 'spinous'), ('L5', 'spinous')]; bones = ['L1', 'L3', 'L5']
        h0, _ = RB.path_penetration(B, P, path, 'R', bones); self.assertIn('L3', h0)
        new, add, nvia, rem = RB.route(B, P, path, 'R', bones, [-1.0, 0, 0])
        self.assertEqual(rem, 0); self.assertGreaterEqual(nvia, 1)
        self.assertEqual(new[0], path[0]); self.assertEqual(new[-1], path[-1])
        for k, v in add.items(): self.assertTrue(k[1].startswith('via:')); self.assertLess(v.mean(0)[0], -0.03)

if __name__ == '__main__':
    unittest.main()

class ViaKeys(unittest.TestCase):                        # Lead #8192621474 / #8193045953
    def test_repeat_pass_keys_unique_and_band_builds(self):
        import spine_param as S
        bad = 0
        for hh in range(14, 29, 1):
            for x0 in (-0.009, -0.011, -0.013):
                mid = 0.05
                B = FakeBones({'L1': TB.box([-0.008, 0.10, -0.01], [0.01, 0.12, 0.01]), 'L5': TB.box([-0.008, -0.02, -0.01], [0.01, 0.0, 0.01]),
                               'L3': TB.box([-0.03, mid - hh / 1000, -0.03], [0.012, mid + hh / 1000, 0.03])})
                P = {('L1', 'spinous', 'R'): np.array([[x0, 0.11, z] for z in (-0.0025, 0, 0.0025)]),
                     ('L5', 'spinous', 'R'): np.array([[x0, -0.01, z] for z in (-0.0025, 0, 0.0025)])}
                path = [('L1', 'spinous'), ('L5', 'spinous')]
                new, add, nvia, rem = RB.route(B, P, path, 'R', ['L1', 'L3', 'L5'], [-1.0, 0, 0])
                Q = dict(P); Q.update(add)
                if RB.check_route(Q, new, 'R'): bad += 1
                ks = [S.key(b, r, 'R') for b, r in new]; self.assertEqual(len(ks), len(set(ks)))
        self.assertEqual(bad, 0)

class EndInputs(unittest.TestCase):                      # Nord #8193288828
    def test_ragged_is_bandinvalid(self):
        import spine_param as S
        from ql_param import BandInvalid
        for v in ([[0, 0, 0], [0, 1]], [['a', 0, 0], [0, 0, 1]]):
            with self.assertRaises(BandInvalid): S.get_patch({'k': v}, 'k')
    def test_short_insertion_rejected(self):
        import spine_param as S
        from ql_param import BandInvalid
        with self.assertRaises(BandInvalid): S.get_insertion({'k': np.zeros((3, 3))}, 'k')
        with self.assertRaises(BandInvalid): S.get_insertion({'k': np.zeros((1, 3))}, 'k')
        self.assertEqual(len(S.get_insertion({'k': np.array([[0, 0, 0], [0.001, 0, 0]])}, 'k')), 2)
