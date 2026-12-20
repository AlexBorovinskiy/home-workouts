"""Small non-donor regression tests. No simulated archive is accepted by the builder."""
import base64
from pathlib import Path
import tempfile
import unittest

import numpy as np

import seek2 as s


def rows():
    rows = []
    for k in range(571):
        q = min(k, 570-k)
        # Exact binary times on either side, with a larger last step.
        t = 2 if q == 285 else q / 256
        row = dict(t=t if k <= 285 else 4.5-t, pelvisDropMm=q, kneeFlexDeg=q*.4,
                   phase="descent" if k <= 285 else "ascent", matrices=[q])
        if k == 285:
            row["holdUntil"] = 2.5
        rows.append(row)
    return rows


class SourceGuards(unittest.TestCase):
    def test_sacrum_raw_and_standing_transport(self):
        from check_input import pelvic_motion
        poses=np.broadcast_to(np.eye(4),(5,129,4,4)).copy()
        for i,k in enumerate([0,1,2,1,0]):
            c,r=np.cos(.35*k),np.sin(.35*k)
            poses[i,107]=[[c,-r,0,.03*k],[r,c,0,-.18*k],[0,0,1,0],[0,0,0,1]]
        poses[:,127]=poses[:,107]
        offset=np.eye(4)
        offset[:3,3]=[.03,-.05,-.09]
        poses[:,128]=poses[:,107]@offset
        before=poses.copy()
        equal,different,unused=pelvic_motion(poses)["pairs"]
        self.assertEqual(equal["equalMatrixKeys"],5)
        self.assertTrue(np.array_equal(before,poses))
        self.assertEqual(different["equalMatrixKeys"],0)
        self.assertEqual(different["sameMotionFromStandingKeys"],5)
        self.assertIsNone(different["firstDifferentMotionKey"])
        poses[2,107,0,3]+=.02
        a,b,c=pelvic_motion(poses)["pairs"]
        self.assertEqual((a["firstDifferentMotionKey"],b["firstDifferentMotionKey"]),(2,2))
        self.assertEqual(a["sameMotionFromStandingKeys"],4)
        self.assertEqual(c["sameMotionFromStandingKeys"],5)

    def test_separate_support_labels(self):
        from check_input import find_labels
        meshes = [{"id":x,"geometry":"example"} for x in
                  ["pelvis","patella-r","sacrum","iliotibial_tract","thoraco-lumbar fascia"]]
        found=find_labels(meshes)
        for k, expected in (("pelvis",[0]),("sacrum",[2]),("thoracolumbar_fascia",[4]),
                            ("iliotibial_tract",[3]),("coccyx",[]),("ilium",[]),
                            ("patellar_ligament",[]),("sacrotuberous_ligament",[])):
            self.assertEqual(found[k]["slots"],expected)

    def test_exact_input(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d)/"seek2.zip"
            f.write_bytes(b"PK")
            with self.assertRaisesRegex(ValueError, "size"):
                s.source_bytes(f)
            with f.open("ab") as out:
                out.truncate(s.SOURCE_BYTES)
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                s.source_bytes(f)

    def test_clock(self):
        self.assertEqual(len(s.clock(rows())), 571)
        for k, key, wrong in ((285, "holdUntil", 2.45), (286, "t", 2.490),
                              (570, "t", 4.6), (387, "phase", "descent"),
                              (411, "kneeFlexDeg", 0), (412, "matrices", [0]),
                              (220, "t", .1), (156, "pelvisDropMm", 130)):
            with self.subTest(k=k, key=key), self.assertRaises(ValueError):
                fs = rows()
                fs[k][key] = wrong
                s.clock(fs)
        with self.assertRaises(ValueError):
            s.clock(rows()[:309])

    def test_sampling_matches_clock(self):
        plan = s.sample_plan(rows())
        self.assertEqual([x[2] for x in plan if x[1]], list(range(571)))
        self.assertEqual([x[0] for x in plan if 2 <= x[0] <= 2.5],
                         [2, 2.001, 2.25, 2.499, 2.5])
        self.assertTrue(all(k == 285 and knee == 114 for t, _, k, knee in plan if 2 <= t <= 2.5))
        self.assertTrue(all(a[0] < b[0] for a, b in zip(plan, plan[1:])))
        self.assertEqual((plan[0][0], plan[-1][0]), (0, 4.5))

    def test_source_geometry_order(self):
        a = b'window.CT_REPLAY.geometry.push({"id": "a"}, {"id":"b"});'
        b = b'CT_REPLAY.geometry.push(\n {"id":"c"});'
        self.assertEqual([x["id"] for x in s.pieces(a+b)], list("abc"))
        with self.assertRaises(ValueError):
            list(s.pieces(b'window.CT_REPLAY.geometry.push({} foo);'))

    def test_geometry_guard(self):
        raw = np.eye(3, dtype="<f4").tobytes()
        data = {"positionsF32LE": base64.b64encode(raw).decode(), "positionCount": 3}
        f, digest = s.surface(data)
        self.assertEqual(digest, s.sha(raw))
        self.assertTrue(np.array_equal(f[0], np.eye(3)))
        for bad in (dict(data, indicesLE="abc"), dict(data, positionCount=1),
                    dict(data, positionsF32LE=base64.b64encode(np.full(9, np.nan, "<f4")).decode())):
            with self.assertRaises(ValueError):
                s.surface(bad)

    def test_wrong_parent(self):
        poses = np.broadcast_to(np.eye(4), (5, 21, 4, 4)).copy()
        poses[1:4, s.PATELLA, 0, 3] = [.03, .10, .03]
        poses[1:4, s.TIBIA, 0, 3] = [.01, .06, .01]
        self.assertEqual(s.parent_control(poses, np.eye(3)),
                         {"femur": [100.]*3, "tibia": [40.]*3})
        poses[:, s.PATELLA] = poses[:, s.FEMUR]
        with self.assertRaises(ValueError):
            s.parent_control(poses, np.eye(3))

    def test_columns(self):
        t = np.eye(4)
        t[:3, 3] = [1, 2, 3]
        t[:3, :3] = [[0, -1, 0], [1, 0, 0], [0, 0, 1]]
        self.assertTrue(np.array_equal(s.xform(t, np.eye(3)), [[1, 3, 3], [0, 2, 3], [1, 2, 4]]))


if __name__ == "__main__":
    unittest.main()
