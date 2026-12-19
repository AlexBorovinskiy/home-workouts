"""Synthetic observer tests. No private source or solver invocation."""
from types import SimpleNamespace
from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

import base52
from drift import trend
from exposure import kernel, fronts
from visibility51 import nearest
from separation import patch, point_face
from geometry import distance_to_surface
from switches import split, affected
from screen_cycle import peak, key_triplet
from refine_cycle import midpoint, branch
from timeline import base
from read_full import Members
from review_full import verify_logged_weights
from read_windows import clock
from produce import receipt, seal
from candidates import anchor
from events_full import stencil
from drift import rank
from plates_full import spatial
from review_plates import components


def obj(t):
    return SimpleNamespace(V=np.asarray(t, float)*.001, F=np.array([[0, 1, 2]]), cap=np.zeros(3, bool))


class Diagnostics(unittest.TestCase):
    def test_spatial_extent(self):
        a = np.zeros((8, 9, 3), np.uint8)
        b = a.copy()
        b[0, 0, 0], b[1, 1, 2], b[6, 8, 1], b[1, 2, 0] = 12, 11, 255, 10
        stats = spatial(a, b, [8, 5])
        self.assertEqual([stats[k] for k in ("rgb_over_10", "components8", "largest8")], [3, 2, 2])
        self.assertEqual(stats["nearest_pivot_px"], 1.)
        self.assertEqual(components(b.max(2) > 10), (2, 2))
        self.assertEqual(components(a.max(2) > 10), (0, 0))
        empty = spatial(a, a, [0, 0])
        self.assertIsNone(empty["nearest_pivot_px"])
        self.assertEqual(empty["largest8"], 0)

    def test_zbuffer(self):
        rng = np.random.default_rng(245)
        triangles = rng.normal(size=(80, 3, 3))
        triangles[0] = 0
        p = np.vstack([rng.normal(size=(80, 3)), triangles[1:].mean(1), [8., 9., 0.]])
        with kernel() as so:
            z, ids = fronts(so, p, triangles)
            np.testing.assert_array_equal(z, [nearest(probe, triangles) for probe in p])
            self.assertEqual(ids[-1], -1)
            with self.assertRaises(ValueError):
                fronts(so, p, triangles[:, :2])
            tri = np.array([[[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]]])
            hits, index = fronts(so, [[.1, .1, 0.], [0., 1., 0.]], np.vstack((tri, tri+[0, 0, 1.])))
            np.testing.assert_equal(index, [1, 1])
            np.testing.assert_equal(hits, [1., 1.])

    def test_distances(self):
        triangle = [[0., 0., 0.], [2., 0., 0.], [0., 2., 0.]]
        a = obj(triangle)
        cases = [
            (np.array(triangle)+[.1, .1, 1.3], 1.3),
            ([[0., 0., 0.], [0., 0., 1.], [0., 1., 1.]], 0.),
            ([[.5, .5, -1.], [.5, .5, 1.], [1., 1., 1.]], 0.),
            (triangle, 0.),
            ([[3., 0., 0.], [4., 0., 0.], [3., 1., 0.]], 1.),
            # Strictly interior skew edges achieve the minimum away from both sets of vertices.
            ([[1., -1., 1.], [1., 1., 1.], [1., 0., 2.]], 1.),
        ]
        for tri, answer in cases:
            b = obj(tri)
            for x, y in ((a, b), (b, a)):
                rec = patch(x, [0], y)
                self.assertAlmostEqual(rec["min_mm"], answer)
                self.assertEqual(bool(rec["kinds"]), answer == 0)
        c = obj([[0., 0., 0.], [2., 0., 0.], [0., -1., -1.]])
        other = obj([[1., -1., 1.], [1., 1., 1.], [1., 0., 2.]])
        self.assertAlmostEqual(patch(c, [0], other)["min_mm"], 1.)
        self.assertGreater(distance_to_surface(c.V*1000, other.V[other.F]*1000).min(), 1.)
        self.assertGreater(distance_to_surface(other.V*1000, c.V[c.F]*1000).min(), 1.)

    def test_point_triangle_batch(self):
        rng = np.random.default_rng(19)
        x = rng.normal(size=(51, 3))
        y = rng.normal(size=(51, 3, 3))
        expected = [distance_to_surface(p[None], t[None])[0] for p, t in zip(x, y)]
        np.testing.assert_allclose(np.sqrt(point_face(x, y)), expected, rtol=1e-13, atol=1e-13)

    def test_observations(self):
        a = np.array([[23, 3, .1, 1, 0], [22, 2, .1, 1, 0], [99, 1, .0008, 0, 0],
                      [24, 2, .3, 1, 0]], float)
        b = np.array([[22, 5, .105, 1, 0], [23, 3, .099, 1, 0], [99, 4, .005, 1, 0],
                      [24, 7, .3, 0, 1]], float)
        c, left, right = split(a, b)
        self.assertEqual(c, dict(common=2, lost=1, gained=1, switched=1))
        np.testing.assert_equal(left[:, 1], [2])
        np.testing.assert_equal(right[:, 1], [5])
        changing, fixed = affected(np.array([[2, 3, 4], [3, 4, 5]]), [[1, "master", 22, 0, 1, .1, .1]])
        np.testing.assert_equal(np.where(changing)[0], [2, 5])
        np.testing.assert_equal(np.where(fixed)[0], [3, 4])

    def test_nonuniform_clock(self):
        t = [0., 1., 2.25, 5.]
        y = np.array([np.full((4, 3), u*u + 2*u) for u in t])
        np.testing.assert_allclose(trend(1, 2, 0, 3, t, y), y[2]-y[1])
        y[2:, 1, 0] += .09
        deviation = y[2]-y[1]-trend(1, 2, 0, 3, t, y)
        self.assertAlmostEqual(deviation[1, 0], .09)
        self.assertEqual(key_triplet(154), ("h5", "m154", "k155"))

    def test_schedule(self):
        clock = [(2*i/154 if i <= 154 else 2.5+2*(i-154)/154, 2.5 if i == 154 else None)
                 for i in range(309)]
        items = base(clock)
        q = SimpleNamespace(poses={s.id: vars(s) for s in items}, cap=SimpleNamespace(clock=clock),
                            active_times={s.time for s in items})
        self.assertEqual(midpoint(q, 0, ("k000", "m000")), ("x000_064", None))
        self.assertEqual(midpoint(q, 154, ("h5", "m154")), ("x154_064", None))
        sid, fresh = midpoint(q, 78, ("k078", "m078"))
        self.assertEqual(fresh.id, sid)
        self.assertAlmostEqual(fresh.alpha, .25)
        for i in (91, 100, 207, 216):
            with self.assertRaises(ValueError):
                midpoint(q, i, key_triplet(i)[:2])

    def test_probe_overrides_cancelled_step(self):
        self.assertEqual(branch([402, 401, 401], [0., 1.]), (0, "reverse"))
        self.assertEqual(branch([401, 401, 402], [1., 0.]), (1, "reverse"))
        self.assertEqual(branch([401, 403, 402], [1., 0.]), (0, "fixed-id"))
        self.assertEqual(branch([None, 401, 402], [0., 1.]), (1, "fixed-id"))
        self.assertEqual(branch([None]*3, [1., 1.]), (0, "fixed-id"))

    def test_frozen_inputs(self):
        f = BytesIO()
        data = b"saved"
        doc = dict(files_sha256={"sample": sha256(data).hexdigest()})
        with ZipFile(f, "w") as z:
            z.writestr("manifest.json", json.dumps(doc))
            z.writestr("sample", data)
        raw = f.getvalue()
        digest = sha256(raw).hexdigest()
        check = Members(raw, digest)
        self.assertEqual(check.verify(), 1)
        with self.assertRaises(ValueError):
            Members(raw, "0"*64)
        check.hashes["sample"] = "0"*64
        with self.assertRaises(ValueError):
            check.verify()
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            q = SimpleNamespace(root=root, poses={"s": dict(input_sha256="source")})
            r = root/"rows"
            r.mkdir()
            (r/"s.zip").write_bytes(raw)
            (r/"s.begun").write_text("source")
            seal(r/"s.json", dict(id="s", input="source", output=digest))
            self.assertEqual(receipt(q, "s")["input"], "source")
            with self.assertRaises(ValueError):
                seal(r/"s.json", dict(id="another"))
            (r/"s.begun").write_text("other")
            with self.assertRaises(ValueError):
                receipt(q, "s")
            (r/"s.begun").write_text("source")
            (r/"s.zip").write_bytes(raw+b"extra")
            with self.assertRaises(ValueError):
                receipt(q, "s")

    def test_clock_binding(self):
        item = dict(id="k000", index=0, time=0., alpha=0., kind="key", source="python-key")
        clock(item, [(0., None)])
        for changed in (dict(time=1.), dict(id="k001"), dict(source="interpolated-pose")):
            with self.assertRaises(ValueError):
                clock({**item, **changed}, [(0., None)])

    def test_recorded_stencil(self):
        ids = np.zeros((2562, 3), int)
        ids[1:-1, 1] = np.repeat(np.arange(1, 81), 32)
        ids[1:-1, 2] = np.tile(np.arange(32), 80)
        ids[[0, -1], 2] = -1
        source = SimpleNamespace(ids=ids, cap=ids[:, 1] == 80, fixed_rim=ids[:, 1] == 80)
        fields = np.zeros((6, len(ids)))
        rng = np.random.default_rng(52)
        valid = base52.m.contact_mask(source)
        fields[0, valid] = -rng.random(int(valid.sum()))
        fields[1] = base52.m.spread(fields[0], valid)
        for i in (1, 32, 33, 2218, 2284, 2528):
            info = stencil(source, i, fields, 0.)
            self.assertEqual(info["selected"], fields[1, i])
            self.assertEqual(len(info["ids"]), 25)
        self.assertIsNone(stencil(source, 2529, fields, 0.))
        fields[1, 2218] += .02
        with self.assertRaises(ValueError):
            stencil(source, 2218, fields, 0.)

    def test_observed_weights(self):
        ids = np.zeros((2562, 3), int)
        ids[1:-1, 1] = np.repeat(np.arange(1, 81), 32)
        v = np.zeros((6, len(ids)))
        v[4, 1:-1] = 1
        v[5, 1:1+72*32] = 1
        verify_logged_weights(ids, v)
        for field, slot in ((4, 10), (5, 1+72*32), (1, 100)):
            wrong = v.copy()
            wrong[field, slot] -= .01
            with self.assertRaises(ValueError):
                verify_logged_weights(ids, wrong)

    def test_select_retained(self):
        f = np.array([[0, 1, 2], [1, 2, 3], [2, 3, 4]])
        seen = dict(reverse=[[1, "a", 10, 0, 1, .02, .04], [1, "b", 20, 1, 2, .05, .03]])
        screen = {"motion": {"a>b": {"decisions": {"k": seen}}}}
        self.assertEqual(anchor(screen, dict(id=0), ("a", "b"), "k", f), [1, "a", 10])
        self.assertIsNone(anchor(screen, dict(id=2), ("a", "b"), "k", f))
        item = dict(head="k", index=1, phase="down", half=1, pair=["a","b"], original_window=False,
                    ranks={"local": {"all": dict(id=4, value=2.)}})
        older = dict(item, index=91, original_window=True,
                     ranks={"local": {"all": dict(id=0, value=7.)}})
        self.assertEqual(rank([older, item], "local", "all", "down", "k")[0]["id"], 4)

    def test_maximum_in_mask(self):
        self.assertIsNone(peak(np.ones(2), np.array([False, False])))
        result = peak(np.array([5., 3., 3.]), np.array([False, True, True]))
        self.assertEqual(result, [3., 1])


if __name__ == "__main__":
    unittest.main()
