"""Synthetic inspector-shaped exports only. Every case runs the real offline CLI."""

import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest


CLI = Path(__file__).with_name("compare_drafts.py").resolve()
COUNT = 201832


def export(reviewer, inner=(), outer=(), unknown=()):
    # Deliberately independent of the comparator. Order follows Review.report().
    return {
        "schema": "roadmap02.right-acetabulum/1", "toolVersion": "1.0.0",
        "status": "manual-candidate", "reviewer": reviewer,
        "side": "right", "slot": 128, "bone": "HIP_RIGHT.stl",
        "indexBase": 0, "faceCount": COUNT,
        "source": {
            "build": "56f095c74a9af70a5d6ab3796c7ba8d635734cc8",
            "adapter": "db4d44f232530da61d390a6ef22261e0165674df",
            "sourceCommit": "049a2611b435b381e3facdc54cf79068f8ba36cd",
            "zipSha256": "5af02516d1e3a4566272c5bb545b92b227893de697d6c4c78bb4b1b2f9495f56",
            "replaySha256": "bd0ed3a9191d32a681f2f06d1601d30298e33baa5cd34bdc0d8ae79f27dd25d0",
            "pelvisSha256": "b632ad973beca89142a3a8e30589db5d8567957cc973ec36d719368911ca3cc4",
            "femurSha256": "8b9067fa2cc5728c3d445601e8a4db446d5841a1259ff97976b9d086e60b9593",
        },
        "labels": {"inner": list(inner), "outer": list(outer), "UNKNOWN": list(unknown)},
    }


def wire(value):
    return (json.dumps(value, indent=2) + "\n").encode("ascii")


def invoke(directory, *args):
    return subprocess.run([sys.executable, "-I", "-B", str(CLI), *args],
                          cwd=directory, capture_output=True, timeout=20, check=False)


