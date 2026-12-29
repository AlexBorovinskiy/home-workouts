import unittest, numpy as np, bonehub_landmarks as B

def box(lo, hi):
    lo, hi = np.array(lo, float), np.array(hi, float); V = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
    F = [[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1], [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]]
    return V[np.array(F)]

def refine(tris, n=4):
    for _ in range(n):
        a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]; ab, bc, ca = (a + b) / 2, (b + c) / 2, (c + a) / 2
        tris = np.concatenate([np.stack(t, 1) for t in ((a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca))])
    return tris

class T(unittest.TestCase):
    def test_tp_corners(self):
        tris = np.concatenate([box([-0.01, -0.01, -0.02], [0.01, 0.01, 0.02]), box([-0.004, -0.004, 0.02], [0.004, 0.004, 0.05])]); tris = refine(tris)
        cen, nrm, ar = B.facets(tris); c = np.average(cen, axis=0, weights=ar)
        u = B.tp_corner(cen, nrm, ar, c, np.array([0, 0, 1.0]), 'upper', 0.006, 0.3)
        l = B.tp_corner(cen, nrm, ar, c, np.array([0, 0, 1.0]), 'lower', 0.006, 0.3)
        self.assertGreater(u[1], l[1]); self.assertGreater(min(u[2], l[2]), 0.04)
    def test_outward_normals(self):
        cen, nrm, ar = B.facets(box([0, 0, 0], [1, 1, 1]))
        self.assertTrue(np.all(np.einsum('ij,ij->i', nrm, cen - 0.5) > 0))
    def test_spread(self):
        s, med = B.spread_mm([np.zeros(3), np.array([0.001, 0, 0]), None]); self.assertAlmostEqual(s, 0.5, 6)

if __name__ == '__main__':
    unittest.main()
