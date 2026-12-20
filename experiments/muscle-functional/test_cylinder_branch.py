"""Synthetic tests for cylinder_branch (Nord #7878247776). Fixtures are invented; no anatomy, no forces."""
import math, unittest
import numpy as np
from scipy.spatial.transform import Rotation
import mtu
from cylinder_branch import Cylinder, Undefined, length, track, moment_arms, initial_state, _chord_angle, _beta
from cylinder_branch import AffineMotion, track_certified, moment_arms_certified

R = 0.025
CYL = Cylinder(center=(0, 0, 0), axis=(0, 0, 1), radius=R, side=1)
P = np.array([0.05, 0.0, 0.0]); Q0 = np.array([0.05, -0.05, 0.0])


def rotz(X, ang, z=0.0):
    c, s = math.cos(ang), math.sin(ang); return np.array([c * X[0] - s * X[1], s * X[0] + c * X[1], X[2] + z])


def mtu_len(Pw, Qw, cyl=CYL):
    w = dict(type='cylinder', center=list(cyl.center), axis=list(cyl.axis), radius=cyl.radius, side=cyl.side, body='b')
    return mtu._wrap_segment(np.asarray(Pw, float), np.asarray(Qw, float), w, np.eye(4))


def th_init(Pw, Qw, k):
    return _chord_angle(np.asarray(Pw)[:2], np.asarray(Qw)[:2]) + 2 * math.pi * k


def chord_clears(p, q):
    d = q - p; t = np.clip(-(p @ d) / (d @ d), 0, 1); return np.linalg.norm(p + t * d) >= R