class CompareCLI(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.a = self.path / "private-a.json"
        self.b = self.path / "private-b.json"
        self.out = self.path / "private-details.json"

    def run_pair(self, left, right, *, refuse="", details=False):
        x, y = (v if isinstance(v, bytes) else wire(v) for v in (left, right))
        self.a.write_bytes(x)
        self.b.write_bytes(y)
        flags = ["--private-ids", str(self.out)] if details or refuse else []
        p = invoke(self.path, self.a, self.b, *flags)
        self.assertEqual((self.a.read_bytes(), self.b.read_bytes()), (x, y))
        self.assertNotIn(b"private-", p.stdout + p.stderr)
        if refuse:
            self.assertEqual(p.returncode, 2, p.stderr)
            self.assertIn(refuse.encode(), p.stderr)
            self.assertEqual(p.stdout, b"")
            self.assertFalse(self.out.exists())
            return
        self.assertEqual((p.returncode, p.stderr), (0, b""))
        self.assertNotIn(b"privateIDs", p.stdout)
        self.assertNotIn(b"privateExportSha256", p.stdout)
        return json.loads(p.stdout)

    def test_all_cells_and_order_independent_private_drilldown(self):
        x = export("1", [0, 1, 2, 3, 42], [4, 5, 6, 7], [8, 9, 10, 11])
        y = export("2", [0, 4, 8, 12, COUNT-1], [1, 5, 9, 13, 42], [2, 6, 10, 14])
        r = self.run_pair(x, y)
        self.assertEqual(set(self.path.iterdir()), {self.a, self.b})
        self.assertEqual(r, self.run_pair(y, x, details=True))
        self.assertEqual(r["coverage"], dict(markedBy1=13, markedBy2=14, only1=3,
                                            only2=4, bothMarked=10, eitherMarked=17,
                                            neitherMarked=COUNT-17))
        self.assertEqual(r["onSharedIDs"], dict(sameLabelIncludingBothUnknown=3,
            differentLabels=7, bothUnknown=1, unknownVsEdge=4, bothEdge=5,
            sameEdge=2, oppositeEdges=3, sameEdgeFraction=.4))
        d = json.loads(self.out.read_bytes())
        self.assertEqual(d.pop("privateExportSha256"), {
            "1": hashlib.sha256(wire(x)).hexdigest(), "2": hashlib.sha256(wire(y)).hexdigest()})
        pairs = d.pop("privateIDsByRowAndColumn")
        self.assertEqual(r, d)
        self.assertEqual(pairs["inner"]["outer"], [1, 42])
        self.assertEqual(pairs["unmarked"]["inner"], [12, COUNT-1])
        self.assertNotIn("unmarked", pairs["unmarked"])
        table = r["rowsReviewer1ColumnsReviewer2"]
        self.assertEqual(sum(sum(row.values()) for row in table.values()), COUNT)
        for r1 in ("inner", "outer", "UNKNOWN", "unmarked"):
            for r2 in ("inner", "outer", "UNKNOWN", "unmarked"):
                if r1 == r2 == "unmarked":
                    self.assertEqual(table[r1][r2], COUNT-17)
                    continue
                n = 2 if (r1, r2) in (("inner", "outer"), ("unmarked", "inner")) else 1
                self.assertEqual(table[r1][r2], n)
                self.assertEqual(len(pairs[r1][r2]), n)
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE(self.out.stat().st_mode) & 0o077, 0)

    def test_empty_one_sided_and_sparse_no_overlap(self):
        for left, right in [(export("1"), export("2")),
                            (export("1", unknown=[9]), export("2")),
                            (export("1", [9], [12], [21]), export("2", [10], [13], [22]))]:
            r = self.run_pair(left, right)
            self.assertEqual(r["coverage"]["bothMarked"], 0)
            shared = r["onSharedIDs"]
            self.assertIsNone(shared["sameEdgeFraction"])
            self.assertEqual(shared["differentLabels"], 0)
            self.assertEqual(shared["sameLabelIncludingBothUnknown"], 0)
        self.assertEqual(r["coverage"]["only1"], 3)
        self.assertEqual(r["coverage"]["only2"], 3)
        self.assertEqual(r["rowsReviewer1ColumnsReviewer2"]["UNKNOWN"]["unmarked"], 1)
        self.assertEqual(r["rowsReviewer1ColumnsReviewer2"]["unmarked"]["UNKNOWN"], 1)

    def test_shared_unknown_is_not_an_edge(self):
        r = self.run_pair(export("1", unknown=[1, 2]), export("2", [1], unknown=[2]))
        self.assertEqual(r["coverage"]["bothMarked"], 2)
        s = r["onSharedIDs"]
        self.assertEqual((s["unknownVsEdge"], s["bothUnknown"], s["bothEdge"]), (1, 1, 0))
        self.assertIsNone(s["sameEdgeFraction"])

    def test_zero_and_one_are_defined_only_for_pairs_of_edges(self):
        for right, fraction in [(export("2", [1]), 1), (export("2", outer=[1]), 0)]:
            r = self.run_pair(export("1", [1]), right)
            self.assertEqual(r["onSharedIDs"]["sameEdgeFraction"], fraction)

    def test_each_source_pin_and_two_identically_wrong_sources(self):
        for field, value in export("2")["source"].items():
            with self.subTest(field=field):
                bad = export("2")
                bad["source"][field] = "0" * len(value)
                self.run_pair(export("1"), bad, refuse="wrong " + field)
        other, bad = export("1"), export("2")
        other["source"]["zipSha256"] = bad["source"]["zipSha256"] = "0" * 64
        self.run_pair(other, bad, refuse="input 1: wrong zipSha256")
        del other["source"]["adapter"]
        self.run_pair(other, export("2"), refuse="wrong source fields")

    def test_wrong_metadata_side_version_or_index_space(self):
        for key, value in [("schema", "independent-fallback"), ("toolVersion", "1.0.1"),
                           ("status", "accepted"), ("side", "left"), ("slot", 127),
                           ("slot", 128.0), ("bone", "HIP_LEFT.stl"), ("indexBase", 1),
                           ("indexBase", False), ("faceCount", COUNT+1)]:
            with self.subTest(key=key, value=value):
                self.run_pair(export("1"), {**export("2"), key: value}, refuse="wrong " + key)
        self.run_pair(export("1"), {"draft": {}}, refuse="wrong export fields")
        self.run_pair(export("1"), {**export("2"), "extra": []}, refuse="wrong export fields")

    def test_distinct_reviewer_ids_are_required(self):
        for val in [1, 2, "3", "", None, True]:
            self.run_pair(export("1"), export(val), refuse="reviewer must be")
        self.run_pair(export("1"), export("1", [6]), refuse="distinct reviewer")
        self.run_pair(export("2", [3]), export("2", [3]), refuse="distinct reviewer")

    def test_invalid_ids_duplicates_conflicts_and_unsorted(self):
        for bad in [-1, COUNT, True, False, "42", 4.0, 7.5, None, float("nan"), {}, []]:
            self.run_pair(export("1"), export("2", [bad]), refuse="invalid original P128")
        for data, reason in [(export("2", [9, 9]), "duplicate face ID"),
                             (export("2", [9], [9]), "conflicting labels"),
                             (export("2", [9], [], [9]), "conflicting labels"),
                             (export("2", [], [9], [9]), "conflicting labels"),
                             (export("2", [9, 1]), "unsorted")]:
            self.run_pair(export("1"), data, refuse=reason)

    def test_unknown_must_be_present_and_unmarked_cannot_be_supplied(self):
        for labels in [dict(inner=[], outer=[]),
                       dict(inner=[], outer=[], UNKNOWN=[], unmarked=[1]),
                       dict(inner=[], outer=[], unknown=[]), None]:
            self.run_pair(export("1"), {**export("2"), "labels": labels},
                          refuse="expected exactly")
        doc = export("1")
        doc["labels"]["UNKNOWN"] = {}
        self.run_pair(doc, export("2"), refuse="expected an array")

    def test_ambiguous_json_and_reformatted_or_truncated_input(self):
        raw = wire(export("2"))
        for key in [b'"reviewer"', b'"pelvisSha256"', b'"inner"']:
            changed = raw.replace(key + b":", key + b": null, " + key + b":", 1)
            self.run_pair(export("1"), changed, refuse="duplicate JSON member")
        for malformed in [raw[:-3], b"\xff", b"[" * 5000, raw + raw]:
            self.run_pair(export("1"), malformed, refuse="malformed")
        for repacked in [raw.rstrip(), raw.replace(b"\n", b"\r\n"),
                         json.dumps(export("2")).encode(), wire(dict(reversed(list(export("2").items()))))]:
            self.run_pair(export("1"), repacked, refuse="serialization")

    def test_existing_inputs_and_existing_private_output_are_never_overwritten(self):
        self.a.write_bytes(wire(export("1")))
        self.b.write_bytes(wire(export("2")))
        self.out.write_bytes(b"existing")
        for path in (self.a, self.b, self.out):
            old = path.read_bytes()
            p = invoke(self.path, self.a, self.b, "--private-ids", path)
            self.assertEqual((p.returncode, p.stdout), (2, b""))
            self.assertIn(b"private output exists", p.stderr)
            self.assertEqual(path.read_bytes(), old)

    def test_all_faces_fit_and_excessive_size_is_rejected(self):
        r = self.run_pair(export("1", range(COUNT)), export("2", [0, COUNT-1]))
        self.assertEqual(r["coverage"]["neitherMarked"], 0)
        self.assertEqual(r["onSharedIDs"]["sameEdge"], 2)
        self.run_pair(export("1"), b" " * (4 * 1024 * 1024), refuse="too large")

    def test_no_url_directory_or_missing_file(self):
        self.a.write_bytes(wire(export("1")))
        for bad in ("https://example.invalid/unused.json", self.path, self.b):
            p = invoke(self.path, self.a, bad, "--private-ids", self.out)
            self.assertEqual((p.returncode, p.stdout), (2, b""))
            self.assertIn(b"input 2:", p.stderr)
            self.assertFalse(self.out.exists())

if __name__ == "__main__":
    unittest.main(verbosity=2)
