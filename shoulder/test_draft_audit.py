"""Synthetic CLI tests. No owner data or reviewer material used.

Run python3 -I -B shoulder/test_draft_audit.py. For positive cases replace only
the archive loader with an in-memory toy. No fixture mode in the shipped CLI.
"""
from contextlib import redirect_stderr, redirect_stdout
from importlib.util import module_from_spec, spec_from_file_location
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np


CLI = Path(__file__).with_name("draft_audit.py").resolve()
spec = spec_from_file_location("draft_audit", CLI)
audit = module_from_spec(spec)
spec.loader.exec_module(audit)
rp = audit.rp


def toy_meshes():
    # An invented tetrahedron with one corner repeated one representable value away.
    v = np.array([[.01, 0., 0.], [.03, 0., 0.], [.01, .02, 0.],
                  [.01, 0., .02], [np.nextafter(.01, .03), 0., 0.]])
    f = np.array([[0, 1, 2], [3, 0, 2], [1, 3, 4], [2, 3, 1]])
    soup = v[f].reshape(-1, 3)
    return {"S132": (soup, np.arange(len(soup)).reshape(-1, 3)), "H72": (v, f)}


def vertex(bone, face, corner):
    return dict(bone=bone, face=face, barycentric=[int(i == corner) for i in range(3)])


