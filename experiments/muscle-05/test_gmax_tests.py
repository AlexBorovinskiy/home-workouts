import sys, os, unittest, numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'muscle-06'))
import gmax_tests as G, adapter_iface as A

def box(lo, hi, n=6):
    """Closed axis-aligned box surface, outward faces, (V,3), (F,3)."""
    import itertools
    lo, hi = np.array(lo, float), np.array(hi, float); V, F = [], []
    def quad(p0, du, dv):
        base = len(V)
        for i in range(n + 1):
            for j in range(n + 1): V.append(p0 + du * i / n + dv * j / n)
        for i in range(n):
            for j in range(n):
                a = base + i * (n + 1) + j; b = a + 1; c = a + n + 2; d = a + n + 1
                F.extend([(a, d, c), (a, c, b)])
    d = hi - lo; ex, ey, ez = np.array([d[0], 0, 0]), np.array([0, d[1], 0]), np.array([0, 0, d[2]])
    quad(lo, ey, ex); quad(lo + ez, ex, ey); quad(lo, ex, ez); quad(lo + ey, ez, ex); quad(lo, ez, ey); quad(lo + ex, ey, ez)
    return np.array(V), np.array(F)

def ident_binding(names=('hip_R', 'sacrum')):
    tr = np.zeros((3, 160, 4, 4)); tr[..., :3, :3] = np.eye(3); tr[..., 3, 3] = 1; tr[1:, :, 0, 3] = 1e-4
    nm = [f's{i}' for i in range(160)]; nm[128], nm[107] = 'hip_R', 'sacrum'
    b = A.Binding.__new__(A.Binding); b.M = tr; b.names = nm; b.index = {k: i for i, k in enumerate(nm)}; b.aliases = {}
    return b

class T(unittest.TestCase):
    def test_point_tri_dist_exact(self):
        A_, B_, C_ = np.array([[0, 0, 0.]]), np.array([[1, 0, 0.]]), np.array([[0, 1, 0.]])
        P = np.array([[0.2, 0.2, 0.5], [2, 0, 0], [-1, -1, 0], [0.5, 0.5, 0]])
        self.assertTrue(np.allclose(G.point_tri_dist(P, A_, B_, C_), [0.5, 1.0, np.sqrt(2), 0.0]))
    def test_continuity_finds_gap_position_and_extent(self):
        V, F = box([0, 0, 0], [0.1, 0.02, 0.03]); b = ident_binding()
        verts = np.repeat(V[None], 3, 0)
        line = np.array([[0.0, -0.001, 0.015], [0.2, -0.001, 0.015]])       # first half 1 mm below the box, second half beyond it
        segs = [dict(name='posterior crest', kind='bone', bone='hip_R', polyline=line),
                dict(name='sacrotuberous ligament', kind='soft', bone=None, polyline=None)]
        r = G.origin_continuity(b, segs, verts, F, [0, 2], [0.002, 0.02], n_per_seg=101)
        s0 = r[0][0]['by_tolerance'][0.002]
        self.assertEqual(s0['n_gaps'], 1); self.assertAlmostEqual(s0['gaps'][0]['end'], 1.0); self.assertAlmostEqual(s0['gaps'][0]['start'], 0.51, places=2)
        self.assertEqual(r[0][0]['by_tolerance'][0.02]['n_gaps'], 1)
        self.assertTrue(r[0][1]['status'].startswith('UNKNOWN'))
    def test_coverage_local_bins(self):
        gm, gf = box([0, 0, 0], [0.09, 0.05, 0.01])                       # 'GMed' slab
        xm, xf = box([0.06, 0.0, 0.015], [0.09, 0.05, 0.03])                # 'GMax' covers only the last third along +X, above +Z
        r = G.normal_coverage(gm, gf, xm, xf, axis_world=[1, 0, 0], n_bins=3)
        cov = [b['covered_fraction'] for b in r['bins']]
        self.assertLess(cov[0], 0.05); self.assertLess(cov[1], 0.2); self.assertGreater(cov[2], 0.1)
        r2 = G.normal_coverage(gm, gf, xm, xf, axis_world=[1, 0, 0], n_bins=3, max_dist_m=0.001)
        self.assertEqual(r2['faces_hit'], 0)                                 # gap 5 mm > 1 mm limit

class Fixed(unittest.TestCase):
    def test_fixed_groups_do_not_migrate(self):
        gm, gf = box([0, 0, 0], [0.09, 0.05, 0.01]); xm, xf = box([0.06, 0.0, 0.015], [0.09, 0.05, 0.03])
        groups, edges, fsha = G.reference_groups(gm, gf, [1, 0, 0], 3)
        moved = gm.copy(); moved[gm[:, 0] > 0.08, 0] += 0.04                # stretch the posterior end of 'GMed'
        a = G.normal_coverage(moved, gf, xm, xf, axis_world=[1, 0, 0])          # per-pose ranges: faces migrate
        b = G.normal_coverage(moved, gf, xm, xf, groups=groups, ref_faces_sha=fsha)                 # fixed membership from reference
        ref = G.normal_coverage(gm, gf, xm, xf, groups=groups, ref_faces_sha=fsha)
        self.assertTrue(b['fixed_groups'] and not a['fixed_groups'])
        self.assertEqual([x['area'] > 0 for x in b['bins']], [True, True, True])
        self.assertNotAlmostEqual(a['bins'][1]['covered_fraction'], b['bins'][1]['covered_fraction'], places=3)
        self.assertAlmostEqual(ref['bins'][0]['covered_fraction'], b['bins'][0]['covered_fraction'], places=12)   # anterior band untouched
    def test_fixed_weights_and_topology_guard(self):
        gm, gf = box([0, 0, 0], [0.09, 0.05, 0.01]); xm, xf = box([0.06, 0.0, 0.015], [0.09, 0.05, 0.03])
        groups, _, fsha = G.reference_groups(gm, gf, [1, 0, 0], 3)
        w = np.ones(len(gf)); r = G.normal_coverage(gm, gf, xm, xf, groups=groups, weights=w, ref_faces_sha=fsha)
        self.assertTrue(r['fixed_weights'])
        with self.assertRaises(ValueError): G.normal_coverage(gm, gf, xm, xf, groups=groups[:-1], ref_faces_sha=fsha)
    def test_permuted_faces_refused(self):
        # Nord #8162024217: same face count, permuted order changes band shares silently -> must be refused
        gm, gf = box([0, 0, 0], [0.09, 0.05, 0.01]); xm, xf = box([0.06, 0.0, 0.015], [0.09, 0.05, 0.03])
        groups, _, fsha = G.reference_groups(gm, gf, [1, 0, 0], 3)
        perm = np.random.default_rng(0).permutation(len(gf))
        with self.assertRaises(ValueError): G.normal_coverage(gm, gf[perm], xm, xf, groups=groups, ref_faces_sha=fsha)
        with self.assertRaises(ValueError): G.normal_coverage(gm, gf, xm, xf, groups=groups)          # no identity given
        rot = gf[:, [1, 2, 0]]                                                                      # same triangles, rotated winding start
        with self.assertRaises(ValueError): G.normal_coverage(gm, rot, xm, xf, groups=groups, ref_faces_sha=fsha)

if __name__ == '__main__':
    unittest.main()
