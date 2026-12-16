"""Exercise the CLI and the in-memory handoff with pinned Git objects only."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

if __package__:
    from . import lp_input_guard as guard
else:
    import lp_input_guard as guard

ROOT = Path(__file__).resolve().parents[1]
BASE = "e2ff8610f7ae7a05cd8df418d4fe26fcaa8c7ca2"
SOURCE = "37f43f8822f8504c379a03f24c4a7acb0d34f2b9"
NEW = "ed0ab1046bb63dfeac2b2026f105e601ff4d1996"
PRE_HOLD = "70adf0e97aee5f12a27423879c9c19948531f37a"
OLD = "927a26701a0df3745af8883f4e6c0c3f0e82038f"
LP2 = "351056eaf4c4eb79d40ecbb97710575cc221efc3"
PREFIX = "experiments/ankle-recalibration/results/"
PLAIN = "lumbopelvic_glideBs3.json"
SUFFIXED = "lumbopelvic_glideBs3_lp2.json"


def record(commit, name):
    path = PREFIX + name
    oid = subprocess.check_output(["git", "--no-replace-objects", "rev-parse", "--verify",
                                   commit + ":" + path], cwd=ROOT, text=True).strip()
    return dict(commit=commit, path=path, blob=oid)


class GuardTests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.tmp = Path(td.name)
        self.out = self.tmp / "receipt.json"
        self.prior = self.tmp / "prior.json"

    def cli(self, *args):
        return subprocess.run([sys.executable, "-B", "-S", guard.__file__, *args],
                              text=True, capture_output=True, cwd=self.tmp, timeout=60)

    def reject(self, reason, *args):
        run = self.cli(*args, "--out", self.out)
        self.assertEqual(run.returncode, 2, run.stderr)
        self.assertIn(reason, run.stderr)
        self.assertEqual(run.stdout, "")
        self.assertFalse(self.out.exists())

    def test_named_profiles(self):
        for name, sha, commit, file in [("baseline", OLD, SOURCE, PLAIN), ("lp2", LP2, NEW, SUFFIXED)]:
            with self.subTest(name=name):
                run = self.cli(name, sha)
                self.assertEqual(run.returncode, 0, run.stderr)
                meta = json.loads(run.stdout)
                self.assertEqual(meta["variant"], name)
                self.assertEqual(meta["contract"]["commit"], BASE)
                self.assertEqual(meta["lower"], record(SOURCE, "squat_frames_glideBs3.json"))
                self.assertEqual(meta["ramp"], record(SOURCE, "trunk_arms_glideBs3.json"))
                self.assertEqual(meta["lp"], record(commit, file))
                self.assertEqual(meta["lp"]["blob"], sha)
                self.assertEqual((meta["schedule"], meta["lp_rows"]), ("arms_forward_ramp", "candidate"))
                self.assertEqual(set(meta), {"schema", "variant", "contract", "lower", "ramp",
                                             "lp", "schedule", "lp_rows"})
                self.prior.write_text(run.stdout)
                target = self.tmp / (name + ".json")
                repeated = self.cli(name, sha, "--verify", self.prior, "--out", target)
                self.assertEqual(repeated.returncode, 0, repeated.stderr)
                self.assertEqual(repeated.stdout, "")
                self.assertEqual(target.read_text(), run.stdout)
                result = guard.select(name, sha, provenance=run.stdout)
                self.assertEqual(result.provenance + "\n", run.stdout)
                with patch.object(guard.pf, "blob", side_effect=AssertionError("second read")):
                    legs, ramp, rows, _ = result.tables()
                    self.assertEqual((len(legs["frames"]), len(ramp), len(rows)), (481, 481, 481))
                    self.assertEqual(rows[240]["hold_until"], 2.5)
                    rows[240].clear()
                    self.assertEqual(result.tables()[2][240]["hold_until"], 2.5)

    def test_explicit_choice_and_digest(self):
        self.reject("required")
        self.reject("required", "lp2")
        self.reject("invalid choice", "auto", LP2)
        for name, digest in [("baseline", LP2), ("lp2", OLD), ("lp2", "0" * 40), ("lp2", LP2[:7])]:
            with self.subTest(name=name, digest=digest):
                self.reject("wrong expected LP blob", name, digest)

    def test_wrong_records(self):
        valid = json.loads(self.cli("lp2", LP2).stdout)
        trap = record(NEW, PLAIN)
        self.assertEqual(trap["blob"], OLD)
        same_lower = record(NEW, "squat_frames_glideBs3.json")
        same_ramp = record(NEW, "trunk_arms_glideBs3.json")
        self.assertEqual(same_lower["blob"], valid["lower"]["blob"])
        self.assertEqual(same_ramp["blob"], valid["ramp"]["blob"])
        for role, wrong in [
            ("lp", trap),
            ("lp", dict(valid["lp"], blob=OLD)),
            ("lp", dict(valid["lp"], commit=SOURCE)),
            ("lp", dict(valid["lp"], path=PREFIX + PLAIN)),
            ("lower", record(SOURCE, "squat_frames_glideB.json")),
            ("ramp", record(NEW, "trunk_arms_glideBs3_v2.json")),
            ("lower", same_lower),
            ("ramp", same_ramp),
            ("schedule", "arms_forward_full"),
            ("lp_rows", "control_95_5"),
        ]:
            with self.subTest(role=role, wrong=wrong):
                self.prior.write_text(json.dumps({**valid, role: wrong}))
                self.reject("provenance mismatch: " + role, "lp2", LP2, "--verify", self.prior)

    def test_pre_hold_object(self):
        earlier = record(PRE_HOLD, PLAIN)
        self.assertEqual(earlier["blob"], "7f35deb9066dd1dbe76017c11d06df6b177651d0")
        self.reject("wrong expected LP blob", "baseline", earlier["blob"])
        old, pinned = [json.loads(guard.pf.blob(c, PREFIX + PLAIN, oid))
                       for c, oid in [(PRE_HOLD, earlier["blob"]), (SOURCE, OLD)]]
        for rows in pinned["rows"].values():
            self.assertEqual(rows[240].pop("hold_until"), 2.5)
        self.assertTrue(old == pinned, "found differences beyond the two hold fields")

    def test_old_bytes_at_correct_lp2_locator(self):
        # Inject the actual old body below the hash check while leaving all labels correct.
        git = subprocess.check_output

        def misread(cmd, **kw):
            if cmd[-1] == NEW + ":" + PREFIX + SUFFIXED:
                cmd = [*cmd[:-1], NEW + ":" + PREFIX + PLAIN]
            return git(cmd, **kw)

        with patch.object(subprocess, "check_output", misread):
            with self.assertRaisesRegex(ValueError, "cannot verify Git blob for lp"):
                guard.select("lp2", LP2)

    def test_bad_receipt_and_existing_file(self):
        self.prior.write_text('{"lp":{},"lp":{}}')
        self.reject("duplicate provenance key", "lp2", LP2, "--verify", self.prior)
        self.reject("at most once", "lp2", LP2, "--verify", self.prior, "--verify", self.prior)
        self.out.write_text("untouched")
        run = self.cli("lp2", LP2, "--out", self.out)
        self.assertEqual((run.returncode, run.stdout, self.out.read_text()), (2, "", "untouched"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
