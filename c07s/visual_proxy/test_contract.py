"""Exact fixture oracles only. No donor or acceptance thresholds."""
from dataclasses import replace
from math import sqrt
import unittest

from fixture import PHASES, SPACE, VIEWS, fixture
from measure import Incompatible, compare, project, summary, world


class ContractTest(unittest.TestCase):
    def setUp(self):
        self.base = fixture()

    def rejected(self, candidate, reason):
        with self.assertRaisesRegex(Incompatible, reason):
            next(compare(self.base, candidate))

    def test_unchanged_all_poses(self):
        rows = list(compare(self.base, fixture()))
        self.assertEqual([(r['t'], r['view']) for r in rows],
                         [(t, v.name) for t, _ in PHASES for v in VIEWS])
        self.assertEqual(len(rows), 21)
        for r in rows:
            self.assertEqual((r['iou'], r['lostPx'], r['addedPx']), (1, 0, 0))
            for zone in r['regions'].values():
                self.assertEqual((zone['worldMm'], zone['projectedPx'], zone['retained']), (0, 0, 1))
        poses = [frame for _, frame in self.base.frames]
        self.assertTrue(all(len(frame) == 160 for frame in poses))
        self.assertNotEqual(poses[0], poses[2])
        self.assertEqual(poses[2], poses[3])
        self.assertEqual(poses[3], poses[4])
        self.assertEqual(poses[-1], poses[0])

    def test_known_origin_axes_and_area(self):
        xyz = world(self.base.frames[0][1][15], (3, 0, 1))
        self.assertEqual(xyz, (63, 36, 1))
        self.assertEqual(project(VIEWS[0], xyz), (286, 40))
        self.assertEqual(project(VIEWS[2], xyz), (158, 40))
        first = next(compare(self.base, fixture()))
        self.assertEqual(first['referencePx'], 159*12*12 + 2*2)

    def test_hidden_pin_shift(self):
        rows = list(compare(self.base, fixture('hidden_shift')))
        for r in rows:
            self.assertEqual(r['iou'], 1)
            pin = r['regions']['pin']
            self.assertEqual(pin['worldMm'], 2)
            expected = {'front': 0, 'oblique': 2*sqrt(2), 'side': 4}
            self.assertAlmostEqual(pin['projectedPx'], expected[r['view']])
        side = rows[2]['regions']['pin']
        self.assertEqual((side['referencePx'], side['lostPx'], side['addedPx']), (16, 16, 8))

    def test_tab_removed_with_landmarks_unchanged(self):
        alt = fixture('lost_tab')
        rows = list(compare(self.base, alt))
        result = summary(rows)
        self.assertAlmostEqual(result['minIoU'], 22896/22900)
        self.assertEqual(result['maxLostPx'], 4)
        self.assertEqual(result['maxAddedPx'], 0)
        self.assertEqual(result['rim']['minRetained'], 14/18)
        self.assertEqual(result['rim']['maxWorldMm'], 0)
        self.assertEqual(result['pin']['minRetained'], 1)
        # Reversing the input must report the added pixels as well.
        reversed_row = next(compare(alt, self.base))
        self.assertEqual(reversed_row['addedPx'], 4)
        self.assertEqual(reversed_row['regions']['rim']['addedPx'], 4)

    def test_axes_declared_or_silently_swapped(self):
        swapped = fixture('swapped_axes')
        self.rejected(swapped, 'coordinate convention')
        self.rejected(replace(self.base, space=('m', *SPACE[1:])), 'coordinate convention')
        wrong_label = replace(swapped, space=SPACE)
        first = next(compare(self.base, wrong_label))
        self.assertLess(first['iou'], 1)
        self.assertAlmostEqual(first['regions']['pin']['worldMm'], sqrt(2))

    def test_camera_scale_and_cropping(self):
        for field in ({'right_xz': (0, 1)}, {'scale': 1}, {'size': (321, 224)}):
            view = replace(VIEWS[0], **field)
            self.rejected(replace(self.base, views=(view, *VIEWS[1:])), 'camera')
        group = self.base.slots[-1][1]
        far = tuple(tuple((x+500, y, z) for x, y, z in body) for body in group)
        self.rejected(replace(self.base, slots=(*self.base.slots[:-1], (159, far))), 'viewport')

    def test_bindings_and_hidden_transform(self):
        slots = self.base.slots
        self.rejected(replace(self.base, slots=slots[:-1]), 'slot identity')
        self.rejected(replace(self.base, slots=(slots[1], slots[0], *slots[2:])), 'slot identity')
        frames = self.base.frames
        t, matrices = frames[3]
        for new_t, new_m, reason in [(t+.01, matrices, 'frame times'),
                                      (t, matrices[:-1], 'transform coverage'),
                                      (t, (*matrices[:-1], matrices[1]), 'different transforms')]:
            changed = (*frames[:3], (new_t, new_m), *frames[4:])
            self.rejected(replace(self.base, frames=changed), reason)


if __name__ == '__main__':
    unittest.main()
