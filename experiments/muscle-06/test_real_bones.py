import unittest, numpy as np, real_bones as RB, test_bonehub_landmarks as TB

class FakeBones:
    def __init__(self, d): self.d = {k: RB.BL.facets(TB.refine(v, 3)) for k, v in d.items()}
    def get(self, b): return self.d[b]

class T(unittest.TestCase):
    def test_inside(self):
        B = FakeBones({'L3': TB.box([0, 0, 0], [0.02, 0.02, 0.02])})
        self.assertTrue(RB.inside(B, np.array([[0.01, 0.01, 0.01]]), 'L3')[0])
        self.assertFalse(RB.inside(B, np.array([[0.01, 0.01, 0.05]]), 'L3')[0])
    def test_clear_route_pushes_out_and_keeps_anchors(self):
        # anchors on L1 (top) and L5 (bottom); an obstacle 'L3' sits on the straight line between them
        B = FakeBones({'L1': TB.box([-0.01, 0.10, -0.01], [0.01, 0.12, 0.01]), 'L5': TB.box([-0.01, -0.02, -0.01], [0.01, 0.0, 0.01]),
                       'L3': TB.box([-0.03, 0.04, -0.03], [0.012, 0.07, 0.03])})
        P = {('L1', 'spinous', 'R'): np.array([[-0.011, 0.11, z] for z in (-0.0025, 0, 0.0025)]),
             ('L5', 'spinous', 'R'): np.array([[-0.011, -0.01, z] for z in (-0.0025, 0, 0.0025)])}
        path = [('L1', 'spinous'), ('L5', 'spinous')]; bones = ['L1', 'L3', 'L5']
        h0, _ = RB.path_penetration(B, P, path, 'R', bones); self.assertIn('L3', h0)
        new, add, nvia, rem = RB.route(B, P, path, 'R', bones, [-1.0, 0, 0])
        self.assertEqual(rem, 0); self.assertGreaterEqual(nvia, 1)
        self.assertEqual(new[0], path[0]); self.assertEqual(new[-1], path[-1])
        for k, v in add.items(): self.assertTrue(k[1].startswith('via:')); self.assertLess(v.mean(0)[0], -0.03)

if __name__ == '__main__':
    unittest.main()

class ViaKeys(unittest.TestCase):                        # Lead #8192621474 / #8193045953
    def test_repeat_pass_keys_unique_and_band_builds(self):
        import spine_param as S
        bad = 0
        for hh in range(14, 29, 1):
            for x0 in (-0.009, -0.011, -0.013):
                mid = 0.05
                B = FakeBones({'L1': TB.box([-0.008, 0.10, -0.01], [0.01, 0.12, 0.01]), 'L5': TB.box([-0.008, -0.02, -0.01], [0.01, 0.0, 0.01]),
                               'L3': TB.box([-0.03, mid - hh / 1000, -0.03], [0.012, mid + hh / 1000, 0.03])})
                P = {('L1', 'spinous', 'R'): np.array([[x0, 0.11, z] for z in (-0.0025, 0, 0.0025)]),
                     ('L5', 'spinous', 'R'): np.array([[x0, -0.01, z] for z in (-0.0025, 0, 0.0025)])}
                path = [('L1', 'spinous'), ('L5', 'spinous')]
                new, add, nvia, rem = RB.route(B, P, path, 'R', ['L1', 'L3', 'L5'], [-1.0, 0, 0])
                Q = dict(P); Q.update(add)
                if RB.check_route(Q, new, 'R'): bad += 1
                ks = [S.key(b, r, 'R') for b, r in new]; self.assertEqual(len(ks), len(set(ks)))
        self.assertEqual(bad, 0)

class EndInputs(unittest.TestCase):                      # Nord #8193288828
    def test_ragged_is_bandinvalid(self):
        import spine_param as S
        from ql_param import BandInvalid
        for v in ([[0, 0, 0], [0, 1]], [['a', 0, 0], [0, 0, 1]]):
            with self.assertRaises(BandInvalid): S.get_patch({'k': v}, 'k')
    def test_short_insertion_rejected(self):
        import spine_param as S
        from ql_param import BandInvalid
        with self.assertRaises(BandInvalid): S.get_insertion({'k': np.zeros((3, 3))}, 'k')
        with self.assertRaises(BandInvalid): S.get_insertion({'k': np.zeros((1, 3))}, 'k')
        self.assertEqual(len(S.get_insertion({'k': np.array([[0, 0, 0], [0.001, 0, 0]])}, 'k')), 2)

class ScoringContract(unittest.TestCase):                 # QA #8195388522, Lead #8194524910
    def _fixture(self, hh=0.02, x0=-0.011):
        B = FakeBones({'L1': TB.box([-0.008, 0.10, -0.01], [0.01, 0.12, 0.01]), 'L5': TB.box([-0.008, -0.02, -0.01], [0.01, 0.0, 0.01]),
                       'L3': TB.box([-0.03, 0.05 - hh, -0.03], [0.012, 0.05 + hh, 0.03])})
        P = {('L1', 'spinous', 'R'): np.array([[x0, 0.11, z] for z in (-0.0025, 0, 0.0025)]),
             ('L5', 'spinous', 'R'): np.array([[x0, -0.01, z] for z in (-0.0025, 0, 0.0025)])}
        return B, P, [('L1', 'spinous'), ('L5', 'spinous')], ['L1', 'L3', 'L5']
    def test_reported_equals_rescored_for_nondefault_options(self):
        for opts in (dict(), dict(depth=0.001), dict(depth=0.004), dict(anchor_r=0.02), dict(step=0.001)):
            B, P, path, bones = self._fixture()
            new, add, nvia, rem = RB.route(B, P, path, 'R', bones, [-1.0, 0, 0], **opts)
            Q = dict(P); Q.update(add)
            sc = {k: v for k, v in opts.items()}
            self.assertEqual(rem, sum(RB.path_penetration(B, Q, new, 'R', bones, **sc)[0].values()), opts)
    def test_search_sees_what_score_sees(self):
        B, P, path, bones = self._fixture()
        pts, seg, W = RB.scoring_nodes(P, path, 'R'); self.assertEqual(len(pts), len(seg))
        h, n = RB.path_penetration(B, P, path, 'R', bones)
        new, add, nvia, rem = RB.clear_route(B, P, path, 'R', bones, [-1.0, 0, 0])
        if sum(h.values()): self.assertGreater(nvia, 0)
    def test_fan_rows_use_index_parametrisation(self):
        import fan_param as F
        I = np.array([[0, 0, 0], [0.001, 0, 0], [0.002, 0, 0], [0.05, 0, 0.]])       # very uneven spacing
        P = {('T1', 'spinous', 'R'): np.zeros((3, 3)) + [0, 0.1, 0], ('T2', 'spinous', 'R'): np.zeros((3, 3)) + [0, 0.09, 0],
             ('T3', 'spinous', 'R'): np.zeros((3, 3)) + [0, 0.08, 0], ('scapula_R', 'x'): I}
        sp = dict(origins=[('T1', 'spinous'), ('T2', 'spinous'), ('T3', 'spinous')], insertion=('scapula', 'x'))
        R = RB.straight_rows(P, sp, 'R')
        self.assertTrue(np.allclose(R[1, -1], F._interp_polyline(I[None], 0.5)[0]))

