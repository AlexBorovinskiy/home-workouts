"""Regression for #8186916230 / #8187469096 / #8188115634: axis validation, K mismatch kept per band,
whole-cell normal check (Lead's purely synthetic control, no model data)."""
import unittest, numpy as np, geom_checks as GC, preview_manifest as PM, ql_param as Q
import test_ql as TQ

def lead_cell(K):
    xs = np.arange(K) * 12.0; xs[-1] = 12.0 * (K - 1)
    A = np.stack([xs, np.zeros(K), np.zeros(K)], 1)
    B = A.copy(); B[:, 1] = 100.0; B[-1] = [12.0 * (K - 2) + 1.0, 88.0, 0.0]
    return A * 1e-3, B * 1e-3

class Axis(unittest.TestCase):
    def test_seeds_bad_axis(self):
        for ax in ([0, 0, 0], [np.nan, 0, 1], [np.inf, 0, 0], [1, 0]):
            with self.assertRaises(ValueError): PM.seeds_to_polyline(np.eye(3), ax)
    def test_seeds_k_one(self):                                    # Nord #8188945824 residual note
        for K in (1, 0, -1, 2.0, True):
            with self.assertRaises(ValueError): PM.seeds_to_polyline(np.eye(3), [1, 0, 0], K=K)
        self.assertEqual(len(PM.seeds_to_polyline(np.eye(3), [1, 0, 0], K=2)), 2)
    def test_seeds_bad_points(self):
        P = np.eye(3); P[1, 1] = np.nan
        with self.assertRaises(ValueError): PM.seeds_to_polyline(P, [1, 0, 0])
    def test_faces_bad_axis(self):
        V = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0.]]); F = np.array([[0, 1, 2], [1, 3, 2]])
        for ax in ([0, 0, 0], [np.inf, 0, 0], [np.nan, 1, 0]):
            with self.assertRaises(ValueError): PM.faces_to_polyline(V, F, [0, 1], ax)
        with self.assertRaises(ValueError): PM.faces_to_polyline(V, F, [0, 1], [1, 0, 0], K=1)
        self.assertIsNone(PM.faces_to_polyline(V, F, [], [1, 0, 0]))
    def test_match_k(self):
        self.assertEqual(PM.match_k(np.zeros((6, 3))), 6)
        with self.assertRaises(ValueError): PM.match_k(np.zeros((1, 3)))

class MixedK(unittest.TestCase):
    def test_mismatch_rejects_band_not_call(self):
        b = TQ.synth_binding()
        for side in 'LR':
            P = TQ.synth_patches(side, b)
            for k in list(P):
                if k[1] in ('crest', 'rib'): P[k] = np.linspace(P[k][0], P[k][-1], 6)
            bands, missing, invalid = Q.build_ql(b, P, side)       # must not raise
            self.assertGreater(len(invalid), 0)
            self.assertTrue(all('mismatch' in v for v in invalid.values()), invalid)
            self.assertEqual(len(bands) + len(missing) + len(invalid), 7)
    def test_one_malformed_end(self):
        b = TQ.synth_binding(); P = TQ.synth_patches('R', b)
        k = next(k for k in P if k[1] == 'rib'); P[k] = P[k][:1]
        bands, missing, invalid = Q.build_ql(b, P, 'R')
        self.assertTrue(any('malformed' in v for v in invalid.values())); self.assertGreater(len(bands), 0)

class WholeCell(unittest.TestCase):
    def test_lead_control_rejected(self):
        for K in (4, 6):
            for flip in (1, -1):
                A, B = lead_cell(K); A[:, 0] *= flip; B[:, 0] *= flip
                nc = GC.normal_consistency(A, B)
                self.assertGreater(nc['flips'], 0, (K, flip)); self.assertLess(nc['min_norm'], 1e-12)
                self.assertTrue(GC.band_validity(A[None], B[None], [0]))
    def test_lifted_control(self):
        A, B = lead_cell(4); B[-1, 2] += 1.5e-3
        nc = GC.normal_consistency(A, B)
        self.assertGreater(nc['flips'], 0); self.assertGreater(nc['min_norm'], 1e-10)
    def test_rectangle_passes(self):
        for K in (4, 6):
            A = np.stack([np.arange(K) * 12e-3, np.zeros(K), np.zeros(K)], 1); B = A + [0, 0.1, 0]
            nc = GC.normal_consistency(A, B)
            self.assertEqual((nc['flips'], nc['column_flips']), (0, 0)); self.assertGreater(nc['min_norm'], 1e-6)
    def test_min_norm_interior(self):
        self.assertAlmostEqual(GC._min_norm_parallelogram(np.array([1., 1, 0]), np.array([-2., 0, 0]), np.array([0., -2, 0])), 0.0)
        self.assertAlmostEqual(GC._min_norm_parallelogram(np.array([1., 1, 1]), np.array([-2., 0, 0]), np.array([0., -2, 0])), 1.0)

if __name__ == '__main__':
    unittest.main()

class LocalInvalidEverywhere(unittest.TestCase):                    # Nord #8190878700
    def test_hand_mixed_k_is_local(self):
        import test_hand_intrinsic as THI, hand_param as Hp
        THI.T.setUpClass(); b = THI.T.b
        for side in 'LR':
            P = THI.patches(b, side)
            k = next(x for x in P if x[1] == 'shaft_palmar')
            P[k] = np.vstack([P[k], P[k][-1:] + 1e-4])                   # 3 -> 4 points on one end
            out, bad = Hp.build_intrinsic(b, P, side)                     # must not raise
            self.assertTrue(any('mismatch' in x for x in bad), bad); self.assertGreater(len(out), 10)
            P[k] = P[k][:1]
            out, bad = Hp.build_intrinsic(b, P, side)
            self.assertTrue(any('malformed' in x for x in bad), bad)
            P[k] = np.full((3, 3), np.nan)
            out, bad = Hp.build_intrinsic(b, P, side)
            self.assertTrue(any('non-finite' in x for x in bad), bad)
    def test_seeds_k_bounds(self):
        with self.assertRaises(ValueError): PM.seeds_to_polyline(np.eye(3), [1, 0, 0], K=4)
        with self.assertRaises(ValueError): PM.seeds_to_polyline(np.eye(3), [1, 0, 0], K=np.timedelta64(2))
        self.assertEqual(len(PM.seeds_to_polyline(np.eye(3), [1, 0, 0], K=np.int64(3))), 3)
    def test_shared_prefixes(self):
        import hand_param as Hp
        g = {tuple(x['paths']): x['segments'] for x in Hp.shared_prefixes()}
        fdp = tuple(sorted(f'flexor_digitorum_profundus.{d}' for d in ('index', 'middle', 'ring', 'little')))
        self.assertEqual(g[fdp], 2)
        self.assertTrue(any('palmaris_longus' in k for k in g))
