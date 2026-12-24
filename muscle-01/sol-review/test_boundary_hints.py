"""Synthetic-only SOL report checks. Run python3 -B muscle-01/sol-review/test_boundary_hints.py -v."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from boundary_hints import boundary_hints
from geometry import BONES, ROOT, sha
from independent import Independent
from masks import face_hash
from review import decode_json, pack


def synthetic():
    # The same vertex occurs on two faces and all three bones, with distinct buffers.
    pair = np.array([[[0, 0, 0], [1, 0, 0], [0, 1, 0]],
                     [[0, 0, 0], [0, 1, 0], [-1, 0, 0]]], dtype="<f4")
    bones, tri, search = {}, {}, {}
    for i, bone in enumerate(BONES):
        tri[bone] = pair * (i + 1)
        digest = sha(tri[bone].tobytes())
        bones[bone] = dict(body=bone, faceCount=2, mesh_sha256=digest)
        mask = "p%d" % (2 * i)
        search[mask + ".c1"] = dict(mask=mask, bone=bone, faces=[0, 1], mesh_sha256=digest,
                                     maskSha256=face_hash([0, 1]), componentSha256=face_hash([0, 1]))
    return dict(side="R", units="m", fixture="SYNTHETIC", bones=bones), tri, search


class BoundaryHints(unittest.TestCase):
    def setUp(self):
        self.session = Independent(synthetic(), "A")
        self.doc = decode_json(self.session.default)

    def mark(self, component, label, category, face=0, weights=(1, 0, 0), role="boundary"):
        part = self.session.search[component]
        bone = part["bone"]
        local = np.array(weights) @ self.session.tri[bone][face].astype(float)
        item = dict(label=label, category=category, role=role, component=component, bone=bone,
                    mask=part["mask"], mesh_sha256=part["mesh_sha256"], face=face,
                    weights=list(weights), localM=local.tolist(), view="posterior",
                    uncertaintyM=None, uncertaintyMethod=None, heldOutResidualM=None)
        self.doc["landmarks"][bone].append(item)
        return item

    def report(self):
        return boundary_hints(self.session.validate(self.doc))

    def test_both_kinds_without_repeated_rule_or_control(self):
        self.doc["labels"]["p4.c1"]["common_achilles"] = [0]
        self.doc["notes"]["p4.c1"] = "local note"
        self.mark("p4.c1", "c-specific", "sol_specific")
        self.mark("p4.c1", "b-common", "common_achilles", weights=(1., 0., -0.))
        self.mark("p4.c1", "a-control", None, role="fit")
        self.mark("p4.c1", "d-medial", "medial")
        raw = self.session.validate(self.doc)
        missing = self.session.unknown(raw)
        where = dict(bone="calcaneus", component="p4.c1", face=0)
        common = dict(index=1, category="common_achilles")
        specific = dict(index=2, category="sol_specific")
        # One row per distinct pair of records. No notes, names or coordinates in the report.
        self.assertEqual(boundary_hints(raw), dict(
            scope="REVIEW_HINTS_ONLY", status="UNKNOWN", reviewer="A", draftSha256=sha(raw),
            possibleGroupBoundary=[dict(where, group="common_achilles", boundary=specific)],
            possibleSamePoint=[dict(where, first=common, second=specific)]))
        self.assertEqual(raw, self.session.validate(decode_json(raw)))
        self.assertEqual(missing, self.session.unknown(raw))
        self.assertIsNone(self.session.meta["registration"])
        self.assertIsNone(self.session.meta["anatomicalAcceptance"])

    def test_other_owner_three_categories_and_distinct_records(self):
        self.session = Independent(synthetic(), "B")
        self.doc = decode_json(self.session.default)
        for name, category in enumerate(("superior", "middle", "inferior", "middle")):
            self.mark("p4.c1", str(name), category)
        report = self.report()
        self.assertEqual(report["reviewer"], "B")
        pairs = [(p["first"]["index"], p["second"]["index"]) for p in report["possibleSamePoint"]]
        self.assertCountEqual(pairs, [(0, 1), (0, 2), (0, 3), (1, 2), (2, 3)])

    def test_original_face_bone_and_compatible_categories(self):
        self.doc["labels"]["p0.c1"]["exclude_articular"] = [0]
        self.mark("p0.c1", "t1", "exclude_articular")
        self.mark("p0.c1", "t2", "soleal_line", face=1)
        self.mark("p2.c1", "f1", "fibular_head")
        # No transitive inference via a third category, or from a facet to a side.
        self.doc["labels"]["p4.c1"]["exclude_plantar"] = [0]
        for category in ("exclude_plantar", "exclude_bursal", "medial", "superior"):
            self.mark("p4.c1", category, category)
        report = self.report()
        self.assertEqual(report["possibleGroupBoundary"], [])
        self.assertEqual(report["possibleSamePoint"], [])

    def test_group_covers_face_but_two_marks_need_same_point(self):
        self.doc["labels"]["p2.c1"]["exclude_articular"] = [0]
        self.mark("p2.c1", "a", "exclude_articular")
        self.mark("p2.c1", "b", "fibular_neck", weights=(0, 1, 0))
        report = self.report()
        self.assertEqual(report["possibleGroupBoundary"], [
            dict(bone="fibula", face=0, component="p2.c1", group="exclude_articular",
                 boundary=dict(index=1, category="fibular_neck"))])
        self.assertEqual(report["possibleSamePoint"], [])

    def test_no_rounding_within_validator_arithmetic_tolerance(self):
        for field in ("weights", "localM"):
            with self.subTest(field=field):
                self.doc = decode_json(self.session.default)
                self.mark("p0.c1", "a", "medial_border", weights=(.5, .25, .25))
                second = self.mark("p0.c1", "b", "exclude_articular", weights=(.5, .25, .25))
                second[field][0] = float(np.nextafter(second[field][0], 1.))
                self.assertEqual(self.report()["possibleSamePoint"], [])

    def test_unrelated_input_cannot_look_like_an_empty_report(self):
        for key, value in (("schema", "another"), ("reviewer", None), ("conflicts", []),
                           ("status", "APPROVED"), ("side", "L")):
            with self.subTest(field=key):
                other = decode_json(self.session.default)
                other["meta"][key] = value
                with self.assertRaisesRegex(ValueError, "independent SOL draft"):
                    boundary_hints(pack(other))

    def test_optional_process_leaves_validator_results_and_file_unchanged(self):
        # The only substitute is the synthetic source. Use the original validation and exits.
        driver = """import runpy
