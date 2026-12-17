"""Private regression checks for the fixed par build. No solver, geometry export or browser."""
import argparse
import copy
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import par_coupled as ab
from par_coupled import gate, ig, src


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v = ab.inputs(ARGS.base_zip,ARGS.coupled_json)
        cls.alternate = ab.companion(cls.v)
        cls.clock = [ig.timing(f) for f in cls.v.replay["frames"]]

    def denied(self, archive, row, reason):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)/"must-not-exist.zip"
            result = subprocess.run([sys.executable,"-I","-B",str(HERE/"par_coupled.py"),
                                     archive,row,"--out",out],capture_output=True)
            self.assertEqual(result.returncode,2)
            self.assertIn(reason.encode(),result.stderr)
            self.assertFalse(out.exists())

    def test_positive(self):
        self.assertEqual(self.v.receipt["status"],"BUNDLE_INPUTS_VERIFIED")
        self.assertEqual(ab.sha(self.alternate),ab.SECOND)
        self.assertEqual(ab.audit(self.v,self.alternate)["protectedPairs"],571*45)
        self.assertEqual(ig.COUNT,481)

    def test_same_replay_different_zip(self):
        with tempfile.TemporaryDirectory() as tmp:
            different = Path(tmp)/"different.zip"
            ig.save(different,self.v.raw+b"x")
            with zipfile.ZipFile(different) as z:
                self.assertEqual(ab.sha(z.read("replay-data.js")),ab.base.REPLAY)
            self.denied(different,ARGS.coupled_json,"base-zip-sha256")

    def test_row_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            different = Path(tmp)/"different.json"
            ig.save(different,ARGS.coupled_json.read_bytes()+b"\n")
            self.denied(ARGS.base_zip,different,"coupled-sha256")

    def test_binding_and_clock(self):
        manifest = src.parse(ab.base.MANIFEST.read_bytes())
        def reject(doc,reason):
            with self.assertRaisesRegex(src.Unknown,reason):
                gate.check_coupled(manifest,self.clock,ab.BINDING,doc)
        for role in ("lp","lower","ramp"):
            doc = copy.deepcopy(self.v.doc)
            doc["inputs"][Path(manifest[role]["path"]).name] = "0"*40
            reject(doc,"coupled-binding")
        reject(dict(self.v.doc,frames=self.v.doc["frames"][:481]),"paired-count")
        for key, field, value in ((285,"holdUntil",None),(285,"holdUntil",2.49),
                                  (286,"t",2.6),(286,"phase","descent")):
            doc = copy.deepcopy(self.v.doc)
            f = doc["frames"][key]
            if value is None:
                f.pop(field)
            else:
                f[field] = value
            reject(doc,"paired-key|paired-return")

    def test_protected_and_world_order(self):
        row = self.v.doc["frames"][285]["delta"]["R"]["H"]
        D = np.array(row).reshape(4,4).T
        j = ig.SIDES["R"]["H"][0]
        M = np.array(self.v.replay["frames"][285]["matrices"][j]).reshape(4,4).T
        for i, wrong in ((src.LOWER[0],None),(src.PELVIS[-1],None),(j,M@D),(j,D@D@M)):
            b = src.unpack(self.alternate)
            mats = b["frames"][285]["matrices"]
            if wrong is None:
                mats[i][12] += .001
                reason = "protected-change"
            else:
                mats[i] = wrong.T.ravel().tolist()
                reason = "world-composition/R/H"
            with self.assertRaisesRegex(src.Unknown,reason):
                ab.audit(self.v,ig.PREFIX+ig.encode(b)+b";\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument("base_zip",type=Path)
    parser.add_argument("coupled_json",type=Path)
    ARGS = parser.parse_args()
    unittest.main(argv=[sys.argv[0]],verbosity=2)
