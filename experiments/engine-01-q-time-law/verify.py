"""Numerical controls. Run explicitly with the published JSON on stdin."""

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
import probe


def step(u):
    return 10*u**3 - 15*u**4 + 6*u**5


class Analytic(unittest.TestCase):
    def test_quintic_on_uneven_clock(self):
        # Two different phase durations. Known polynomial and its first two derivatives.
        u = np.array([0., .08, .3, .51, .92, 1.])
        t = np.r_[2*u, 2.5 + 3*u[1:]]
        q = np.r_[-1 + 2*step(u), 1 - 2*step(u[1:])]
        _, curve = probe.build(t, q, 2.5, len(u) - 1)
        s = np.linspace(0, 1, 101)
        for start, duration, direction in [(0., 2., 1.), (2.5, 3., -1.)]:
            x = start + duration*s
            expected = (direction * (2*step(s) - 1),
                        direction * 60*s**2*(1-s)**2 / duration,
                        direction * 120*s*(1-s)*(1-2*s) / duration**2)
            for k, values in enumerate(expected):
                assert_allclose(curve(x, k), values, atol=1e-10, rtol=0)

    def test_exact_extrema_rms_and_kink(self):
        # One unit change per second. Integral of (step(u) - u)^2 is 5/462.
        t, q = np.array([0., 1., 2.5]), np.array([0., 1., 0.])
        line, curve = probe.build(t, q, 1.5, 1)
        result = probe.compare(line, curve, t, q)
        u = (1 - math.sqrt(1 - 4/math.sqrt(30))) / 2
        peaks = np.array(result["deltaRadMinMaxAtS"])[:, 0]
        assert_allclose(peaks, [step(u) - u, u - step(u)], atol=1e-12, rtol=0)
        self.assertAlmostEqual(result["deltaRadRmsTimeWeighted"], math.sqrt(2 * 5/462 / 2.5))
        self.assertAlmostEqual(result["speedMinMaxAtS"][1][0], 15/8)
        self.assertAlmostEqual(result["accelerationMinMaxAtS"][1][0], 10/math.sqrt(3))
        for h in (.125, .0625, .03125):
            assert_allclose(probe.centered(line, 1., h), [.5, -1/h])
        # Deliberately spoil the span. Endpoints alone cannot certify monotonicity.
        curve.offset.c[2, 0] = 10.
        bad = probe.compare(line, curve, t, q)
        self.assertEqual(bad["originalKeyMaxAbsRad"], 0.)
        self.assertIsNone(bad["overshootRad"])
        self.assertGreater(bad["deltaRadMinMaxAtS"][1][0], 1.)


