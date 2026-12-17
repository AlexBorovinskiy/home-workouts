"""Small fixed controls for the preflight CLI. No simulation or external data."""

import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest

if __package__:
    from . import preflight as pf
else:
    import preflight as pf


class PreflightTests(unittest.TestCase):
    def cli(self, name, status, *, kernel="OK", net=None, single=False):
        cmd = [sys.executable, "-B", str(Path(pf.__file__)), "--case", name]
        if single:
            cmd.append("--single-step")
        proc = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0 if status == pf.USABLE else 1, proc.stderr)
        report = json.loads(proc.stdout)
        json.dumps(report, allow_nan=False)
        self.assertTrue(report["synthetic_only"])
        self.assertEqual(report["mtu_blob"], "d984b5121b344dc613f42c263b4720d5b7355115")
        self.assertEqual(report["mtu_revision"], "b4a8832851a751393d5361bc0e1c5ee5929fefa1")
        self.assertEqual((report["case"], report["status"]), (name, status))
        self.assertEqual(report["kernel_status"], kernel)
        if net:
            self.assertEqual(report["net_status"], net)
        self.assertIsNone(report["usable_torque_Nm"])
        data = report["diagnostic"]
        expected = data["kernel_r_m_per_rad"] if status == pf.USABLE else None
        self.assertEqual(report["usable_r_m_per_rad"], expected)
        if status == pf.USABLE:
            self.assertIsNotNone(expected)
        if data is not None:
            if kernel != "OK":
                self.assertIsNone(data["kernel_r_m_per_rad"])
                self.assertIn("KERNEL_" + kernel, data["reasons"])
            self.assertEqual(data["steps_rad"], [0.0003] if single else [0.01, 0.003, 0.001, 0.0003])
            self.assertEqual(data["has_step_comparison"], not single)
            self.assertFalse(data["nondifferentiable_bracket"])
            for row, pair in zip(data["local_segments"], data["segments"], strict=True):
                i = pair["index"]
                self.assertEqual(set(row), {"segment", "r", "spread", "length_m", "resolved"})
                self.assertEqual(row["segment"], [str(i), str(i + 1)])
                self.assertIsInstance(row["resolved"], bool)
                self.assertAlmostEqual(row["length_m"], pair["length_m"])
                if pair["kernel_r_m_per_rad"] is not None:
                    self.assertEqual(row["r"], pair["kernel_r_m_per_rad"])
        return data

    def test_masked_short_segment_blocks_both_signs(self):
        mtu, _ = pf.geometry()
        for case, sign, raw in (("masked_positive", 1, -.09996664829204963),
                                ("masked_negative", -1, -.10003331495796418)):
            d = self.cli(case, "UNRESOLVED", kernel="UNRESOLVED_LOCAL_SEGMENT", net="LOCAL_VETO")
            # The CLI must pass through all five fields from the whole-path call.
            reg, pose, coord = pf.fixture(case)
            source = mtu.moment_arm(mtu.load_registry(reg), "toy", pose, coord)
            self.assertEqual(d["local_segments"], source["local_segments"])
            self.assertAlmostEqual(d["oracle_r_m_per_rad"], sign * .125 - .1)
            self.assertAlmostEqual(d["raw_r_m_per_rad"], raw, places=11)
            ab, bc = d["local_segments"]
            self.assertEqual((ab["length_m"], bc["length_m"]), (1e-8, .05))
            self.assertEqual((ab["resolved"], bc["resolved"]), (False, True))
            self.assertGreater(ab["spread"], 0.)
            self.assertGreater(sign * ab["r"], 0.)  # Nonzero evidence survives rejection.
            first, second = d["segments"]
            self.assertEqual(first["kernel_status"], "UNRESOLVED_LOCAL_SEGMENT")
            self.assertIsNone(first["kernel_r_m_per_rad"])
            self.assertIsNone(first["stencil_r_m_per_rad"])
            self.assertIn("STENCIL_CAN_SPAN_SEGMENT", first["issues"])
            self.assertEqual(second["kernel_status"], "OK")
            self.assertFalse(second["issues"])

    def test_resolved_long_gap_controls(self):
        for case, expected in (("long_positive", .025), ("long_negative", -.225)):
            d = self.cli(case, pf.USABLE, net="SIGN_SEPARATED")
            self.assertTrue(all(row["resolved"] for row in d["local_segments"]))
            self.assertEqual(d["local_segments"][0]["length_m"], .01)
            self.assertAlmostEqual(d["oracle_r_m_per_rad"], expected)
            self.assertAlmostEqual(d["kernel_r_m_per_rad"], expected)
            self.assertLessEqual(abs(d["kernel_r_m_per_rad"] - expected), d["net_bound_m_per_rad"])

    def test_inconsistent_local_diagnostics_block_ok_before_arithmetic(self):
        mtu, _ = pf.geometry()
        for fault in ("missing", "order", "nonfinite", "unresolved"):
            def damaged(reg, mid, pose, coord):
                result = mtu.moment_arm(reg, mid, pose, coord)
                if len(reg["muscles"][mid]["path"]) == 3:
                    rows = result["local_segments"]
                    if fault == "missing":
                        del result["local_segments"]
                    elif fault == "order":
                        rows.reverse()
                    elif fault == "nonfinite":
                        rows[0]["spread"] = float("nan")
                    else:
                        rows[0]["resolved"] = False
                    result["per_step"] = dict.fromkeys(result["per_step"], object())
                return result

            proxy = SimpleNamespace(load_registry=mtu.load_registry, validate=mtu.validate,
                                    path_length=mtu.path_length, moment_arm=damaged)
            report = pf.assess(proxy, *pf.fixture("long_positive"))
            self.assertEqual((report["kernel_status"], report["net_status"]), ("OK", "LOCAL_VETO"))
            self.assertIsNone(report["usable_r_m_per_rad"])
            self.assertIsNone(report["usable_torque_Nm"])
            reason = "OK_WITH_UNRESOLVED_SEGMENT" if fault == "unresolved" else "INVALID_LOCAL_SEGMENTS"
            self.assertIn(reason, report["diagnostic"]["reasons"])
            json.dumps(report, allow_nan=False)

    def test_collapsed_internal_segment_nonzero_path(self):
        d = self.cli("collapsed", "UNDEFINED", kernel="UNDEFINED_COLLAPSED_SEGMENT")
        self.assertEqual(d["length_m"], 0.3)
        self.assertEqual((d["raw_r_m_per_rad"], d["raw_spread_m_per_rad"]), (0., 0.))
        self.assertIsNone(d["oracle_r_m_per_rad"])
        self.assertEqual([s["index"] for s in d["segments"] if s["issues"]], [1])
        self.assertIsNone(d["segments"][1]["oracle_r_m_per_rad"])

    def test_near_gap_is_unresolved_on_all_default_steps(self):
        d = self.cli("near", "UNRESOLVED", kernel="UNRESOLVED_LOCAL_SEGMENT", net="LOCAL_VETO")
        self.assertAlmostEqual(d["raw_r_m_per_rad"], 1 / 30000, places=11)
        self.assertLess(d["raw_spread_m_per_rad"], 0.00004)
        self.assertAlmostEqual(d["oracle_r_m_per_rad"], 0.1)
        middle = d["segments"][1]
        self.assertEqual(middle["length_m"], 1e-8)
        self.assertGreater(min(middle["motion_over_length"]), 2999.)
        self.assertIsNone(middle["kernel_r_m_per_rad"])
        self.assertIsNone(middle["selected_relative_error"])
        self.assertIn("STENCIL_CAN_SPAN_SEGMENT", middle["issues"])
        self.assertIn("KERNEL_UNRESOLVED_LOCAL_SEGMENT", middle["issues"])

    def test_agreement_of_totals_cannot_hide_two_bad_segments(self):
        d = self.cli("cancellation", "UNRESOLVED", kernel="UNRESOLVED_LOCAL_SEGMENT", net="LOCAL_VETO")
        self.assertEqual([row["resolved"] for row in d["local_segments"]], [False, False])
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
        self.assertIsNone(self.cli("wrap", "UNSUPPORTED_WRAP", kernel=None))
        self.assertEqual(pf.assess(None, *pf.fixture("wrap"))["status"], "UNSUPPORTED_WRAP")

    def test_oracle_vetoes_sign_or_scale_fault_even_on_smooth_path(self):
        # Perturb returned numbers in a test double only, without modifying the module.
        mtu, _ = pf.geometry()
        for count, factor, reason in ((2, -1., "SEGMENT_REFUSED"), (3, 0.5, "PATH_STENCIL_DISAGREES")):
            def altered(reg, mid, pose, coord):
                out = mtu.moment_arm(reg, mid, pose, coord)
                if len(reg["muscles"][mid]["path"]) == count and out["status"] == "OK" and out["r"] is not None:
                    out["r"] *= factor
                    out["per_step"] = {h: r * factor for h, r in out["per_step"].items()}
                return out

            proxy = SimpleNamespace(load_registry=mtu.load_registry, validate=mtu.validate,
                                    path_length=mtu.path_length, moment_arm=altered)
            report = pf.assess(proxy, *pf.fixture("moving_via"))
            self.assertEqual(report["status"], "UNRESOLVED")
            self.assertIn(reason, report["diagnostic"]["reasons"])
            self.assertIsNone(report["usable_r_m_per_rad"])

    def test_net_positive_and_kernel_veto_at_same_analytic_arm(self):
        accepted = self.cli("net_positive", pf.USABLE, net="SIGN_SEPARATED")
        refused = self.cli("net_positive_asym", "UNRESOLVED",
                           kernel="UNRESOLVED_STEP_SPREAD", net="UNRESOLVED_NET")
        for d in (accepted, refused):
            self.assertAlmostEqual(d["oracle_r_m_per_rad"], 0.025)
            self.assertFalse(d["oracle_envelope_includes_zero"])
        self.assertAlmostEqual(accepted["kernel_r_m_per_rad"], 0.025)
        self.assertIsNone(refused["kernel_r_m_per_rad"])
        self.assertEqual(refused["reasons"], ["KERNEL_UNRESOLVED_STEP_SPREAD"])

    def test_smooth_zero_and_same_sign_near_zero(self):
        for case, net in (("net_zero", "ZERO_COMPATIBLE"), ("net_near", "UNRESOLVED_NET")):
            d = self.cli(case + "_asym", "UNRESOLVED", kernel="UNRESOLVED_STEP_SPREAD", net=net)
            self.assertTrue(all(not s["issues"] for s in d["segments"]))
            self.assertEqual(d["net_bound_m_per_rad"],
                             sum(s["smooth_bound_m_per_rad"][-1] for s in d["segments"]))
            self.assertTrue(d["oracle_envelope_includes_zero"])
            self.assertGreater(d["raw_r_m_per_rad"], 0.)
            if case == "net_zero":
                self.assertEqual(d["oracle_r_m_per_rad"], 0.)
            else:
                y = 4 * (1 - 1e-8)
                self.assertEqual(d["oracle_r_m_per_rad"], (4/5 - y / math.hypot(3, y)) / 8)
                self.assertGreater(d["oracle_r_m_per_rad"], 0.)
                self.assertLess(d["oracle_r_m_per_rad"], d["net_bound_m_per_rad"])
                self.assertGreater(d["raw_r_m_per_rad"], d["oracle_r_m_per_rad"])

    def test_single_step_always_withheld_even_without_local_veto(self):
        for case in ("near", "net_positive", "masked_positive"):
            d = self.cli(case, "UNRESOLVED", net="NO_STEP_COMPARISON", single=True)
            self.assertIn("NO_STEP_COMPARISON", d["reasons"])
            self.assertEqual(d["raw_spread_m_per_rad"], 0.)
            self.assertIsNotNone(d["kernel_r_m_per_rad"])
            self.assertTrue(all(row["resolved"] for row in d["local_segments"]))
            self.assertEqual("SEGMENT_REFUSED" in d["reasons"], case != "net_positive")
            if case == "near":
                self.assertAlmostEqual(d["kernel_r_m_per_rad"], 1 / 30000, places=11)
                self.assertEqual(d["oracle_r_m_per_rad"], 0.1)
                self.assertGreater(d["segments"][1]["selected_relative_error"], 0.9996)
            if case == "masked_positive":
                self.assertLess(d["kernel_r_m_per_rad"], 0.)
                self.assertGreater(d["oracle_r_m_per_rad"], 0.)

    def test_kernel_refusal_before_arithmetic_for_path_and_segment(self):
        mtu, _ = pf.geometry()
        for count in (2, 3):
            for status, value, reason in (("OK", None, "KERNEL_NULL_ARM"),
                                          ("OK", float("nan"), "KERNEL_INVALID_ARM"),
                                          ("UNRESOLVED_LOCAL_SEGMENT", None,
                                           "KERNEL_UNRESOLVED_LOCAL_SEGMENT"),
                                          ("NONDIFFERENTIABLE_BRACKET", 0.5,
                                           "KERNEL_NONDIFFERENTIABLE_BRACKET")):
                def blocked(reg, mid, pose, coord):
                    result = mtu.moment_arm(reg, mid, pose, coord)
                    if len(reg["muscles"][mid]["path"]) == count:
                        result.update(status=status, r=value, r_raw=17.)
                        # Poison the rejected samples. Even diagnostic arithmetic would fail.
                        result["per_step"] = dict.fromkeys(result["per_step"], object())
                    return result

                proxy = SimpleNamespace(load_registry=mtu.load_registry, validate=mtu.validate,
                                        path_length=mtu.path_length, moment_arm=blocked)
                result = pf.assess(proxy, *pf.fixture("net_positive"))
                self.assertIsNone(result["usable_r_m_per_rad"])
                self.assertIsNone(result["usable_torque_Nm"])
                if status == "UNRESOLVED_LOCAL_SEGMENT":
                    self.assertEqual(result["net_status"], "LOCAL_VETO")
                d = result["diagnostic"]
                rejected = d if count == 3 else d["segments"][0]
                self.assertIn(reason, rejected["reasons"] if count == 3 else rejected["issues"])
                self.assertIsNone(rejected["kernel_r_m_per_rad"])
                if count == 2:
                    self.assertIsNone(rejected["stencil_r_m_per_rad"])
                json.dumps(result, allow_nan=False)

    def test_net_veto_is_independent_of_kernel_veto(self):
        # Equal triangle scales: real kernel OK for the path and both segments.
        for case, net in (("net_zero", "ZERO_COMPATIBLE"), ("net_near", "UNRESOLVED_NET")):
            d = self.cli(case, "UNRESOLVED", kernel="OK", net=net)
            self.assertTrue(all(s["kernel_status"] == "OK" and not s["issues"] for s in d["segments"]))
            self.assertEqual(d["reasons"], ["NET_ENVELOPE_INCLUDES_ZERO"])
            self.assertTrue(d["oracle_envelope_includes_zero"])
            for key in ("kernel_r_m_per_rad", "oracle_r_m_per_rad"):
                if case == "net_zero":
                    self.assertEqual(d[key], 0.)
                else:
                    self.assertGreater(d[key], 0.)
                    self.assertLess(d[key], d["net_bound_m_per_rad"])

    def test_reject_changed_kernel_before_execution(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "path_moment" / "preflight.py"
            kernel = Path(tmp) / "muscle-functional" / "mtu.py"
            script.parent.mkdir()
            kernel.parent.mkdir()
            script.write_bytes(Path(pf.__file__).read_bytes())
            kernel.write_bytes(b"raise RuntimeError('executed')\n")
            proc = subprocess.run([sys.executable, "-B", str(script), "--case", "net_positive"],
                                  capture_output=True, text=True)
            self.assertEqual((proc.returncode, proc.stdout), (2, ""))
            self.assertIn(pf.KERNEL_BLOB, proc.stderr)
            self.assertNotIn("executed", proc.stderr)


if __name__ == "__main__":
    unittest.main()
