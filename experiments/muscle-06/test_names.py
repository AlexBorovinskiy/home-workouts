"""Full source names + short aliases (Lead #8154652940): build_ql / span_profile / neighbour checks must work
when the binding carries the unchanged source names (slots.json) and the QL code uses short names."""
import unittest, numpy as np, adapter_iface as A, slots_group1 as G, ql_param as Q, test_ql as TQ

SHORT = ['hip_L', 'hip_R', 'rib12_L', 'rib12_R', 'L2', 'L3', 'L4']

def full_names():
    names = [f'SRC_{i:03d}_bone' for i in range(A.N_SLOTS)]            # stand-in source names, order unchanged
    return names, {s: names[G.SLOTS[s]] for s in SHORT}

class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tr = A.synthetic_track(5, amp=0.07)
        names, cls.alias = full_names()
        cls.bf = A.Binding(cls.tr, names, aliases=cls.alias)
        cls.bs = TQ.synth_binding()                                          # short names written into the list
        TQ._B = cls.bs
        cls.P = {s: TQ.synth_patches(s, cls.bs) for s in 'LR'}
    def test_short_without_alias_fails_clearly(self):
        names, _ = full_names(); b = A.Binding(self.tr, names)
        with self.assertRaises(KeyError) as e: b.local('hip_R', [0, 0, 0])
        self.assertIn('alias', str(e.exception))
    def test_build_ql_with_full_names_matches_short(self):
        for s in 'LR':
            bf, mf, if_ = Q.build_ql(self.bf, self.P[s], s)
            bs, ms, is_ = Q.build_ql(self.bs, self.P[s], s)
            self.assertEqual((sorted(bf), mf, sorted(if_)), (sorted(bs), ms, sorted(is_)))
            for n in bf: self.assertLess(np.abs(bf[n][0] - bs[n][0]).max(), 1e-12, n)
    def test_span_and_neighbors_with_full_names(self):
        F = [0, 113, 120, 135, 150, 157, 270]
        for s in 'LR':
            a = Q.span_profile(self.bf, self.P[s], s, F)['measured']; b = Q.span_profile(self.bs, self.P[s], s, F)['measured']
            self.assertEqual(a.keys(), b.keys())
            for k in a: self.assertAlmostEqual(a[k]['rel_range_all'], b[k]['rel_range_all'], places=12)
            self.assertEqual(Q.neighbor_check(self.P[s], s)['problems'], [])
    def test_alias_side_swap_rejected(self):
        names, al = full_names(); bad = dict(al); bad['hip_L'], bad['hip_R'] = al['hip_R'], al['hip_L']
        with self.assertRaises(ValueError): A.Binding(self.tr, names, aliases=bad)
    def test_alias_to_unknown_name_rejected(self):
        names, al = full_names(); bad = dict(al); bad['L3'] = 'nope'
        with self.assertRaises(KeyError): A.Binding(self.tr, names, aliases=bad)
    def test_negative_index_still_rejected(self):
        with self.assertRaises(IndexError): self.bf.local(-1, [0, 0, 0])

if __name__ == '__main__':
    unittest.main()
