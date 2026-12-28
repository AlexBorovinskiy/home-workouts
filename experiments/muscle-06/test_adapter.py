import unittest, numpy as np, adapter_iface as A, slots_group1 as G

class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tr = A.synthetic_track(1); cls.b = A.Binding(cls.tr)
    def test_roundtrip(self):
        rng = np.random.default_rng(2)
        err = max(self.b.roundtrip_error(s, rng.uniform(-1, 2, 3)) for s in range(A.N_SLOTS))
        self.assertLess(err, 5e-15)
    def test_rigid_follow(self):
        p, q = np.array([0.1, 1.0, 0.0]), np.array([0.12, 1.05, 0.03])
        d0 = np.linalg.norm(p - q)
        d = np.linalg.norm(self.b.position(5, self.b.local(5, p)) - self.b.position(5, self.b.local(5, q)), axis=1)
        self.assertLess(np.abs(d - d0).max(), 1e-14)
    def test_column_major_roundtrip(self):
        self.assertTrue(np.array_equal(A.from_column_major(A.to_column_major(self.tr)), self.tr))
    def test_negatives(self):
        tr = self.tr
        bad = {'transposed': tr.transpose(0, 1, 3, 2).copy(), 'float32': tr.astype(np.float32),
               'nan': tr.copy(), 'mm': tr.copy(), 'mirror': tr.copy(), 'frozen': np.repeat(tr[:1], A.T_SAMPLES, 0),
               'lost_sample': tr[:-1]}
        bad['nan'][3, 7, 0, 0] = np.nan; bad['mm'][..., :3, 3] *= 1000; bad['mirror'][..., :3, 2] *= -1
        for k, v in bad.items():
            self.assertTrue(A.validate(v), k)
        self.assertEqual(A.validate(tr), [])
    def test_side_swap_detectable_by_hash(self):
        sw = self.tr.copy(); sw[:, [127, 128]] = sw[:, [128, 127]]
        self.assertNotEqual(A.sha256_track(sw), A.sha256_track(self.tr))
    def test_slots(self):
        ids = list(G.SLOTS.values()); self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all(0 <= i < A.N_SLOTS for i in ids))
        for m, role, bones, d in G.LANDMARKS:
            for b in bones: self.assertIn(b, G.SLOTS, (m, b))
    def test_paired_sides(self):
        for k in G.SLOTS:
            if k.endswith('_L'): self.assertIn(k[:-2] + '_R', G.SLOTS)

if __name__ == '__main__':
    unittest.main()