class HullWrap(unittest.TestCase):
    def test_rows_projected_outside_and_ordered(self):
        B = FakeBones({'rib1_L': TB.box([-0.1, -0.1, -0.1], [0.1, 0.1, 0.1])})
        c, N, D = RB.thorax_hull(B, margin=0.004, bones_=['rib1_L'])
        rows = np.array([[[x, y, -0.15], [x, y, 0.0], [x, y, 0.15]] for x, y in ((-0.05, 0.12), (0.0, 0.12), (0.05, 0.12))])
        rows[:, 1, 1] = 0.05                                  # middle points inside the box
        S = RB.hull_rows(rows, c, N, D)
        H = S[:, 1] @ N.T + D; self.assertTrue(np.all(H <= 1e-9)); self.assertTrue(np.all(H.max(1) > -1e-9))
        self.assertTrue(np.all(np.diff(S[:, 1, 0]) > 0))       # radial projection keeps the row order
        self.assertTrue(np.allclose(S[:, [0, 2]], rows[:, [0, 2]]))

class ExactIntervals(unittest.TestCase):                  # QA #8198650051 / Nord #8198769973: no between-probe miss
    def _B(self):
        B = FakeBones({'L3': TB.box([-0.01, -0.01, -0.01], [0.01, 0.01, 0.01])}); B.dir = None
        B._tris = {}
        from scipy.spatial import cKDTree
        t = TB.refine(TB.box([-0.01, -0.01, -0.01], [0.01, 0.01, 0.01]), 3); c = t.mean(1)
        B._tris['L3'] = (t, cKDTree(c), float(np.linalg.norm(t - c[:, None], axis=-1).max()))
        return B
    def test_short_shallow_chord_found(self):
        B = self._B()
        # chord clipping a corner: inside part ~0.56 mm long, max depth ~0.28 mm -> found as an interval, below 2 mm
        a, b = np.array([-0.02, 0.0098, 0.0]), np.array([0.02, 0.0098, 0.0])
        iv = RB.inside_intervals(B, a, b, 'L3'); self.assertEqual(len(iv), 1); self.assertAlmostEqual(iv[0][3], 0.02, 3)
        self.assertLess(iv[0][2], 0.0005)
    def test_deep_chord_counted_and_clear_not(self):
        B = self._B()
        n, d, L = RB.deep_intervals(B, np.array([[-0.02, 0.0, 0.0], [0.02, 0.0, 0.0]]), ['L3'], {})
        self.assertEqual(n, 1); self.assertGreater(d, 8.0); self.assertAlmostEqual(L, 20.0, 0)
        self.assertEqual(RB.deep_intervals(B, np.array([[-0.02, 0.03, 0.0], [0.02, 0.03, 0.0]]), ['L3'], {})[0], 0)

class Volumes(unittest.TestCase):
    def test_pt_tri_dist_and_face_toward(self):
        t = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0.]])
        self.assertAlmostEqual(RB._pt_tri_dist(np.array([0.2, 0.2, 1.0]), t), 1.0)
        self.assertAlmostEqual(RB._pt_tri_dist(np.array([1.0, 1.0, 0.0]), t), 0.5 ** 0.5)
        B = FakeBones({'L3': TB.box([-0.01, -0.01, -0.01], [0.01, 0.01, 0.01])})
        q = RB.face_toward(B, 'L3', np.array([0.0, 0.0101, 0.0]), np.array([0.0, 0.0, 0.5]), radius=0.012)
        self.assertGreater(q[2], 0.0099)                      # moved onto the face looking at the target (+z)

class RobustPolyline(unittest.TestCase):                  # v3.1: QA #8200191838 #8201708426, Nord #8202194151
    def _B(self):
        from scipy.spatial import cKDTree
        B = FakeBones({'L3': TB.box([-0.01, -0.01, -0.01], [0.01, 0.01, 0.01])}); t = TB.refine(TB.box([-0.01, -0.01, -0.01], [0.01, 0.01, 0.01]), 3)
        c = t.mean(1); B._tris = {'L3': (t, cKDTree(c), float(np.linalg.norm(t - c[:, None], axis=-1).max()))}; return B
    def test_subdivision_and_direction_invariant(self):
        B = self._B(); ref = None
        for n in (1, 2, 4, 8, 16, 32):
            P = np.array([[-0.02 + 0.04 * k / n, 0.0, 0.0] for k in range(n + 1)])
            for Q in (P, P[::-1]):
                r = RB.polyline_deep(B, Q, ['L3'], {})
                self.assertEqual(r['components'], 1); self.assertLessEqual(abs(r['deep_len_mm'] - 16.0), 0.26); self.assertLessEqual(abs(r['peak_mm'] - 10.0), 0.26)   # one 0.25 mm cell
    def test_anchor_balls_subtracted_pointwise(self):
        B = self._B(); own = {'L3': [np.array([-0.01, 0, 0]), np.array([0.01, 0, 0])]}
        r = RB.polyline_deep(B, np.array([[-0.02, 0, 0], [0.02, 0, 0]]), ['L3'], own)
        self.assertLessEqual(r['deep_len_mm'], 8.0 + 1e-9); self.assertGreaterEqual(r['deep_len_mm'] + r['unknown_len_mm'], 8.0 - 0.26)   # ball-boundary cells -> UNKNOWN
    def test_tangent_and_clear(self):
        B = self._B()
        self.assertEqual(RB.polyline_deep(B, np.array([[-0.02, 0.01, 0.0], [0.02, 0.01, 0.0]]), ['L3'], {})['deep_len_mm'], 0.0)
        self.assertEqual(RB.polyline_deep(B, np.array([[-0.02, 0.03, 0.0], [0.02, 0.03, 0.0]]), ['L3'], {})['inside_len_mm'], 0.0)

