"""Controls for topology_gate (QA #8297673003 fixture classes, independently built here)."""
import unittest, numpy as np, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import topology_gate as TG
from check_exact_reciprocal import box


def join(*ms):
    V = []; F = []; n = 0
    for v, f in ms: V.append(v); F.append(f + n); n += len(v)
    return np.concatenate(V), np.concatenate(F)


class TestGate(unittest.TestCase):
    def v(self, m): return TG.gate(*m)['verdict']
    def test_single_valid(self): self.assertEqual(self.v(box((0, 0, 0), (1, 1, 1))), 'VALID')
    def test_disjoint_valid(self): self.assertEqual(self.v(join(box((0, 0, 0), (1, 1, 1)), box((2, 0, 0), (3, 1, 1)))), 'VALID')
    def test_open_invalid(self):
        v, f = box((0, 0, 0), (1, 1, 1)); r = TG.gate(v, f[:-1]); self.assertEqual(r['verdict'], 'INVALID'); self.assertIn('T3_edges_incidence_ne_2', r['failing'])
    def test_duplicated_faces_invalid(self):
        v, f = box((0, 0, 0), (1, 1, 1)); r = TG.gate(v, np.concatenate([f, f])); self.assertEqual(r['verdict'], 'INVALID'); self.assertIn('T2_duplicate_index_faces', r['failing'])
    def test_coincident_shells_invalid(self):
        r = TG.gate(*join(box((0, 0, 0), (1, 1, 1)), box((0, 0, 0), (1, 1, 1)))); self.assertEqual(r['verdict'], 'INVALID'); self.assertIn('T2_duplicate_geometric_faces', r['failing'])
    def test_overlapping_outward_invalid(self):
        r = TG.gate(*join(box((0, 0, 0), (1, 1, 1)), box((0.5, 0.2, 0.3), (1.5, 0.8, 0.7)))); self.assertEqual(r['verdict'], 'INVALID'); self.assertIn('T5_self_strict', r['failing'])
    def test_nested_outward_invalid(self):
        r = TG.gate(*join(box((0, 0, 0), (1, 1, 1)), box((0.3, 0.3, 0.3), (0.6, 0.6, 0.6)))); self.assertEqual(r['verdict'], 'INVALID'); self.assertIn('T6_orientation_vs_depth', r['failing'])
    def test_cavity_valid(self):
        iv, iff = box((0.3, 0.3, 0.3), (0.6, 0.6, 0.6)); r = TG.gate(*join(box((0, 0, 0), (1, 1, 1)), (iv, iff[:, ::-1]))); self.assertEqual(r['verdict'], 'VALID'); self.assertEqual(r['T6_cavities'], 1)
    def test_two_nested_cavities_invalid(self):   # outward host, inward shell, inward shell inside it (QA #8299677467)
        a = box((0, 0, 0), (1, 1, 1)); b = box((0.2, 0.2, 0.2), (0.8, 0.8, 0.8)); c = box((0.4, 0.4, 0.4), (0.6, 0.6, 0.6))
        r = TG.gate(*join(a, (b[0], b[1][:, ::-1]), (c[0], c[1][:, ::-1]))); self.assertEqual(r['verdict'], 'INVALID'); self.assertIn('T6_orientation_vs_depth', r['failing'])
    def test_alternating_island_valid(self):   # outward / inward cavity / outward island
        a = box((0, 0, 0), (1, 1, 1)); b = box((0.2, 0.2, 0.2), (0.8, 0.8, 0.8)); c = box((0.4, 0.4, 0.4), (0.6, 0.6, 0.6))
        r = TG.gate(*join(a, (b[0], b[1][:, ::-1]), c)); self.assertEqual(r['verdict'], 'VALID'); self.assertEqual(r['T6_max_depth'], 2)
    def test_pinched_vertex_invalid(self):   # two boxes sharing one corner vertex index
        a = box((0, 0, 0), (1, 1, 1)); b = box((1, 1, 1), (2, 2, 2)); V = np.concatenate([a[0], b[0]]); F = np.concatenate([a[1], b[1] + 8]); F[F == 8] = 6
        r = TG.gate(V, F); self.assertEqual(r['verdict'], 'INVALID'); self.assertIn('T4_nonmanifold_vertices', r['failing'])
    def test_flipped_face_invalid(self):
        v, f = box((0, 0, 0), (1, 1, 1)); f = f.copy(); f[0] = f[0, ::-1]; r = TG.gate(v, f); self.assertEqual(r['verdict'], 'INVALID'); self.assertIn('T3_directed_edges_repeated', r['failing'])


if __name__ == '__main__':
    unittest.main()
