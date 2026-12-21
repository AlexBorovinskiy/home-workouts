"""Synthetic clocks, protocol faults and controlled geometry. No private inputs."""
from __future__ import annotations

from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

import cycle_report as report
import full_cycle as runner
import test_translation as fixture
import translate
import verify


def synthetic_keys():
    frames = [dict(t=2*i/285, phase="descent", pelvisDropMm=i, kneeFlexDeg=i/3)
              for i in range(286)]
    frames[-1]["holdUntil"] = 2.5
    frames.extend(dict(row, t=4.5-row["t"], phase="ascent") for row in frames[-2::-1])
    return frames


class Fake:
    """Shape-compatible sentinel stream used only to exercise the accounting.

    The established plan() and selector run on a synthetic 571-key clock.
    Matrix slot 37 tags equal pairs. No geometry result comes from this clock.
    """
    FACE_IDS, MOVABLE, BAND = verify.FACE_IDS, verify.MOVABLE, verify.BAND
    FEMUR, PATELLA = verify.FEMUR, verify.PATELLA
    plan, reconcile = staticmethod(verify.plan), staticmethod(verify.reconcile)
    SIDES = translate.SIDES
    band_faces, xform = staticmethod(translate.band_faces), staticmethod(translate.xform)

    def __init__(self, templates, faces, mode=""):
        self.mode = mode
        self.templates = templates
        self.keys = synthetic_keys()
        self.rows = self.plan(self.keys)
        self.ordinal = {row["t"]: i for i, row in enumerate(self.rows)}
        self.largest_batch = 0
        self.faces = faces
        self.base = np.zeros((1610, 3), dtype=np.float32)
        self.active = 0

    def selected_rows(self, frames):
        labels = [self.rows[i]["t"] for i in (0, 285, 500, 540, 569, 570)]
        return verify.selected_rows(frames, labels)

    def hits(self, _):
        # Equal counts, different face sets when the synthetic direction turns.
        return np.array([[0, 5], [1, 6+int(self.active >= 400)]])

    def weights_and_bound(self, *args):
        weights = np.zeros(1610)
        weights[35*24:36*24] = .75 if self.active >= 400 else 1.
        return weights, None

    def direction(self, *args):
        return np.eye(3)[int(self.active >= 400)]

    def cycle(self):
        surf = SimpleNamespace(points=self.base, faces=self.faces, _results={},
                               index=SimpleNamespace(tri=self.base, hits=self.hits))
        bones = {slot: surf for slot in translate.LABEL}
        return runner.Cycle(self, self, {"frame": np.eye(4).T.ravel()},
                            self.keys, "", bones)

    def emit(self, recipe, frames, rows, *args):
        self.largest_batch = max(self.largest_batch, len(rows))
        stats = [dict(reason="control only"), dict(reason=None), dict(reason=None)]
        for row in rows:
            i = self.ordinal[row["t"]]
            if i == 15 and self.mode == "missing":
                continue
            if i == 16 and self.mode == "interrupt":
                raise KeyboardInterrupt
            if i == 20 and self.mode == "duplicate":
                row = self.rows[19]
            if i == 19 and self.mode == "wrong_phase":
                row = dict(row, phase="hold")
            poses = np.repeat(np.eye(4)[None], 160, axis=0)
            poses[37, 0, 3] = min(i, 1142-i, 570)
            if (self.mode, i) in (("minus_zero", 1131), ("hold", 571), ("return", 1142)):
                poses[7, 0, 1] = -0.0
            yield row, poses, SimpleNamespace(faces=self.faces), [self.base]*3, [None, self.base, self.base], stats
        if self.mode == "trailer" and rows[-1]["t"] == 2.5:
            raise ValueError("unread trailer")
        if self.mode == "extra":
            yield None

    def propose(self, layers, faces, bones, poses, frame, cap):
        n = self.active = int(poses[37, 0, 3])
        on = n >= 300
        d = deepcopy(self.templates[on])
        out = self.base.copy()
        if on:
            d["before"].update(pairs=2, overFilter=44 if n < 540 else 55 if n < 569 else 59)
            d["solve"]["contactFaces"] = 2
            out[35*24:36*24, int(n >= 400)] = .002
        if self.mode in ("hidden", "mix") and n == 370:
            return translate.Result(dict(structure="VI", disposition="HIDDEN",
                                         visible=False, reason="test blocked"))
        if self.mode == "mix" and n == 395:
            d["disposition"] = "UNSUPPORTED"
        if self.mode == "mix" and n == 391:
            return translate.Result(dict(structure="VI", disposition="FAIL",
                                         visible=False, reason="test failed"))
        if self.mode == "stale" and n == 299:
            out[35*24:36*24, 0] = .002
        if self.mode == "mismatch" and n == 500:
            d["before"]["overFilter"] = 0
        out.setflags(write=False)
        return translate.Result(d, out)