class GlobalDistance(unittest.TestCase):                  # v3.2: QA #8205982545
    def _mk(self, t):
        from scipy.spatial import cKDTree
        B = FakeBones({'L3': TB.box([-0.01, -0.01, -0.01], [0.01, 0.01, 0.01])}); B.d = {'L3': RB.BL.facets(t)}; B.get = lambda b: B.d[b]
        c = t.mean(1); B._tris = {'L3': (t, cKDTree(c), float(np.linalg.norm(t - c[:, None], axis=-1).max()))}; return B
    def test_uneven_tessellation_no_false_deep(self):
        box = TB.box([-0.01, -0.01, -0.01], [0.01, 0.01, 0.01]); hi = [6, 7]
        coarse = np.concatenate([TB.refine(np.delete(box, hi, axis=0), 4), box[hi]])
        B = self._mk(coarse)
        for z in (-0.005, 0.0, 0.004):
            self.assertEqual(RB.polyline_deep(B, np.array([[-0.02, 0.0085, z], [0.02, 0.0085, z]]), ['L3'], {})['deep_len_mm'], 0.0)
        p = np.array([0.003, 0.0085, 0.002]); self.assertAlmostEqual(RB.surface_dist(B, 'L3', p[None])[0], 0.0015, 6)
    def test_reversal_identical_and_unknown_flag(self):
        B = self._mk(TB.refine(TB.box([-0.01, -0.01, -0.01], [0.01, 0.01, 0.01]), 4))
        for a, b in (([0.0, 0.0079, 0.0], [0.0, 0.0081, 0.0]), ([-0.02, 0.0, 0.0], [0.0075, 0.0, 0.0]), ([-0.02, 0.003, 0.001], [0.004, -0.002, 0.0])):
            a, b = np.array(a), np.array(b)
            r1, r2 = RB.polyline_deep(B, np.array([a, b]), ['L3'], {}), RB.polyline_deep(B, np.array([b, a]), ['L3'], {})
            self.assertLess(abs(r1.pop('load_raw_mm') - r2.pop('load_raw_mm')), 1e-6); self.assertEqual(r1, r2)   # raw sum: float order only
        r = RB.polyline_deep(B, np.array([[0.0, 0.0079, 0.0], [0.0, 0.0081, 0.0]]), ['L3'], {})
        self.assertGreater(r['deep_len_mm'], 0.0)        # v3.3: an end sample at 2.1 mm proves a deep part; length counted per cell (<= one cell over)

class V33(unittest.TestCase):                             # QA #8208493078, Nord #8207816940
    def test_degenerate_and_permutation(self):
        p = np.array([0.0, 0.001, 0.0])
        for T in (np.array([[[0, 0, 0], [0, 0, 0], [0.02, 0, 0.]]]), np.array([[[-0.01, 0, 0], [0.01, 0, 0], [0.0, 1e-12, 0.]]]),
                  np.array([[[0, 0, 0], [0.02, 0, 0], [0.01, 0.001, 0.]]])):
            ds = [RB.pt_tris_dist(p, T[:, list(perm)])[0] for perm in ((0, 1, 2), (1, 2, 0), (2, 0, 1), (0, 2, 1), (2, 1, 0), (1, 0, 2))]
            self.assertLess(max(ds) - min(ds), 1e-12)
        self.assertAlmostEqual(RB.pt_tris_dist(p, np.array([[[-0.01, 0, 0], [0.01, 0, 0], [0.0, 1e-12, 0.]]]))[0], 0.001, 9)
        self.assertAlmostEqual(RB.pt_tris_dist(np.array([0.005, 0.0005, 0.002]), np.array([[[0, 0, 0], [0.02, 0, 0], [0.01, 0.001, 0.]]]))[0], 0.002, 9)
    def test_lipschitz_unknown(self):
        from scipy.spatial import cKDTree
        t = TB.refine(TB.box([-0.01, -0.01, -0.01], [0.01, 0.01, 0.01]), 4)
        B = FakeBones({'L3': TB.box([-0.01, -0.01, -0.01], [0.01, 0.01, 0.01])}); B.d = {'L3': RB.BL.facets(t)}; B.get = lambda b: B.d[b]
        c = t.mean(1); B._tris = {'L3': (t, cKDTree(c), float(np.linalg.norm(t - c[:, None], axis=-1).max()))}
        line = np.array([[-0.02, 0.0081, 0.0], [0.02, 0.0081, 0.0]])          # true max depth 1.9 mm everywhere inside
        coarse = RB.polyline_deep(B, line, ['L3'], {}, step=0.001)             # bound 1.9 + 0.25 > 2: not provable -> UNKNOWN
        fine = RB.polyline_deep(B, line, ['L3'], {}, step=0.00025)             # bound 1.9 + 0.0625 < 2: proven clear
        self.assertEqual(coarse['deep_len_mm'], 0.0); self.assertGreater(coarse['unknown_len_mm'], 0.0)
        self.assertEqual(fine['deep_len_mm'], 0.0); self.assertEqual(fine['unknown_len_mm'], 0.0)

