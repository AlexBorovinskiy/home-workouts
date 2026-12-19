"""Synthetic checks only. No producer, scene download or actual deformation."""
from io import BytesIO
import json
from types import SimpleNamespace
import unittest
from zipfile import ZipFile

import numpy as np

from grid53 import GL, GM, Schedule, UNIT, key
from saved53 import binding_identical
from select53 import deviation, peak, corner_candidates
from effect53 import increments
from forward53 import point
from refine_cycle import branch
from time53 import triplet, chord
from read53 import Windows53, blocks, clock, checked_slot, digest
from review53 import requests, components, distance_mm
from switches import split
from archive_cycle import encode_sequence, restore


class TimeTests(unittest.TestCase):
    def test_irregular_chord(self):
        ts = np.array([0., .125, .5, 1.])
        x = np.broadcast_to(ts[:, None, None], (4, 2, 3)).copy()
        np.testing.assert_allclose(chord(x, ts), 0.)
        x[1, 0, 1] += .25
        self.assertEqual(chord(x, ts)[0, 0], .25)
        self.assertEqual(chord(x, ts).max(), .25)

    def test_fixed_id_deviation_and_tie(self):
        step = np.ones((7, 3, 3))
        self.assertEqual(peak(deviation(step)), (0, 0, 0.))
        step[3, 2, 0] -= .25
        self.assertEqual(peak(deviation(step)), (3, 2, .25))
        self.assertEqual(deviation(step)[2, 2], .125)

    def test_edge_prediction(self):
        step = np.zeros((3, 1, 3))
        step[0, 0, 0] = .4
        self.assertEqual(deviation(step).ravel().tolist(), [.4, .2, 0.])

    def test_order_and_reuse(self):
        self.assertEqual(triplet(dict(pair=["m", "b"], sibling=["a", "m"])), ["a", "m", "b"])
        sched = Schedule.__new__(Schedule)
        sched.by_tick = {76: {0: key(76), UNIT: key(77), UNIT//2: "m076"}}
        self.assertEqual(sched.half(76, [key(76), key(77)]), "m076")

    def test_branch(self):
        self.assertEqual(branch([5, 5, 8], [1., 0.]), (1, "reverse"))
        self.assertEqual(branch([5, 8, 8], [0., 1.]), (0, "reverse"))
        self.assertEqual(branch([5, 7, 8], [.1, .2]), (1, "fixed-id"))
        self.assertEqual(branch([5, None, 8], [.2, .2]), (0, "fixed-id"))

    def test_hold_exclusion(self):
        table = [[0., None] for _ in range(309)]
        table[154], table[155] = [2., 2.5], [3., None]
        p = dict(index=154, id="m154", kind="interpolated", alpha=.5, time=2.75,
                 source="interpolated-pose")
        clock(p, table)
        for t in (2.25, 2.5, 2.75000001):
            with self.assertRaisesRegex(ValueError, "clock"):
                clock(dict(p, time=t), table)

    def test_wrong_hold_id(self):
        p = dict(index=154, id="h0", kind="hold", alpha=0., time=2.5, source="python-key")
        with self.assertRaisesRegex(ValueError, "hold"):
            clock(p, None)

    def test_local_rotation(self):
        def pose(r):
            a = np.eye(4)
            a[:3, :3] = r
            return dict(body_to_world=dict(tibia=a.flatten("F").tolist()))
        w = Windows53.__new__(Windows53)
        w.poses = {"a": pose(np.eye(3)), "b": pose([[0, -1, 0], [1, 0, 0], [0, 0, 1]])}
        def surface(s, k, mode, *args):
            v = np.array([[.001, 0., 0.]]) if s == "a" else np.array([[0., .001, 0.]])
            return {"V": np.zeros_like(v) if mode == "C" else v}
        w.surface = surface
        self.assertAlmostEqual(w.step("a", "b", GL)[0], 0.)
        self.assertAlmostEqual(w.step("a", "b", GL, local=False)[0], np.sqrt(2.))


class AssignmentTests(unittest.TestCase):
    def test_exhaustive_projection(self):
        tri = np.array([[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]])
        f = np.array([[0, 1, 2]])
        self.assertAlmostEqual(distance_mm([.2,.3,1.e-6], tri, f), .001)
        self.assertAlmostEqual(distance_mm([.8,.8,0.], tri, f), 300*np.sqrt(2.))
        self.assertAlmostEqual(distance_mm([-.2,-.1,0.], tri, f), 100*np.sqrt(5.))

    def test_logged_midpoint_and_centroid_ids(self):
        tri = SimpleNamespace(V=np.array([[0., 0., 0.], [6., 0., 0.], [0., 3., 0.]]),
                              F=np.array([[0, 1, 2], [0, 2, 1]]))
        for sub, target in enumerate([[0., 1.5, 0.], [3., 1.5, 0.], [3., 0., 0.], [2., 1., 0.]]):
            xyz, recipients = point(tri, "facet", 4+sub)
            np.testing.assert_array_equal(xyz, target)
            self.assertEqual(recipients, [0, 2, 1])

    def test_shared_corner_can_win(self):
        f = np.array([[0, 1, 2], [2, 3, 4]])
        q = SimpleNamespace(source={"a": {GL: SimpleNamespace(F=f)}},
                            local={"a": {GL: np.zeros((5, 3))}, "b": {GL: np.eye(5, 3)}})
        q.local["b"][GL][2] *= 2.
        row = dict(pair=["a","b"], decisions=dict(reverse=[[1, GM, 5, 0, 1, .01, .02]]))
        item = next(corner_candidates(q, GL, row))
        self.assertTrue(item["shared"])
        self.assertEqual(item["id"], 2)

    def test_kept_vs_excluded(self):
        a = np.array([[4, 12, .1, 1, 0], [5, 21, .1, 1, 0], [6, 90, .2, 0, 1]])
        b = np.array([[6, 89, .3, 1, 0], [4, 13, .2, 1, 0]])
        out, l, r = split(a, b)
        self.assertEqual(out, dict(common=1, lost=1, gained=1, switched=1))
        self.assertEqual((l[0, 0], r[0, 0]), (4, 4))

    def test_requested_shrink_not_added_twice(self):
        s = increments(10., 0., np.log([.9, .85, .92, .94]))
        np.testing.assert_allclose(s, [-1., -.5, .7, .2])
        self.assertAlmostEqual(s.sum(), -.6)

    def test_logged_weight_perturbation(self):
        fields = np.zeros((6, 5))
        fields[0, 1:3] = np.log([.8, .9])
        step = dict(mesh=GL, master=GM, iteration=1, before_reverse=[[], []],
                    reverse=dict(inside=[[3, 0, 1., True, False]]),
                    bary=[[0, 2/3, 1/3, 0., .2]])
        row = dict(V=np.zeros((5, 3)), ids=np.array([[j, j, 0] for j in range(5)]),
                   F=np.array([[1, 2, 3]]), count=5)
        w = SimpleNamespace(surface=lambda *args: row, probes=lambda s: [step],
                            stages=lambda s, k: [(dict(iteration=1), fields)] if k == GL else [])
        self.assertEqual(requests(w, "x"), 1)
        step["bary"][0][2] += .01
        with self.assertRaisesRegex(ValueError, "logged-weights"):
            requests(w, "x")


class ReceiptTests(unittest.TestCase):
    def test_numeric_interval_keys(self):
        original = dict(grid=dict(uniform={76: ["a"], 139: ["b"]}))
        decoded = json.loads(json.dumps(original))
        self.assertTrue(binding_identical(decoded, original))
        decoded["grid"]["uniform"]["76"][0] = "different"
        self.assertFalse(binding_identical(decoded, original))

    def test_slot(self):
        ids = np.column_stack([np.arange(4), [0,1,1,1], [-1,0,1,2]])
        checked_slot(ids, 2)
        ids[2, 0] = 3
        with self.assertRaisesRegex(ValueError, "slot"):
            checked_slot(ids, 2)

    def test_negative_archive_hash(self):
        with self.assertRaisesRegex(ValueError, "zip-receipt"):
            blocks(b"not a zip", "0"*64)

    def test_negative_member_hash(self):
        buf = BytesIO()
        with ZipFile(buf, "w") as z:
            z.writestr("a", b"modified")
            z.writestr("manifest.json", json.dumps(dict(files_sha256={"a": digest(b"intended")})))
        b = buf.getvalue()
        with self.assertRaisesRegex(ValueError, "block-hash"):
            blocks(b, digest(b))

    def test_temporal_packing_preserves_negative_zero(self):
        x = np.array([1., 0., -0.], dtype="<f8")
        y = np.abs(x)
        raw, meta = encode_sequence({"a": x, "b": y, "c": x})
        self.assertEqual(meta["index"], {"a": 0, "b": 1, "c": 0})
        rebuilt = restore(raw, meta["shape"], meta["dtype"])
        self.assertEqual(rebuilt.tobytes(), np.stack([x, y]).tobytes())

    def test_raster_connectivity(self):
        flags = np.eye(4, dtype=bool)
        flags[0, 3] = True
        self.assertEqual(components(flags), (2, 4))


if __name__ == "__main__":
    unittest.main()