class FullCycle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.Translation.setUpClass()
        case = fixture.Translation()
        case.setUp()
        active = case.run_case()
        case.layers["VI"] = active.pending
        quiet = case.run_case()
        cls.templates = (quiet.summary, active.summary)
        cls.faces = case.faces

    def build(self, mode=""):
        fake = Fake(self.templates, self.faces, mode)
        return fake, fake.cycle()

    def exercise(self, mode=""):
        fake, cycle = self.build(mode)
        cycle.run()
        code, data = runner.finish(cycle)
        json.dumps(data, allow_nan=False)
        self.assertLessEqual(fake.largest_batch, 65)
        self.assertFalse(data["visible"] or data["continuousGuarantee"])
        return code, data

    def test_complete_id_census_zero_crossings_and_rates(self):
        code, r = self.exercise()
        self.assertEqual(code, 0)
        self.assertEqual((r["solverCalls"], r["byteReuses"]), (571, 572))
        self.assertEqual(r["coverage"]["states"], dict(NO_EDIT=600, PENDING_REVIEW=543,
                                                       MISSING=0, FAIL=0, HIDDEN=0))
        self.assertEqual(r["coverage"]["byPhase"]["hold"]["PENDING_REVIEW"], 3)
        self.assertEqual(r["coverage"]["byKind"]["hold"]["PENDING_REVIEW"], 2)
        self.assertEqual(r["measuredOutputCount"], 1143)
        self.assertEqual(r["metrics"]["solve.projectedMm"]["n"], 543)
        tr = r["transitions"]
        self.assertEqual((tr["measured"], tr["unavailableStartIDs"]), (1142, []))
        for name, a, b in [("on", "M149", "K150"), ("off", "K420", "M420")]:
            event, = tr["switches"][name]
            self.assertEqual((event["start"], event["end"], event["editRing"]), (a, b, 35))
            self.assertAlmostEqual(event["editStepMm"], 2., places=5)
            self.assertAlmostEqual(event["editRateMmPerS"], 2*285, places=4)
            self.assertNotIn("directionDeg", event)
            self.assertNotIn("weightStep", event)
            self.assertEqual(event["fromEditMm" if name == "on" else "toEditMm"], 0.)
        self.assertAlmostEqual(tr["extremes"]["directionDeg"]["worst"]["directionDeg"], 90.)
        w = tr["extremes"]["weightStep"]["worst"]
        self.assertEqual((w["weightStep"], w["weightRing"], w["start"], w["end"]),
                         (.25, 35, "M199", "K200"))
        self.assertEqual(tr["patchChanges"], 4)
        self.assertEqual(len(tr["patchChangeStartIDs"]), 4)
        self.assertEqual(tr["holdAndEnds"]["K285"]["editStepMm"], 0.)
        self.assertIsNone(tr["holdAndEnds"]["K285"]["editRing"])
        self.assertEqual(tr["holdAndEnds"]["H250"]["end"], "M285")
        self.assertGreater(tr["holdAndEnds"]["H250"]["toSeconds"], 2.5)
        self.assertTrue(r["controls"]["hold"]["sameInputs"])
        self.assertTrue(r["controls"]["return"]["sameOutput"])

    def test_actual_pinned_solver_and_read_only_fixture(self):
        runner.check_sources()
        v, solver = runner.implementation()
        case = fixture.Translation()
        case.setUp()
        fake = Fake(self.templates, self.faces)
        fake.FACE_IDS = {"VI": case.cap}
        fake.propose = v.propose
        frame = np.linalg.solve(case.poses[v.FEMUR], case.frame)
        cycle = runner.Cycle(fake, solver, {"frame": frame.T.ravel()}, fake.keys, "", case.bones)
        raw = [case.layers[k] for k in ("VL", "VM", "VI")]
        packet = (fake.rows[0], case.poses, SimpleNamespace(faces=case.faces), raw,
                  [None, *raw[1:]], [dict(reason="control only"), dict(reason=None), dict(reason=None)])
        trial, reused = cycle.evaluate(packet, None)
        self.assertFalse(reused)
        self.assertEqual(trial.value.state, report.ON, trial.value.details)
        self.assertEqual(len(trial.value.patch), trial.value.details["before"]["pairs"])
        self.assertEqual(len({j for _, j in trial.value.patch}), 2)
        self.assertEqual(trial.value.weights.shape, (17,))
        self.assertAlmostEqual(np.linalg.norm(trial.value.axis), 1.)
        self.assertTrue(cycle.evaluate(packet, trial)[1])
        self.assertEqual(cycle.log.calls, 1)
        self.assertFalse(case.bones[verify.PATELLA]._results)

    def test_reject_absent_duplicate_or_incomplete_phase(self):
        for mode in ("missing", "duplicate", "wrong_phase", "trailer", "extra"):
            with self.subTest(mode=mode):
                _, cycle = self.build(mode)
                with self.assertRaises(ValueError):
                    cycle.run()
                code, summary = runner.finish(cycle)
                self.assertEqual(code, 2)
                self.assertFalse(summary["completeCalendar"])
                if mode == "trailer":
                    self.assertEqual(summary["coverage"]["observed"], 1143)
                else:
                    self.assertGreater(summary["coverage"]["states"]["MISSING"], 0)
        fake, _ = self.build()
        bad = fake.rows.copy()
        bad[571] = dict(bad[571], phase="ascent")
        with self.assertRaises(report.Invalid):
            report.calendar(bad)
        with self.assertRaises(report.Invalid):
            report.calendar(bad[:-1])

    def test_never_reuse_stale_result_even_for_identical_inputs(self):
        stale = runner.Trial(object(), (), report.Measurement(object(), {}), None)
        with self.assertRaisesRegex(report.Invalid, "stale"):
            stale.matches(object(), ())
        _, cycle = self.build()
        with self.assertRaisesRegex(report.Invalid, "stale"):
            cycle.log.add(0, cycle.log.clock[0], stale.value)
        code, data = self.exercise("stale")
        self.assertEqual(code, 2)
        self.assertIn("FAIL: stale edit state", data["reasons"])
        self.assertEqual(data["transitions"]["switches"], dict(on=[], off=[]))

    def test_mirror_reuse_checks_bytes_including_signed_zero(self):
        code, r = self.exercise("minus_zero")
        self.assertEqual(code, 0)
        self.assertEqual((r["solverCalls"], r["byteReuses"]), (572, 571))
        self.assertEqual(r["mirrored"]["midpoint"]["differentInputs"], ["M005"])
        for mode in ("hold", "return"):
            _, cycle = self.build(mode)
            with self.assertRaisesRegex(report.Invalid, "identit"):
                cycle.run()
            code, data = runner.finish(cycle)
            self.assertEqual(code, 2)
            self.assertFalse(data["controls"][mode]["sameInputs"])

    def test_no_bridge_over_hidden_or_unsupported_results(self):
        code, r = self.exercise("hidden")
        self.assertEqual(code, 3)
        self.assertEqual(r["coverage"]["states"]["HIDDEN"], 2)
        self.assertEqual(r["transitions"]["measured"], 1138)
        self.assertEqual(r["metrics"]["bones.femur.pairs"]["n"], 1141)
        self.assertEqual(r["reasons"]["HIDDEN: test blocked"]["firstID"], "K185")
        code, r = self.exercise("mix")
        self.assertEqual(code, 2)
        self.assertEqual((r["coverage"]["states"]["HIDDEN"], r["coverage"]["states"]["FAIL"]), (2, 4))
        self.assertIn("FAIL: unsupported solver disposition", r["reasons"])
        self.assertIn("FAIL: test failed", r["reasons"])
        self.assertEqual(r["transitions"]["measured"], 1130)

    def test_six_references_remain_mandatory(self):
        code, data = self.exercise("mismatch")
        self.assertEqual(code, 3)
        self.assertEqual(len(data["controls"]["unmatchedSeconds"]), 1)
        fake, cycle = self.build()
        fake.reconcile = lambda r: dict(verify.reconcile(r), disposition="UNKNOWN")
        with self.assertRaisesRegex(report.Invalid, "unsupported reference"):
            cycle.run()
        self.assertEqual(runner.finish(cycle)[0], 2)

    def test_interrupt_never_becomes_success(self):
        _, cycle = self.build("interrupt")
        with self.assertRaises(KeyboardInterrupt):
            cycle.run()
        code, data = runner.finish(cycle, "interrupted", True)
        self.assertEqual(code, 130)
        self.assertEqual(data["disposition"], "INTERRUPTED")
        self.assertEqual(data["coverage"]["observed"], 32)
        self.assertFalse(data["completeCalendar"])
        with self.assertRaisesRegex(report.Invalid, "stale run"):
            cycle.run()

    def test_wrong_source_pin_and_invalid_cli_input(self):
        out = io.StringIO()
        with patch.dict(runner.PINS, {"verify.py": "0"*64}), redirect_stdout(out):
            self.assertEqual(runner.main(["unused"]), 2)
        self.assertIn("pin mismatch", json.loads(out.getvalue())["reason"])
        with tempfile.TemporaryDirectory() as tmp:
            old = Path(tmp)/"old.json"
            old.write_text('{"exitCode":0,"completeCalendar":true}')
            process = subprocess.run([sys.executable, "-B", str(runner.HERE/"full_cycle.py"), str(old)],
                                     cwd=tmp, capture_output=True, text=True)
            self.assertEqual(process.returncode, 2)
            self.assertNotIn(tmp, process.stdout)
            data = json.loads(process.stdout)
            self.assertEqual(data["coverage"]["states"]["MISSING"], 1143)
            self.assertEqual(data["disposition"], "BLOCKED")
            self.assertEqual(list(Path(tmp).iterdir()), [old])

    def test_correct_size_wrong_archive_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            invalid = Path(tmp)/"zeros.bin"
            with invalid.open("wb") as f:
                f.truncate(verify.R1_BYTES)
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(runner.main([str(invalid)]), 2)
            result = json.loads(out.getvalue())
            self.assertEqual(result["reason"], "exact R1 digest required")
            self.assertEqual(result["coverage"]["observed"], 0)
            self.assertNotIn("verifiedR1", result)


if __name__ == "__main__":
    unittest.main()
