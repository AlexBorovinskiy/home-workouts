"""Private readback and rejection controls. python3 -I -B bs3soft/test_par_base.py BASE.zip"""
import argparse
import io
from pathlib import Path
from types import SimpleNamespace
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import par_base as base
from par_base import gate, pf, soft, src


archive = None


class Par(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if archive is None:
            raise unittest.SkipTest("Run test_par_base.py with the authorized base ZIP")
        cls.bundle = base.select()
        raw = gate.pinned(archive, base.ZIP, "archive")
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            cls.replay = src.unpack(z.read("replay-data.js"))
        shell = base.support(soft.SHELL, "frontal-chain-c05/squat-r5-frontal-c05.zip")
        with zipfile.ZipFile(io.BytesIO(shell)) as z:
            cls.original = src.unpack(z.read("replay-data.js"))

    def test_old_lp_bytes_at_correct_path(self):
        rev, name, oid = soft.PINS[2]
        old_lp = pf.blob(rev, pf.PREFIX+name, oid)
        spec = self.bundle.meta["lp"]
        target = spec["commit"]+":"+spec["path"]
        real = subprocess.check_output

        def altered(cmd, **options):
            return old_lp if cmd[-1] == target else real(cmd, **options)

        with patch.object(subprocess, "check_output", altered), patch.object(base, "assemble") as build:
            with self.assertRaisesRegex(src.Unknown, "lp-blob-or-snapshot"):
                base.run()
            build.assert_not_called()

    def test_wrong_receipt(self):
        receipt = dict(self.bundle.receipt, status="CONTROL_ONLY")
        with patch.object(gate, "check", return_value=receipt), patch.object(base, "assemble") as build:
            with self.assertRaisesRegex(src.Unknown, "unexpected-sources"):
                base.run()
            build.assert_not_called()

    def test_readback_at_one_key(self):
        # Compare an existing pose against its true rows, then the adjacent
        # LP or ramp row. No synthetic replay, output file or changed input.
        i = self.bundle.receipt["holdKey"]
        one = dict(self.replay, frames=[self.replay["frames"][i]])

        def verify(role=None):
            tracks = tuple([track[i-1 if k == role else i]]
                           for k, track in zip(soft.ROLES, self.bundle.tracks, strict=True))
            b = SimpleNamespace(tracks=tracks, geometry=self.bundle.geometry)
            return base.verify_routes(b, self.original, one)

        self.assertEqual(verify(), 160)
        for role in ("lp", "ramp"):
            with self.subTest(role=role), self.assertRaisesRegex(src.Unknown, "upper-or-pelvis-route"):
                verify(role)

    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"existing.zip"
            path.write_bytes(b"sentinel")
            with self.assertRaisesRegex(src.Unknown, "new-private-zip"):
                base.run(path)
            self.assertEqual(path.read_bytes(), b"sentinel")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    archive = parser.parse_args().archive
    unittest.main(argv=[sys.argv[0]], verbosity=2)
