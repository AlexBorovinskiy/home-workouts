"""Optional slow negative control with the original emit and propose.

Entirely artificial clock and geometry. Separate unittest, never an input
mode for full_cycle.py. Run with python3 -B -m unittest -v cycle_fixture.
"""
import sys
from types import SimpleNamespace
import unittest

import numpy as np

import full_cycle as runner


class SyntheticStream(unittest.TestCase):
    def test_all_slots_with_node_and_vtk_stay_hidden_on_wrong_localization(self):
        runner.check_sources()
        v, solver = runner.implementation()
        from controls import fixture, hull
        from contacts import Bone
        from seek2 import FEMUR, PATELLA, TIBIA, FIBULA

        # The established cylinder and spinning sphere. Three distant supports
        # deliberately give zero femur intersections, unlike real R1 controls.
        recipe, frames, rows, three, ball, ids = fixture()

        def box(x):
            return Bone(hull(np.array([[x+a*.003, b*.005, c*.004] for a in (-1, 1)
                                       for b in (-1, 1) for c in (-1, 1)])), strict=True)
        bones = {PATELLA: ball, FEMUR: box(-.3), TIBIA: box(-.45), FIBULA: box(-.65)}
        labels = [rows[i]["t"] for i in (0, 285, 500, 540, 569, 570)]
        control = SimpleNamespace(FEMUR=FEMUR, PATELLA=PATELLA, MOVABLE=v.MOVABLE, BAND=v.BAND,
                                  FACE_IDS=ids, emit=v.emit, plan=v.plan, propose=v.propose,
                                  selected_rows=lambda f: v.selected_rows(f, labels), reconcile=v.reconcile)
        cycle = runner.Cycle(control, solver, recipe, frames, three, bones)
        cycle.run(runner.progress)
        code, report = runner.finish(cycle)
        self.assertEqual((code, report["disposition"]), (3, "HIDDEN"))
        self.assertTrue(report["completeCalendar"])
        self.assertEqual(report["controls"]["unmatchedSeconds"], labels[2:])
        self.assertEqual(report["coverage"]["states"]["NO_EDIT"], 1143)
        self.assertEqual(report["transitions"]["measured"], 1142)
        self.assertEqual(report["solverCalls"] + report["byteReuses"], 1143)
        self.assertLessEqual(report["largestBatch"], 65)
        self.assertFalse(report["visible"] or report["continuousGuarantee"])
        print("Synthetic only. Expected HIDDEN.", report["solverCalls"], "calls,",
              report["byteReuses"], "identical repeats.", file=sys.stderr)
