"""Targeted VI controls only. No private inputs and no distal collision audit."""
from __future__ import annotations

from contextlib import redirect_stdout
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from inset import (BAND, END, FOCUS, LIMIT, MOVABLE, ROOT, SIDES, START, band_faces,
                   contour, inward, offsets, peers, propose, trial)
from contacts import Bone, GuardError
from controls import fixture, hull, transform
from inputs import emit
from seek2 import FEMUR, PATELLA, TIBIA, FIBULA, xform
from verify import check, main, reconcile, selected_rows, sources


def shell():
    # Actual section.js loft on analytic, arched sections. A displaced tail
    # after ring 45 acts as a byte sentinel, not as a patella fixture.
    js = r"""
    const g = require('./section.js').loft(67,24,1);
    g.update(Array.from({length:67},(_,i)=>[
      [Math.max(0,i-45)*.0003, (35-i)*.004, 0],
      [0,0,-.010], [.005,0,0], .40, 0
    ]));
    console.log(JSON.stringify([Array.from(g.positions),g.index]));
    """
    p, f = json.loads(subprocess.check_output(["node", "-e", js], cwd=ROOT))
    return np.array(p, np.float32).reshape(-1, 3), np.array(f).reshape(-1, 3)


def solid(x=-.0015, y=0., dy=.008, dz=.011):
    return hull(np.array([[u, y+v, w] for u in (-.040, x)
                          for v in (-dy, dy) for w in (-dz, dz)]))


def shift(p, z):
    return p+np.array([0., 0., z], np.float32)