class Branch(unittest.TestCase):
    def test_old_cut_t0_is_continuous_with_state(self):
        # QA fixture: mtu jumps 190.474 -> 50.000 mm across the projection boundary. Tracked in the wrapped class the length is
        # continuous; tracked in the straight class it is the chord. The class is the caller's explicit choice.
        h = 1e-6
        L_mtu_m, _, e1 = mtu_len(P, rotz(Q0, -h)); L_mtu_p, _, e2 = mtu_len(P, rotz(Q0, +h))
        self.assertTrue(e1 and not e2); self.assertGreater(L_mtu_m - L_mtu_p, 0.14)          # the defect is real in mtu
        for k in (0, 1):
            stages = [(P, rotz(Q0, a)) for a in (-2 * h, -h, 0, h, 2 * h)]
            st = track(CYL, stages, th_init(*stages[0], k))
            Ls = [s[0] for s in st]
            self.assertLess(max(abs(b - a) for a, b in zip(Ls, Ls[1:])), 1e-6)
        self.assertAlmostEqual(track(CYL, [(P, rotz(Q0, -h))], th_init(P, rotz(Q0, -h), 1))[0][0], L_mtu_m, delta=1e-9)

    def test_both_projection_boundaries(self):
        # Find mtu's actual cuts (jumps > 1 mm while the chord clears the cylinder) for |p| < |q| and |p| > |q|, classify the
        # boundary by the line projection t of the straight side, then track THROUGH the cut in the class mtu used before it.
        found = {0: 0, 1: 0}
        for Pw, Qw in ((P, Q0), (Q0, P), (np.array([0.03, 0.02, 0.0]), np.array([0.09, -0.03, 0.0])),
                       (np.array([0.09, -0.03, 0.0]), np.array([0.03, 0.02, 0.0]))):
            angs = np.linspace(-3.0, 3.0, 6001)
            Ls = []; Es = []
            for a in angs: L, _, e = mtu_len(Pw, rotz(Qw, a)); Ls.append(L); Es.append(e)
            for i in np.where(np.abs(np.diff(Ls)) > 1e-3)[0]:
                j = i if not Es[i] else i + 1                      # straight side of the cut
                p, q = Pw[:2], rotz(Qw, angs[j])[:2]; d = q - p; t = -(p @ d) / (d @ d)
                if not chord_clears(p, q): continue
                end = 0 if abs(t) < abs(t - 1) else 1
                k_side = i if Es[i] else i + 1                      # wrapped side: its class
                pw, qw = Pw[:2], rotz(Qw, angs[k_side])[:2]; phi = _chord_angle(pw, qw)
                th = phi + 2 * math.pi * (1 if CYL.side > 0 and phi < 0 else 0)
                stages = [(Pw, rotz(Qw, a)) for a in np.linspace(angs[k_side], angs[j], 41)]
                st = track(CYL, stages, th_init(*stages[0], round((th - _chord_angle(stages[0][0][:2], stages[0][1][:2])) / (2 * math.pi))))
                dL = np.abs(np.diff([x[0] for x in st])); self.assertLess(dL.max(), 2 * R * (angs[1] - angs[0]) / 40 + 1e-12)
                self.assertGreater(abs(Ls[i + 1] - Ls[i]), 1e-3); found[end] += 1
        self.assertGreater(found[0], 0); self.assertGreater(found[1], 0)

    def test_true_tangency_is_c1(self):
        # rotate Q so |theta| passes beta in the class where the chord becomes tangent: L and dL/dq continuous
        p, q = P[:2], Q0[:2]; beta = _beta(p, q, R)[0]; phi = _chord_angle(p, q)
        Qs = lambda a: rotz(Q0, a); th0 = phi                      # phi = -0.785 (cw); move Q ccw -> theta grows to +beta
        a_tan = beta - phi
        angs = a_tan + np.array([-2e-4, -1e-4, 1e-4, 2e-4])
        # a cw-negative start would cross 0; track from phi with small steps
        grid = np.concatenate([np.linspace(0, a_tan - 3e-4, 80), angs])
        st = track(CYL, [(P, Qs(a)) for a in grid], th0)
        L = {a: s[0] for a, s in zip(grid, st)}; e = {a: s[1] for a, s in zip(grid, st)}
        self.assertFalse(e[angs[1]]); self.assertTrue(e[angs[2]])
        dl = (L[angs[1]] - L[angs[0]]) / 1e-4; dr = (L[angs[3]] - L[angs[2]]) / 1e-4
        mid = (L[angs[2]] - L[angs[1]]) / 2e-4
        self.assertLess(abs(mid - dl), 2e-5); self.assertLess(abs(mid - dr), 2e-5)   # continuous (no jump across the tangent)
        self.assertLess(abs(dr - dl), 2e-5)                           # C1 within discretisation

    def test_chord_clearance_equals_class_rule(self):
        rng = np.random.default_rng(7)
        for _ in range(4000):
            p = rng.uniform(-0.1, 0.1, 2); q = rng.uniform(-0.1, 0.1, 2)
            if min(np.linalg.norm(p), np.linalg.norm(q)) <= R * 1.001: continue
            phi = _chord_angle(p, q); beta = _beta(p, q, R)[0]
            if abs(abs(phi) - beta) < 1e-9: continue
            self.assertEqual(chord_clears(p, q), abs(phi) < beta)

    def test_matches_mtu_away_from_its_cut(self):
        rng = np.random.default_rng(3); n = 0
        for _ in range(3000):
            Pw = np.r_[rng.uniform(-0.1, 0.1, 2), rng.uniform(-0.05, 0.05)]; Qw = np.r_[rng.uniform(-0.1, 0.1, 2), rng.uniform(-0.05, 0.05)]
            p, q = Pw[:2], Qw[:2]
            if min(np.linalg.norm(p), np.linalg.norm(q)) <= R * 1.01: continue
            d = q - p; t = -(p @ d) / (d @ d)
            if not (0.01 < t < 0.99): continue                     # mtu's own selection is valid only inside its projection interval
            Lm, _, em = mtu_len(Pw, Qw); phi = _chord_angle(p, q); beta = _beta(p, q, R)[0]
            # mtu class: wrapped side +1 when it engages; straight otherwise
            if em: th = phi if phi >= beta else phi + 2 * math.pi
            else: th = phi
            Lb, eb = length(CYL, Pw, Qw, th)
            self.assertEqual(eb, em); self.assertAlmostEqual(Lb, Lm, delta=1e-12); n += 1
        self.assertGreater(n, 300)

    def test_forbidden_side_contact_is_undefined(self):
        phi = _chord_angle(P[:2], Q0[:2])   # cw, -0.785; rotating Q cw makes theta -> -beta on side -1, forbidden for side +1
        with self.assertRaises(Undefined) as cm:
            track(CYL, [(P, rotz(Q0, -a)) for a in np.linspace(0, 1.6, 60)], phi)
        self.assertEqual(cm.exception.reason, 'FORBIDDEN_SIDE_CONTACT')
        cyl_m = Cylinder(center=(0, 0, 0), axis=(0, 0, 1), radius=R, side=-1)    # same motion is admissible on side -1
        st = track(cyl_m, [(P, rotz(Q0, -a)) for a in np.linspace(0, 1.6, 60)], phi)
        self.assertTrue(st[-1][1])

    def test_inconsistent_or_missing_initial_class(self):
        phi = _chord_angle(P[:2], Q0[:2])
        for bad in (phi + 1.0, phi + math.pi, float('nan')):
            with self.assertRaises(Undefined): initial_state(CYL, P, Q0, bad)
        self.assertEqual(initial_state(CYL, P, Q0, phi), phi)

    def test_atomic_refusal_and_step_limit(self):
        phi = _chord_angle(P[:2], Q0[:2]); stages = [(P, rotz(Q0, a)) for a in (0, 0.01, 0.02, 1.2, 1.21)]
        with self.assertRaises(Undefined) as cm: track(CYL, stages, phi)
        self.assertEqual((cm.exception.reason, cm.exception.index), ('UNRESOLVED_STEP', 3))

    def test_endpoint_inside(self):
        with self.assertRaises(Undefined) as cm: track(CYL, [(np.array([0.02, 0, 0]), Q0)], 0.0)
        self.assertEqual(cm.exception.reason, 'ENDPOINT_ON_OR_INSIDE')

    def test_rigid_invariance(self):
        T = Rotation.from_rotvec([0.31, -0.77, 0.22]).as_matrix(); o = np.array([0.8, -1.2, 0.3])
        cyl2 = Cylinder(center=tuple(o), axis=tuple(T @ [0, 0, 1]), radius=R, side=1)
        angs = np.linspace(-0.02, 0.02, 9)
        for k in (0, 1):
            th0 = th_init(P, rotz(Q0, angs[0]), k)
            a = track(CYL, [(P, rotz(Q0, x, 0.01)) for x in angs], th0)
            b = track(cyl2, [(T @ P + o, T @ rotz(Q0, x, 0.01) + o) for x in angs], th0)
            np.testing.assert_allclose([s[0] for s in a], [s[0] for s in b], atol=1e-12)
            self.assertEqual([s[1] for s in a], [s[1] for s in b])

    def test_moment_arm_analytic_and_tangency_bracket(self):
        phi = _chord_angle(P[:2], Q0[:2]); dz = 0.02
        pose = lambda q: (P, rotz(Q0, q, dz))
        res = moment_arms(CYL, pose, [-0.01, 0.0, 0.01], th_init(*pose(-0.01), 1))
        p, q = P[:2], Q0[:2]; beta, rp, rq = _beta(p, q, R)
        for x, r in zip([-0.01, 0.0, 0.01], res):
            th = phi + 2 * math.pi + x; lxy = math.sqrt(rp * rp - R * R) + math.sqrt(rq * rq - R * R) + R * (th - beta)
            self.assertAlmostEqual(r['r'], -lxy * R / math.hypot(lxy, dz), delta=1e-9)
        a_tan = beta - phi
        with self.assertRaises(Undefined) as cm:
            moment_arms(CYL, pose, list(np.linspace(0, a_tan, 200)), phi)
        self.assertEqual(cm.exception.reason, 'TANGENCY_BRACKET')


