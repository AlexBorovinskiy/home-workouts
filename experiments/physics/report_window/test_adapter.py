"""Synthetic boundary tests and a direct raw-vs-CLI comparison of all six runs."""

import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import numpy as np

import adapter


HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "adapter.py"
SOURCE = HERE.parent / "ankle_sandbox.py"


def run_cli(*args, script=SCRIPT):
    return subprocess.run([sys.executable, "-B", str(script), *args],
                          text=True, capture_output=True, check=False)


def read_report(*args):
    process = run_cli(*args)
    if process.returncode:
        raise AssertionError(process.stderr)
    return json.loads(process.stdout)


class ReportingTests(unittest.TestCase):
    def setUp(self):
        # Fabricated clock and state rows, independent of the model.
        self.trace = np.zeros((5001, 4))
        self.trace[:, 0] = np.arange(5001) * 0.002
        self.trace[:, 1] = np.radians(3.0)

    def report(self, lo=-5.0, hi=5.0):
        return adapter.present(self.trace, dt_ms=2, lower_deg=lo, upper_deg=hi, prefix=True)

    def test_both_boundaries_inclusive_then_one_ulp_outside(self):
        for sign, side in ((-1, "lower"), (1, "upper")):
            with self.subTest(side=side):
                edge = np.radians(5 * sign)
                outside = np.nextafter(edge, sign * np.inf)
                self.trace[:2, 1] = edge, outside
                result = self.report()
                self.assertEqual(result["status"], "OUT_OF_REPORTING_DOMAIN")
                self.assertEqual(result["event"], dict(index=1, last_in_domain_s=0.,
                                 observed_s=.002, side=side, bound_deg=5 * sign, observed_q_sign=sign))
                self.assertEqual(result["prefix"], [self.trace[0].tolist()])
                self.assertIsNone(result["terminal"])
                # Re-entry, late non-finites and changes after the exit cannot affect output.
                saved = self.trace.copy()
                self.trace[2:] = np.nan
                self.assertEqual(self.report(), result)
                self.trace = saved

    def test_side_and_signed_angle_are_independent(self):
        self.trace[4, 1] = np.radians(0.5)
        event = self.report(1., None)["event"]
        self.assertEqual((event["side"], event["observed_q_sign"]), ("lower", 1))

    def test_outside_at_start_has_no_predecessor(self):
        for sign in (-1, 1):
            self.trace[0, 1] = np.radians(6 * sign)
            result = self.report()
            self.assertEqual(result["prefix"], [])
            self.assertIsNone(result["event"]["last_in_domain_s"])
            self.assertEqual(result["event"]["observed_s"], 0)
            self.assertEqual(result["event"]["observed_q_sign"], sign)

    def test_exit_on_final_sample_preempts_terminal_check(self):
        self.trace[-1, 1] = np.radians(6)
        result = self.report(None, 5)
        self.assertEqual(result["included_rows"], 5000)
        self.assertEqual(result["event"]["observed_s"], 10)
        self.assertIsNone(result["terminal"])

    def test_recovery_distinct_from_no_recovery_at_horizon(self):
        self.trace[3999, 2] = 1.0  # 7.998 s is outside the terminal window.
        self.assertEqual(self.report()["status"], "RECOVERED")
        for column, value in ((1, np.radians(3.02)), (2, np.radians(-0.01))):
            old = self.trace[4000, column]
            self.trace[4000, column] = value  # The 8 s sample counts. Equality fails.
            result = self.report()
            self.assertEqual(result["status"], "NOT_RECOVERED_BY_HORIZON")
            self.assertIsNone(result["event"])
            self.assertIsNotNone(result["terminal"])
            self.assertEqual(result["included_rows"], 5001)
            self.trace[4000, column] = old

    def test_bad_clock_and_nonfinite_columns(self):
        for col in range(4):
            for bad in (np.nan, np.inf, -np.inf):
                old = self.trace[3, col]
                self.trace[3, col] = bad
                result = self.report()
                self.assertEqual(result["status"], "NONFINITE_SAMPLE")
                self.assertEqual(result["prefix"], self.trace[:3].tolist())
                self.assertEqual(result["event"]["observed_s"], .006 if col else None)
                self.assertIsNone(result["terminal"])
                json.dumps(result, allow_nan=False)
                self.trace[3, col] = old
        self.trace[1, 0] = 0
        self.assertEqual(self.report()["status"], "INVALID_CLOCK")

    def test_require_bounds_and_complete_trace(self):
        for lo, hi in ((None, None), (1, 1), (1, -1), (False, None), (np.nan, 2), (-5, np.inf)):
            with self.assertRaises(ValueError):
                self.report(lo, hi)
        self.trace = self.trace[:-1]
        with self.assertRaises(ValueError):
            self.report()


