"""Source-host regression. Requires the private subset and local public objects, never B."""
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

HERE = Path(__file__).resolve().parent


@unittest.skipUnless(os.getenv("QA_JSON"), "Private source subset required")
class SubsetCheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = runpy.run_path(str(HERE / "sacrum_input.py"))
        cls.w = cls.mod["w"]
        cls.e = cls.w.evidence()
        cls.subset = Path(os.environ["QA_JSON"]).absolute()
        cls.raw = cls.w.read_file(cls.subset, 3291, "subset")
        cls.w.need(cls.w.sha(cls.raw) == cls.mod["SUBSET_SHA"], "subset-identity")

    def check_cli(self, args, *, env=None, error=None, solves=1150, targets=0, witness=0):
        with TemporaryDirectory() as coverage:
            p = subprocess.run(["node", "sync-check.mjs", *args], cwd=HERE, capture_output=True,
                               env={**(env or os.environ), "NODE_V8_COVERAGE": coverage},
                               stdin=subprocess.DEVNULL, timeout=120)
            self.assertEqual(p.returncode, int(error is not None))
            self.assertFalse(p.stdout if error else p.stderr)
            report = json.loads(p.stderr if error else p.stdout)
            if error:
                self.assertEqual(report, dict(status="BLOCKED", reason=error, verdict=None))
            calls = {}
            for path in Path(coverage).glob("*.json"):
                for script in json.loads(path.read_bytes())["result"]:
                    for fn in script["functions"]:
                        calls[script["url"], fn["functionName"]] = fn["ranges"][0]["count"]
            for module, name, count in (
                ("../../motion-core/kinematics.mjs", "composeMatrixPose", solves),
                ("../../motion-core/kinematics.mjs", "forwardKinematics", solves),
                ("weld.mjs", "prepareWeld", 0),
                ("weld-check.mjs", "publicWitness", witness),
                ("weld-check.mjs", "originalTracks", targets),
                ("check.mjs", "loadInput", targets),
                ("archive.mjs", "openArchive", targets),
            ):
                self.assertEqual(calls[(HERE / module).resolve().as_uri(), name], count, name)
            return report

    def test_metadata_controls(self):
        # Exercise inner checks independently of the outer exact-byte check.
        for reason, change in [
            ("subset-format", lambda x: x.update(completeArchives=True)),
            ("subset-selection", lambda x: x["selection"].update(side="l")),
            ("subset-provenance", lambda x: x["provenance"]["ct-hip.json"].update(rawMemberSha256="0"*64)),
            ("subset-provenance", lambda x: x["provenance"]["mvp-report.json"].update(gitBlob="0"*40)),
            ("subset-projection", lambda x: x["fields"]["ct-hip.json"]["sides"]["r"].update(centerM=[])),
            ("subset-projection", lambda x: x["fields"]["bilateral-articulation.json"].update(samples=[])),
        ]:
            doc = self.mod["parse"](self.raw)
            change(doc)
            with self.assertRaisesRegex(self.w.Reject, reason):
                self.mod["_projection"](doc, self.e)

    def test_equivalence_and_fail_closed(self):
        archive = self.check_cli(["--public-sacrum"], witness=1)
        with TemporaryDirectory() as temp:
            root = Path(temp)
            folder, git = root / "flat sources", root / "no-archives.git"
            folder.mkdir()
            env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            subprocess.run(["git", "init", "--bare", "--quiet", "--object-format=sha1", "--template=", git],
                           env=env, check=True)
            env["GIT_DIR"] = str(git)
            # Exactly ten public JSON blobs. The three ZIPs are never copied.
            files = {**self.mod["DONOR_FILES"], **{self.e[k]: v for k, v in self.w.PUBLIC.items()
                                                    if k != "c05ShellBlob"}}
            self.assertEqual(len(files), 10)
            for oid, (name, size) in files.items():
                raw = self.mod["d"].blob(oid)
                self.assertEqual(len(raw), size)
                (folder / name).write_bytes(raw)
                got = subprocess.check_output(["git", "hash-object", "-w", "--stdin"], input=raw, env=env)
                self.assertEqual(got.decode().strip(), oid)
            self.check_cli(["--public-sacrum"], env=env, error="sacrum-input-unavailable", solves=0)
            args = ["--sacrum-subset", self.subset]
            local = self.check_cli([*args, "--source-only"], env=env)
            self.assertEqual(local["provenance"]["sourceMode"], "local-git")
            env["GIT_DIR"] = str(root / "no-git")
            files_args = [*args, "--source-dir", folder]
            flat = self.check_cli([*files_args, "--source-only"], env=env)
            self.assertEqual(flat["provenance"]["sourceMode"], "source-dir")
            for report in (local, flat):
                for key in ("clock", "inputSha", "schedule", "computed", "solvesBeforeReference"):
                    self.assertEqual(report[key], archive[key], key)
                self.assertEqual(report["scope"], "verified-subset")
                self.assertIs(report["completeArchives"], False)
                self.assertIs(report["completeMembers"], False)
                self.assertIs(report["provenance"]["rawMembersRehashed"], False)
                self.assertEqual(report["target"], "NOT_RUN")
                self.assertEqual(report["seek2Archives"], 0)
                self.assertEqual(report["comparedTimes"], 0)
                self.assertEqual(report["fullRegisteredFK"], 0)
                self.assertEqual(report["uniqueTimes"], 1149)
                self.assertEqual([(g["times"], g["held"]) for g in report["schedule"].values()],
                                 [(571, 1), (570, 1), (8, 5), (1, 0)])
                self.assertIn("override-t0", report["denied"])

            # Wrong content at the right size reaches the original loader only
            # after a complete solve. This is an empty sparse file, never B.
            bad = root / "invalid"
            with bad.open("xb") as f:
                f.truncate(56131164)
            compare = ["--seek2", bad]
            self.check_cli([*files_args, *compare], env=env, error="archive-identity", targets=1)
            wrong = root / "wrong"
            wrong.write_bytes(b" " * 3291)
            self.check_cli(["--sacrum-subset", wrong, "--source-dir", folder, *compare], env=env,
                           error="subset-identity", solves=0)
            # Same-size single-byte changes. Do not touch the checkout or input.
            for name, reason in [("symplane.json", "symplane-identity"),
                                 ("lumbopelvic_glideBs3par_lp2.json", "lp2blob-identity")]:
                path = folder / name
                raw = path.read_bytes()
                path.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
                self.check_cli([*files_args, *compare], env=env, error=reason, solves=0)
                path.write_bytes(raw)

    def test_no_foreign_t0(self):
        # A real frame from a different source instance is still foreign even
        # if its values coincide. No original B frame is needed or requested.
        program = """
import assert from 'node:assert/strict';
import {createSacrumSource} from './sacrum-source.mjs';
const file = process.argv[1], original = await createSacrumSource();
const subset = await createSacrumSource('verified-subset',file);
const t0 = original.sample(0);
assert.ok(subset.sample(0).world.equals(t0.world) && !subset.reference.equals(t0.world));
assert.throws(() => subset.solve(t0,0), /sacrum-source/);
assert.throws(() => subset.sample(0,t0.world), /sacrum-no-override/);
await assert.rejects(createSacrumSource('verified-subset',file,t0.world), /sacrum-no-override/);
for (const t of [.125,.375,1.295,1.99,2.25,2.5,2.501,4.499]) {
  const a = original.solve(original.sample(t),t), b = subset.solve(subset.sample(t),t);
  assert.ok(a.sacrum.equals(b.sacrum) && a.pelvis.equals(b.pelvis));
}
"""
        p = subprocess.run(["node", "--input-type=module", "-e", program, self.subset], cwd=HERE,
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
        self.assertEqual(p.returncode, 0)
        self.assertFalse(p.stderr or p.stdout)


if __name__ == "__main__":
    if not os.getenv("QA_JSON"):
        sys.exit("Set QA_JSON to the already authorized source subset")
    unittest.main()