def qa_pair(Rr, delta, f, side):
    """QA #7880374576 construction: both endpoints rotated by delta about the axis; midpoint chord clearance d cos(delta/2) - R."""
    d = Rr * (1 + f * (1 / math.cos(delta / 2) - 1))
    Pa, Qa = np.array([-2 * Rr, d, 0.0]), np.array([2 * Rr, d, 0.3 * Rr])
    if side < 0: Pa, Qa = Qa, Pa
    return Pa, Qa, rotz(Pa, delta), rotz(Qa, delta)


def rich(m, cyl, th0, q=0.0, h=1e-5):
    """Independent check of the analytic arm: Richardson-extrapolated central difference of track_certified lengths."""
    L = lambda x: track_certified(cyl, m, [q, x], th0)[-1][0]
    d1 = (L(q + h) - L(q - h)) / (2 * h); d2 = (L(q + h / 2) - L(q - h / 2)) / h
    return -(4 * d2 - d1) / 3


class Certified(unittest.TestCase):
    """Nord #7880463587: sampled-only vs certified support for an explicitly declared piecewise-affine motion."""

    def test_sampled_results_are_labelled_and_consumer_refused(self):
        pose = lambda q: (P, rotz(Q0, -0.4 - q, 0.01))
        r = moment_arms(CYL, pose, [0.0], th_init(*pose(0.0), 1))[0]
        self.assertEqual((r['support'], r['certified']), ('sampled', False))
        with self.assertRaises(Undefined) as cm: moment_arms(CYL, pose, [0.0], th_init(*pose(0.0), 1), require_certified=True)
        self.assertEqual(cm.exception.reason, 'UNCERTIFIED_SUPPORT')

    def test_qa_hidden_interval_contact(self):
        for side in (1, -1):
            for Rr in (.02, .05, .1):
                for delta in (.3, .5, .7):
                    for f, safe in ((.25, 0), (.5, 0), (.75, 0), (1.25, 1), (1.5, 1), (1.75, 1)):
                        Pa, Qa, Pb, Qb = qa_pair(Rr, delta, f, side); cyl = Cylinder((0, 0, 0), (0, 0, 1), Rr, side)
                        th0 = th_init(Pa, Qa, 0); m = AffineMotion([(0, Pa, Qa), (1, Pb, Qb)])
                        track(cyl, [(Pa, Qa), (Pb, Qb)], th0)            # sampled: blind, as QA showed
                        if safe: self.assertFalse(track_certified(cyl, m, [0, 1], th0)[-1][1])
                        else:
                            with self.assertRaises(Undefined) as cm: track_certified(cyl, m, [0, 1], th0)
                            self.assertEqual((cm.exception.reason, cm.exception.index), ('FORBIDDEN_SIDE_CONTACT', 1))
                        # permitted side: the engagement is legal for the track, the stage end is free again
                        cylm = Cylinder((0, 0, 0), (0, 0, 1), Rr, -side)
                        self.assertFalse(track_certified(cylm, m, [0, 1], th0)[-1][1])

    def test_qa_bracket_witness_and_controls(self):
        for flip in (0, 1):
            for side in (1, -1):
                for Rr in (.02, .05, .1):
                    for delta in (.2, .3, .4):
                        for f in (.25, .5, .75, 1.25, 1.5, 1.75):
                            Pa, Qa, Pb, Qb = qa_pair(Rr, delta, f, side)
                            cyl = Cylinder((0, 0, 0), (0, 0, 1), Rr, -side if flip else side)
                            pose = lambda q: (Pa + (q - .0003) / .0007 * (Pb - Pa), Qa + (q - .0003) / .0007 * (Qb - Qa))
                            m = AffineMotion([(-0.002, *pose(-0.002)), (0.002, *pose(0.002))]); th0 = th_init(*pose(0.0), 0)
                            rs = moment_arms(cyl, pose, [0.0], th0)[0]['r']      # sampled: accepted in all cases
                            if f > 1:
                                rc = moment_arms_certified(cyl, m, [0.0], th0)[0]
                                self.assertTrue(rc['certified']); self.assertAlmostEqual(rc['r_fd'], rs, delta=1e-10)
                                self.assertAlmostEqual(rc['r'], rich(m, cyl, th0), delta=1e-6 * max(1, abs(rc['r'])))
                            else:
                                with self.assertRaises(Undefined) as cm: moment_arms_certified(cyl, m, [0.0], th0)
                                self.assertEqual(cm.exception.reason, 'TANGENCY_BRACKET' if flip else 'FORBIDDEN_SIDE_CONTACT')

    def test_certified_matches_sampled_on_regular_motion(self):
        # wrapped (k=1), more than one turn (k=2), free, and a permitted tangency crossing; forward and reverse stage order
        for k, a0, a1 in ((1, 0.3, 1.2), (2, 0.3, 1.2), (0, -1.5, -1.0), (0, 0.6, -0.6)):
            angs = np.linspace(a0, a1, 7)
            knots = [(float(i), P, rotz(Q0, -a, 0.002 * i)) for i, a in enumerate(angs)]
            m = AffineMotion(knots); qs = np.linspace(0, 6, 25)
            for order in (qs, qs[::-1]):
                th0 = th_init(*m.pose(order[0]), k)
                a = track(CYL, [m.pose(q) for q in order], th0); b = track_certified(CYL, m, order, th0)
                for x, y in zip(a, b):
                    self.assertAlmostEqual(x[0], y[0], delta=1e-12); self.assertEqual(x[1], y[1]); self.assertAlmostEqual(x[2], y[2], delta=1e-12)

    def test_certified_arms_inside_segments_and_knot_refusal(self):
        m = AffineMotion([(-0.1, P, rotz(Q0, -0.3, 0.0)), (0.1, P, rotz(Q0, -0.9, 0.004))])
        th0 = th_init(*m.pose(-0.05), 1)
        a = moment_arms(CYL, m.pose, [-0.05, 0.0, 0.05], th0); b = moment_arms_certified(CYL, m, [-0.05, 0.0, 0.05], th0)
        for x, y in zip(a, b):
            self.assertAlmostEqual(x['r'], y['r_fd'], delta=1e-12); self.assertAlmostEqual(x['r'], y['r'], delta=1e-8)
        m2 = AffineMotion([(-0.1, P, rotz(Q0, -0.3)), (0.0, P, rotz(Q0, -0.6)), (0.1, P, rotz(Q0, -1.2))])
        with self.assertRaises(Undefined) as cm: moment_arms_certified(CYL, m2, [-0.05, 0.0], th_init(*m2.pose(-0.05), 1))
        self.assertEqual((cm.exception.reason, cm.exception.index), ('BRACKET_CROSSES_KNOT', 1))
        with self.assertRaises(Undefined) as cm: track_certified(CYL, m2, [0.05, 0.2], th_init(*m2.pose(0.05), 1))
        self.assertEqual(cm.exception.reason, 'OUTSIDE_SUPPORTED_MOTION')

    def test_hidden_endpoint_entry(self):
        # endpoint stays outside at both samples, dips inside the cylinder in between (azimuth step 0.4 < pi/4)
        Pa = rotz(np.array([1.01 * R, 0, 0]), -0.2); Pb = rotz(np.array([1.01 * R, 0, 0]), 0.2); Qf = np.array([0.0, -0.08, 0.0])
        th0 = th_init(Pa, Qf, 0); m = AffineMotion([(0, Pa, Qf), (1, Pb, Qf)]); cyl = Cylinder((0, 0, 0), (0, 0, 1), R, -1)
        track(cyl, [(Pa, Qf), (Pb, Qf)], th0)
        with self.assertRaises(Undefined) as cm: track_certified(cyl, m, [0, 1], th0)
        self.assertEqual(cm.exception.reason, 'ENDPOINT_ON_OR_INSIDE')

    def test_exact_grazing_is_refused_not_guessed(self):
        Pa, Qa, Pb, Qb = qa_pair(0.05, 0.5, 1.0, 1); cyl = Cylinder((0, 0, 0), (0, 0, 1), 0.05, 1)
        with self.assertRaises(Undefined) as cm: track_certified(cyl, AffineMotion([(0, Pa, Qa), (1, Pb, Qb)]), [0, 1], th_init(Pa, Qa, 0))
        self.assertIn(cm.exception.reason, ('FORBIDDEN_SIDE_CONTACT', 'UNCERTIFIED_INTERVAL'))

    def test_certified_atomic_and_retry_identical(self):
        Pa, Qa, Pb, Qb = qa_pair(0.05, 0.5, 0.5, 1); cyl = Cylinder((0, 0, 0), (0, 0, 1), 0.05, 1)
        m = AffineMotion([(0, Pa, Qa), (1, Pa, Qa), (2, Pb, Qb), (3, Pb, Qb)]); th0 = th_init(Pa, Qa, 0)
        with self.assertRaises(Undefined) as cm: track_certified(cyl, m, [0, 0.5, 1, 1.1, 2, 3], th0)
        self.assertEqual((cm.exception.reason, cm.exception.index), ("FORBIDDEN_SIDE_CONTACT", 4))   # contact for q in ~(1.16, 1.84)
        self.assertEqual(track_certified(cyl, m, [0, 0.5, 1], th0), track_certified(cyl, m, [0, 0.5, 1], th0))


    def test_qa_cusp_zero_length_chord_refused(self):
        # QA #7881069332 A: Q - P axial, L = v|q - root|; certified geometry but undefined derivative at the root
        for Rr in (.02, .05, .1):
            for side in (1, -1):
                for v in (.02, .1, .4):
                    for ph in (0, .61, 1.7):
                        Pp = np.array([2 * Rr * math.cos(ph), 2 * Rr * math.sin(ph), 0.0]); cyl = Cylinder((0, 0, 0), (0, 0, 1), Rr, side)
                        for root in (.004, 0.0, .00005, .0002):
                            m = AffineMotion([(x, Pp, Pp + np.array([0, 0, v * (x - root)])) for x in (-.01, .01)])
                            if root == .004:
                                self.assertAlmostEqual(moment_arms_certified(cyl, m, [0.0], 0.0)[0]['r'], v, delta=1e-12)
                            else:
                                with self.assertRaises(Undefined) as cm: moment_arms_certified(cyl, m, [0.0], 0.0)
                                self.assertEqual(cm.exception.reason, 'NONDIFFERENTIABLE_BRACKET')

    def test_qa_duck_typed_motion_refused(self):
        # QA #7881069332 B: an object with pose/pieces/crosses_knot is not a declared affine motion
        class Fake:
            def pose(self, q): return P, rotz(Q0, -0.4 - q)
            def pieces(self, a, b): return [(a, b)]
            def crosses_knot(self, a, b): return False
        for f in (track_certified, moment_arms_certified):
            with self.assertRaises(Undefined) as cm: f(CYL, Fake(), [0.0], th_init(*Fake().pose(0.0), 1))
            self.assertEqual(cm.exception.reason, 'UNSUPPORTED_MOTION')
        class Sub(AffineMotion): pass
        with self.assertRaises(Undefined) as cm:
            track_certified(CYL, Sub([(0, P, Q0), (1, P, rotz(Q0, -0.2))]), [0.0], th_init(P, Q0, 1))
        self.assertEqual(cm.exception.reason, 'UNSUPPORTED_MOTION')
        knots = [[0.0, P.copy(), Q0.copy()], [1.0, P.copy(), rotz(Q0, -0.2)]]; m = AffineMotion(knots)
        knots[1][2][:] = 0.0                                              # caller mutates its own data afterwards
        self.assertAlmostEqual(np.linalg.norm(m.pose(1.0)[1] - rotz(Q0, -0.2)), 0.0, delta=0)
        with self.assertRaises(AttributeError): m.P = None
        with self.assertRaises(ValueError): m.P[0, 0] = 1.0


    def test_qa_negative_or_invalid_steps_refused(self):
        # QA #7881781767 A: negative h reversed the knot test and certified a genuine cusp (left/right dL/dq = .1 / .3)
        Pp = np.array([0.05, 0.0, 0.0])
        m = AffineMotion([(x, Pp, Pp + np.array([0, 0, .02 + x * (.1 if x < 0 else .3)])) for x in (-.01, 0.0, .01)])
        for steps in ((-.001,), (-.001, -.0003, -.0001), (), (0.0,), (float('nan'),), (float('inf'),), ('a',), None):
            with self.assertRaises(Undefined) as cm: moment_arms_certified(CYL, m, [0.0], 0.0, steps=steps)
            self.assertEqual(cm.exception.reason, 'INVALID_STEPS')
        with self.assertRaises(Undefined) as cm: moment_arms_certified(CYL, m, [0.0], 0.0)
        self.assertEqual(cm.exception.reason, 'BRACKET_CROSSES_KNOT')

    def test_qa_arm_accuracy_is_analytic(self):
        # QA #7881781767 B: near-coincident free endpoints; exact r(0) = v^2 root / hypot(eps, v root); FD is only diagnostic
        worst = 0.0
        for Rr in (.02, .05, .1):
            for side in (1, -1):
                for v in (.02, .1, .4):
                    for ph in (0, .61, 1.7):
                        Pp = np.array([2 * Rr * math.cos(ph), 2 * Rr * math.sin(ph), 0.0]); cyl = Cylinder((0, 0, 0), (0, 0, 1), Rr, side)
                        off = np.array([math.cos(ph), math.sin(ph), 0.0])
                        for root in (.000025, .00005, .000075):
                            for ratio in (.25, 1, 4, 40):
                                eps = v * root * ratio
                                m = AffineMotion([(x, Pp, Pp + eps * off + np.array([0, 0, v * (x - root)])) for x in (-.01, .01)])
                                res = moment_arms_certified(cyl, m, [0.0], 0.0)[0]
                                exact = v * v * root / math.hypot(eps, v * root)
                                worst = max(worst, abs(res['r'] - exact) / exact); self.assertEqual(res['r_method'], 'analytic')
        self.assertLess(worst, 1e-9)   # observed ~1.3e-11: rounding of D = Q - P ~ 1e-7 m formed from ~0.1 m coordinates

    def test_analytic_wrapped_arm(self):
        # wrapped and multi-turn classes with axial offset and both endpoints moving: analytic vs Richardson
        for k in (1, 2):
            m = AffineMotion([(-0.1, rotz(P, 0.1, 0.0), rotz(Q0, -0.3, 0.0)), (0.1, rotz(P, -0.05, 0.003), rotz(Q0, -0.9, 0.006))])
            th0 = th_init(*m.pose(0.0), k); r = moment_arms_certified(CYL, m, [0.0], th0)[0]
            self.assertTrue(r['engaged']); self.assertAlmostEqual(r['r'], rich(m, CYL, th0), delta=1e-8)


if __name__ == '__main__':
    unittest.main()
