"""Explicit controls and regression checks. Read the public input on stdin."""

import hashlib
import io
import json
import math
from pathlib import Path
import sys
import unittest

import numpy as np
from numpy.testing import assert_allclose, assert_array_equal

sys.path.insert(0, str(Path(__file__).resolve().parent))
import shared_phase as phase


class Analytic(unittest.TestCase):
    def test_clock_and_inverse(self):
        t = np.array([-.1, 0, .5, 1., 1.5, 2., 2.25, 2.5, 3.5, 4.5, 5.])
        s, v, a = phase.clock(t)
        assert_array_equal(s, [0, 0, .103515625, .5, .896484375, 1, 1, 1, 1.5, 2, 2])
        assert_array_equal(v, [0, 0, .52734375, .9375, .52734375, 0, 0, 0, .9375, 0, 0])
        assert_array_equal(a, [0, 0, 1.40625, 0, -1.40625, 0, 0, 0, 0, 0, 0])
        assert_allclose(phase.descent_times(s[1:6]), t[1:6], atol=1e-15, rtol=0)

    def test_known_vector_and_tiny_hold_displacement(self):
        # The natural cubic on 0 → 1 → 0 has initial slope 1.5. The bound
        # changes it to 1.25, leaving the midpoint curvature -3 unchanged.
        q = np.array([[0., 2., -3.], [1., 2., -1.], [0., 2., -3.]])
        law = phase.SharedPhase(q, [1, 1, 1])
        t = np.linspace(0, 2, 101)
        s, v, a = phase.clock(t)
        y = 1.25*s + s**3 - 2*s**4 + .75*s**5
        dy = 1.25 + 3*s**2 - 8*s**3 + 3.75*s**4
        ddy = 6*s - 24*s**2 + 15*s**3
        delta = q[1] - q[0]
        for k, expected in enumerate([y, dy*v, ddy*v**2 + dy*a]):
            actual = law.state(t)[k]
            offset = q[0] if k == 0 else 0.
            assert_allclose(actual, offset + np.outer(expected, delta), atol=1e-13, rtol=0)
        x = phase.ease(phase.H/2)
        gap = x**2 * (1.5 + .5*x - 1.75*x**2 + .75*x**3)  # 1 - y(1-x)
        for probe in phase.rest_differences(law)[1:3]:
            assert_allclose(probe["d2"], -np.outer(gap/phase.H**2, delta), atol=0, rtol=1e-13)

    def test_interior_peak(self):
        # -(2 - (u - .3)^2) has a signed absolute peak at .3.
        b = np.array([[-1.91], [-2.21], [-1.51]])
        value, time = phase.peak(b, np.array([0.]), np.array([1.]), 1e-12)
        self.assertLessEqual(abs(value + 2), 1e-12)
        self.assertLessEqual(abs(time - .3), 1e-6)


