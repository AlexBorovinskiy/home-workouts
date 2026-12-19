"""Synthetic controls for the archive and measurements. No C inputs or solver calls."""
import unittest
from types import SimpleNamespace

import numpy as np

from grid52 import Edge, Schedule, TARGETS, UNIT
from inputs52 import GM, GL, ci
from motion52 import changes, precision, signed_increments, summarize
from attribution52 import projection
from regions52 import components
from read_windows import Windows, clock
from archive_cycle import encode_sequence
from read_cycle import restore
from views52 import descriptor


def pose(rotation, offset):
    matrix = np.eye(4)
    matrix[:3, :3] = rotation
    matrix[:3, 3] = offset
    return dict(body_to_world={"tibia": matrix.ravel(order="F").tolist()})


class Controls(unittest.TestCase):
    def test_rotate_each_endpoint(self):
        p = pose(np.eye(3), [0, 0, 0])
        r = pose([[0, -1, 0], [1, 0, 0], [0, 0, 1]], [1, 2, 3])
        xa, xb = np.array([[2., 0., 0.]]), np.array([[1., 4., 3.]])
        a, b = xa+np.array([[.25, 0., 0.]]), xb+np.array([[0., .25, 0.]])
        d, raw, final = changes(p, r, a, b, xa, xb, True)
        self.assertEqual([d[0], raw[0], final[0]], [0., 0., 0.])
        self.assertAlmostEqual(changes(p, r, a, b, xa, xb)[0][0], np.sqrt(2)*250)

    def test_maximum_not_between_maxima(self):
        p = pose(np.eye(3), [0, 0, 0])
        a = np.asarray([[0., 0., 0.], [1., 0., 0.], [.5, 0., 0.]])
        b = a[[1, 0, 2]]
        zero = np.zeros_like(a)
        values = changes(p, p, a, b, zero, zero)
        self.assertEqual(np.linalg.norm(a, axis=1).max(), np.linalg.norm(b, axis=1).max())
        x = summarize(values, np.array([False, True, True]), 2)
        self.assertEqual((x["id"], x["peak"], x["stable_id"], x["stable_peak"], x["target"]),
                         (0, 1000., 1, 1000., 0.))

    def test_input_and_output_rounding(self):
        p = pose(np.eye(3), [0, 0, 0])
        src = np.ones((1, 3), dtype="<f4")
        ref = SimpleNamespace(V=src)
        v = src.astype(float)
        w = v.copy()
        w[0, 1] += 2.**-26
        q = SimpleNamespace(poses={"a": p, "b": p}, source={s: {GM: ref} for s in "ab"},
                            states={s: {"F64": {GM: SimpleNamespace(V=x)}, "F32": {GM: ref}}
                                    for s, x in [("a", v), ("b", w)]})
        result = precision(q, "a", "b", GM, 0)
        self.assertEqual(result["unchanged_components"], 3)
        self.assertEqual(result["max_input_spacing_mm"], 2.**-23*1000)
        self.assertEqual(result["rounded_step_error_mm"], 2.**-26*1000)

    def test_pass_stages(self):
        r = np.array([4., 6.])
        last = np.log(np.array([.5, 1.]))
        fields = np.log(np.array([[1., 1.], [.25, .5], [.5, 1.5], [1., 1.]]))
        signed = signed_increments(r, last, fields)
        np.testing.assert_allclose(signed, [[-1., -3.], [1., 6.], [2., -3.]])
        self.assertGreater(np.abs(signed[0]+signed[2]-signed.sum(0)).max(), 1.)

    def test_stored_face_projection(self):
        tri = np.array([[0., 0., 0.], [2., 0., 0.], [0., 2., 0.]])
        examples = [([.5, .5, -3], [.5, .5, 0]), ([3, 3, 1], [1, 1, 0]), ([-1, -1, 1], [0, 0, 0])]
        for point, expected in examples:
            np.testing.assert_allclose(projection(np.asarray(point), tri), expected)

    def test_edge_not_vertex(self):
        faces = np.asarray([[1, 2, 3], [2, 1, 4], [4, 5, 6], [1, 4, 5]])
        self.assertEqual(components(faces, [True, True, True, False]), [[0, 1], [2]])
        self.assertEqual(components(faces, [True]*4), [[0, 1, 2, 3]])

    def test_grid(self):
        q = Schedule.__new__(Schedule)
        q.points, q.paths, q.by_tick = {}, {}, {91: {0: "left", UNIT: "right"}}
        q.clock = [[i, 0] for i in range(309)]
        q.tracks = {"pair_91": [Edge(91, 0, UNIT)]}
        self.assertEqual(len(q.refine(0, lambda *args: 1.)), 1)
        q.refine(1, lambda head, a, b: int((b == "right") and head == GM))
        gm, gl = [q.paths["pair_91_"+k][-1] for k in (GM, GL)]
        self.assertEqual(gm["pair"], gl["sibling"])
        self.assertEqual(gl["pair"][0], "left")
        self.assertEqual(gm["pair"][1], "right")
        with self.assertRaises(ValueError):
            Edge(91, 0, 1).halves()

    def test_clock(self):
        times = [[i, 0] for i in range(309)]
        p = dict(id="q", index=91, time=91.25, kind="interpolated", alpha=.25, source="interpolated-pose")
        clock(p, times)
        with self.assertRaisesRegex(ValueError, "clock"):
            clock(dict(p, time=91.125), times)
        with self.assertRaisesRegex(ValueError, "key"):
            clock(dict(p, id="k092", time=91, kind="key", alpha=0, source="python-key"), times)

    def test_hash(self):
        with self.assertRaisesRegex(ValueError, "external-receipt"):
            Windows(b"wrong", "0"*64)

    def test_bytes(self):
        values = {"a": np.array([0.0, -0.0]), "b": np.array([-0.0, 0.0]), "c": np.array([0., -0.])}
        lanes, spec = encode_sequence(values)
        self.assertEqual(spec["index"], {"a": 0, "b": 1, "c": 0})
        result = restore(lanes, spec["shape"], spec["dtype"])
        self.assertTrue(ci.identical(values["a"], result[0]))
        self.assertFalse(ci.identical(values["a"], result[1]))

    def test_raster(self):
        x = np.zeros((3, 3, 3), dtype=np.uint8)
        y = x.copy()
        y[0, 2, 1], y[1, 1, 2] = 11, 10
        self.assertEqual(descriptor(x, y)["rgb_over_10"], 1)
        self.assertEqual(descriptor(y, x)["any"], 2)
        self.assertEqual(descriptor(x, x)["max_abs"], 0)

    def test_target_distinct(self):
        self.assertNotEqual(TARGETS[GM][0], TARGETS[GL][0])
        self.assertTrue(all(1+(ring-1)*32+slot == v for v, ring, slot in TARGETS.values()))


if __name__ == "__main__":
    unittest.main()
