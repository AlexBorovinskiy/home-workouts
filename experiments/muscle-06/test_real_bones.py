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