from unittest.mock import patch
from test_boundary_hints import synthetic
with patch("masks.read_source", return_value=synthetic()):
    runpy.run_path("review.py", run_name="__main__")
"""

        def run(*args):
            p = subprocess.run([sys.executable, "-B", *args], cwd=ROOT, capture_output=True)
            return p.returncode, p.stdout, p.stderr

        with TemporaryDirectory() as temp:
            good, bad = Path(temp) / "good", Path(temp) / "bad"
            good.write_bytes(self.session.default)
            code, out, err = run("boundary_hints.py", "--validated", good)
            self.assertEqual((code, err), (0, b""))
            self.assertEqual(decode_json(out)["possibleSamePoint"], [])
            bad.write_bytes(b"{}")
            self.assertEqual(run("boundary_hints.py", "--validated", bad)[:2], (1, b""))
            self.doc["labels"]["p0.c1"]["soleal_line"] = [0]
            self.mark("p0.c1", "a", "exclude_articular")
            self.mark("p0.c1", "b", "soleal_line")
            raw = self.session.validate(self.doc)
            good.write_bytes(raw)
            self.doc["labels"]["p0.c1"]["exclude_articular"] = [0]
            bad.write_bytes(pack(self.doc))

            def decisions():
                args = ("-c", driver, "--soleus-html", "SYNTHETIC", "--reviewer", "A", "--check")
                return [run(*args, good), run(*args, good, "--require-filled"), run(*args, bad)]

            before = decisions()
            self.assertEqual([r[0] for r in before], [0, 3, 1])
            self.assertIn(b"UNKNOWN", before[0][1])
            self.assertIn(b"conflicting labels", before[2][2])
            self.assertEqual(run("boundary_hints.py", "--validated", good),
                             (0, pack(boundary_hints(raw)), b""))
            self.assertEqual(good.read_bytes(), raw)
            self.assertEqual(decisions(), before)


if __name__ == "__main__":
    unittest.main()