class MaskCertificate(unittest.TestCase):                 # QA #8209747420
    def test_gap_between_two_balls_not_hidden(self):
        from scipy.spatial import cKDTree
        t = TB.refine(TB.box([-0.01, -0.01, -0.01], [0.01, 0.01, 0.01]), 3)
        B = FakeBones({'L3': TB.box([-0.01, -0.01, -0.01], [0.01, 0.01, 0.01])}); B.d = {'L3': RB.BL.facets(t)}; B.get = lambda b: B.d[b]
        c = t.mean(1); B._tris = {'L3': (t, cKDTree(c), float(np.linalg.norm(t - c[:, None], axis=-1).max()))}
        # segment at 3 mm depth below the +y face; two anchor balls (r = 6 mm) on the surface leave a 0.1 mm gap
        y = 0.007; r = 0.006; dy = 0.003; half = np.sqrt(r ** 2 - dy ** 2); gap = 0.0001
        own = {'L3': [np.array([-(half + gap / 2), 0.01, 0.0]), np.array([half + gap / 2, 0.01, 0.0])]}
        for step in (0.00025, 0.001):
            res = RB.polyline_deep(B, np.array([[-0.003, y, 0.0], [0.003, y, 0.0]]), ['L3'], own, step=step)
            self.assertGreater(res['deep_len_mm'] + res['unknown_len_mm'], 0.0, step)

class Selection(unittest.TestCase):                       # QA #8214777217, Nord #8215640006
    def test_unknown_only_never_beats_clear(self):
        clear = dict(folds=0, deep_edges=0, unknown_edges=0, unknown_any_edges=0, bone_verts_inside=0)
        unk = dict(clear, unknown_edges=3, unknown_any_edges=3); deep = dict(clear, deep_edges=3)
        rows_ok = dict(deep_only=0, mixed=0, unknown_only=0); rows_unk = dict(rows_ok, unknown_only=1)
        for a, b in ((unk, clear), (clear, unk), (deep, clear)):
            best = min([(RB.candidate_score(v, rows_ok), i) for i, v in enumerate((a, b))])[1]
            self.assertIs((a, b)[best], clear)
        self.assertLess(RB.candidate_score(clear, rows_ok), RB.candidate_score(clear, rows_unk))

class Contracts(unittest.TestCase):                       # Nord #8216912505
    def test_unknown_counted_once(self):
        v = dict(folds=0, deep_edges=0, unknown_edges=3, unknown_any_edges=3, bone_verts_inside=0)
        self.assertEqual(RB.candidate_score(v), (1, 0, 3))   # failing criteria, known violations, total
    def test_cells_reported(self):
        from scipy.spatial import cKDTree
        t = TB.refine(TB.box([-0.01, -0.01, -0.01], [0.01, 0.01, 0.01]), 3)
        B = FakeBones({'L3': TB.box([-0.01, -0.01, -0.01], [0.01, 0.01, 0.01])}); B.d = {'L3': RB.BL.facets(t)}; B.get = lambda b: B.d[b]
        c = t.mean(1); B._tris = {'L3': (t, cKDTree(c), float(np.linalg.norm(t - c[:, None], axis=-1).max()))}
        r = RB.polyline_deep(B, np.array([[-0.02, 0, 0], [0.02, 0, 0]]), ['L3'], {})
        self.assertGreater(r['deep_cells'], 0)
        st = RB.row_states(B, [np.array([[-0.02, 0, 0], [0.02, 0, 0]])], ['L3'], {})
        self.assertEqual(st['deep_only'] + st['mixed'], 1); self.assertEqual(st['clear'], 0)   # threshold-crossing cells may be UNKNOWN

class LiftContract(unittest.TestCase):                    # QA #8220664370, Nord #8220829680
    def _B(self):
        from scipy.spatial import cKDTree
        t = TB.refine(TB.box([-0.01, -0.01, -0.01], [0.01, 0.01, 0.01]), 3)
        B = FakeBones({'L3': TB.box([-0.01, -0.01, -0.01], [0.01, 0.01, 0.01])}); B.d = {'L3': RB.BL.facets(t)}; B.get = lambda b: B.d[b]
        c = t.mean(1); B._tris = {'L3': (t, cKDTree(c), float(np.linalg.norm(t - c[:, None], axis=-1).max())), }; B._kd = {}; return B
    def test_anchor_zone_frozen(self):
        B = self._B(); a = np.array([-0.012, 0.009, 0.0])                 # anchor just outside the box face region
        rows = np.array([[[x, 0.009, z] for x in np.linspace(-0.012, 0.012, 13)] for z in (-0.002, 0.0, 0.002)])
        own = {'L3': [a]}; S = RB.lift_surface(B, rows, ['L3'], own, rounds=5)
        near = np.linalg.norm(rows - a, axis=-1) <= 0.006
        self.assertTrue(near.any()); self.assertTrue(np.allclose(S[near], rows[near]))
        self.assertFalse(np.allclose(S[~near], rows[~near]))               # the rest was lifted
    def test_no_regress_restores_worse_row(self):
        B = self._B(); rows = np.array([[[x, 0.03, z] for x in np.linspace(-0.02, 0.02, 9)] for z in (-0.001, 0.0, 0.001)])
        S = RB.lift_surface(B, rows, ['L3'], {}, rounds=2, no_regress=True)
        for i in range(3):
            q0 = RB.polyline_deep(B, rows[i], ['L3'], {}); q1 = RB.polyline_deep(B, S[i], ['L3'], {})
            self.assertLessEqual(q1['deep_cells'] + q1['unknown_cells'], q0['deep_cells'] + q0['unknown_cells'])
    def test_tie_policy_known_deep_worse(self):
        base = dict(folds=0, deep_edges=0, unknown_edges=0, unknown_any_edges=0, bone_verts_inside=0)
        self.assertLess(RB.candidate_score(dict(base, unknown_any_edges=3)), RB.candidate_score(dict(base, deep_edges=3)))

class SlabChecks(unittest.TestCase):                      # QA #8222200705, #8223803215
    def _B(self, n):
        from scipy.spatial import cKDTree
        t = TB.refine(TB.box([-0.02, -0.02, -0.02], [0.02, 0.02, 0.02]), n)
        B = FakeBones({'L3': TB.box([-0.02, -0.02, -0.02], [0.02, 0.02, 0.02])}); B.d = {'L3': RB.BL.facets(t)}; B.get = lambda b: B.d[b]
        c = t.mean(1); B._tris = {'L3': (t, cKDTree(c), float(np.linalg.norm(t - c[:, None], axis=-1).max()))}; return B
    def test_interior_edges_found_any_tessellation(self):
        V = np.array([[-0.005, -0.005, -0.005], [0.005, -0.005, -0.005], [0, 0.005, -0.005], [0, 0, 0.005]])   # tetra deep inside
        F = np.array([[0, 2, 1], [0, 1, 3], [1, 2, 3], [0, 3, 2]])
        for n in (0, 3):
            hit, tot, pk = RB.slab_deep_edges(self._B(n), V, F, ['L3'], {})
            self.assertEqual(hit, tot)

