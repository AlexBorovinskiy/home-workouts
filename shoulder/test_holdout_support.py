"""Synthetic controls for holdout_support.py. Run python3 -I -B shoulder/test_holdout_support.py.

Only the archive loader is replaced for toy meshes. The command parser,
file contracts, original resolver and report code run unchanged. The actual
subprocess refusal tests use no replacement. No private inputs are needed.
"""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from importlib.util import module_from_spec, spec_from_file_location
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np


CLI = Path(__file__).with_name("holdout_support.py").resolve()
spec = spec_from_file_location("holdout_support", CLI)
tool = module_from_spec(spec)
spec.loader.exec_module(tool)
rp = tool.rp


def toy():
    # Invented local metres. Face 1 shares an edge with 0. Face 2 is remote.
    # 3 repeats a position under a new index, 4 misses it by one float step.
    # The midpoint on 5 coincides with a corner of 0 despite different endpoints.
    v = np.array([[0., 0., 0.], [2., 0., 0.], [0., 2., 0.], [0., 0., 2.],
                  [10., 3., 2.], [12., 3., 2.], [10., 5., 2.], [0., 0., 0.],
                  [0., 0., 0.], [-1., 0., 0.], [1., 0., 0.], [0., 0., 3.]])/1000
    v[8, 0] = np.nextafter(v[1, 0], 1.)
    f = np.array([[0, 1, 2], [3, 0, 2], [4, 5, 6], [7, 5, 6], [8, 5, 6], [9, 10, 11]])
    return {"H72": (v, f), "S132": (v[f].reshape(-1, 3), np.arange(f.size).reshape(-1, 3))}


def pick(face, weights=(.5, .25, .25), bone="H72", **tags):
    return dict(bone=bone, face=face, barycentric=list(weights), **tags)


def group(role, *samples):
    return dict(schema=tool.SCHEMA, group=role, source=deepcopy(rp.PIN),
                exporterBlob=tool.audit.EXPORTER_BLOB, samples=list(samples))


