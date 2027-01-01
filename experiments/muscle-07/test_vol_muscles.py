import os, sys, unittest, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vol_muscles as VM

class Union(unittest.TestCase):
    def test_variable_radius_counterexample(self):        # Anatomy #8288760417
        G = VM.Grid([-0.02, -0.02, -0.02], [0.02, 0.02, 0.02], 0.001); lo = np.zeros(3, int); shp = np.array(G.shape)
        C = np.array([[0, 0, 0], [0.003, 0, 0]]); R = np.array([0.002, 0.00795])
        m = VM.union_of_balls(C, R, G, lo, shp); n = VM.nearest_criterion(C, R, G, lo, shp); i = G.idx([0, 0.003, 0])
        self.assertTrue(m[tuple(i)]); self.assertFalse(n[tuple(i)])
    def test_matches_exhaustive(self):                    # Nord #8289034782 style control
        rng = np.random.default_rng(42); G = VM.Grid([0, 0, 0], [0.05, 0.05, 0.05], 0.001); shp = np.array(G.shape); lo = np.zeros(3, int)
        C = rng.uniform(0.005, 0.045, (150, 3)); R = rng.uniform(0.001, 0.006, 150)
        m = VM.union_of_balls(C, R, G, lo, shp)
        X = G.world(np.stack(np.meshgrid(*[np.arange(s) for s in shp], indexing='ij'), -1).reshape(-1, 3))
        ref = np.zeros(len(X), bool)
        for c, r in zip(C, R): ref |= ((X - c) ** 2).sum(1) <= r * r
        self.assertEqual(int((m.reshape(-1) ^ ref).sum()), 0)

if __name__ == '__main__': unittest.main()