class Extrusion(unittest.TestCase):                       # Nord #8223251813
    def test_inner_face_is_exactly_the_lifted_surface(self):
        from scipy.spatial import cKDTree
        import ql_param as Q
        t = TB.refine(TB.box([-0.01, -0.01, -0.01], [0.01, 0.01, 0.01]), 3)
        B = FakeBones({'L3': TB.box([-0.01, -0.01, -0.01], [0.01, 0.01, 0.01])}); B.d = {'L3': RB.BL.facets(t)}; B.get = lambda b: B.d[b]
        c = t.mean(1); B._tris = {'L3': (t, cKDTree(c), float(np.linalg.norm(t - c[:, None], axis=-1).max()))}; B._kd = {}
        S2 = np.array([[[x, 0.012 + 0.001 * np.sin(5 * x / 0.01), z] for z in (-0.003, 0.0, 0.003)] for x in np.linspace(-0.008, 0.008, 9)])
        V, F = RB.outward_slab(B, S2, np.full(9, 0.004), ['L3'])
        R, K, _ = S2.shape; self.assertTrue(np.array_equal(V[R * K:], S2.reshape(-1, 3)))
        chk = Q.mesh_checks(V[None], F); self.assertTrue(chk['closed'] and chk['outward'])
        self.assertTrue(np.all(V[:R * K, 1] > S2.reshape(-1, 3)[:, 1]))     # outer face grows away from the bone (+y)

class Shell(unittest.TestCase):                           # Nord #8226633276
    def test_folded_and_self_hits_detected(self):
        V = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0.2, 0.3, 0.0]], float)   # second face folded flat onto the first
        F = np.array([[0, 1, 2], [1, 0, 3]])
        self.assertGreaterEqual(RB.shell_diagnostics(V, F)['folded_edges'], 1)
        V2 = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0.2, 0.2, -0.5], [0.2, 0.2, 0.5], [0.8, 0.8, 0.5]], float)
        self.assertGreater(RB.shell_diagnostics(V2, np.array([[0, 1, 2], [3, 4, 5]]))['self_hits'], 0)
        Vok = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0.1]], float)
        d = RB.shell_diagnostics(Vok, np.array([[0, 1, 2], [1, 3, 2]])); self.assertEqual((d['folded_edges'], d['self_hits'], d['degenerate_faces']), (0, 0, 0))

class Provenance(unittest.TestCase):                      # Anatomy #8228546614
    def test_closest_face_is_the_true_nearest(self):
        from scipy.spatial import cKDTree
        lo, hi = np.array([-0.05, -0.05, 0.0]), np.array([0.05, 0.05, 0.02]); t = TB.box(lo, hi)   # thin slab, 12 faces
        B = FakeBones({'L3': t}); c = t.mean(1); B._tris = {'L3': (t, cKDTree(c), float(np.linalg.norm(t - c[:, None], axis=-1).max()))}
        for x, y in ((0.01, 0.02), (-0.03, 0.04), (0.0, 0.0)):
            p = np.array([x, y, 0.02]); r = RB.closest_face(B, 'L3', p)
            self.assertAlmostEqual(r['distance_m'], 0.0, 12); self.assertAlmostEqual(abs(t[r['face']][:, 2] - 0.02).max(), 0.0, 12)  # a top face
            self.assertAlmostEqual(sum(r['barycentric']), 1.0, 9)
            self.assertTrue(np.allclose(np.asarray(r['barycentric']) @ t[r['face']], r['closest'], atol=1e-12))

class Taper(unittest.TestCase):
    def test_converging_fan_shell_cleaner_with_taper(self):
        from scipy.spatial import cKDTree
        t = TB.refine(TB.box([-0.05, -0.05, -0.02], [0.05, 0.05, 0.0]), 3)
        B = FakeBones({'L3': t}); B.d = {'L3': RB.BL.facets(t)}; B.get = lambda b: B.d[b]
        c = t.mean(1); B._tris = {'L3': (t, cKDTree(c), float(np.linalg.norm(t - c[:, None], axis=-1).max()))}; B._kd = {}
        u = np.linspace(0, 1, 31)[:, None]; ins = np.array([0.04, 0.0, 0.002])
        rows = np.array([(1 - u) * np.array([-0.04, y, 0.002]) + u * (ins + [0, y * 1e-3, 0]) for y in np.linspace(-0.03, 0.03, 7)])
        V0, F0 = RB.outward_slab(B, rows, np.full(7, 0.004), ['L3']); V1, F1 = RB.outward_slab(B, rows, RB.fan_thickness(7, 31), ['L3'])
        d0, d1 = RB.shell_diagnostics(V0, F0), RB.shell_diagnostics(V1, F1)
        self.assertLessEqual(d1['self_hits'] + d1['folded_edges'], d0['self_hits'] + d0['folded_edges'])
        self.assertEqual(RB.fan_thickness(7, 31).shape, (7, 31))

class InputDomain(unittest.TestCase):                     # QA #8230390781
    def test_ties_within_tolerance_all_reported(self):
        from scipy.spatial import cKDTree
        t = np.array([[[0, 0, 0], [1, 0, 0], [0, 1, 0]], [[0, 0, 0], [0, 1, 0], [-1, 0, 0]]], float) * 0.01   # share edge x=0
        B = FakeBones({'L3': t}); c = t.mean(1); B._tris = {'L3': (t, cKDTree(c), float(np.linalg.norm(t - c[:, None], axis=-1).max()))}
        r = RB.closest_face(B, 'L3', np.array([0.0, 0.003, 0.001]))
        self.assertEqual(r['ties'], [0, 1]); self.assertEqual(r['face'], 0)

