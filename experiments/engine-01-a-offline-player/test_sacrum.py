"""Offline regression for the opt-in CLI. Requires the pinned local public objects."""
import json
import os
from pathlib import Path
import runpy
import subprocess
from tempfile import TemporaryDirectory
import unittest

HERE = Path(__file__).resolve().parent


class SourceCheck(unittest.TestCase):
    def cli(self, mode, env, code=0):
        p = subprocess.run(["node", "sync-check.mjs", mode], cwd=HERE, env=env,
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
        self.assertEqual(p.returncode, code, mode)
        self.assertFalse(p.stdout if code else p.stderr)
        return json.loads(p.stderr if code else p.stdout)

    def measured(self, directory, env, code):
        result = self.cli("--public-sacrum", {**env, "NODE_V8_COVERAGE": str(directory)}, code)
        # V8 observes the actual ES modules, with no replacement of the solver or the inputs.
        counts = {}
        for path in directory.glob("*.json"):
            for script in json.loads(path.read_bytes())["result"]:
                for fn in script["functions"]:
                    counts[script["url"], fn["functionName"]] = fn["ranges"][0]["count"]

        def calls(module, name):
            return counts[(HERE / module).resolve().as_uri(), name]

        core = "../../motion-core/kinematics.mjs"
        self.assertEqual(calls(core, "composeMatrixPose"), 0 if code else 1150)
        self.assertEqual(calls(core, "forwardKinematics"), 0 if code else 1150)
        self.assertEqual(calls("weld.mjs", "prepareWeld"), 0)
        self.assertEqual(calls("archive.mjs", "openArchive"), 0)
        self.assertEqual(calls("weld-check.mjs", "publicWitness"), 0 if code else 1)
        return result

    def test_source_and_missing_named_reference(self):
        with TemporaryDirectory() as folder:
            tmp = Path(folder)
            full = self.measured(tmp / "full", os.environ, 0)
            self.assertEqual(full["solvesBeforeReference"], 1150)
            self.assertEqual([full["sacrum"][k]["times"] for k in
                              ("keys", "temporalMidpoints", "boundary", "additionalMovingHalf")],
                             [571, 570, 8, 1])
            self.assertEqual([full["sacrum"][k]["held"] for k in
                              ("keys", "temporalMidpoints", "boundary", "additionalMovingHalf")],
                             [1, 1, 5, 0])
            self.assertEqual(set(full["denied"]), {"disabled", "same-value-clone", "stale", "after-end",
                                                   "replay-107", "override-107"})
            self.assertEqual(full["seek2Archives"], 0)
            self.assertEqual(full["fullRegisteredFK"], 0)

            # Only the temporary repository lacks the donor sequence. Leave all
            # seven witness inputs available so a replay fallback could succeed.
            d = runpy.run_path(str(HERE / "sacrum_input.py"))["d"]
            e = d.w.evidence()
            objects = [e[k] for k in d.w.PUBLIC] + [d.HIP, d.BILATERAL, d.SYM, d.TOPOLOGY, d.WELD]
            self.assertNotIn(d.SEQUENCES, objects)
            git = tmp / "source.git"
            env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            subprocess.run(["git", "init", "--bare", "--quiet", "--object-format=sha1", "--template=", str(git)],
                           env=env, check=True)
            env["GIT_DIR"] = str(git)
            for oid in objects:
                stored = subprocess.check_output(["git", "hash-object", "-w", "--stdin"],
                                                 input=d.blob(oid), env=env)
                self.assertEqual(stored.decode().strip(), oid)
            blocked = self.measured(tmp / "disabled", env, 1)
            self.assertEqual(blocked, dict(status="BLOCKED", reason="sacrum-input-unavailable", verdict=None))
            legacy = self.cli("--public-tracks", env)
            self.assertEqual(legacy["series"], full["referenceSha"])
            self.assertEqual(legacy["clock"], full["clock"])


if __name__ == "__main__":
    unittest.main()