class EntryPointTests(unittest.TestCase):
    def test_source_mismatch_before_execution(self):
        with tempfile.TemporaryDirectory() as root:
            entry = Path(root) / HERE.name / SCRIPT.name
            entry.parent.mkdir()
            shutil.copyfile(SCRIPT, entry)
            (entry.parent.parent / SOURCE.name).write_bytes(b"raise RuntimeError('executed')\n")
            process = run_cli("regression", script=entry)
            self.assertEqual(process.returncode, 2)
            self.assertIn(adapter.BLOB, process.stderr)
            self.assertNotIn("executed", process.stderr)
            self.assertEqual(process.stdout, "")

    def test_cli_rejects_unpinned_cases_and_bulk_export(self):
        for command in (("case", "--dt-ms", "nan", "--v0-deg-s", "-10"),
                        ("case", "--dt-ms", "1", "--v0-deg-s", "-9"),
                        ("regression", "--prefix")):
            process = run_cli(*command)
            self.assertEqual(process.returncode, 2)
            self.assertEqual(process.stdout, "")

    def test_all_six_against_unmodified_simulator(self):
        self.assertEqual(hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
                         "238daa4cdec540541701c7fcfd4a09607a184debdc0396ec34198bb27a66d558")
        spec = importlib.util.spec_from_file_location("raw_control", SOURCE)
        model = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(model)
        report = read_report("regression")
        saved = json.loads((HERE / "regression.json").read_text(encoding="utf-8"))
        self.assertEqual(report["inclusive_reporting_bounds"], {"lower_deg": -5., "upper_deg": None})
        self.assertEqual(len(report["runs"]), 6)
        for run in report["runs"]:
            self.assertNotIn("prefix", run)
        ref = np.radians(3.)
        for i, (ms, first) in enumerate(((2, 458), (1, 915), (0.5, 1830))):
            for j, v in enumerate((-5, -10)):
                with self.subTest(dt_ms=ms, v0=v):
                    raw, a = model.simulate_fb(model.SYN, ref, np.radians(v), ref, 4, 1, 10, ms / 1000)
                    self.assertTrue(np.isfinite(raw).all())
                    self.assertEqual(raw[-1, 0], 10.)
                    self.assertAlmostEqual(float(a), 0.149121146727, places=12)
                    case = read_report("case", "--dt-ms", str(ms), "--v0-deg-s", str(v), "--prefix")
                    run, = case["runs"]
                    prefix = np.array(run.pop("prefix"), dtype=np.float64)
                    self.assertEqual(run, report["runs"][2 * i + j])
                    self.assertEqual((run["dt_ms"], run["v0_deg_s"], run["a_ref"]), (ms, v, a))
                    stop = first if v == -10 else len(raw)
                    self.assertEqual((run["computed_rows"], run["included_rows"]), (len(raw), stop))
                    self.assertEqual(prefix.shape, (stop, 4))
                    self.assertTrue(prefix.tobytes() == raw[:stop].tobytes(), "prefix changed")
                    if v == -10:
                        self.assertEqual(int(np.flatnonzero(raw[:, 1] < np.radians(-5.))[0]), first)
                        self.assertLess(raw[first:, 1].min(), -2 * np.pi)  # Raw tail really exists.
                        self.assertLess(prefix[:, 1].min(), 0.)  # Vertical crossing is retained.
                        self.assertEqual(run["status"], "OUT_OF_REPORTING_DOMAIN")
                        self.assertEqual(run["event"], dict(index=first, last_in_domain_s=raw[first - 1, 0],
                                         observed_s=raw[first, 0], side="lower", bound_deg=-5., observed_q_sign=-1))
                        self.assertIsNone(run["terminal"])
                    else:
                        self.assertEqual(run["status"], "RECOVERED")
                        self.assertIsNone(run["event"])
                        final = raw[raw[:, 0] >= 8.]
                        self.assertEqual(run["terminal"], dict(max_error_deg=np.degrees(abs(final[:, 1] - ref).max()),
                                         max_speed_deg_s=np.degrees(abs(final[:, 2]).max())))
        # Allow tiny cross-platform math differences only in the stored reference aggregates.
        for got, expected in zip(report["runs"], saved["runs"]):
            self.assertAlmostEqual(got.pop("a_ref"), expected.pop("a_ref"), places=12)
            if got["terminal"] is not None:
                for key, value in got.pop("terminal").items():
                    self.assertAlmostEqual(value, expected["terminal"][key], places=10)
                expected.pop("terminal")
        self.assertEqual(report, saved)


if __name__ == "__main__":
    unittest.main()
