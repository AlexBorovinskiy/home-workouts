import unittest, numpy as np, adapter_iface as A, slots_group1 as G, ql_param as Q

FRAMES = [0, 113, 120, 135, 150, 157, 270]

def synth_binding():
    tr = A.synthetic_track(5)
    names = [f's{i:03d}' for i in range(A.N_SLOTS)]
    for k, i in G.SLOTS.items(): names[i] = k
    return A.Binding(tr, names)

def synth_patches(side):
    """Synthetic local polylines (metres) for tests only; real patches come from Lead/Nord masks."""
    sx = -1 if side == 'L' else 1; K = 4
    line = lambda c, dvec: np.array(c, float) + np.linspace(-0.5, 0.5, K)[:, None] * np.array(dvec, float)
    p = {(f'hip_{side}', 'crest'): line([0, 0, 0.06 * sx], [0, 0, 0.03]),
         (f'rib12_{side}', 'rib'): line([0, -0.12, 0.05 * sx], [0, 0, 0.03])}
    for L in ('L2', 'L3', 'L4'):
        p[(L, 'upper', side)] = line([0, 0.01, 0.04 * sx], [0, 0.004, 0.002 * sx])
        p[(L, 'lower', side)] = line([0, -0.01, 0.04 * sx], [0, 0.004, 0.002 * sx])
        p[(L, 'MLF', side)] = line([-0.006, 0.0, 0.046 * sx], [0, 0.004, 0])
        p[(L, 'psoas', side)] = line([0.008, 0.0, 0.03 * sx], [0, 0.004, 0])
    return p

class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reg = Q.load_lead(); cls.b = synth_binding()
        cls.res = {s: Q.build_ql(cls.b, synth_patches(s), s, cls.reg) for s in ('L', 'R')}
    def test_lead_registry_matches_slots(self):
        for k, v in self.reg['slots'].items(): self.assertEqual(G.SLOTS[k], v, k)
        self.assertEqual(self.reg['frames'], FRAMES)
    def test_three_families_seven_bands_per_side(self):
        for s, (bands, missing) in self.res.items():
            self.assertEqual(missing, []); self.assertEqual(len(bands), 7)
            fam = {n.split('_')[0] for n in bands}
            self.assertEqual(fam, {'iliocostal', 'iliolumbar', 'lumbocostal'})
    def test_families_have_different_bony_ends(self):
        for s in ('L', 'R'):
            ends = {k: {(ba, ra), (bb, rb)} for k, ba, ra, bb, rb in Q.ql_bands(self.reg, s)}
            ic = ends['iliocostal']
            for k, e in ends.items():
                if k != 'iliocostal': self.assertNotEqual(e, ic, k)
            self.assertNotEqual(ends['iliolumbar_L3'], ends['lumbocostal_L3'])
    def test_closed_finite_outward(self):
        for s, (bands, _) in self.res.items():
            for name, (v, f) in bands.items():
                c = Q.mesh_checks(v, f)
                self.assertTrue(c['closed'] and c['finite'] and c['outward'], (s, name))
                self.assertEqual(v.shape[0], A.T_SAMPLES)
    def test_ends_follow_own_bone(self):
        bands, _ = self.res['R']; v, f = bands['lumbocostal_L3']; ns, K = 12, 4
        P = synth_patches('R')
        mid0 = 0.5 * (v[:, 1] + v[:, ns * K + 1])
        self.assertLess(np.abs(mid0 - self.b.position('L3', P[('L3', 'upper', 'R')][1])).max(), 1e-12)
        mid1 = 0.5 * (v[:, (ns - 1) * K + 1] + v[:, ns * K + (ns - 1) * K + 1])
        self.assertLess(np.abs(mid1 - self.b.position('rib12_R', P[('rib12_R', 'rib')][1])).max(), 1e-12)
    def test_deformation_between_ends(self):
        for s in ('L', 'R'):
            sp = Q.span_profile(self.b, synth_patches(s), s, FRAMES, self.reg)
            self.assertEqual(len(sp), 7)
            for name, r in sp.items():
                self.assertEqual(r['rel'][0], 0.0)
                self.assertGreater(r['rel_range_all'], 1e-3, name)   # ends on different bones: span is not rigid
    def test_rigid_control_has_zero_deformation(self):
        tr = A.synthetic_track(5); tr[:] = tr[:, :1]          # every bone follows bone 0: no relative motion
        tr[:, :, :3, 3] += np.linspace(0, 0.01, A.T_SAMPLES)[:, None, None]  # avoid 'frozen' rejection
        names = [f's{i:03d}' for i in range(A.N_SLOTS)]
        for k, i in G.SLOTS.items(): names[i] = k
        sp = Q.span_profile(A.Binding(tr, names), synth_patches('R'), 'R', FRAMES, self.reg)
        for r in sp.values(): self.assertLess(r['rel_range_all'], 1e-12)
    def test_neighbor_zones(self):
        for s in ('L', 'R'): self.assertEqual(Q.neighbor_check(synth_patches(s), s, self.reg), [])
        bad = synth_patches('R'); bad[('L3', 'MLF', 'R')] = bad[('L3', 'upper', 'R')].copy()
        self.assertTrue(any('L3' in p for p in Q.neighbor_check(bad, 'R', self.reg)))
        faces = {k: {i} for i, k in enumerate(synth_patches('L'))}; faces[('L2', 'psoas', 'L')] = {faces[('L2', 'upper', 'L')].copy().pop()}
        self.assertTrue(any('share faces' in p for p in Q.neighbor_check(synth_patches('L'), 'L', self.reg, faces)))
        miss = synth_patches('L'); del miss[('L4', 'psoas', 'L')]
        self.assertTrue(any('missing' in p for p in Q.neighbor_check(miss, 'L', self.reg)))
    def test_missing_patch_reported(self):
        p = synth_patches('L'); del p[('L3', 'upper', 'L')]
        bands, missing = Q.build_ql(self.b, p, 'L', self.reg)
        self.assertEqual(missing, ['lumbocostal_L3'])
    def test_bad_polylines(self):
        with self.assertRaises(ValueError): Q.band_mesh(self.b, 'hip_R', np.zeros((3, 3)), 'rib12_R', np.zeros((4, 3)))

if __name__ == '__main__':
    unittest.main()
