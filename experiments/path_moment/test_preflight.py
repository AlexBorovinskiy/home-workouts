"""Small fixed controls for the preflight CLI. No simulation or external data."""

import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest

if __package__:
    from . import preflight as pf
else:
    import preflight as pf


class PreflightTests(unittest.TestCase):
    def cli(self, name, status):
        cmd = [sys.executable, "-B", str(Path(pf.__file__)), "--case", name]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0 if status == pf.USABLE else 1, proc.stderr)
        report = json.loads(proc.stdout)
        json.dumps(report, allow_nan=False)
        self.assertTrue(report["synthetic_only"])
        self.assertEqual((report["case"], report["status"]), (name, status))
        data = report["diagnostic"]
        expected = data["raw_r_m_per_rad"] if status == pf.USABLE else None
        self.assertEqual(report["usable_r_m_per_rad"], expected)
        if data is not None:
            self.assertEqual(data["steps_rad"], [0.01, 0.003, 0.001, 0.0003])
            self.assertFalse(data["nondifferentiable_bracket"])
        return data

    def test_collapsed_internal_segment_nonzero_path(self):
        d = self.cli("collapsed", "UNDEFINED")
        self.assertEqual(d["length_m"], 0.3)
        self.assertEqual((d["raw_r_m_per_rad"], d["raw_spread_m_per_rad"]), (0., 0.))
        self.assertIsNone(d["oracle_r_m_per_rad"])
        self.assertEqual([s["index"] for s in d["segments"] if s["issues"]], [1])
        self.assertIsNone(d["segments"][1]["oracle_r_m_per_rad"])

    def test_near_gap_is_unresolved_on_all_default_steps(self):
        d = self.cli("near", "UNRESOLVED")
        self.assertAlmostEqual(d["raw_r_m_per_rad"], 1 / 30000, places=11)
        self.assertLess(d["raw_spread_m_per_rad"], 0.00004)
        self.assertAlmostEqual(d["oracle_r_m_per_rad"], 0.1)
        middle = d["segments"][1]
        self.assertEqual(middle["length_m"], 1e-8)
        self.assertGreater(min(middle["motion_over_length"]), 2999.)
        self.assertGreater(middle["selected_relative_error"], 0.9996)
        self.assertEqual(middle["issues"], ["STENCIL_CAN_SPAN_SEGMENT"])

    def test_agreement_of_totals_cannot_hide_two_bad_segments(self):
        d = self.cli("cancellation", "UNRESOLVED")
        self.assertEqual((d["raw_r_m_per_rad"], d["oracle_r_m_per_rad"]), (0., 0.))
        self.assertEqual(d["raw_spread_m_per_rad"], 0.)
        for s, sign in zip(d["segments"], (1, -1), strict=True):
            self.assertTrue(s["issues"])
            self.assertAlmostEqual(s["oracle_r_m_per_rad"], sign * 0.1)

    def test_moving_middle_and_uniform_rescaling(self):
        base = self.cli("moving_via", pf.USABLE)
        small = self.cli("scaled_via", pf.USABLE)
        self.assertAlmostEqual(small["segments"][0]["length_m"] / 1e-8, 1.)
        for data, scale in ((base, 1.), (small, 5e-8)):
            self.assertAlmostEqual(data["raw_r_m_per_rad"] / scale, 0.04, places=8)
            for s, arm in zip(data["segments"], (0.1, -0.06), strict=True):
                self.assertFalse(s["issues"])
                self.assertAlmostEqual(s["oracle_r_m_per_rad"] / scale, arm)
                self.assertAlmostEqual(s["motion_over_length"][-1], 0.00015)
                self.assertLess(s["abs_error_m_per_rad"][-1], s["abs_error_m_per_rad"][0])

    def test_wrap_rejected_before_geometry(self):
        self.assertIsNone(self.cli("wrap", "UNSUPPORTED_WRAP"))
        self.assertEqual(pf.assess(None, *pf.fixture("wrap"))["status"], "UNSUPPORTED_WRAP")

    def test_oracle_vetoes_sign_or_scale_fault_even_on_smooth_path(self):
        # Perturb returned numbers in a test double only, without modifying the module.
        mtu, _ = pf.geometry()
        for count, factor, reason in ((2, -1., "SEGMENT_REFUSED"), (3, 0.5, "PATH_STENCIL_DISAGREES")):
            def altered(reg, mid, pose, coord):
                out = mtu.moment_arm(reg, mid, pose, coord)
                if len(reg["muscles"][mid]["path"]) == count:
                    out["r"] *= factor
                    out["per_step"] = {h: r * factor for h, r in out["per_step"].items()}
                return out

            proxy = SimpleNamespace(load_registry=mtu.load_registry, validate=mtu.validate,
                                    path_length=mtu.path_length, moment_arm=altered)
            report = pf.assess(proxy, *pf.fixture("moving_via"))
            self.assertEqual(report["status"], "UNRESOLVED")
            self.assertIn(reason, report["diagnostic"]["reasons"])
            self.assertIsNone(report["usable_r_m_per_rad"])


if __name__ == "__main__":
    unittest.main()