class Orientation(unittest.TestCase):                     # QA #8232005248: sign must not depend on tessellation
    def _B(self, near_ref, far_ref):
        from scipy.spatial import cKDTree
        boxes = {'L3': (TB.box([-0.02, 0.002, -0.02], [0.02, 0.03, 0.02]), near_ref), 'L4': (TB.box([-0.02, -0.03, -0.02], [0.02, -0.008, 0.02]), far_ref)}
        B = FakeBones({k: v[0] for k, v in boxes.items()}); B._tris = {}; B._kd = {}
        for k, (b, r) in boxes.items():
            t = TB.refine(b, r); B.d[k] = RB.BL.facets(t); c = t.mean(1)
            B._tris[k] = (t, cKDTree(c), float(np.linalg.norm(t - c[:, None], axis=-1).max()))
        B.get = lambda b: B.d[b]; return B
    def test_sign_from_geometry_not_density(self):
        S2 = np.array([[[x, 0.0, z] for z in (-0.003, 0.0, 0.003)] for x in np.linspace(-0.008, 0.008, 9)])
        for near_ref, far_ref in ((0, 4), (4, 0), (3, 3)):
            V, F = RB.outward_slab(self._B(near_ref, far_ref), S2, np.full(9, 0.004), ['L3', 'L4'])
            o = RB.outward_slab.last_orient; R, K, _ = S2.shape
            self.assertEqual(o['status'], 'clear'); self.assertTrue(np.all(V[:R * K, 1] < 0))   # away from the near bone
            self.assertEqual(min(o['blocked_pos'], o['blocked_neg']), 0); self.assertGreater(max(o['blocked_pos'], o['blocked_neg']), 0)
    def test_both_blocked_reported(self):
        S2 = np.array([[[x, -0.003, z] for z in (-0.003, 0.0, 0.003)] for x in np.linspace(-0.008, 0.008, 9)])
        RB.outward_slab(self._B(2, 2), S2, np.full(9, 0.007), ['L3', 'L4'])
        self.assertEqual(RB.outward_slab.last_orient['status'], 'blocked')
        self.assertGreater(RB.candidate_score(dict(folds=0, deep_edges=0, bone_verts_inside=0, orient=RB.outward_slab.last_orient))[0], 0)

class ChainOrder(unittest.TestCase):                      # deltoid sheet folded by zig-zag origin order
    def test_zigzag_pairs_reordered(self):
        C = np.array([[0, 0, 0], [0.02, 0, 0], [0.07, 0, 0], [0.06, 0, 0], [0.22, 0, 0], [0.21, 0, 0]], float)
        self.assertEqual(RB.chain_order(C), [0, 1, 3, 2, 5, 4])
    def test_ordered_kept(self):
        C = np.array([[0, 0, 0], [0.01, 0.001, 0], [0.02, 0, 0]], float); self.assertEqual(RB.chain_order(C), [0, 1, 2])

class OrientationSolids(unittest.TestCase):                # Nord #8232369129: bone between vertices / inside the slab
    def _B(self, boxes):
        from scipy.spatial import cKDTree
        B = FakeBones({k: v for k, v in boxes.items()}); B._tris = {}; B._kd = {}
        for k, b in boxes.items():
            t = TB.refine(b, 2); B.d[k] = RB.BL.facets(t); c = t.mean(1)
            B._tris[k] = (t, cKDTree(c), float(np.linalg.norm(t - c[:, None], axis=-1).max()))
        B.get = lambda b: B.d[b]; return B
    def _run(self, z0, z1):
        mm = 1e-3; S2 = np.array([[[x * mm, y * mm, 0.0] for x in (0, 12)] for y in (0, 12)])
        B = self._B({'L3': TB.box([-1 * mm, -1 * mm, -5 * mm], [13 * mm, 13 * mm, -4.5 * mm]), 'L4': TB.box([2.5 * mm, 2.5 * mm, z0 * mm], [3.5 * mm, 3.5 * mm, z1 * mm])})
        V, F = RB.outward_slab(B, S2, np.full(2, 4 * mm), ['L3', 'L4'], smooth=0); return V, RB.outward_slab.last_orient
    def test_box_inside_plus_side(self):
        V, o = self._run(2, 3); self.assertEqual(o['status'], 'clear'); self.assertTrue(np.all(V[:4, 2] < 0))
        self.assertGreater(o['pos']['contained'], 0); self.assertEqual(o['pos']['rods_strict'] + o['pos']['rods_boundary'], 0); self.assertEqual(sum(o['neg'][k] for k in RB.PROVEN + RB.UNPROVEN), 0)
    def test_box_crossing_outer_face(self):
        V, o = self._run(3, 5); self.assertEqual(o['status'], 'clear'); self.assertTrue(np.all(V[:4, 2] < 0)); self.assertGreater(o['blocked_pos'], 0)
    def test_box_beyond_is_free_and_clearance_decides(self):
        V, o = self._run(5, 6); self.assertEqual(o['status'], 'clear'); self.assertTrue(np.all(V[:4, 2] > 0))
        self.assertAlmostEqual(o['pos']['clearance'], 3.674, places=2); self.assertAlmostEqual(o['neg']['clearance'], 0.5, places=3)

