import unittest, numpy as np, test_ql as t, ql_sensitivity as S, synth_helpers as H

def centre(n):
    sx = -1 if n.endswith('_L') else 1
    if n.startswith('hip'): return np.array([0, 0.0, 0.07 * sx])
    if n.startswith('rib12'): return np.array([0, 0.14, 0.06 * sx])
    if n in ('L2', 'L3', 'L4'): return np.array([-0.01, {'L4': 0.06, 'L3': 0.082, 'L2': 0.104}[n], 0.0])
    return np.zeros(3)

class T(unittest.TestCase):
    def test_zero_shift_is_identity_and_change_grows(self):
        b = H.named_binding(H.articulated_track(centre, rel_deg=3.0)); t._B = b; P = t.synth_patches('R', b)
        r = S.study(b, P, 'R', [0.0, 0.002, 0.011], n_trials=8, seed=1); r.pop('base_rel_range')
        self.assertEqual(r[0.0]['span_range_change_median'], 0.0); self.assertEqual(r[0.0]['valid_fraction_min'], 1.0)
        self.assertLess(r[0.002]['span_range_change_rel_median'], r[0.011]['span_range_change_rel_median'])
        self.assertEqual(r[0.002]['trials_with_empty_measurement'], 0)
    def test_common_directions(self):
        import ql_sensitivity as S2
        d1 = S2.directions(['a', 'b'], 3, 5); d2 = S2.directions(['a', 'b'], 3, 5)
        self.assertTrue(all(np.allclose(d1[i][k][0], d2[i][k][0]) for i in range(3) for k in 'ab'))
        P = {'a': np.zeros((2, 3)), 'b': np.zeros((2, 3))}
        x = S2.perturbed(P, 0.002, d1[0], 'fixed'); y = S2.perturbed(P, 0.011, d1[0], 'fixed')
        self.assertTrue(np.allclose(y['a'] / 0.011, x['a'] / 0.002))           # same direction, scaled magnitude

if __name__ == '__main__':
    unittest.main()
