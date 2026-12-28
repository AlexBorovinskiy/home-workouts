import unittest, numpy as np, adapter_iface as A, slots_group1 as G, ql_param as Q

def synth_binding():
    tr = A.synthetic_track(5)
    names = [f's{i:03d}' for i in range(A.N_SLOTS)]
    for k, i in G.SLOTS.items(): names[i] = k
    return A.Binding(tr, names)

def synth_patches(side):
    sx = -1 if side == 'L' else 1; K = 4
    line = lambda c, d: np.array(c) + np.linspace(-0.5, 0.5, K)[:, None] * np.array(d)
    p = {(f'hip_{side}', 'crest_inner_lip'): line([0, 0, 0.06 * sx], [0, 0, 0.03]),
         (f'rib12_{side}', 'rib12_inferoanterior'): line([0, -0.12, 0.05 * sx], [0, 0, 0.03])}
    for L in ('L2', 'L3', 'L4'):
        p[(L, f'tp_{side}_inferolateral')] = line([0, -0.01, 0.04 * sx], [0, 0.005, 0])
        p[(L, f'tp_{side}_superolateral')] = line([0, 0.01, 0.04 * sx], [0, 0.005, 0])
    return p

class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = synth_binding()
        cls.res = {s: Q.build_ql(cls.b, synth_patches(s), s) for s in ('L', 'R')}
    def test_all_bands_built(self):
        for s, (bands, missing) in self.res.items():
            self.assertEqual(missing, []); self.assertEqual(len(bands), 7)
    def test_closed_finite_outward(self):
        for s, (bands, _) in self.res.items():
            for name, (v, f) in bands.items():
                c = Q.mesh_checks(v, f)
                self.assertTrue(c['closed'], name); self.assertTrue(c['finite'], name); self.assertTrue(c['outward'], name)
                self.assertEqual(v.shape[0], A.T_SAMPLES)
    def test_ends_follow_own_bone(self):
        bands, _ = self.res['R']; v, f = bands['iliocostal']
        ns, K = 12, 4
        mid_origin = 0.5 * (v[:, 0 * K + 1] + v[:, ns * K + 0 * K + 1])    # top/bottom average on the origin row
        exp = self.b.position('hip_R', synth_patches('R')[('hip_R', 'crest_inner_lip')][1])
        self.assertLess(np.abs(mid_origin - exp).max(), 1e-12)
        mid_ins = 0.5 * (v[:, (ns - 1) * K + 1] + v[:, ns * K + (ns - 1) * K + 1])
        exp = self.b.position('rib12_R', synth_patches('R')[('rib12_R', 'rib12_inferoanterior')][1])
        self.assertLess(np.abs(mid_ins - exp).max(), 1e-12)
    def test_missing_patch_reported(self):
        p = synth_patches('L'); del p[('L3', 'tp_L_superolateral')]
        bands, missing = Q.build_ql(self.b, p, 'L')
        self.assertEqual(missing, ['lumbocostal_L3']); self.assertEqual(len(bands), 6)
    def test_no_common_centre(self):
        ends = {(ba, pa) for _, ba, pa, _, _ in Q.QL_BANDS['R']} | {(bb, pb) for _, _, _, bb, pb in Q.QL_BANDS['R']}
        self.assertGreaterEqual(len(ends), 8)   # crest, rib XII, 2 corners x 3 TPs
    def test_bad_polylines(self):
        with self.assertRaises(ValueError): Q.band_mesh(self.b, 'hip_R', np.zeros((3, 3)), 'rib12_R', np.zeros((4, 3)))

if __name__ == '__main__':
    unittest.main()
