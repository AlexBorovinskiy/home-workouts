"""Consumer checks only. Run each pinned CLI case once and reuse its JSON."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

if __package__:
    from . import heel_events as events
else:
    import heel_events as events


SCRIPT = Path(events.__file__).resolve()
EXPECTED = {"heel_raise.py": "4aa1c7d8092ff57130bf862c9bf6041b25bea3c1",
            "ankle_sandbox.py": "c5ff3ab7e7c71cffaa72f3fb2516aa4978655baa"}


def cli(case, script=SCRIPT):
    return subprocess.run([sys.executable, "-B", str(script), "--case", case],
                          cwd=script.parent, capture_output=True, text=True)


class ReporterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = {}
        for case in ("nominal", "zero", "weak"):
            proc = cli(case)
            if proc.returncode or proc.stderr:
                raise AssertionError(proc.stderr)
            result = json.loads(proc.stdout)
            json.dumps(result, allow_nan=False)
            cls.runs[case] = result

    def test_sources_units_and_schedule(self):
        for case, r in self.runs.items():
            self.assertTrue(r["synthetic_only"])
            self.assertEqual(r["case"], case)
            self.assertEqual(r["source"]["revision"], "12ec27b7360b40dcdafe122ac1cc4c8a41cab1a6")
            self.assertEqual(r["source"]["git_blobs"], EXPECTED)
            self.assertEqual((r["dt_s"], r["end_s"], r["sample_count"]), (.0005, 4.5, 9001))
            phases = [(p["kind"], p["start_s"], p["stop_s_exclusive"],
                       p["first_index"], p["stop_index_exclusive"]) for p in r["reference_phases"]]
            self.assertEqual(phases, [("RISE", 0, 1.2, 0, 2400), ("HOLD", 1.2, 2.2, 2400, 4400),
                                      ("LOWER", 2.2, 4., 4400, 8000), ("ZERO_TARGET", 4., None, 8000, 9001)])
            self.assertEqual(r["sample_units"], dict(t="s", phi="rad", phid="rad/s", a="1",
                                                     u="1", F="N", x="1", v="1", phi_ref="rad"))
            indices = [s["index"] for s in r["samples"]]
            self.assertEqual(indices, sorted(set(indices)))
            self.assertEqual(indices[-1], 9000)
            for sample in r["samples"]:
                self.assertEqual(set(sample), set(r["sample_units"]) | {"index"})
                self.assertEqual(sample["t"], sample["index"] * r["dt_s"])

    def test_observed_transitions_preserve_reopening(self):
        r = self.runs["nominal"]
        samples = {s["index"]: s for s in r["samples"]}
        transitions = r["contact_events"]
        self.assertEqual([(e["kind"], e["indices"]) for e in transitions],
                         [("LIFTOFF", [217, 218]), ("RETURN_CONTACT", [7952, 7953]),
                          ("LIFTOFF", [7953, 7954])])
        for event in transitions:
            i, j = event["indices"]
            self.assertEqual(event["bracket_s"], [samples[i]["t"], samples[j]["t"]])
            self.assertIsNone(event["exact_time_s"])
            up = event["kind"] == "LIFTOFF"
            self.assertEqual((samples[i]["phi"] > 0, samples[j]["phi"] > 0), (not up, up))
        self.assertEqual(samples[7953]["phid"], 0.)
        self.assertLess(samples[7952]["phid"], 0.)
        self.assertIsNone(transitions[1]["pre_impact_phid_rad_s"])
        self.assertIsNone(transitions[1]["contact_impulse_Ns"])
        self.assertTrue(r["contact"]["liftoff_observed"] and r["contact"]["return_observed"])
        self.assertIs(r["contact"]["all_samples_on_floor_since_first_return"], False)
        self.assertFalse(r["contact"]["final_sample_on_floor"])
        self.assertGreater(samples[9000]["phi"], 0.)
        self.assertLess(samples[9000]["phi"], 1e-6)

    def test_analysis_marker_is_later_than_geometric_departure(self):
        r = self.runs["nominal"]
        s = {row["index"]: row for row in r["samples"]}
        marker = r["analyse"]["liftoff"]
        self.assertEqual((marker["index"], marker["sample_time_s"]), (224, .112))
        self.assertEqual(marker["bracket_s"], [s[223]["t"], s[224]["t"]])
        self.assertLessEqual(s[223]["phi"], 1e-6)
        self.assertGreater(s[224]["phi"], 1e-6)
        self.assertGreater(s[224]["phid"], 0.)
        self.assertLess(s[224]["v"], 0.)
        self.assertGreater(s[7952]["v"], 0.)

    def test_hold_is_a_reference_window(self):
        for case, r in self.runs.items():
            hold = r["hold_observation"]
            self.assertEqual(hold["reference_phi_rad"], .35)
            self.assertEqual(hold["sample_count"], 2000)
            self.assertEqual(hold["above_floor_count"], 2000 if case == "nominal" else 0)
            self.assertEqual(hold["above_floor_all_samples"], case == "nominal")
            self.assertIsNone(hold["steady_hold_confirmed"])
        analysis = self.runs["nominal"]["analyse"]
        # Follow the source's floating-point time comparison, including row 2800.
        self.assertEqual(analysis["hold_drift_indices_inclusive"], [2800, 4399])
        self.assertAlmostEqual(analysis["hold_drift_deg"], 0.00010821288452851287, places=11)

    def test_no_false_lift_or_return_in_negative_controls(self):
        for case, excitation, capacity in (("zero", 0., 4000.), ("weak", 1., 1200.)):
            r = self.runs[case]
            self.assertEqual(r["controller"]["reference_used"], case == "weak")
            self.assertEqual(r["controller"]["excitation_range"], [excitation, excitation])
            self.assertEqual(r["model"]["Fmax_N"], capacity)
            self.assertEqual(r["contact_events"], [])
            self.assertIsNone(r["analyse"]["liftoff"])
            self.assertFalse(r["contact"]["liftoff_observed"] or r["contact"]["return_observed"])
            self.assertIsNone(r["contact"]["all_samples_on_floor_since_first_return"])
            self.assertTrue(r["contact"]["final_sample_on_floor"])
            self.assertTrue(any(row["phi_ref"] > 0 for row in r["samples"]))
            self.assertTrue(all(row["phi"] == 0 for row in r["samples"]))

    def test_reject_either_wrong_blob_before_execution(self):
        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder) / SCRIPT.name
            script.write_bytes(SCRIPT.read_bytes())
            for bad, blob in EXPECTED.items():
                for name in EXPECTED:
                    data = (SCRIPT.parent / name).read_bytes()
                    if name == bad:
                        data = b"raise RuntimeError('unexpected execution')"
                    (script.parent / name).write_bytes(data)
                p = cli("nominal", script)
                self.assertEqual((p.returncode, p.stdout), (2, ""))
                self.assertIn(blob, p.stderr)
                self.assertNotIn("unexpected execution", p.stderr)

    def test_pinned_curves_override_cached_import_only_during_load(self):
        shadow = object()
        prior = sys.path[:]
        with patch.dict(sys.modules, {"ankle_sandbox": shadow}):
            module = events.load_pinned()
            self.assertTrue(callable(module.f_l))
            self.assertIs(sys.modules["ankle_sandbox"], shadow)
            self.assertEqual(sys.path, prior)

    def test_no_interpolation_over_damaged_samples(self):
        for times in ([0., .5, 1.5], [0., .5, .5], [0., .5, np.nan]):
            rows = np.zeros((3, 9))
            rows[:, 0] = times
            with self.assertRaisesRegex(ValueError, "sample times|finite"):
                events.observe({}, rows)


if __name__ == "__main__":
    unittest.main()