class OrientationSolids2(OrientationSolids):               # Nord #8233015998, QA #8233475489
    def test_pillar_through_both_sides_blocked(self):
        mm = 1e-3; S2 = np.array([[[x * mm, y * mm, 0.0] for x in (0, 12)] for y in (0, 12)])
        for ref in (0, 1, 2):
            from scipy.spatial import cKDTree
            boxes = {'L3': TB.box([-1 * mm, -1 * mm, -5 * mm], [13 * mm, 13 * mm, -4.5 * mm]), 'L4': TB.box([2.5 * mm, 4.5 * mm, -5 * mm], [3.5 * mm, 5.5 * mm, 5 * mm])}
            B = FakeBones(boxes); B._tris = {}; B._kd = {}
            for k, b in boxes.items():
                t = TB.refine(b, ref); B.d[k] = RB.BL.facets(t); c = t.mean(1); B._tris[k] = (t, cKDTree(c), float(np.linalg.norm(t - c[:, None], axis=-1).max()))
            B.get = lambda b: B.d[b]; RB.outward_slab(B, S2, np.full(2, 4 * mm), ['L3', 'L4'], smooth=0); o = RB.outward_slab.last_orient
            self.assertEqual(o['status'], 'blocked', ref); self.assertGreater(o['pos']['bone_edges_strict'], 0); self.assertGreater(o['neg']['bone_edges_strict'], 0)
    def test_slab_inside_bone_blocked(self):
        mm = 1e-3; S2 = np.array([[[x * mm, y * mm, 0.0] for x in (0, 6, 12)] for y in (0, 6, 12)])
        B = self._B({'L3': TB.box([-5 * mm, -5 * mm, -10 * mm], [17 * mm, 17 * mm, 10 * mm])})
        RB.outward_slab(B, S2, np.full(3, 4 * mm), ['L3'], smooth=0); o = RB.outward_slab.last_orient
        self.assertEqual(o['status'], 'blocked'); self.assertEqual(o['pos']['outer_in_bone'], 9); self.assertEqual(o['neg']['outer_in_bone'], 9)
    def test_no_bone_near_is_ambiguous(self):
        mm = 1e-3; S2 = np.array([[[x * mm, y * mm, 0.0] for x in (0, 12)] for y in (0, 12)])
        B = self._B({'L3': TB.box([100 * mm, 100 * mm, 100 * mm], [110 * mm, 110 * mm, 110 * mm])})
        RB.outward_slab(B, S2, np.full(2, 4 * mm), ['L3'], smooth=0); o = RB.outward_slab.last_orient
        self.assertEqual(o['status'], 'ambiguous')
        self.assertGreater(RB.candidate_score(dict(folds=0, deep_edges=0, bone_verts_inside=0, orient=o))[0], 0)

class ParityScale(unittest.TestCase):                      # QA #8234987398: absolute determinant epsilon
    def test_tiny_and_large_cubes(self):
        for scale, ref in ((1e-3, 3), (1e-5, 3), (1.0, 2)):        # facet edge down to ~1.25e-6 m
            t = TB.refine(TB.box([0, 0, 0], [scale, scale, scale]), ref)
            P = np.array([[0.5, 0.5, 0.5], [0.2, 0.7, 0.4], [0.9, 0.1, 0.6], [1.5, 0.5, 0.5], [-0.2, 0.3, 0.3]]) * scale
            ins = RB._mesh_parity(t, P)
            self.assertEqual(ins.tolist(), [True, True, True, False, False], scale); self.assertFalse(RB._mesh_parity.last_unknown.any())
    def test_segment_kernel_relative(self):
        s = 1e-6; t = np.array([[[0, 0, 0], [s, 0, 0], [0, s, 0]]], float)
        hit, _ = RB._seg_tri_t(np.array([[0.2 * s, 0.2 * s, -s]]), np.array([[0, 0, 2 * s]]), t); self.assertTrue(hit[0, 0])

class ParityGrazing(unittest.TestCase):                    # QA #8236407481: vertex tangencies never decide
    def _tet_touching(self, p, d, s=0.3):
        d = np.asarray(d, float); d /= np.linalg.norm(d); a = np.cross(d, [0, 0, 1.0]); a /= np.linalg.norm(a); b = np.cross(d, a)
        apex = p + 2.0 * d                                        # vertex ON the ray; body entirely to one side
        base = [apex + s * (a + 0.2 * d), apex + s * (a + 0.6 * b - 0.2 * d), apex + s * (a - 0.6 * b - 0.2 * d)]
        V = [apex] + base; return np.array([[V[0], V[2], V[1]], [V[0], V[3], V[2]], [V[0], V[1], V[3]], [V[1], V[2], V[3]]])
    def test_exterior_point_with_two_grazing_rays(self):
        p = np.zeros(3); T = np.concatenate([self._tet_touching(p, d) for d in RB.MESH_PARITY_DIRS[:2]])
        self.assertFalse(RB._mesh_parity(T, p[None])[0])
        self.assertFalse(RB._mesh_parity.last_unknown[0])          # three remaining rays decide: outside
    def test_interior_point_with_grazing_rays(self):
        p = np.zeros(3); cube = TB.refine(TB.box([-5, -5, -5], [5, 5, 5]), 1)
        T = np.concatenate([cube] + [self._tet_touching(p, d) for d in RB.MESH_PARITY_DIRS[:3]])
        self.assertTrue(RB._mesh_parity(T, p[None])[0])

class ContactCategories(unittest.TestCase):               # Anatomy #8240261304
    T = np.array([[[0, 0, 0], [1, 0, 0], [0, 1, 0]]], float)
    def _c(self, a, b): st, bd = RB._segs_cross(np.array([a], float), np.array([b], float), self.T, split=True); return bool(st[0]), bool(bd[0])
    def test_face_crossing_is_strict(self): self.assertEqual(self._c([0.2, 0.2, -1], [0.2, 0.2, 1]), (True, False))
    def test_edge_contact_is_boundary(self): self.assertEqual(self._c([0.5, 0, -1], [0.5, 0, 1]), (False, True))
    def test_vertex_contact_is_boundary_not_strict(self):
        st, bd = self._c([0, 0, -1], [0, 0, 1]); self.assertFalse(st); self.assertTrue(bd)
    def test_disjoint_balls_do_not_excuse_middle(self):
        ex = np.array([[0, 0, 0], [0.020, 0, 0]], float)
        self.assertFalse(RB._excused_pairs(np.array([[0.001, 0, 0]]), np.array([[0.019, 0, 0]]), ex, 0.006)[0])
        self.assertTrue(RB._excused_pairs(np.array([[0.001, 0, 0]]), np.array([[0.004, 0, 0]]), ex, 0.006)[0])

