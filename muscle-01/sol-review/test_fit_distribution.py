"""Run python3 -B muscle-01/sol-review/test_fit_distribution.py -v. Synthetic inputs only."""
import math
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from fit_distribution import fit_distribution, fit_metrics
from geometry import BONES, ROOT, sha
from independent import Independent, LABELS
from masks import face_hash
from review import decode_json, pack


def synthetic(rows):
    """One synthetic triangle per record. Grid units are exactly 1/1024 metre."""
    bones, tri, search, marks = {}, {}, {}, {b: [] for b in BONES}
    offsets = np.array([[0, 0, 0], [0, 1, 0], [0, 0, 1]], dtype="<f4")
    for i, bone in enumerate(BONES):
        records = [(c, r, xyz) for c, r, xyz in rows if int(c[1]) // 2 == i]
        origins = np.array([p for _, _, p in records] or [[0, 0, 0]], dtype="<f4")
        tri[bone] = (origins[:, None, :] + offsets) / 1024
        digest = sha(tri[bone].tobytes())
        bones[bone] = dict(body=bone, faceCount=len(tri[bone]), mesh_sha256=digest)
        for face, (component, role, _) in enumerate(records):
            mask = component.split(".")[0]
            part = search.setdefault(component, dict(mask=mask, bone=bone, mesh_sha256=digest, faces=[]))
            part["faces"].append(face)
            marks[bone].append(dict(
                label="fixture-%02d" % face, bone=bone, component=component, role=role,
                category=LABELS[bone][0] if role == "boundary" else None, face=face,
                mask=mask, mesh_sha256=digest, weights=[1, 0, 0], localM=tri[bone][face, 0].tolist(),
                view="posterior", uncertaintyM=None, uncertaintyMethod=None, heldOutResidualM=None))
    for part in search.values():
        part["maskSha256"] = part["componentSha256"] = face_hash(part["faces"])
    meta = dict(fixture="SYNTHETIC", side="R", units="m", bones=bones)
    return (meta, tri, search), marks


def checked(rows=(), reviewer="A"):
    source, marks = synthetic(rows)
    session = Independent(source, reviewer)
    doc = decode_json(session.default)
    doc["landmarks"] = marks
    return session.validate(doc)


def fit(points):
    return [("p0.c1", "fit", xyz) for xyz in points]


def tibia(rows):
    return fit_distribution(checked(rows))["bones"]["tibia"]["fit"]


class FitDistribution(unittest.TestCase):
    def test_same_count_different_span_and_shape(self):
        small = fit([(0, 0, 0), (4, 0, 0), (0, 1, 0)])
        large = fit([(0, 0, 0), (64, 0, 0)]) + [("p1.c1", "fit", (0, 64, 0))]
        for rows in (small, large):
            session = Independent(synthetic(rows)[0], "A")
            self.assertNotIn("tibia.fit", session.unknown(checked(rows)))
        narrow, spread = tibia(small), tibia(large)
        self.assertEqual((narrow["count"], spread["count"]), (3, 3))
        self.assertEqual(narrow["byComponent"], {"p0.c1": 3})
        self.assertEqual(spread["byComponent"], {"p0.c1": 2, "p1.c1": 1})
        # The most distant pair does not contain the first point.
        self.assertAlmostEqual(narrow["maxPairDistanceMm"], 1000 * math.sqrt(17) / 1024)
        self.assertAlmostEqual(spread["maxPairDistanceMm"], 1000 * math.sqrt(2) / 16)
        a, b = (x["normalizedSingularValues"] for x in (narrow, spread))
        self.assertGreater(a[1], 0)
        self.assertLess(a[1], b[1])
        np.testing.assert_allclose(b, [1, 1 / math.sqrt(3), 0])

    def test_empty_single_pair_and_line(self):
        for rows in ([], fit([(1, 2, 3)])):
            metrics = tibia(rows)
            self.assertEqual(metrics["count"], len(rows))
            self.assertIsNone(metrics["maxPairDistanceMm"])
            self.assertIsNone(metrics["normalizedSingularValues"])
        line = [(i, 2*i, 0) for i in range(4)]
        for n in (2, 3, 4):
            metrics = tibia(fit(line[:n]))
            self.assertAlmostEqual(metrics["maxPairDistanceMm"], (n-1) * math.sqrt(5) * 1000 / 1024)
            np.testing.assert_allclose(metrics["normalizedSingularValues"], [1, 0, 0], atol=1e-14)
        # Repeated controls cannot pass Independent.validate. Exercise only the arithmetic guard.
        self.assertEqual(fit_metrics([[1, 2, 3]] * 3),
                         dict(maxPairDistanceMm=0., normalizedSingularValues=None))

    def test_translation_rotation_order_and_scale(self):
        half = np.diag([20, 10, 5])
        points = np.vstack([half, -half])
        rotation = np.array([[3, -4, 0], [4, 3, 0], [0, 0, 5]]) / 5
        for scale, moved in [(1, points), (1, points + [50, -70, 30]),
                             (1, points[::-1] @ rotation.T), (8, 8 * points @ rotation.T + [50, -70, 30])]:
            metrics = tibia(fit(moved))
            self.assertAlmostEqual(metrics["maxPairDistanceMm"], 40 * scale * 1000 / 1024)
            np.testing.assert_allclose(metrics["normalizedSingularValues"], [1, .5, .25])

    def test_separate_roles_bones_and_reviewers(self):
        original = fit([(1, 0, 0), (2, 0, 0)])
        extra = [("p1.c1", "heldOut", (0, 100, 0)), ("p0.c1", "boundary", (100, 100, 0)),
                 ("p2.c1", "heldOut", (1, 0, 0)), ("p3.c1", "heldOut", (2, 0, 0)),
                 ("p4.c1", "fit", (0, 0, 1))]
        b = fit_distribution(checked(original + extra, "B"))
        self.assertEqual((b["reviewer"], b["status"]), ("B", "UNKNOWN"))
        self.assertEqual(b["bones"]["tibia"]["fit"], tibia(original))
        self.assertEqual(b["bones"]["tibia"]["heldOut"], dict(count=1, byComponent={"p1.c1": 1}))
        self.assertEqual(b["bones"]["fibula"]["heldOut"],
                         dict(count=2, byComponent={"p2.c1": 1, "p3.c1": 1}))
        self.assertEqual(b["bones"]["fibula"]["fit"]["count"], 0)
        self.assertEqual(b["bones"]["calcaneus"]["fit"]["count"], 1)
        self.assertEqual(fit_distribution(checked())["bones"]["calcaneus"]["fit"]["count"], 0)

    def test_near_and_far_same_fit_and_components(self):
        # Move only one held-out control on its own synthetic triangle.
        rows = fit([(0, 0, 0), (0, 32, 0), (32, 0, 0)]) + [("p0.c1", "heldOut", (0, 0, 0))]
        source, marks = synthetic(rows)
        session = Independent(source, "A")
        doc = decode_json(session.default)
        doc["landmarks"] = marks
        prior = []
        for fraction in (1/64, 1):
            marks["tibia"][3].update(weights=[1-fraction, 0, fraction], localM=[0, 0, fraction / 1024])
            raw = session.validate(doc)
            report = fit_distribution(raw)
            self.assertEqual(report.pop("draftSha256"), sha(raw))
            self.assertEqual(report["bones"]["tibia"].pop("heldOutNearestFit"), [
                dict(heldOutIndex=3, nearestFitIndex=0, distanceMm=fraction * 1000 / 1024)])
            prior.append(report)
        self.assertEqual(prior[0], prior[1])

    def test_nearest_fit_uses_whole_bone_and_original_indices(self):
        # The boundary and another bone's fit coincide with the first held-out point.
        rows = [("p0.c1", "boundary", (3, 4, 12)), ("p0.c1", "fit", (100, 0, 0)),
                ("p0.c1", "heldOut", (3, 4, 12)), ("p1.c1", "fit", (0, 0, 0)),
                ("p0.c1", "heldOut", (98, 0, 0)), ("p1.c1", "heldOut", (50, 0, 0)),
                ("p2.c1", "fit", (3, 4, 12))]
        source, marks = synthetic(rows)
        # The validator sorts by name. Input landmark indices now differ from face IDs.
        marks["tibia"][4]["label"] = "a-first"
        session = Independent(source, "B")
        doc = decode_json(session.default)
        doc["landmarks"] = marks
        bones = fit_distribution(session.validate(doc))["bones"]
        self.assertEqual(bones["tibia"]["heldOutNearestFit"], [
            dict(heldOutIndex=0, nearestFitIndex=2, distanceMm=2 * 1000 / 1024),
            dict(heldOutIndex=3, nearestFitIndex=4, distanceMm=13 * 1000 / 1024),
            dict(heldOutIndex=5, nearestFitIndex=2, distanceMm=50 * 1000 / 1024)])
        self.assertEqual(bones["fibula"]["heldOutNearestFit"], [])

    def test_missing_fit_and_empty_roles(self):
        rows = [("p0.c1", "heldOut", (1, 0, 0)), ("p1.c1", "heldOut", (2, 0, 0)),
                ("p2.c1", "fit", (1, 0, 0))]
        bones = fit_distribution(checked(rows))["bones"]
        self.assertEqual(bones["tibia"]["heldOutNearestFit"], [
            dict(heldOutIndex=i, nearestFitIndex=None, distanceMm=None) for i in (0, 1)])
        self.assertEqual(bones["fibula"]["heldOutNearestFit"], [])
        self.assertEqual(bones["calcaneus"]["heldOutNearestFit"], [])

    def test_local_process_read_only_and_single_input(self):
        def run(*args):
            return subprocess.run([sys.executable, "-B", ROOT / "fit_distribution.py", *args],
                                  capture_output=True)

        raw = checked(fit([(1, 0, 0), (3, 1, 0), (4, 0, 0)]) + [("p1.c1", "heldOut", (1, 0, 1))])
        with TemporaryDirectory() as directory:
            path = Path(directory) / "draft"
            path.write_bytes(raw)
            result = run("--validated", path)
            self.assertEqual((result.returncode, result.stderr), (0, b""))
            self.assertEqual(result.stdout, pack(fit_distribution(raw)))
            self.assertEqual(path.read_bytes(), raw)
            self.assertEqual(list(path.parent.iterdir()), [path])
            report = decode_json(result.stdout)
            self.assertEqual((report["draftSha256"], report["reviewer"], report["status"]),
                             (sha(raw), "A", "UNKNOWN"))
            self.assertEqual(report["bones"]["tibia"]["heldOutNearestFit"], [
                dict(heldOutIndex=3, nearestFitIndex=0, distanceMm=1000 / 1024)])
            for private in (b"fixture-", b"localM", b"heldOutResidualM", b"weights"):
                self.assertNotIn(private, result.stdout)
            other = path.with_name("other")
            other.write_bytes(checked(reviewer="B"))
            doubled = run("--validated", path, "--validated", other)
            self.assertEqual((doubled.returncode, doubled.stdout), (2, b""))
            unrelated = decode_json(raw)
            unrelated["meta"]["units"] = "mm"
            other.write_bytes(pack(unrelated))
            wrong_units = run("--validated", other)
            self.assertEqual((wrong_units.returncode, wrong_units.stdout), (1, b""))


if __name__ == "__main__":
    unittest.main()
