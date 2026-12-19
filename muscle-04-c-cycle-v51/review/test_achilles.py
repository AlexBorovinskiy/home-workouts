"""Synthetic checks for the optional seam supplement."""
import unittest

from review.achilles import measured
from test_cycle import T, CROSS, triangle


class Junction(unittest.TestCase):
    def test_full_cap_is_not_necessarily_fixed_support(self):
        stats, pairs, _ = measured(triangle(T, (True,)*3), triangle(CROSS))
        self.assertEqual((stats["lines"], stats["other_full_cap"]), (1, 1))
        self.assertFalse(pairs["fixed"] or pairs["away"])

    def test_positive_outside_and_isolated_touch(self):
        stats, pairs, _ = measured(triangle(T), triangle(CROSS))
        self.assertEqual(pairs["away"], {(0, 0)})
        self.assertEqual(stats["away_lines"], 1)
        stats, pairs, _ = measured(triangle(T), triangle([[0, 0, 0], [-1, 0, 0], [0, -1, 0]]))
        self.assertEqual(stats["away_all"], 1)
        self.assertFalse(pairs["positive"] or pairs["lines"])

    def test_shared_segment_and_area(self):
        a = triangle(T, (True, True, False))
        b = triangle([[0, 0, 0], [1, 0, 0], [0, 0, 1]], (True, True, False))
        stats, pairs, _ = measured(a, b)
        self.assertEqual(pairs["fixed"], {(0, 0)})
        self.assertEqual(stats["lines"], 1)
        stats, pairs, _ = measured(a, a)
        self.assertEqual(stats["coplanar_area"], 1)
        self.assertEqual(stats["other_touches_cap"], 1)
        self.assertFalse(pairs["lines"] or pairs["fixed"])
