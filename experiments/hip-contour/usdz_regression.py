"""Public synthetic checks for fixed-size USDA vector edits and sample equality.

Run with Python 3.10+ and usd-core. No project assets are opened. This handles
flat vector rows emitted by an exporter, not general USDA syntax. For a real
stage always reopen the final package with OpenUSD and compare skinned points.
"""
from itertools import product
import math
import re
import unittest

from pxr import Sdf, Usd

_NUMBER = r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?"
_VECTOR = re.compile(r"\(\s*(" + _NUMBER + r")\s*,\s*(" + _NUMBER + r")\s*,\s*(" + _NUMBER + r")\s*\)")


def vectors(text, expected):
    """Extract whole tuples, including the final closing parenthesis."""
    rows = []
    pos = 0
    for item in _VECTOR.finditer(text):
        separator = text[pos:item.start()].strip()
        if separator != ("," if rows else ""):
            raise ValueError("unexpected separator or incomplete tuple")
        if not all(math.isfinite(float(x)) for x in item.groups()):
            raise ValueError("nonfinite coordinate")
        rows.append(item.group())
        pos = item.end()
    if text[pos:].strip() or len(rows) != expected:
        raise ValueError("wrong number of complete vectors")
    return rows


def replace_groups(row, edits, size):
    """Accept sorted, disjoint (start, count, replacement) ranges."""
    items = vectors(row, size)
    cursor = 0
    for start, count, group in edits:
        stop = start + count
        if not cursor <= start < stop <= size:
            raise ValueError("overlapping or out-of-range edit")
        items[start:stop] = vectors(group, count)
        cursor = stop
    return ", ".join(items)


def load_points(rows):
    samples = ",\n".join(f"        {i}: [{row}]" for i, row in rows)
    text = ('#usda 1.0\n\ndef Xform "Probe" {\n'
            '    custom float3[] samples.timeSamples = {\n'
            + samples + '\n    }\n}\n')
    layer = Sdf.Layer.CreateAnonymous("synthetic.usda")
    if not layer.ImportFromString(text):
        raise ValueError("USDA rejected")
    return Usd.Stage.Open(layer)


def compare(a, b):
    """Require the same authored clock before comparing keys and midpoints."""
    left, right = [s.GetAttributeAtPath("/Probe.samples") for s in (a, b)]
    times = left.GetTimeSamples()
    if not times or times != right.GetTimeSamples():
        raise ValueError("different authored samples")
    for t in times + [(x + y) / 2 for x, y in zip(times, times[1:])]:
        if left.Get(t) != right.Get(t):
            raise ValueError(f"value mismatch at {t}")


class ExportRegression(unittest.TestCase):
    def test_every_contiguous_range(self):
        for size in (1, 2, 5, 9):
            old = [f"({i},0,0)" for i in range(size)]
            for start, stop in product(range(size), range(1, size+1)):
                if stop <= start:
                    continue
                new = ["(2.5e-2, -3, 4.)"] * (stop - start)
                result = replace_groups(",".join(old),
                                        [(start, stop-start, ", ".join(new))], size)
                self.assertEqual(vectors(result, size), old[:start] + new + old[stop:])

    def test_multiple_and_terminal(self):
        old = "(0,0,0), (1,2,3), (0,0,0), (0,0,0)"
        actual = replace_groups(old, [(0, 1, "(1,0,0)"), (2, 2, "(2,0,0),(3,0,0)")], 4)
        expected = "(1,0,0),(1,2,3),(2,0,0),(3,0,0)"
        compare(load_points([(0, old), (2, actual)]), load_points([(0, old), (2, expected)]))

    def test_malformed(self):
        one = "(0,1,2)"
        for bad in [one[:-1], "(0,1)", "(0,1,2,3)", "(0,1,2))", "0,1,2",
                    "((0,1,2))", one+",", "(0,nan,0)", "(0,1e9999,0)"]:
            with self.assertRaises(ValueError):
                replace_groups(one, [(0, 1, bad)], 1)
        for edits in [[(0, 1, one), (0, 1, one)], [(-1, 1, one)], [(0, 2, one)]]:
            with self.assertRaises(ValueError):
                replace_groups(one, edits, 1)

    def test_key_omission_and_interior_excursion(self):
        endpoints = [(0, "(0,0,0)"), (2, "(2,0,0)")]
        dense = load_points([endpoints[0], (1, "(1,0,0)"), endpoints[1]])
        bumped = load_points([endpoints[0], (1, "(1,1,0)"), endpoints[1]])
        with self.assertRaisesRegex(ValueError, "authored"):
            compare(dense, load_points(endpoints))
        with self.assertRaisesRegex(ValueError, "mismatch"):
            compare(dense, bumped)


if __name__ == "__main__":
    unittest.main()
