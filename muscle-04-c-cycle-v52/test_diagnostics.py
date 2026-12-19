"""Synthetic observer tests. No private source or solver invocation."""
from types import SimpleNamespace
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


def obj(t):
    return SimpleNamespace(V=np.asarray(t, float)*.001, F=np.array([[0, 1, 2]]), cap=np.zeros(3, bool))


class Diagnostics(unittest.TestCase):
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

    def test_maximum_in_mask(self):
        self.assertIsNone(peak(np.ones(2), np.array([False, False])))
        result = peak(np.array([5., 3., 3.]), np.array([False, True, True]))
        self.assertEqual(result, [3., 1])


if __name__ == "__main__":
    unittest.main()
