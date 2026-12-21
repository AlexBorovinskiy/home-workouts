"""One controlled arched tube, closed ridge and tip target. No R1 data."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

import numpy as np

from translate import MOVABLE, ROOT, SIDES, propose, ring_areas, swept_contacts
from contacts import Bone
from controls import hull, transform
from seek2 import FEMUR, PATELLA, TIBIA, FIBULA, xform
from verify import main, sources


def tube():
    script = """
    const g = require('./section.js').loft(67,24,1);
    g.update(Array.from({length:67},(_,i)=>[
      [Math.max(0,i-45)*.0003,(35-i)*.004,0],
      [0,0,-.010*(1-.003*(i-35))],[.005,0,0],.4,0
    ]));
    g.positions[g.positions.length-2] -= .004;
    console.log(JSON.stringify([Array.from(g.positions),g.index]));
    """
    p, f = json.loads(subprocess.check_output(["node", "-e", script], cwd=ROOT))
    return np.array(p, np.float32).reshape(-1, 3), np.array(f).reshape(-1, 3)


def ridge():
    # Two slopes, multiple contact faces and a known 3.5 mm axial exit.
    vertices = [[x, y, z] for z in (-.02, .02) for x, y in
                [(-.04, -.04), (-.0215, -.04), (-.0015, 0.), (-.0215, .04), (-.04, .04)]]
    return hull(np.array(vertices))


class Translation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.vi, cls.faces = tube()
        target = hull(np.array([[-.05, 0., -.025], [.05, 0., -.025],
                                [0., 0., .05], [0., -.04, 0.]])+cls.vi[-1])
        cls.cap = int(np.argmax(target[:, :, 1].mean(axis=1)))
        cls.target = Bone(target, strict=True)
        cls.far = Bone(ridge()-.4, strict=True)

    def setUp(self):
        self.layers = dict(VI=self.vi.copy(), VM=self.vi-[0., 0., .03], VL=self.vi+[0., 0., .03])
        self.layers = {name: p.astype(np.float32) for name, p in self.layers.items()}
        self.frame = transform(-.51, [.13, -.61, .22])
        self.poses = np.repeat(self.frame[None], 160, axis=0)
        self.poses[FEMUR] = transform(.74, [.11, .23, .17])
        self.local = np.linalg.solve(self.poses[FEMUR], self.frame)
        self.bones = {FEMUR: Bone(xform(self.local, ridge()), strict=True),
                      PATELLA: self.target, TIBIA: self.far, FIBULA: self.far}

    def run_case(self):
        return propose(self.layers, self.faces, self.bones, self.poses, self.frame, self.cap)

    def test_clearance_with_sections_preserved(self):
        inputs = [p.tobytes() for p in (*self.layers.values(), self.poses, self.frame)]
        result = self.run_case()
        s, p = result.summary, result.pending
        self.assertEqual(s["disposition"], "PENDING_REVIEW", s)
        self.assertFalse(s["visible"])
        self.assertGreater(s["before"]["inside"], 0)
        self.assertGreater(s["before"]["pairs"], 0)
        self.assertGreaterEqual(s["solve"]["contactFaces"], 2)
        self.assertAlmostEqual(s["solve"]["projectedMm"], 3.5, places=4)
        self.assertEqual(s["bones"]["femur"]["pairs"]+s["bones"]["femur"]["inside"], 0)
        self.assertEqual(s["bones"]["patella"]["tipPairs"], 24)
        self.assertEqual(s["contour"]["nonSharedSelfPairs"], 0)
        for peer in s["peers"].values():
            self.assertEqual(peer["sweptPairs"]+peer["newPairs"], 0)
        self.assertFalse(p.flags.writeable)
        self.assertEqual(inputs, [v.tobytes() for v in (*self.layers.values(), self.poses, self.frame)])
        self.assertEqual(p[:MOVABLE.start].tobytes(), self.vi[:MOVABLE.start].tobytes())
        self.assertEqual(p[MOVABLE.stop:].tobytes(), self.vi[MOVABLE.stop:].tobytes())
        delta = (p.astype(float)-self.vi)[MOVABLE].reshape(-1, SIDES, 3)
        self.assertLess(np.abs(delta-delta[:, :1]).max(), 1.e-8)
        self.assertGreater(delta[:, 0, 0].max(), .0035)
        np.testing.assert_allclose(ring_areas(p.astype(float))[0],
                                   ring_areas(self.vi.astype(float))[0], rtol=1.e-6)
        self.layers["VI"] = p
        self.assertEqual(self.run_case().summary["disposition"], "NO_EDIT")

    def test_no_escape_or_no_peer_space_hides_vi_only(self):
        actual = self.bones[FEMUR]
        self.bones[FEMUR] = Bone(xform(self.local, ridge()+[.004, 0., 0.]), strict=True)
        result = self.run_case()
        self.assertIsNone(result.pending)
        self.assertIn("travel", result.summary["reason"])
        self.bones[FEMUR] = actual
        self.layers["VM"] = (self.vi+[.004, 0., 0.]).astype(np.float32)
        result = self.run_case()
        self.assertIsNone(result.pending)
        self.assertEqual(result.summary["disposition"], "HIDDEN")
        self.assertIn("taper", result.summary["reason"])

    def test_prism_crossing_despite_clear_endpoints(self):
        a = self.vi[self.faces].astype(float)
        r = np.flatnonzero((self.faces//SIDES == 35).sum(axis=1) == 2)[0]
        p = a[r:r+1]
        # Tiny closed obstacle wholly between two parallel triangles.
        shift = np.cross(p[0, 1]-p[0, 0], p[0, 2]-p[0, 0])
        shift *= .003/np.linalg.norm(shift)
        obstacle = Bone(ridge()*.002+p[0].mean(axis=0)+shift/2, strict=True)
        self.assertEqual(len(obstacle.index.hits(p))+len(obstacle.index.hits(p+shift)), 0)
        self.assertGreater(swept_contacts(p, p+shift, obstacle), 0)

    def test_missing_data_never_substituted(self):
        sources()
        self.layers["VM"] = None
        self.assertIsNone(self.run_case().pending)
        with tempfile.TemporaryDirectory() as tmp:
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(main([str(Path(tmp)/"absent")]), 2)
            self.assertNotIn(tmp, out.getvalue())
            self.assertEqual(json.loads(out.getvalue())["disposition"], "BLOCKED")
            self.assertEqual(list(Path(tmp).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
