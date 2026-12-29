import unittest, numpy as np, preview_manifest as PM, ql_param as Q, test_ql as TQ

class T(unittest.TestCase):
    def test_manifest_covers_all_band_ends_and_neighbors(self):
        for s in 'LR':
            m = PM.build_manifest(s)
            self.assertEqual(m['status'], 'EXPERIMENTAL-UNREGISTERED')
            ks = {tuple(e['key']) for e in m['keys'].values()}
            for b in m['bands']:
                for k in b['ends']: self.assertIn(tuple(k), ks)
            self.assertEqual(len([k for k in ks if k[1] in ('upper', 'lower', 'MLF', 'psoas')]), 12)
            self.assertTrue(all(e['source'] for e in m['keys'].values()))
    def test_missing_reported_not_invented(self):
        avail = set(map(tuple, (e['key'] for e in PM.build_manifest('R')['keys'].values()))) - {('rib12_R', 'rib')}
        m = PM.build_manifest('R', available=avail)
        self.assertEqual(m['missing'], [['rib12_R', 'rib']])
        self.assertEqual(sorted(m['skipped_bands']), sorted(['iliocostal', 'lumbocostal_L2', 'lumbocostal_L3', 'lumbocostal_L4']))
    def test_faces_to_polyline_orders_along_axis(self):
        # a strip of 20 triangles along +X
        V = []; F = []
        for i in range(11): V += [[i * 0.001, 0, 0], [i * 0.001, 0.002, 0]]
        for i in range(10): a = 2 * i; F += [[a, a + 2, a + 1], [a + 1, a + 2, a + 3]]
        P = PM.faces_to_polyline(np.array(V), np.array(F), range(len(F)), [1, 0, 0], K=4)
        self.assertEqual(len(P), 4); self.assertTrue(np.all(np.diff(P[:, 0]) > 0))
        Pn = PM.faces_to_polyline(np.array(V), np.array(F), range(len(F)), [-1, 0, 0], K=4)
        self.assertTrue(np.all(np.diff(Pn[:, 0]) < 0))
        self.assertIsNone(PM.faces_to_polyline(np.array(V), np.array(F), [], [1, 0, 0]))
    def test_seeds_to_polyline(self):
        P = PM.seeds_to_polyline([[0.03, 0, 0], [0.01, 0, 0], [0.02, 0, 0]], [1, 0, 0])
        self.assertTrue(np.allclose(P[:, 0], [0.01, 0.02, 0.03]))
        self.assertIsNone(PM.seeds_to_polyline([[0, 0, 0]], [1, 0, 0]))
    def test_converted_polylines_feed_build_ql(self):
        # synthetic: convert dense synthetic patches through the seed rule along a consistent axis and build
        b = TQ.synth_binding(); TQ._B = b; P = TQ.synth_patches('R', b)
        P2 = {k: PM.seeds_to_polyline(v, [0, 0, 1.0]) for k, v in P.items()}   # synthetic layout runs along +Z
        bands, miss, inv = Q.build_ql(b, P2, 'R')
        self.assertEqual(len(bands) + len(inv) + len(miss), 7); self.assertEqual(miss, [])
    def test_single_ordering_convention(self):
        self.assertEqual(set(PM.ORDER_AXES.values()), {'medial_to_lateral'})
    def test_mixed_conventions_rejected(self):
        b = TQ.synth_binding(); TQ._B = b; P = TQ.synth_patches('R', b)
        P2 = {k: PM.seeds_to_polyline(v, [0, 0, 1.0]) for k, v in P.items()}
        P2[('rib12_R', 'rib')] = P2[('rib12_R', 'rib')][::-1].copy()          # rib ordered the other way
        bands, miss, inv = Q.build_ql(b, P2, 'R')
        self.assertTrue({'iliocostal', 'lumbocostal_L2', 'lumbocostal_L3', 'lumbocostal_L4'} <= set(inv))
    def test_manifest_hash_stable(self):
        self.assertEqual(PM.build_manifest('L')['manifest_sha256'], PM.build_manifest('L')['manifest_sha256'])

if __name__ == '__main__':
    unittest.main()
