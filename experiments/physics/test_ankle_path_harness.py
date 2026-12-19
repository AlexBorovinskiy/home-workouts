"""Author controls for the synthetic fixture only. No production thresholds."""

import itertools
import math
import unittest

if __package__:
    from . import ankle_path_harness as harness
else:
    import ankle_path_harness as harness


def diagnose(provider):
    report = harness.measure(provider, harness.analytic)
    # Allow for centred differences and Simpson quadrature in this fixture.
    faults = {key for key, error in report["max_abs_error"].items()
              if error > (1e-9 if key == "dL_dq_m_rad" else 1e-12)}
    for key in ("deterministic", "distinct", "clock_invariant"):
        if not report[key]:
            faults.add(key)
    work = report["work_J"]
    for key in ("by_length", "by_torque"):
        if abs(work[key] - work["reference"]) > 1e-9:
            faults.add(key)
    return report, faults


class PathControls(unittest.TestCase):
    def test_live_stages_and_repeatable_full_path(self):
        report, faults = diagnose(harness.synthetic)
        self.assertEqual(faults, set())
        rows = report["stages"]
        self.assertEqual([r["t_s"] for r in rows], [0, .02, .02, .04, .04, .06, .06, .08])
        for i in (1, 3, 5):  # k2/k3, step boundary k4/k1, k2/k3
            for key in ("q_rad", "length_m", "arm_m_rad", "torque_Nm"):
                self.assertNotEqual(rows[i][key], rows[i + 1][key])
        self.assertGreater(harness.synthetic(0, harness.Q_A)[1], 0)
        self.assertLess(harness.synthetic(0, harness.Q_B)[1], 0)
        self.assertLess(report["work_J"]["reference"], 0.0)

    def test_stale_time_key(self):
        for key in (None, 0.0, 0.04):  # always stale, exact start only, boundary only
            cache = {}

            def stale(t, q):
                if key is not None and t != key:
                    return harness.synthetic(t, q)
                if t not in cache:
                    cache[t] = harness.synthetic(t, q)
                return cache[t]

            with self.subTest(key=key):
                report, faults = diagnose(stale)
                self.assertTrue({"distinct", "length_m", "dL_dq_m_rad", "torque_Nm"} <= faults)
                if key != 0.0:
                    rows = report["stages"]
                    self.assertNotEqual(rows[3]["q_rad"], rows[4]["q_rad"])
                    self.assertEqual(rows[3]["length_m"], rows[4]["length_m"])

    def test_tendon_only(self):
        report, faults = diagnose(lambda t, q: (harness.SHARED_M, 0.0))
        self.assertTrue({"length_m", "dL_dq_m_rad", "torque_Nm", "by_length", "by_torque"} <= faults)
        self.assertEqual(report["work_J"]["by_torque"], 0)

    def test_double_shared_chord_only_absolute_length_exposes_it(self):
        def double(t, q):
            length, arm = harness.synthetic(t, q)
            return length + harness.SHARED_M, arm

        report, faults = diagnose(double)
        self.assertEqual(faults, {"length_m"})
        self.assertAlmostEqual(report["max_abs_error"]["length_m"], 0.125, delta=1e-12)

    def test_reversed_arm_preserves_length(self):
        def reverse(t, q):
            length, arm = harness.synthetic(t, q)
            return length, -arm

        self.assertEqual(diagnose(reverse)[1], {"arm_m_rad", "torque_Nm", "by_torque"})

    def test_phase_offset_and_history_dependence(self):
        def offset(t, q):
            length, arm = harness.synthetic(t, q)
            return length + 0.01 * t, arm

        self.assertEqual(diagnose(offset)[1], {"clock_invariant", "length_m"})
        calls = itertools.count()
        self.assertIn("deterministic", diagnose(lambda t, q: offset(next(calls), q))[1])

    def test_no_silent_fallback(self):
        for invalid in ((math.nan, 0), (0, 0), (0.25, math.inf), None):
            with self.subTest(invalid=invalid), self.assertRaises((ValueError, TypeError)):
                harness.measure(lambda t, q: invalid, harness.analytic)


if __name__ == "__main__":
    unittest.main()