class PublishedCommand(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = sys.stdin.buffer.read(probe.SIZE + 1)
        cls.t, cls.q, cls.end = probe.read_command(io.BytesIO(cls.data))
        cls.line, cls.curve = probe.build(cls.t, cls.q, cls.end)

    def test_reject_other_input(self):
        for data in (b"", self.data[:-1], self.data + b"\n",
                     self.data.replace(b'"hold_until": 2.5', b'"hold_until": 2.4', 1),
                     self.data.replace(b'2.569803196086258', b'2.569803196086259', 1),
                     self.data.replace(b"2.679848566321487", b"2.679848566321488", 1)):
            with self.assertRaises(ValueError):
                probe.read_command(io.BytesIO(data))

    def test_source_and_linear_reference(self):
        self.assertEqual(hashlib.sha1(b"blob 2943105\0" + self.data).hexdigest(),
                         "643b9b0ca99fe01cfcf00577054637bb0aa9ea2f")
        self.assertEqual(len(self.t), 571)
        self.assertEqual(self.end, 2.5)
        rows = json.loads(self.data)["frames"]
        assert_array_equal(self.t, [r["t"] for r in rows])
        assert_allclose(self.q, [math.radians(r["joints"]["knee_flex_deg"]) for r in rows],
                        rtol=0, atol=5e-16)
        assert_array_equal(self.t[[0, 285, 286, -1]], [0., 2., 2.569803196086258, 4.5])
        assert_allclose(np.rad2deg(self.q[[0, 285]]), [2.679848566321487, 126.42961070215397])
        grid = np.linspace(0, 4.5, 10001)
        reference = np.interp(grid, np.insert(self.t, 286, 2.5), np.insert(self.q, 286, self.q[285]))
        assert_allclose(self.line(grid), reference, atol=1e-15, rtol=0)
        assert_allclose(np.rad2deg(self.line.sides(1)[[0, 285, 286, -1]]),
                        [[0, 17.23427], [3.58150, 0], [0, -3.58150], [-17.23427, 0]],
                        atol=5e-6, rtol=0)
        with self.assertRaises(ValueError):
            probe.build(self.t, self.q, 2.)

    def test_keys_hold_and_joins(self):
        c = self.curve
        assert_array_equal(np.delete(c.t, 286), self.t)
        assert_array_equal(c(self.t), self.q)
        assert_array_equal(c(np.linspace(2., 2.5, 1001)), self.q[285])
        for k, tol in enumerate((0., 1e-12, 1e-9)):
            left, right = c.sides(k).T
            assert_allclose(left, right, atol=tol, rtol=0)
            if k:
                assert_array_equal(c.sides(k)[[0, 285, 286, -1]], 0.)
                assert_array_equal(c(np.linspace(2., 2.5, 1001), k), 0.)
            x = np.linspace(0., 2., 2001)
            assert_allclose(c(x, k), (-1)**k * c(4.5-x, k), atol=1e-8, rtol=0)

    def test_span_bounds_and_tradeoff(self):
        c = self.curve
        result = probe.compare(self.line, c, self.t, self.q)
        self.assertEqual(result["monotoneSpans"], 571)
        self.assertEqual(result["overshootRad"], 0.)
        error = np.array(result["deltaRadMinMaxAtS"])
        assert_allclose(error[:, 0], [-.0035755905962, .0012990720423], atol=1e-11, rtol=0)
        assert_allclose(c(error[:, 1]) - self.line(error[:, 1]), error[:, 0], atol=1e-13, rtol=0)
        assert_allclose(c(error[:, 1], 1), self.line(error[:, 1], 1), atol=1e-10, rtol=0)
        self.assertAlmostEqual(result["accelerationMinMaxAtS"][1][0], 20.84637203, places=6)

    def test_variational_condition(self):
        # Vary each free knot's speed or acceleration while fixing all positions.
        # The integral of q''' times each variation's third derivative must vanish.
        c = self.curve
        h = np.diff(c.t)
        z, w = np.polynomial.legendre.leggauss(3)  # quadratic times quadratic
        u = (1 + z) / 2
        jerk = c(c.t[:-1] + np.outer(u, h), 3)
        # Third derivatives of the normalized quintic Hermite basis functions
        # at the start and end of a span. h powers include the integration dt.
        for power, start, end in [(-1, -36 + 192*u - 180*u**2, -24 + 168*u - 180*u**2),
                                  (0, -9 + 36*u - 30*u**2, 3 - 24*u + 30*u**2)]:
            left = (w * start) @ jerk * h**power
            right = (w * end) @ jerk * h**power
            gradient = left[1:] + right[:-1]
            free = np.delete(gradient, [284, 285])  # the hold edges are clamped
            scale = np.max(np.abs(left[1:]) + np.abs(right[:-1]))
            self.assertLess(np.max(np.abs(free)), 1e-7 * scale)

    def test_all_knots_and_midpoints(self):
        c = self.curve
        # Local h never crosses an extra knot. Linear second differences scale as 1/h.
        self.assertLess(probe.FINE_H[0], np.diff(c.t).min()/2)
        jump = np.diff(self.line.sides(1), axis=1).ravel()
        for h in probe.FINE_H:
            assert_allclose(probe.centered(self.line, c.t, h)[:, 1] * h, jump, atol=2e-11, rtol=0)
        for group in probe.report(self.t, self.q, self.end)["maxCenteredErrors"].values():
            errors = np.array([r["maxAbsErrorVA"] for r in group])
            self.assertTrue(np.all(errors[1:] < errors[:-1] * [.3, .55]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