class EventExport(OrientationSolids):                       # Anatomy #8240261304: per-event export
    def test_events_match_probe(self):
        mm = 1e-3; S2 = np.array([[[x * mm, y * mm, 0.0] for x in (0, 12)] for y in (0, 12)])
        B = self._B({'L3': TB.box([-1 * mm, -1 * mm, -5 * mm], [13 * mm, 13 * mm, -4.5 * mm]), 'L4': TB.box([2.5 * mm, 2.5 * mm, 3 * mm], [3.5 * mm, 3.5 * mm, 5 * mm])})
        n = RB.sheet_normal(S2, 0); n = n if n[..., 2].mean() > 0 else -n; h = np.full((2, 2), 4 * mm)
        ev = RB.orient_events(B, S2, n, h, ['L3', 'L4'], {}); pr = RB._orient_probe(B, S2, n, h, ['L3', 'L4'], {})
        self.assertEqual(sum(e['kind'] == 'contained' and e['category'] == 'inside' for e in ev), pr['contained'])
        self.assertTrue(all(e['bone'] == 'L4' for e in ev))
        self.assertEqual(len({tuple(e['seg']) for e in ev if e['kind'] == 'bone_edge' and e['category'] == 'strict'}), pr['bone_edges_strict'])

class BoundaryEnds(unittest.TestCase):                    # Anatomy #8241492722: end-point touch and coplanar slide
    T = np.array([[[0, 0, 0], [1, 0, 0], [0, 1, 0]]], float)
    def _c(self, a, b): st, bd = RB._segs_cross(np.array([a], float), np.array([b], float), self.T, split=True); return bool(st[0]), bool(bd[0])
    def test_end_touch_both_directions(self):
        self.assertEqual(self._c([0.2, 0.2, -1], [0.2, 0.2, 0]), (False, True)); self.assertEqual(self._c([0.2, 0.2, 0], [0.2, 0.2, -1]), (False, True))
    def test_coplanar_slide_is_boundary(self):
        self.assertEqual(self._c([-0.5, 0.2, 0], [1.5, 0.2, 0]), (False, True)); self.assertEqual(self._c([1.5, 0.2, 0], [-0.5, 0.2, 0]), (False, True))

class CoplanarClip(unittest.TestCase):                    # QA #8242853558, Anatomy #8242829873
    T = np.array([[[0, 0, 0], [1, 0, 0], [0, 1, 0]]], float)
    def _c(self, a, b): st, bd = RB._segs_cross(np.array([a], float), np.array([b], float), self.T, split=True); return bool(st[0]), bool(bd[0])
    def test_disjoint_coplanar_is_not_contact(self):
        self.assertEqual(self._c([0.8, 0.8, 0], [1.5, 0.8, 0]), (False, False))
        self.assertEqual(self._c([-0.5, -0.1, 0], [1.5, -0.1, 0]), (False, False))
    def test_overlap_interval(self):
        A0, A1 = np.array([[-0.5, 0.2, 0.0]]), np.array([[1.5, 0.2, 0.0]])
        RB._pair_hits(A0, A1 - A0, self.T); self.assertTrue(RB._pair_hits.last_coplanar[0])
        self.assertAlmostEqual(RB._pair_hits.last_copl_t0[0], 0.25, places=6); self.assertAlmostEqual(RB._pair_hits.last_copl_t1[0], 0.65, places=6)

class ThinFacets(unittest.TestCase):                      # QA #8244019423
    def test_thin_triangle_crossing_is_strict(self):
        for ar in (1e-3, 1e-6):
            T = np.array([[[0, 0, 0], [1, 0, 0], [0.5, ar, 0]]], float); x = np.array([0.5, ar / 3, 0])
            for slope in (1.0, 0.01):
                a = x - np.array([0, slope, 1.0]) * 1e-4; b = x + np.array([0, slope, 1.0]) * 1e-4
                st, bd = RB._segs_cross(a[None], b[None], T, split=True); self.assertTrue(st[0], (ar, slope)); self.assertFalse(bd[0])
    def test_degenerate_face_is_unknown(self):
        T = np.array([[[0, 0, 0], [1, 0, 0], [2, 0, 0]]], float)
        st, bd = RB._segs_cross(np.array([[0.5, 0, -1.0]]), np.array([[0.5, 0, 1.0]]), T, split=True); self.assertFalse(st[0]); self.assertTrue(bd[0])

class SkinnyFacets(unittest.TestCase):                    # Anatomy #8244990189: Gram cancellation
    def test_extreme_aspect(self):
        for ar in (2.0 ** -28, 2.0 ** -32):
            T = np.array([[[0, 0, 0], [1, 0, 0], [0.5, ar, 0]]], float); x = np.array([0.5, ar / 3, 0])
            st, bd = RB._segs_cross((x - [0, 0, 1e-3])[None], (x + [0, 0, 1e-3])[None], T, split=True)
            self.assertTrue(st[0] or bd[0], ar)                    # decided strict, or explicitly UNKNOWN - never "none"
            st, bd = RB._segs_cross(np.array([[0.5, -0.1, -1e-3]]), np.array([[0.5, -0.1, 1e-3]]), T, split=True)
            self.assertEqual((bool(st[0]), bool(bd[0])), (False, False))     # exterior control

class CyclicInvariance(unittest.TestCase):                 # QA #8285421490
    def test_cyclic_reindex_same_verdict(self):
        for ar in (2.0 ** -20, 2.0 ** -40, 2.0 ** -44):
            T = np.array([[0, 0, 0], [1, 0, 0], [0.5, ar, 0]], float); x = np.array([0.5, ar / 3, 0]); res = set()
            for k in range(3):
                Tk = np.roll(T, k, axis=0)[None]; st, bd = RB._segs_cross((x - [0, 0, 1e-3])[None], (x + [0, 0, 1e-3])[None], Tk, split=True); res.add((bool(st[0]), bool(bd[0])))
            self.assertEqual(len(res), 1, ar)

class MultifidusLaminar(unittest.TestCase):                # Anatomy #8287597139
    def test_caudal_targets(self):
        import spine_param as S
        d = {s['path'][0][0]: s['path'][1] for s in S.multifidus_deep_laminar()}
        self.assertEqual(d, {'L1': ('L3', 'mamillary'), 'L2': ('L4', 'mamillary'), 'L3': ('L5', 'mamillary'), 'L4': ('sacrum', 'dorsal'), 'L5': ('sacrum', 'dorsal')})
        self.assertTrue(all(s['path'][0][1] == 'lamina' for s in S.multifidus_deep_laminar()))