class SyntheticCLI(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.fit, self.holdout = self.root/"fit.json", self.root/"holdout.json"
        self.args = ["toy.zip", "--fit", str(self.fit), "--holdout", str(self.holdout)]

    def cli(self, a, b, *, args=None, expect=0):
        raw = tuple(x if isinstance(x, bytes) else rp.pretty(x) for x in (a, b))
        self.fit.write_bytes(raw[0])
        self.holdout.write_bytes(raw[1])
        out, err = io.StringIO(), io.StringIO()
        with patch.object(rp, "load_archive", return_value=toy()), redirect_stdout(out), redirect_stderr(err):
            try:
                code = tool.main(self.args if args is None else args)
            except SystemExit as exc:
                code = exc.code
        self.assertEqual(code, expect, err.getvalue())
        self.assertEqual(raw, (self.fit.read_bytes(), self.holdout.read_bytes()))
        if expect:
            self.assertEqual(out.getvalue(), "")
            self.assertTrue(err.getvalue())
            return
        self.assertEqual(err.getvalue(), "")
        text = out.getvalue()
        for field in ('"face":', '"barycentric":', '"region":', '"reviewer":', '"source":'):
            self.assertNotIn(field, text)
        return json.loads(text)

    def compare(self, a, b, bone="H72"):
        return self.cli(group("fit", *a), group("holdout", *b))["bones"][bone]

    def test_same_face_false_holdout(self):
        a = [pick(0, [i/16, 1/16, (15-i)/16]) for i in range(1, 10)]
        result = self.compare(a, [pick(0)])
        self.assertEqual(result["relation"], "SHARED_FACES")
        self.assertEqual(result["samples"], {"fit": 9, "holdout": 1})
        self.assertEqual(result["exactResolvedPoints"]["shared"], 0)
        self.assertEqual(result["originalFaces"]["shared"], 1)
        self.assertEqual(result["sourceVertexIds"]["shared"], 3)
        self.assertEqual(result["originalCornerSlots"]["shared"], 3)

    def test_adjacent_faces_share_vertices_even_with_zero_weights(self):
        result = self.compare([pick(0, (0, 1, 0))], [pick(1, (1, 0, 0))])
        self.assertEqual(result["relation"], "DISJOINT_FACES_SHARED_VERTICES")
        self.assertEqual(result["originalFaces"]["shared"], 0)
        self.assertEqual(result["originalCornerSlots"]["shared"], 0)
        self.assertEqual(result["sourceVertexIds"]["shared"], 2)
        self.assertEqual(result["positiveWeightSupport"]["sourceVertexIds"]["shared"], 0)
        self.assertEqual(result["exactResolvedPoints"]["shared"], 0)

    def test_truly_disjoint_support_and_local_axis_lengths(self):
        result = self.compare([pick(0, region=7)], [pick(2, region=7)])
        self.assertEqual(result["relation"], "DISJOINT_OBSERVED_SUPPORT")
        for field in ("originalFaces", "sourceVertexIds", "exactCornerCoordinates", "exactResolvedPoints"):
            self.assertEqual(result[field]["shared"], 0)
        box = result["localAxisLengthsMm"]["faceCorners"]
        np.testing.assert_allclose(box["fitSpan"], [2., 2., 0.])
        np.testing.assert_allclose(box["holdoutSpan"], [2., 2., 0.])
        np.testing.assert_allclose(box["gap"], [8., 1., 2.])
        self.assertEqual(result["callerRegions"]["observedTags"]["shared"], 1)
        self.assertTrue(result["callerRegions"]["bothGroupsFullyTagged"])

    def test_nonindexed_exact_identical_corner_different_slots(self):
        result = self.compare([pick(0, (1, 0, 0), "S132")], [pick(1, (0, 1, 0), "S132")], "S132")
        self.assertEqual(result["relation"], "DISJOINT_FACES_SHARED_CORNER_COORDINATES")
        self.assertEqual(result["vertexIdentity"], "UNKNOWN_NONINDEXED")
        self.assertIsNone(result["sourceVertexIds"])
        self.assertIsNone(result["positiveWeightSupport"]["sourceVertexIds"])
        self.assertEqual(result["originalCornerSlots"]["shared"], 0)
        self.assertEqual(result["exactCornerCoordinates"]["shared"], 2)
        self.assertEqual(result["positiveWeightSupport"]["exactCornerCoordinates"]["shared"], 1)
        self.assertEqual(result["exactResolvedPoints"]["shared"], 1)
        self.assertEqual(result["distinctFaceWeightTuples"]["shared"], 0)

    def test_no_welding_or_tolerance_in_either_layout(self):
        for bone in rp.BONES:
            same = self.compare([pick(0, bone=bone)], [pick(3, bone=bone)], bone)
            self.assertEqual(same["relation"], "DISJOINT_FACES_SHARED_CORNER_COORDINATES")
            self.assertEqual(same["exactCornerCoordinates"]["shared"], 1)
            near = self.compare([pick(0, (0, 1, 0), bone)], [pick(4, (1, 0, 0), bone)], bone)
            self.assertEqual(near["relation"], "DISJOINT_OBSERVED_SUPPORT")
            if bone == "H72":
                self.assertEqual(same["sourceVertexIds"]["shared"], 0)
            else:
                self.assertIsNone(near["sourceVertexIds"])

    def test_distinct_corners_with_an_identical_resolved_point(self):
        result = self.compare([pick(0, (1, 0, 0))], [pick(5, (.5, .5, 0))])
        self.assertEqual(result["relation"], "DISJOINT_FACES_SHARED_RESOLVED_POINTS")
        self.assertEqual(result["exactResolvedPoints"]["shared"], 1)
        self.assertEqual(result["exactCornerCoordinates"]["shared"], 0)

    def test_exact_resolved_sample_at_other_unsampled_corner_in_both_directions(self):
        edge, other = pick(5, (.5, .5, 0)), pick(0)
        for a, b, hits in ((edge, other, (1, 0)), (other, edge, (0, 1))):
            r = self.compare([a], [b])
            self.assertEqual(r["relation"], "DISJOINT_FACES_SAMPLE_AT_OTHER_CORNER")
            self.assertEqual(r["exactPointsAtOtherCorners"], dict(fit=hits[0], holdout=hits[1]))
            self.assertEqual(r["exactResolvedPoints"]["shared"], 0)
            self.assertEqual(r["exactCornerCoordinates"]["shared"], 0)

    def test_partial_region_tags_and_repeated_picks_preserve_counts(self):
        result = self.compare([pick(0, region=1), pick(0)], [pick(0, region=2)])
        self.assertEqual(result["relation"], "SHARED_FACES")
        self.assertEqual(result["samples"]["fit"], 2)
        self.assertEqual(result["distinctFaceWeightTuples"]["fit"], 1)
        self.assertEqual(result["callerRegions"]["untaggedSamples"], dict(fit=1, holdout=0))
        self.assertEqual(result["callerRegions"]["observedTags"]["shared"], 0)
        self.assertFalse(result["callerRegions"]["bothGroupsFullyTagged"])
        self.assertIsNone(self.compare([pick(0)], [pick(1)])["callerRegions"]["observedTags"])

    def test_per_bone_no_cross_matching_or_empty_disjoint_claim(self):
        result = self.cli(group("fit", pick(0)), group("holdout", pick(0, bone="S132")))
        self.assertEqual(result["comparableBones"], [])
        self.assertEqual(result["bones"]["H72"]["relation"], "FIT_ONLY")
        self.assertEqual(result["bones"]["S132"]["relation"], "HOLDOUT_ONLY")
        for block in result["bones"].values():
            self.assertIsNone(block["localAxisLengthsMm"]["faceCorners"]["gap"])
        empty = self.compare([pick(0)], [pick(0)], "S132")
        self.assertEqual(empty["relation"], "NOT_OBSERVED")
        both = self.cli(group("fit", pick(0), pick(1, bone="S132")),
                        group("holdout", pick(2), pick(1, bone="S132")))
        self.assertEqual(set(both["comparableBones"]), set(rp.BONES))
        self.assertEqual(both["bones"]["H72"]["relation"], "DISJOINT_OBSERVED_SUPPORT")
        self.assertEqual(both["bones"]["S132"]["relation"], "SHARED_FACES")

    def test_explicit_roles_only_no_drafts_or_implicit_partition(self):
        a, b = group("fit", pick(0)), group("holdout", pick(2))
        for args in (self.args[:3], self.args + self.args[1:3], self.args + self.args[3:]):
            self.cli(a, b, args=args, expect=2)
        for wrong in (group("fit"), b, rp.template("1"), dict(a, reviewer="1"),
                      dict(a, schema="other"), dict(a, group="1"), b'{"group":1,"group":2}'):
            self.cli(wrong, b, expect=2)
        self.cli(a, a, expect=2)
        self.cli(a, group("holdout"), expect=2)

    def test_mixed_pin_side_mirror_index_units_and_mesh_refused(self):
        a, b = group("fit", pick(0)), group("holdout", pick(1))
        for patch in (dict(side="left"), dict(mirrorZ=0), dict(indexBase=1),
                      dict(weights="sorted"), dict(units="mm"), dict(zipSha256="0"*64),
                      dict(replaySha256="0"*64), dict(bones={})):
            changed = dict(b, source=dict(b["source"], **patch))
            self.cli(a, changed, expect=2)
        self.cli(dict(a, exporterBlob="0"*40), b, expect=2)
        wrong = deepcopy(a)
        wrong["source"]["bones"]["H72"]["indicesSha256"] = "0"*64
        self.cli(wrong, b, expect=2)

    def test_invalid_face_bone_corner_weights_or_region_refused(self):
        for bad in [pick(-1), pick(True), pick(6), pick(1.), pick(6, bone="S132"),
                    pick(0, bone="H42"), pick(0, (1, 1, 0)), pick(0, (1., -.1, .1)),
                    pick(0, (True, 0, 0)), pick(0, (.5, .5)), pick(0, region=True),
                    pick(0, region=-1), pick(0, reviewer=2), pick(0, side="left")]:
            with self.subTest(kind=str(bad)):
                self.cli(group("fit", pick(0)), group("holdout", bad), expect=2)


class SubprocessRefusals(unittest.TestCase):
    def refused(self, tool_path, archive, reason):
        out = subprocess.run([sys.executable, "-I", "-B", str(tool_path), str(archive),
                              "--fit", "unused-a", "--holdout", "unused-b"],
                             capture_output=True, text=True, timeout=20)
        self.assertEqual(out.returncode, 2)
        self.assertEqual(out.stdout, "")
        self.assertIn(reason, out.stderr)
        self.assertNotIn(str(archive), out.stderr)

    def test_wrong_archive_refused_before_group_reads(self):
        self.refused(CLI, CLI, "pinned private A/B ZIP")

    def test_pinned_exporter_and_audit_checked_before_execution(self):
        for helper in ("draft_audit.py", "review_pack.py"):
            with self.subTest(helper=helper), TemporaryDirectory() as root:
                for path in (CLI, CLI.with_name("draft_audit.py"), CLI.with_name("review_pack.py")):
                    shutil.copyfile(path, Path(root)/path.name)
                (Path(root)/helper).write_text('raise AssertionError("must not execute")\n')
                self.refused(Path(root)/CLI.name, Path(root)/"unused.zip", helper)


if __name__ == "__main__":
    unittest.main()
