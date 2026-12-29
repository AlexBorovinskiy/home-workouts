"""Measure changes in two co-registered boolean background masks.

Run this file with Python 3, NumPy and SciPy to execute the synthetic tests.
True pixels show through the rendering. A component belongs to the exterior
when a 4-neighbour path connects it to any image edge. Counts are in pixels.
A new path can change the class of many unchanged pixels, so retain both the
number of pixels that changed visibility and the net area by class.
"""
from typing import NamedTuple
import unittest

import numpy as np
from scipy.ndimage import label


class Changes(NamedTuple):
    filled_inside: int
    opened_inside: int
    filled_exterior: int
    opened_exterior: int
    enclosed_net: int
    exterior_net: int

    @property
    def total_net(self):
        return self.enclosed_net + self.exterior_net


def enclosed(mask):
    """Return the pixels in background components isolated from all edges."""
    if mask.ndim != 2 or not mask.size or mask.dtype != np.bool_:
        raise ValueError("Expected a non-empty 2-D boolean mask")
    ids, count = label(mask)
    exterior = np.zeros(count + 1, dtype=bool)
    exterior[0] = True
    for side in (ids[0], ids[-1], ids[:, 0], ids[:, -1]):
        exterior[side] = True
    return ~exterior[ids]


def compare(before, after):
    """A positive net count indicates more background of the given class."""
    if before.shape != after.shape:
        raise ValueError("Expected masks with the same shape")
    old, new = enclosed(before), enclosed(after)
    filled = before & ~after
    opened = after & ~before
    count = np.count_nonzero
    delta = count(new) - count(old)
    return Changes(count(filled & old), count(opened & new),
                   count(filled & ~old), count(opened & ~new),
                   delta, count(opened) - count(filled) - delta)


class SyntheticChecks(unittest.TestCase):
    def setUp(self):
        self.mask = np.zeros((7, 9), dtype=bool)
        self.mask[2:5, 3:6] = True

    def test_fill(self):
        self.assertEqual(compare(self.mask, np.zeros_like(self.mask)),
                         Changes(9, 0, 0, 0, -9, 0))

    def test_open_channel(self):
        exposed = self.mask.copy()
        exposed[:2, 4] = True
        self.assertEqual(compare(self.mask, exposed), Changes(0, 0, 0, 2, -9, 11))
        self.assertEqual(compare(exposed, self.mask), Changes(0, 0, 2, 0, 9, -11))

    def test_move_same_area(self):
        shifted = np.roll(self.mask, 1, axis=1)
        self.assertEqual(compare(self.mask, shifted), Changes(3, 3, 0, 0, 0, 0))

    def test_corners(self):
        diagonal = np.eye(4, dtype=bool)
        self.assertEqual(np.count_nonzero(enclosed(diagonal)), 2)
        self.assertFalse(enclosed(np.ones((1, 7), dtype=bool)).any())

    def test_invalid_inputs(self):
        for other in (self.mask.astype(float), self.mask[:, :-1], self.mask.ravel()):
            with self.assertRaises(ValueError):
                compare(self.mask, other)
        with self.assertRaises(ValueError):
            enclosed(np.empty((0, 4), dtype=bool))

    def test_net_balance(self):
        rng = np.random.default_rng(42)
        for _ in range(50):
            a, b = rng.random((2, 24, 32)) < 0.6
            result = compare(a, b)
            self.assertEqual(result.total_net, int(b.sum()) - int(a.sum()))
            self.assertEqual(result.filled_inside + result.filled_exterior,
                             np.count_nonzero(a & ~b))
            self.assertEqual(result.opened_inside + result.opened_exterior,
                             np.count_nonzero(b & ~a))


if __name__ == "__main__":
    unittest.main()
