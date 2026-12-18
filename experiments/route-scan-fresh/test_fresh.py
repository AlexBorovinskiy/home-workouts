"""Process/file controls only. All inputs, including the stale OUT, are generated."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fresh


class Boundary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.previous = fresh.scan("declared")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.old = self.work / "out.json"
        self.saved = json.dumps(self.previous, allow_nan=False).encode()
        self.old.write_bytes(self.saved)
        self.mtime = self.old.stat().st_mtime_ns

    def tearDown(self):
        self.assertEqual(self.old.read_bytes(), self.saved)
        self.assertEqual(self.old.stat().st_mtime_ns, self.mtime)
        self.assertEqual(list(self.work.iterdir()), [self.old])

    def cli(self, case):
        # Inherited names deliberately point outside the child's run, including a real old OUT.
        env = dict(OUT=str(self.old), TMPDIR=str(self.work), REGISTRY="bad", FRAMES="bad",
                   MID="bad", ANKLE_DATA="bad", TERMINAL_MM="bad", MUSCLES="bad", OPENBLAS_NUM_THREADS="1")
        p = subprocess.run([sys.executable, "-IB", str(HERE / "fresh.py"), "--case", case],
                           cwd=self.work, env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(p.stderr, "")
        result = json.loads(p.stdout)
        self.assertIs(result["synthetic_only"], True)
        self.assertEqual(result["case"], case)
        self.assertEqual(result["commit"], "356f33270ee646327e3c2dae00fa37d53245dd78")
        self.assertEqual(result["route_scan_blob"], "0debe136a708a603dbacea0ffdcf77ec80d535ba")
        return p.returncode, result

    def test_failed_process_cannot_publish_previous_out(self):
        rc, r = self.cli("malformed")
        self.assertEqual((rc, r["producer_exit"], r["status"]), (1, 1, "PRODUCER_FAILED"))
        self.assertIn("RegistryError: invalid face id(s)", r["detail"])
        self.assertIsNone(r["report"])

    def test_independent_concurrent_runs_share_only_the_external_decoy(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(self.cli, ("declared", "absent")))
        self.assertEqual(len({r["registry"] for _, r in results} | {self.previous["registry"]}), 3)
        for rc, r in results:
            self.assertEqual((rc, r["producer_exit"], r["status"]), (0, 0, "FRESH_REPORT"))
            item = r["report"]
            self.assertEqual(item["wraps_engaged"], {})
            self.assertAlmostEqual(item["length_m"], .004)
            occupancy = item["occupancy"]
            self.assertEqual(occupancy["occupancy_status"], "complete")
            self.assertAlmostEqual(occupancy["interior_total_mm"], .4)
            self.assertEqual(occupancy["interior_total_mm"], occupancy["interior_known_mm"])
            excluded = item["events"]["excluded_declared_contact"]
            hits = item["events"]["undeclared_crossings"]
            if r["case"] == "declared":
                self.assertEqual([(e["endpoint"], e["reason"], e["face"]) for e in excluded],
                                 [("origin", "declared", 0)])
                self.assertEqual(hits, [])
            else:
                self.assertEqual(excluded, [])
                self.assertEqual([(e["crossings"], e["events"][0]["faces"]) for e in hits], [(1, [0])])

    def test_partial_occupancy_survives_no_undeclared_events(self):
        rc, r = self.cli("partial")
        self.assertEqual(rc, 0)
        self.assertEqual(r["report"]["events"]["undeclared_crossings"], [])
        occupancy = r["report"]["occupancy"]
        self.assertEqual(occupancy["occupancy_status"], "partial")
        self.assertEqual(occupancy["interior_unknown_entries"], 1)
        self.assertAlmostEqual(occupancy["interior_known_mm"], .4)
        self.assertIsNone(occupancy["interior_total_mm"])
        self.assertEqual(occupancy["interior_intervals"][-1]["interior_mm"], "UNKNOWN (mesh not closed)")

    def test_exit_zero_then_out_missing_damaged_or_from_other_run(self):
        # Intercept only after the real CLI has finished. No fault flags in the shipped CLI.
        run = subprocess.run
        for fault, status in [("missing", "MISSING_REPORT"), ("truncated", "INVALID_REPORT"),
                              ("stale", "INVALID_REPORT"), ("empty_rows", "INVALID_REPORT")]:
            with self.subTest(fault=fault):
                def disrupt(*args, **kwargs):
                    out = Path(kwargs["env"]["OUT"])
                    self.assertEqual(out.parent, kwargs["cwd"])
                    self.assertFalse(out.exists())
                    proc = run(*args, **kwargs)
                    self.assertEqual(proc.returncode, 0, proc.stderr)
                    current = json.loads(out.read_bytes())
                    self.assertNotEqual(current["registry"], self.previous["registry"])
                    if fault == "missing":
                        out.unlink()
                    elif fault == "truncated":
                        out.write_bytes(b'{"rows":')
                    elif fault == "stale":
                        out.write_bytes(self.saved)
                    else:
                        out.write_text(json.dumps(dict(current, rows=[])), encoding="utf-8")
                    return proc

                output = io.StringIO()
                with patch.object(subprocess, "run", disrupt), redirect_stdout(output):
                    rc = fresh.main(["--case", "declared"])
                r = json.loads(output.getvalue())
                self.assertEqual((rc, r["producer_exit"], r["status"], r["report"]), (1, 0, status, None))

    def test_receiver_rejects_invalid_fields_and_nonfinite_or_duplicate_json(self):
        # File-layer controls on a captured good report. No additional producer run.
        raw = self.previous
        hashes = raw["coverage"]["mesh_positions_f32le_sha256"]
        proc = subprocess.CompletedProcess([], 0)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.json"
            env = dict(REGISTRY=raw["registry"], FRAMES=raw["frames"], OUT=str(out))
            out.write_bytes(self.saved)
            self.assertEqual(fresh._receive(proc, env, hashes), raw)
            failed = subprocess.CompletedProcess([], 1, stderr="")
            with self.assertRaisesRegex(fresh.Refused, "PRODUCER_FAILED"):
                fresh._receive(failed, env, hashes)
            broken = {
                "different frames": json.dumps(dict(raw, frames="elsewhere")),
                "different registry": json.dumps(dict(raw, registry="other.json")),
                "duplicate key": '{"rows":[],' + self.saved.decode()[1:],
                "nonfinite": json.dumps(dict(raw, terminal_mm=float("nan"))),
                "overflow": '{"extra":1e999,' + self.saved.decode()[1:],
            }
            for key, value in [("interior_total_mm", 0), ("interior_known_mm", None),
                               ("interior_unknown_entries", False), ("wraps_engaged", {"x": True})]:
                copy = json.loads(self.saved)
                copy["rows"][0]["muscles"]["toy"][key] = value
                broken[key] = json.dumps(copy)
            for label, text in broken.items():
                with self.subTest(label=label):
                    out.write_text(text, encoding="utf-8")
                    with self.assertRaisesRegex(fresh.Refused, "INVALID_REPORT"):
                        fresh._receive(proc, env, hashes)
            out.unlink()
            out.symlink_to(self.old)
            with self.assertRaisesRegex(fresh.Refused, "INVALID_REPORT"):
                fresh._receive(proc, env, hashes)

    def test_altered_source_stops_before_process(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            script = fresh.stage(root)
            script.write_bytes(script.read_bytes() + b"\n")
            here = root / "route-scan-fresh"
            here.mkdir()
            (here / "sources.txt").write_bytes((HERE / "sources.txt").read_bytes())
            with patch.object(fresh, "HERE", here), patch.object(subprocess, "run") as run:
                with self.assertRaisesRegex(fresh.Refused, "SOURCE_MISMATCH") as error:
                    fresh.scan("declared")
                self.assertEqual(error.exception.detail, fresh.SCANNER)
                run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
