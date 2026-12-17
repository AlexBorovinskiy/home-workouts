"""Synthetic analytic controls plus the real CSV entry point on all three clocks."""

import csv
import io
import math
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest

import numpy as np

import audit


HERE = Path(__file__).resolve().parent


def invoke(*args, path=HERE / "audit.py"):
    return subprocess.run([sys.executable, "-B", str(path), *args], capture_output=True, text=True)


class AnalyticControls(unittest.TestCase):
    # Independent algebraic fixtures. None is sent to the simulator.
    def test_wrong_sign_and_milliseconds_are_detected(self):
        t = np.arange(5) / 4
        q, w = 2*t - t**2/2, 2 - t
        # I = 2, torque = -2 Nm. Exact kinetic change and work are both -3 J.
        def residual(sign, time_scale):
            return audit.ledger(t*time_scale, q, w, sign*10., 0.,
                                inertia=2., mgL=0., r=0.2, c=0.)[-1]

        np.testing.assert_array_equal(residual(1, 1), np.zeros_like(t))
        self.assertEqual(residual(-1, 1)[-1], -6.)
        self.assertEqual(residual(1, 1000)[-1], 2997.)

    def test_constant_speed_with_distinct_positive_loss(self):
        t = np.arange(5) / 4
        # Driving torque -3 Nm exactly offsets +3 Nm viscous torque.
        _, _, _, work, _, loss, error = audit.ledger(
            t, -2*t, np.full_like(t, -2.), 30., 0., inertia=2., mgL=0., r=0.1, c=1.5)
        self.assertEqual((work[-1], loss[-1]), (6., 6.))
        np.testing.assert_array_equal(error, np.zeros_like(t))

    def test_gravity_only_counted_once(self):
        # Exact q'' = sin(q), K + cos(q) = 1.
        t = np.linspace(0, 1, 17)
        q, w = 4*np.arctan(np.exp(t - 2)), 2/np.cosh(t - 2)
        K, U, dU, *_, R = audit.ledger(t, q, w, 0., 0., inertia=1., mgL=1., r=0., c=0.)
        self.assertLess(dU[-1], -0.5)
        np.testing.assert_allclose(K + U, 1., rtol=0., atol=1e-14)
        np.testing.assert_allclose(R, 0., rtol=0., atol=1e-14)

    def test_split_force_against_pinned_scalar_law(self):
        p = audit.parameters()
        self.assertEqual(p["c"], 0.)
        law = runpy.run_path(str(audit.MODEL))["mtu_force"]
        q = np.array([-0.1, 0., 0.01, 0.02, -0.03, 0.04, 0.05])
        w = np.array([-16., -2., -0.1, 0., 0.1, 3., 16.])
        a = np.linspace(0., 1., len(q))
        active, passive = audit.split_force(p, q, w, a)
        expected = [law(p, x, v, activation) for x, v, activation in zip(q, w, a)]
        np.testing.assert_allclose(active + passive, expected, rtol=1e-13, atol=1e-12)
        np.testing.assert_allclose(passive, [law(p, x, 0., 0.) for x in q], rtol=1e-13)


class EntryPoint(unittest.TestCase):
    def test_bad_source_or_unlisted_speed_yields_no_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "feedback_energy" / "audit.py"
            path.parent.mkdir()
            shutil.copyfile(HERE / "audit.py", path)
            model, adapter = root / audit.MODEL.name, root / "report_window" / "adapter.py"
            adapter.parent.mkdir()
            for target, expected in ((model, audit.MODEL_BLOB), (adapter, audit.ADAPTER_BLOB)):
                shutil.copyfile(audit.MODEL, model)
                shutil.copyfile(audit.ADAPTER, adapter)
                target.write_bytes(b"raise RuntimeError('executed')\n")
                proc = invoke(path=path)
                self.assertEqual((proc.returncode, proc.stdout), (2, ""))
                self.assertIn(expected, proc.stderr)
                self.assertNotIn("executed", proc.stderr)
        proc = invoke("--v0-deg-s", "-7.25")
        self.assertEqual((proc.returncode, proc.stdout), (2, ""))

    def test_all_reported_balances_and_common_endpoints(self):
        proc = invoke()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        actual = list(csv.DictReader(io.StringIO(proc.stdout)))
        with (HERE / "balance.csv").open(encoding="utf-8", newline="") as f:
            saved = list(csv.DictReader(f))
        self.assertEqual((len(actual), len(saved)), (15, 15))
        cases = {-5: (10., [5001, 10001, 20001]), -7: (10., [5001, 10001, 20001]),
                 -7.5: (10., [5001, 10001, 20001]), -8: (1.912, [957, 1916, 3833]),
                 -10: (0.914, [458, 915, 1830])}
        for i, (v, (end, counts)) in enumerate(cases.items()):
            previous = None
            for j, ms in enumerate((2, 1, 0.5)):
                row = actual[3*i+j]
                self.assertEqual((float(row["v0_deg_s"]), float(row["dt_ms"])), (v, ms))
                self.assertEqual(int(row["prefix_rows"]), counts[j])
                self.assertEqual(float(row["common_end_s"]), end)
                self.assertLessEqual(end, float(row["prefix_end_s"]))
                self.assertEqual(float(row["D_J"]), 0.)
                peak = float(row["common_peak_J"])
                if previous is not None:
                    self.assertLess(peak, previous)
                    self.assertAlmostEqual(float(row["p_observed"]), math.log2(previous / peak), places=11)
                previous = peak
                reference = saved[3*i+j]
                self.assertEqual(row.keys(), reference.keys())
                for name, value in reference.items():
                    if name == "status" or not value:
                        self.assertEqual(row[name], value)
                    else:
                        # Ratios of small residuals are sensitive to platform roundoff.
                        tol = 1e-7 if name in ("peak_ratio", "p_observed") else 1e-10
                        self.assertTrue(math.isclose(float(row[name]), float(value), abs_tol=tol,
                                                     rel_tol=0.), (v, ms, name))

        # Recompute two endpoint integrals with the original scalar force and math.fsum.
        p = audit.parameters()
        law = runpy.run_path(str(audit.MODEL))["mtu_force"]
        for v in (-7.5, -8):
            row = next(r for r in actual if float(r["v0_deg_s"]) == v and float(r["dt_ms"]) == 1)
            _, trace = audit.cli_prefix(v, 1)
            end = round(1000*float(row["common_end_s"]))

            def integrate(passive_only):
                power = [-p["r"] * law(p, q, w, 0. if passive_only else a) * w
                         for _, q, w, a in trace[:end + 1]]
                return math.fsum([power[0]/2, *power[1:-1], power[-1]/2]) / 1000.

            work, passive = integrate(False), integrate(True)
            self.assertAlmostEqual(work, float(row["W_MTU_J"]), places=11)
            self.assertAlmostEqual(passive, float(row["W_passive_J"]), places=11)
            self.assertAlmostEqual(work - passive, float(row["W_active_J"]), places=11)
            _, q, w, _ = trace[[0, end]].T
            change = 33*(w[1]**2 - w[0]**2) + 588.6*(math.cos(q[1]) - math.cos(q[0]))
            self.assertAlmostEqual(change - work, float(row["R_J"]), places=11)


if __name__ == "__main__":
    unittest.main()