class Commands(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = sys.stdin.buffer.read(phase.SIZE + 1)
        cls.t, cls.q = phase.read_commands(io.BytesIO(cls.raw))
        cls.law = phase.SharedPhase(cls.q, [1, 1, 1])
        cls.result = phase.report(cls.t, cls.q)

    def test_source(self):
        self.assertEqual(hashlib.sha1(b"blob 2943105\0" + self.raw).hexdigest(),
                         "643b9b0ca99fe01cfcf00577054637bb0aa9ea2f")
        rows = json.loads(self.raw)["frames"]
        assert_array_equal(self.t, [r["t"] for r in rows])
        fields = ["knee_flex_deg", "talocrural_rot_deg", "tibial_rotation_deg"]
        assert_allclose(self.q, [[math.radians(r["joints"][k]) for k in fields] for r in rows],
                        atol=5e-16, rtol=0)
        for bad in (self.raw[:-1], self.raw + b"\n",
                    self.raw.replace(b'"hold_until": 2.5', b'"hold_until": 2.4', 1),
                    self.raw.replace(b'"talocrural_rot_deg"', b'"talocrural_bad_deg"', 1)):
            with self.assertRaises(ValueError):
                phase.read_commands(io.BytesIO(bad))

    def test_no_implicit_symmetrization_or_key_deletion(self):
        q = self.q.copy()
        q[1] = q[0]
        with self.assertRaises(ValueError):
            phase.SharedPhase(q, [1, 1, 1])
        for weights in ([1, 1], [1, 0, 1], [1, np.inf, 1]):
            with self.assertRaises(ValueError):
                phase.SharedPhase(self.q, weights)
        q[-2] = q[-1]
        with self.assertRaises(ValueError):
            phase.SharedPhase(q, [1, 1, 1])

    def test_joint_configuration_and_clock(self):
        m = self.law
        length = np.array([math.dist(a, b) for a, b in zip(self.q, self.q[1:])])
        assert_allclose(m.s[1:], 2*np.cumsum(length)/length.sum(), atol=5e-15, rtol=0)
        self.assertTrue(np.all(np.diff(m.times) > 0))
        assert_array_equal(m.times[[0, 285, -1]], [0., 2., 4.5])
        assert_allclose(phase.clock(m.times)[0], m.s, atol=2e-15, rtol=0)
        assert_allclose(m.spatial(m.s)[0], self.q, atol=2e-15, rtol=0)
        assert_allclose(m.state(m.times)[0], self.q, atol=3e-15, rtol=0)
        t = np.linspace(2, 2.5, 1001)
        q, v, a = m.state(t)
        assert_array_equal(q, np.tile(self.q[285], (len(t), 1)))
        assert_array_equal(v, 0.)
        assert_array_equal(a, 0.)
        for values in m.state([0., 4.5])[1:]:
            assert_array_equal(values, 0.)
        plateau = np.linspace(m.times[225], m.times[345], 1001)
        assert_allclose(m.state(plateau)[0][:, 1], self.q[225, 1], atol=1e-15, rtol=0)

    def test_composed_polynomials_against_chain_rule(self):
        # Independently evaluate the degree-25 representation and its derivatives
        # on all 570 moving spans. Zero and one are checked as one-sided limits.
        m = self.law
        dt = m.end - m.start
        b = m.time_controls()
        for k, tol in enumerate((5e-15, 2e-12, 1e-8)):
            n = len(b) - 1
            for u in (0., .15, .5, .83, 1.):
                basis = [math.comb(n, j)*u**j*(1-u)**(n-j) for j in range(n+1)]
                y = np.einsum("i,ijk->jk", basis, b)
                actual = m.state(m.start + u*dt)[k]
                assert_allclose(y + (self.q[:-1] if k == 0 else 0.), actual, atol=tol, rtol=0)
            b = n*np.diff(b, axis=0) / dt[:, None]

    def test_scale_and_units(self):
        scale = np.array([1., 1., 180/math.pi])
        converted = phase.SharedPhase(self.q*scale, 1/scale)
        assert_allclose(converted.times, self.law.times, atol=3e-15, rtol=0)
        x = np.linspace(0, 4.5, 5001)
        for k, tol in enumerate((5e-15, 2e-12, 1e-8)):
            y = self.law.state(x)[k]
            assert_allclose(converted.state(x)[k]/scale, y, atol=tol, rtol=0)
            assert_allclose(self.law.state(4.5-x)[k], (-1)**k*y, atol=tol, rtol=0)

    def test_shape_jumps_and_peaks(self):
        cases = [self.result["primary"], *self.result["sensitivity"]]
        for case in cases:
            m = phase.SharedPhase(self.q, case["scales"])
            self.assertEqual(case["movedKeys"], 568)
            assert_array_equal(case["monotoneMovingSpans"], [570, 570, 570])
            self.assertEqual(case["overshootRad"], 0.)
            self.assertGreater(min(case["polygonMaxSpeedJump"]), .01)
            self.assertLess(np.max(case["spatialMaxJumps"]), 1e-9)
            self.assertLess(np.max(case["temporalMaxJumps"]), 1e-9)
            distance, s = case["peakDistanceToOwnChordAtPhase"]
            i = np.searchsorted(m.s, s) - 1
            chord = self.q[i + 1] - self.q[i]
            delta = m.spatial(s)[0] - self.q[i]
            u = np.clip(delta @ chord / (chord @ chord), 0., 1.)
            self.assertAlmostEqual(np.linalg.norm(delta - u*chord), distance, places=12)
            self.assertGreater(distance, 0.)
            values, times = case["peakAccelAtS"].T
            assert_allclose(np.diag(m.state(times)[2]), values, atol=1e-8, rtol=0)
            self.assertTrue(np.all(abs(values) >= case["threeKeyAccelLowerBound"]))
            self.assertGreater(abs(values[2]), case["axialMonotoneLowerBound64to66"])
        assert_allclose([abs(c["peakAccelAtS"][0, 0]) for c in cases],
                        [15.720448, 9.967497, 65.693620], atol=1e-6, rtol=0)

    def test_step_convergence(self):
        c = self.result["convergence"]
        for group in ("movingKeys", "movingMidpoints"):
            for error in c[group].values():
                self.assertTrue(np.all(error[1:] < .6 * error[:-1]))
        self.assertGreater(c["movingKeys"]["maxErrorD2"][2, 2], 16.)
        for edge in c["rest"]:
            d = abs(edge["d2"])
            self.assertTrue(np.all(d[1:] <= .51*d[:-1]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
