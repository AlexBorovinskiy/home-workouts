"""Peer SAT reuse controls. Only public mathematical fixtures, no archive."""
from contextlib import nullcontext, redirect_stdout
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

import full_cycle as runner
import peer_cycle as candidate

v, solver = runner.implementation()
from contacts import Bone, GuardError, TriangleIndex
from controls import fixture
import test_translation as tube


class PeerCycle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        recipe, frames, rows, three, ball, ids = fixture()
        cls.frames = frames
        cls.labels = [rows[i]["t"] for i in (0, 285, 500, 540, 569, 570)]
        selected = [rows[i] for i in (0, 285, 570)]
        cls.packets = list(v.emit(recipe, frames, selected, three, ball, ids))
        tube.Translation.setUpClass()

    def test_exact_key_does_not_mix_queries_or_peers(self):
        class Index:
            def __init__(self):
                self.calls = 0

            def hits(self, triangles):
                self.calls += 1
                return np.array([[self.calls, 2]], dtype=int)

        counts = {"computedSAT": 0, "repeatedSAT": 0}
        source = Index()
        index = candidate.PeerIndex(source, counts)
        points = np.zeros((2, 3, 3), np.float64)
        answer = index.hits(points)
        answer[0, 0] = 999
        self.assertEqual(index.hits(points.copy())[0, 0], 1)
        points[0, 0, 0] = -0.
        self.assertEqual(index.hits(points)[0, 0], 2)
        self.assertEqual(index.hits(points.astype(np.float32))[0, 0], 3)
        self.assertEqual(index.hits(points.astype(np.float32).reshape(3, 2, 3))[0, 0], 4)
        other = candidate.PeerIndex(Index(), counts)
        self.assertEqual(other.hits(points.astype(np.float32).reshape(3, 2, 3))[0, 0], 1)
        self.assertEqual(counts, dict(computedSAT=5, repeatedSAT=1))

    def trace(self, a, b, layers, faces, reuse):
        peers = {name: Bone(points[faces]) for name, points in layers.items()}
        indices = {id(peer.index): name for name, peer in peers.items()}
        report, sat, directed, physical, swept = {}, [], [], [], []
        native = TriangleIndex.hits
        proxy = candidate.PeerIndex.hits
        distance = Bone.signed
        prism = solver.swept_contacts
        unchanged = a.tobytes() == b.tobytes()

        def observe(index, triangles):
            value = native(index, triangles)
            physical.append(indices[id(index)])
            if not (reuse and unchanged):
                sat.append((indices[id(index)], candidate.exact(value)))
            return value

        def logical(index, triangles):
            value = proxy(index, triangles)
            sat.append((indices[id(index.index)], candidate.exact(value)))
            return value

        def signed(bone, points, **kw):
            value = distance(bone, points, **kw)
            directed.append((kw["parity"], candidate.exact(points), candidate.exact(value)))
            return value

        def sweep(before, after, other):
            value = prism(before, after, other)
            index = other.index.index if isinstance(other.index, candidate.PeerIndex) else other.index
            swept.append((indices[id(index)], value))
            return value

        context = candidate.unchanged_peers(solver) if reuse else nullcontext()
        with patch.object(TriangleIndex, "hits", observe), patch.object(Bone, "signed", signed), \
                patch.object(candidate.PeerIndex, "hits", logical), \
                patch.object(solver, "swept_contacts", sweep), context:
            solver.peer_check(a, b, peers, faces, solver.band_faces(faces), report)
        self.assertEqual(len(directed), 8)
        self.assertTrue(all(x[0] for x in directed))
        self.assertEqual(len(sat), 4)
        self.assertEqual(len(swept), 2)
        self.assertEqual(physical, ["VL", "VM"] if reuse and unchanged else ["VL", "VL", "VM", "VM"])
        return report, sat, directed, swept

    def test_real_peer_pair_sets_signed_depths_and_sweeps(self):
        for row, _, zones, raw, distal, _ in self.packets:
            with self.subTest(t=row["t"]):
                vi = distal[2].astype(float)
                args = vi, vi.copy(), {"VL":raw[0], "VM":distal[1]}, zones.faces
                initial = self.trace(*args, False)
                self.assertTrue(all(d["beforePairs"] > 0 and d["VI_in_peer"]["beforeMm"] > 0
                                    for d in initial[0].values()))
                self.assertEqual(initial, self.trace(*args, True))

    def test_actual_shift_keeps_both_peer_queries(self):
        case = tube.Translation()
        case.setUp()
        before = case.run_case()
        self.assertEqual(before.summary["disposition"], "PENDING_REVIEW")
        args = (case.vi.astype(float), before.pending.astype(float),
                {n:case.layers[n] for n in ("VL", "VM")}, case.faces)
        self.assertEqual(self.trace(*args, False), self.trace(*args, True))
        case.bones[v.PATELLA]._results.clear()
        with candidate.unchanged_peers(solver) as counts:
            after = case.run_case()
        self.assertEqual(before.summary, after.summary)
        self.assertEqual(before.pending.tobytes(), after.pending.tobytes())
        self.assertEqual(counts, dict(changed=1, unchanged=0, computedSAT=0, repeatedSAT=0))

    def test_failure_and_interrupt_do_not_escape_as_clear(self):
        _, _, zones, raw, distal, _ = self.packets[0]
        a = distal[2].astype(float)
        faces = zones.faces
        peers = {"VL":Bone(raw[0][faces]), "VM":Bone(distal[1][faces])}
        saved = solver.peer_check
        for error in (RuntimeError, KeyboardInterrupt):
            with self.subTest(error=error), self.assertRaises(error), \
                    patch.object(peers["VL"].index, "hits", side_effect=error), \
                    candidate.unchanged_peers(solver) as counts:
                solver.peer_check(a, a.copy(), peers, faces, solver.band_faces(faces), {})
            self.assertIs(solver.peer_check, saved)
            self.assertEqual(counts["repeatedSAT"], 0)

        # The second parity call can still reject even on an unchanged input.
        for reuse in (False, True):
            calls = [np.zeros(len(a)), GuardError("ambiguous membership")]
            context = candidate.unchanged_peers(solver) if reuse else nullcontext()
            with patch.object(peers["VL"], "signed", side_effect=calls) as signed, context, \
                    self.assertRaisesRegex(GuardError, "ambiguous membership"):
                solver.peer_check(a, a.copy(), peers, faces, solver.band_faces(faces), {})
            self.assertEqual(signed.call_count, 2)
        self.assertIs(solver.peer_check, saved)

    def test_proposal_failure_has_no_output_or_successful_repeat(self):
        case = tube.Translation()
        case.setUp()
        case.layers["VI"] = case.run_case().pending
        api = SimpleNamespace(FEMUR=v.FEMUR, PATELLA=v.PATELLA, MOVABLE=v.MOVABLE,
                              BAND=v.BAND, FACE_IDS={"VI":case.cap}, plan=v.plan,
                              selected_rows=lambda f: v.selected_rows(f, self.labels),
                              propose=v.propose)
        cycle = runner.Cycle(api, solver, {"frame":case.local.T.ravel()}, self.frames, "", case.bones)
        raw = [case.layers[name] for name in ("VL", "VM", "VI")]
        packet = (cycle.log.clock[0], case.poses, SimpleNamespace(faces=case.faces), raw,
                  [None, *raw[1:]], [dict(reason="control only"), dict(reason=None), dict(reason=None)])
        with candidate.unchanged_peers(solver):
            for error, state in ((GuardError("query failed"), "HIDDEN"), (RuntimeError(), "FAIL")):
                with patch.object(candidate.PeerIndex, "hits", side_effect=error) as hits:
                    failed, reused = cycle.evaluate(packet, None)
                    self.assertFalse(reused)
                    self.assertEqual(failed.value.state, state)
                    self.assertIsNone(failed.output)
                    if state == "FAIL":
                        again, reused = cycle.evaluate(packet, failed)
                        self.assertFalse(reused)
                        self.assertEqual(again.value.state, "FAIL")
                        self.assertEqual(hits.call_count, 2)
            with patch.object(candidate.PeerIndex, "hits", side_effect=KeyboardInterrupt), \
                    self.assertRaises(KeyboardInterrupt):
                cycle.evaluate(packet, None)
        self.assertFalse(case.bones[v.PATELLA]._results)

    def test_cli_archive_guard_and_outcome(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp)/"zeros.bin"
            with bad.open("wb") as f:
                f.truncate(v.R1_BYTES)
            answers = []
            for entry in ("full_cycle.py", "peer_cycle.py"):
                p = subprocess.run([sys.executable, "-B", str(runner.HERE/entry), str(bad)],
                                   capture_output=True, text=True, cwd=tmp)
                self.assertEqual(p.returncode, 2)
                self.assertNotIn(tmp, p.stdout)
                data = json.loads(p.stdout)
                if entry == "peer_cycle.py":
                    self.assertEqual(data.pop("candidate")["sha256"], candidate.identity())
                answers.append(data)
            self.assertEqual(*answers)
            self.assertEqual(answers[1]["reason"], "exact R1 digest required")
            self.assertEqual(answers[1]["coverage"]["states"]["MISSING"], 1143)
            self.assertEqual(list(Path(tmp).iterdir()), [bad])

    def test_cli_help_and_missing_argument(self):
        for args, status in ((["--help"], 0), ([], 2)):
            p = subprocess.run([sys.executable, "-B", "peer_cycle.py", *args],
                               capture_output=True, text=True, cwd=runner.HERE)
            self.assertEqual(p.returncode, status)
            self.assertIn("usage: peer_cycle.py", p.stderr if status else p.stdout)
            if not status:
                self.assertIn("candidate", p.stdout)
            self.assertNotIn("SAMPLED_REVIEW_ONLY", p.stdout)

    def test_pin_malformed_report_and_interrupt(self):
        saved = solver.peer_check
        for context, expected in (
                (patch.dict(candidate.RUNNER, {"full_cycle.py": "0"*64}), 2),
                (patch.object(runner, "main", return_value=0), 2),
                (patch.object(runner, "main", side_effect=KeyboardInterrupt), 130)):
            out = io.StringIO()
            with context, redirect_stdout(out):
                self.assertEqual(candidate.main(["unused"]), expected)
            result = json.loads(out.getvalue())
            self.assertFalse(result["visible"] or result["completeCalendar"])
            self.assertEqual(result["exitCode"], expected)
            self.assertIs(solver.peer_check, saved)

    def test_sigterm_during_cli_input_stays_interrupted(self):
        # The child signals itself at input validation. It never opens a file
        # or substitutes a synthetic packet for a verified archive.
        script = """
import runpy, signal, sys
import full_cycle
checked, _ = full_cycle.implementation()
def terminate(path):
    signal.raise_signal(signal.SIGTERM)
    raise RuntimeError("signal was ignored")
checked.original = terminate
runpy.run_path(sys.argv[1], run_name="__main__")
"""
        for entry in ("full_cycle.py", "peer_cycle.py"):
            p = subprocess.run([sys.executable, "-B", "-c", script, entry],
                               capture_output=True, text=True, cwd=runner.HERE)
            self.assertEqual(p.returncode, 130, p.stderr)
            report = json.loads(p.stdout)
            self.assertEqual(report["exitCode"], 130)
            self.assertEqual(report["disposition"], "INTERRUPTED")
            self.assertFalse(report["completeCalendar"])
            self.assertEqual(report["coverage"]["states"]["MISSING"], 1143)


if __name__ == "__main__":
    unittest.main()