class Band(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.vi, cls.faces = shell()
        cls.band = band_faces(cls.faces)
        cls.far = Bone(solid()-.2, strict=True)

    def setUp(self):
        self.layers = dict(VI=self.vi.copy(), VM=shift(self.vi, -.030), VL=shift(self.vi, .030))
        self.poses = np.repeat(np.eye(4)[None], 160, axis=0)
        self.frame = np.eye(4)
        self.bones = {FEMUR: Bone(solid(), strict=True), PATELLA: self.far,
                      TIBIA: self.far, FIBULA: self.far}

    def result(self):
        return propose(self.layers, self.faces, self.bones, self.poses, self.frame)

    def hidden(self, reason):
        r = self.result()
        self.assertIsNone(r.pending)
        self.assertFalse(r.summary["visible"])
        self.assertEqual(r.summary["disposition"], "HIDDEN")
        self.assertIn(reason, r.summary["reason"])

    def test_local_contact_and_byte_scope(self):
        raw = {k: p.tobytes() for k, p in self.layers.items()}
        out = self.result()
        s = out.summary
        self.assertEqual(s["disposition"], "PENDING_REVIEW", s)
        self.assertFalse(s["visible"])
        self.assertGreater(s["before"]["pairs"], 0)
        self.assertAlmostEqual(s["before"]["peakMm"], 3.5, places=5)
        self.assertEqual(s["after"]["pairs"], 0)
        self.assertEqual(s["after"]["inside"], 0)
        self.assertLessEqual(s["amount"], LIMIT)
        self.assertGreater(s["contour"]["minThicknessRatio"], .49)
        self.assertGreater(s["contour"]["minSpanRatio"], .74)
        self.assertEqual(s["contour"]["remoteSelfPairs"], 0)
        self.assertEqual(len(self.band), 864)
        self.assertEqual(s["peers"]["VM"]["newPairs"]+s["peers"]["VL"]["newPairs"], 0)
        self.assertEqual(raw, {k: p.tobytes() for k, p in self.layers.items()})
        p = out.pending
        self.assertFalse(p.flags.writeable)
        self.assertEqual(p[:MOVABLE.start].tobytes(), self.vi[:MOVABLE.start].tobytes())
        self.assertEqual(p[MOVABLE.stop:].tobytes(), self.vi[MOVABLE.stop:].tobytes())
        self.assertFalse(np.array_equal(p[FOCUS*SIDES+16], self.vi[FOCUS*SIDES+16]))

    def test_no_touch_no_edit(self):
        self.bones[FEMUR] = self.far
        r = self.result()
        self.assertEqual(r.summary["disposition"], "NO_EDIT", r.summary)
        self.assertEqual(self.vi.tobytes(), r.pending.tobytes())

    def test_independent_bone_and_shaft_frames(self):
        ref = self.result()
        self.frame = transform(-.51, [.13, -.61, .22])
        self.poses[FEMUR] = transform(.74, [.11, .23, .17])
        m = np.linalg.solve(self.poses[FEMUR], self.frame)
        self.bones[FEMUR] = Bone(xform(m, solid()), strict=True)
        out = self.result()
        self.assertEqual(out.summary["disposition"], "PENDING_REVIEW", out.summary)
        self.assertEqual(ref.pending.tobytes(), out.pending.tobytes())
        self.assertAlmostEqual(ref.summary["before"]["peakMm"], out.summary["before"]["peakMm"])
        self.poses[FEMUR] = np.zeros((4, 4))
        self.hidden("frame")

    def test_crossing_no_vertex_inside(self):
        self.bones[FEMUR] = Bone(solid(-.003, y=.002, dy=.00035), strict=True)
        r = self.result()
        self.assertEqual(r.summary["before"]["inside"], 0)
        self.assertGreater(r.summary["before"]["pairs"], 0)
        self.assertEqual(r.summary["disposition"], "PENDING_REVIEW", r.summary)

    def test_all_band_inside_without_surface_crossing(self):
        self.bones[FEMUR] = Bone(solid(.04, dy=.06, dz=.04), strict=True)
        s = self.result().summary
        self.assertEqual(s["before"]["pairs"], 0)
        self.assertEqual(s["before"]["inside"], BAND.stop-BAND.start)
        self.assertEqual(s["disposition"], "HIDDEN")

    def test_femur_too_deep_or_at_fixed_ring(self):
        for mesh in (solid(.002), solid(y=(FOCUS-START)*.004),
                     solid(y=(FOCUS-END)*.004)):
            self.bones[FEMUR] = Bone(mesh, strict=True)
            self.hidden("local bound")

    def test_no_unresolved_substitution(self):
        self.bones[FEMUR] = Bone(solid()[:-1])
        self.hidden("support")
        del self.bones[FEMUR]
        self.hidden("support")
        self.layers["VM"] = None
        self.hidden("a6d4867")

    def test_adjacent_support_checked_on_actual_output(self):
        self.bones[TIBIA] = Bone(solid(.003))
        self.hidden("tibia contact")

    def test_peer_controls_both_directions(self):
        for key, z in (("VL", .015), ("VM", -.015)):
            changed = self.vi.copy()
            changed[MOVABLE] = shift(changed[MOVABLE], z)
            report = {}
            with self.assertRaisesRegex(GuardError, key+" overlap"):
                peers(self.vi.astype(float), changed.astype(float),
                      self.layers, self.faces, self.band, report)
            self.assertGreater(report[key]["newPairs"], 0)
            self.assertGreater(report[key]["VI_in_peer"]["increased"], 0)
            self.assertGreater(report[key]["peer_in_VI"]["increased"], 0)

    def test_winding_boundary_and_local_expansion(self):
        v = self.vi.astype(float)
        bad = self.vi.copy()
        bad[45*SIDES, 0] += .001
        with self.assertRaisesRegex(GuardError, "fixed rings"):
            contour(self.vi, bad, self.faces, self.band, {})
        with self.assertRaisesRegex(GuardError, "inverted"):
            inward(v[self.band], v[self.band[:, [0, 2, 1]]])
        bad = v.copy()
        bad[FOCUS*SIDES+6, 0] += .0005
        with self.assertRaisesRegex(GuardError, "outward"):
            inward(v[self.band], bad[self.band])
        with self.assertRaisesRegex(GuardError, "bound"):
            trial(self.vi, offsets(self.vi), LIMIT+.01)


class Offline(unittest.TestCase):
    def test_missing_reported_defect_is_not_clearance(self):
        rows = [dict(seconds=i, before=dict(overFilter=n))
                for i, n in enumerate((0, 0, 44, 55, 59, 59))]
        report = dict(observations=rows, disposition="SAMPLED_REVIEW_ONLY")
        self.assertNotIn("unmatchedSeconds", reconcile(report))
        rows[4]["before"]["overFilter"] = 0
        self.assertEqual(reconcile(report)["disposition"], "HIDDEN")
        self.assertEqual(report["unmatchedSeconds"], [4])

    def test_dependency_identity_and_no_private_errors(self):
        sources()
        with patch("verify.DISTAL", {"approach.cjs": "0"*64}):
            with self.assertRaisesRegex(GuardError, "a6d4867"):
                sources()
        with tempfile.TemporaryDirectory() as tmp:
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(main([str(Path(tmp)/"absent-private-file")]), 2)
            self.assertNotIn(tmp, out.getvalue())
            self.assertNotIn("absent-private-file", out.getvalue())
            self.assertEqual(json.loads(out.getvalue())["disposition"], "BLOCKED")
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_curved_emitted_band_and_fail_closed_hold(self):
        # The existing synthetic cylinder/ball only supplies a curved loft
        # via the untouched emitter. No patella strip collision run here.
        recipe, frames, plan, three, ball, ids = fixture()
        labels = [round(plan[i]["t"], 6) for i in (0, 285, 500, 540, 569, 570)]
        rows = selected_rows(frames, labels)
        self.assertEqual(rows[4]["t"], plan[569]["t"])
        self.assertNotEqual(rows[4]["t"], labels[4])
        with self.assertRaisesRegex(GuardError, "clock label"):
            selected_rows(frames, labels[:-1]+[1.9999])
        bottom = next(emit(recipe, frames, [rows[5]], three, ball, ids))
        ring = bottom[4][2].astype(float).reshape(-1, 3)[FOCUS*SIDES:(FOCUS+1)*SIDES]
        centre, h, w = (ring[6]+ring[18])/2, (ring[6]-ring[18])/2, (ring[0]-ring[12])/2
        axes = np.stack([h, np.cross(h, w), -w], axis=1)
        axes /= np.linalg.norm(axes, axis=0)
        obstacle = solid(x=-.25*np.linalg.norm(h), dy=.002, dz=.010)@axes.T+centre
        far = Bone(solid()-.2, strict=True)
        bones = {FEMUR: Bone(obstacle, strict=True), PATELLA: ball, TIBIA: far, FIBULA: far}
        result = check(recipe, frames, rows, three, bones, ids)
        self.assertEqual(result["distinctInputs"], 6)
        self.assertEqual(result["disposition"], "HIDDEN")
        self.assertTrue(result["sameInputsAtHoldAndReturn"])
        obs = result["observations"]
        self.assertEqual([r["disposition"] for r in obs],
                         ["NO_EDIT"]*2+["PENDING_REVIEW"]*2+["HIDDEN"]*4+["NO_EDIT"])
        # Contact recedes across old VM faces. Count pair identities as
        # well as the contacted peer surface and both directed depths.
        for r in obs[2:4]:
            vm = r["peers"]["VM"]
            self.assertGreater(vm["newPairs"], 0)
            self.assertEqual(vm["newPeerFaces"], 0)
            self.assertLess(vm["afterPairs"], vm["beforePairs"])
            self.assertEqual(vm["VI_in_peer"]["increased"]+vm["peer_in_VI"]["increased"], 0)
        for r in obs[4:8]:
            self.assertEqual(r["atLimit"]["inside"], 0)
            self.assertGreater(r["atLimit"]["pairs"], 0)
            self.assertNotIn("after", r)
        self.assertNotIn("pending", json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    unittest.main()