class SyntheticCLI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.meshes = toy_meshes()
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.blank = Path(temp.name) / "blank"
        rp.export_pack(cls.meshes, cls.blank)

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.views = self.root / "pack"
        shutil.copytree(self.blank, self.views)
        self.log = self.root / "records"
        self.log.mkdir()
        self.report = self.root / "private.json"
        self.draft = self.root / "draft.json"
        self.doc = rp.template("2")
        self.sidecar = self.log / "a.json"
        self.png = self.views / "S132-face.png"
        self.capture = ["capture", "2", "rim", self.png, 471, 583, self.sidecar]

    def cli(self, *args, expect=0):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(rp, "load_archive", return_value=self.meshes), \
                redirect_stdout(out), redirect_stderr(err):
            try:
                code = audit.main(["toy.zip", *map(str, args)])
            except SystemExit as refusal:
                code = refusal.code
        self.assertEqual(code, expect, err.getvalue())
        if out.getvalue():
            return json.loads(out.getvalue())
        self.assertTrue(err.getvalue())

    def check(self, code, provenance=True, report=False):
        raw = rp.pretty(self.doc)
        self.draft.write_bytes(raw)
        args = ["audit", self.draft]
        if provenance:
            args += ["--provenance", self.views, self.log]
        if report:
            args += ["--private-report", self.report]
        result = self.cli(*args, expect=code)
        self.assertEqual(raw, self.draft.read_bytes())
        if result:
            self.assertFalse({"face", "barycentric", "pixel", "conflicts"} & result.keys())
        return result

    def add(self):
        picked = self.cli(*self.capture)
        self.doc["labels"]["rim"].append(picked)
        return picked

    def test_shared_vertex_distinct_face_and_corner_both_mesh_layouts(self):
        for bone in self.meshes:
            self.doc["labels"]["exclusion"].append(vertex(bone, 0, 0))
            self.doc["labels"]["UNKNOWN"].append(vertex(bone, 1, 1))
        self.assertEqual(rp.check_draft(self.meshes, self.doc)["counts"]["UNKNOWN"], 2)
        result = self.check(3, provenance=False, report=True)
        self.assertEqual(result["exactConflictGroups"], 2)
        self.assertEqual(result["provenance"], "UNVERIFIED")
        detail = rp.read_json(self.report)
        self.assertEqual(detail["draftSha256"], rp.digest(self.draft.read_bytes()))
        self.assertEqual({row["bone"] for row in detail["conflicts"]}, set(self.meshes))
        for row in detail["conflicts"]:
            i = 0 if row["bone"] == "S132" else 1
            self.assertEqual(row["items"], [{"category": "exclusion", "index": i},
                                             {"category": "UNKNOWN", "index": i}])

    def test_shared_edge_and_independent_provenance_failure(self):
        for category, face, weights in [("rim", 0, [.5, 0, .5]), ("bed", 1, [0, .5, .5])]:
            self.doc["labels"][category].append(dict(bone="S132", face=face, barycentric=weights))
        self.sidecar.write_text("{}")
        result = self.check(2, report=True)
        self.assertEqual(result["exactConflictGroups"], 1)
        self.assertEqual(result["provenance"], "MISMATCH")
        self.assertEqual(len(rp.read_json(self.report)["conflicts"]), 1)

    def test_one_ulp_distinct_same_label_same_position_and_other_bone(self):
        labels = self.doc["labels"]
        labels["rim"] = [vertex("S132", 0, 0), vertex("S132", 1, 1)]
        labels["bed"] = [vertex("S132", 2, 2)]  # one float64 step from the first
        labels["head"] = [vertex("H72", 0, 0)]  # same numbers in a different bone
        result = self.check(4, provenance=False)
        self.assertEqual((result["points"], result["exactConflictGroups"]), (4, 0))
        self.assertEqual(result["provenance"], "UNVERIFIED")

    def test_legacy_rules_stay_in_force(self):
        p = vertex("S132", 0, 0)
        self.doc["labels"]["rim"] = [p]
        self.assertTrue(self.check(4, provenance=False)["legacySchemaValid"])
        self.doc["labels"]["bed"] = [p]
        self.assertIsNone(self.check(2, provenance=False))
        self.doc["labels"]["bed"] = []
        self.doc["source"]["side"] = "left"
        self.assertIsNone(self.check(2, provenance=False))

    def test_two_native_picks_and_partial_coverage(self):
        self.assertEqual(self.check(4)["provenance"], "UNVERIFIED")
        picked = self.add()
        receipt = rp.read_json(self.sidecar)
        self.assertEqual(picked, rp.select_pixel(self.meshes, self.png, (471, 583)))
        self.assertEqual(receipt["pngSha256"], rp.digest(self.png.read_bytes()))
        self.assertEqual(receipt["point"], picked)
        self.assertEqual(receipt["pixel"], [471, 583])
        self.assertEqual(self.check(0)["provenance"], "REPLAYED")
        self.assertEqual(self.check(4, provenance=False)["provenance"], "UNVERIFIED")
        second = self.log / "b.json"
        head = self.cli("capture", 2, "head", self.views / "H72-face.png", 507, 509, second)
        self.doc["labels"]["head"].append(head)
        result = self.check(0)
        self.assertEqual(result["replayed"], 2)
        second.unlink()
        result = self.check(4)
        self.assertEqual((result["provenance"], result["replayed"], result["notReplayed"]),
                         ("UNVERIFIED", 1, 1))
        self.png.unlink()
        self.assertEqual(self.check(4)["missingEvidenceFiles"], 1)

    def test_record_identity_and_replay_mismatches(self):
        self.add()
        original = rp.read_json(self.sidecar)
        for change in (dict(reviewer="1"), dict(category="UNKNOWN"), dict(pngSha256="0"*64),
                       dict(exporterBlob="0"*40), dict(zipSha256="0"*64),
                       dict(pixel=[472, 583]), dict(pixel=[1, 2]), dict(pixel=[True, 583]),
                       dict(png="../S132-face.png"), dict(point=vertex("S132", 0, 0))):
            with self.subTest(field=next(iter(change))):
                self.sidecar.write_bytes(rp.pretty({**original, **change}))
                self.assertEqual(self.check(2)["provenance"], "MISMATCH")
        self.sidecar.write_bytes(rp.pretty(original))
        self.doc["labels"]["rim"][0] = vertex("S132", 0, 0)
        self.assertEqual(self.check(2)["provenance"], "MISMATCH")
        # Forging both stored points cannot replace the actual native pixel.
        original["point"] = vertex("S132", 0, 0)
        self.sidecar.write_bytes(rp.pretty(original))
        self.assertEqual(self.check(2)["provenance"], "MISMATCH")

    def test_tampered_png_even_with_rewritten_manifest_and_record(self):
        self.add()
        self.png.write_bytes(self.png.read_bytes() + b"modified")
        self.assertEqual(self.check(2)["provenance"], "MISMATCH")
        path = self.views / "manifest.json"
        manifest = rp.read_json(path)
        receipt = rp.read_json(self.sidecar)
        new = rp.digest(self.png.read_bytes())
        manifest["images"][self.png.name]["pngSha256"] = new
        receipt["pngSha256"] = new
        path.write_bytes(rp.pretty(manifest))
        self.sidecar.write_bytes(rp.pretty(receipt))
        self.assertEqual(self.check(2)["provenance"], "MISMATCH")
        self.assertIsNone(self.cli(*self.capture[:-1], self.log/"b.json", expect=2))

    def test_duplicate_records_and_non_overwrite(self):
        self.add()
        original = self.sidecar.read_bytes()
        self.assertIsNone(self.cli(*self.capture, expect=2))
        self.assertEqual(original, self.sidecar.read_bytes())
        self.check(0, report=True)
        before = self.report.read_bytes()
        self.assertIsNone(self.check(2, report=True))
        self.assertEqual(before, self.report.read_bytes())
        (self.log / "b.json").write_bytes(original)
        self.assertEqual(self.check(2)["mismatchRecords"], 1)
        if os.name == "posix":
            for path in (self.sidecar, self.report):
                self.assertEqual(path.stat().st_mode & 0o077, 0)

    def test_missing_evidence_vs_malformed_record_and_bad_manifest(self):
        self.add()
        raw = self.sidecar.read_bytes()
        self.sidecar.write_text('{"pixel": 0, "pixel": 0}')
        self.assertEqual(self.check(2)["provenance"], "MISMATCH")
        self.sidecar.write_bytes(raw)
        manifest = self.views / "manifest.json"
        doc = rp.read_json(manifest)
        doc["images"][self.png.name]["axes"][0][0] *= -1
        manifest.write_bytes(rp.pretty(doc))
        self.assertEqual(self.check(2)["provenance"], "MISMATCH")
        manifest.unlink()
        self.assertEqual(self.check(4)["provenance"], "UNVERIFIED")
        self.log.rename(self.root / "not-supplied")
        self.assertEqual(self.check(4)["provenance"], "UNVERIFIED")

    def test_capture_refuses_non_native_pixel_and_bad_category(self):
        for label, x in (("rim", 0), ("head", 471)):
            self.assertIsNone(self.cli("capture", 2, label, self.png, x, 583,
                                       self.sidecar, expect=2))
            self.assertFalse(self.sidecar.exists())

    def test_actual_subprocess_wrong_archive_and_altered_exporter(self):
        fake = self.root / "wrong.zip"
        fake.write_bytes(b"not an archive")
        args = [sys.executable, "-I", "-B", str(CLI), fake, "audit", self.draft]
        result = subprocess.run(args, capture_output=True, timeout=20)
        self.assertEqual((result.returncode, result.stdout), (2, b""))
        isolated = self.root / "isolated"
        isolated.mkdir()
        shutil.copyfile(CLI, isolated/CLI.name)
        (isolated/"review_pack.py").write_text('print("unexpected execution")')
        args[3] = str(isolated/CLI.name)
        altered = subprocess.run(args, capture_output=True, timeout=20)
        self.assertEqual(altered.returncode, 2)
        self.assertEqual(altered.stdout, b"")
        self.assertIn(b"Wrong review_pack.py", altered.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
