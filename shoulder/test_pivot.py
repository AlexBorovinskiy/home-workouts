"""Controls for the isolated pivot experiment. Set SOFT_ZIP for the VTK check."""
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

import numpy as np

from . import audit, pivot, surfaces


class PivotTest(unittest.TestCase):
    def test_hash_before_unpack(self):
        with tempfile.TemporaryDirectory() as d:
            bad = Path(d, 'other.zip')
            bad.write_bytes(b'not the pinned model')
            with self.assertRaisesRegex(ValueError, 'ZIP SHA-256'):
                pivot.experiment(bad)

    def test_same_marker_when_pivot_changes(self):
        s = np.tile(np.eye(4), (3, 1, 1))
        h = s.copy()
        h[1, :2, :2] = [[0, -1], [1, 0]]
        marker = np.array([.022, 0., 0., 1.])
        for x, radius in [(0., 22.), (.020, 2.), (.022, 0.)]:
            alt = h.copy()
            alt[:, :3, 3] += pivot.key_shift(h, s, np.array([x, 0., 0., 1.]))
            self.assertAlmostEqual(pivot.travel(alt, s, marker)[1], radius*np.sqrt(2))

    def test_missed_hand_or_changed_angle(self):
        src = np.tile(np.eye(4), (2, 3, 1, 1))
        shift = np.zeros((2, 3))
        shift[1, 0] = .0001
        alt = src.copy()
        alt[1, 0, 0, 3] = shift[1, 0]
        with self.assertRaisesRegex(ValueError, 'translation only'):
            pivot.check_move(src, alt, slice(2), shift)
        alt[1, 1, 0, 3] = shift[1, 0]
        pivot.check_move(src, alt, slice(2), shift)
        alt[1, 0, :2, :2] = [[0, -1], [1, 0]]
        with self.assertRaisesRegex(ValueError, 'translation only'):
            pivot.check_move(src, alt, slice(2), shift)

    def test_hold(self):
        frames = [dict(t=t) for t in np.r_[np.linspace(0., 2., 241), np.linspace(2.6, 4.5, 240)]]
        with self.assertRaisesRegex(ValueError, 'hold'):
            pivot.sample_clock(frames)
        frames[240]['holdUntil'] = 2.5
        self.assertAlmostEqual(pivot.sample_clock(frames)[240], 2.55)

    @unittest.skipUnless(os.getenv('SOFT_ZIP'), 'set SOFT_ZIP for pinned data')
    def test_trial_intersections_and_world_minima(self):
        # Alternative arm translation via world deltas, VTK in world space, no FCL.
        from . import verify
        report = json.loads(Path(__file__).with_name('pivot_report.json').read_text())
        raw = pivot.pinned(Path(os.environ['SOFT_ZIP']).read_bytes(), audit.BUILDS['soft'][1], 'ZIP')
        with ZipFile(io.BytesIO(raw)) as z:
            d, m, _ = audit.replay(z)
            geo, _ = surfaces.buffers(z, d['meshes'], sum(audit.SIDES.values(), ()))
            scripts = dict(lib=z.read('three-offline.js').decode(), viewer=z.read('viewer.js').decode())
        lm = json.loads(audit.blob(audit.SOFT, 'sagittal-refinement/landmarks.json'))['landmarksLocalMm']
        for side, (i, j, _) in audit.SIDES.items():
            gh = np.r_[np.array(lm[side+'GhLocal'])/1000, 1.]
            for name, point in [('GH0', gh), ('H047', pivot.fit(geo[i], gh)[0])]:
                keys = m[:, [i, j]].copy()
                motion = keys @ np.linalg.inv(keys[0])
                shift = (motion[:, 1]-motion[:, 0]) @ (keys[0, 0] @ point)
                keys[:, 0, :3, 3] += shift[:, :3]
                poses = pivot.interleave(keys, d['frames'], pivot.sample_clock(d['frames']), scripts)
                # Cross-check all trial predicates with the oracle's AABB + VTK path.
                b = verify.triangles(geo[j][0][geo[j][1].ravel()], poses[0, 1])
                sc, sw = verify.boxes(b)
                tree = verify.cKDTree(sc)
                points = geo[i][0][geo[i][1].ravel()]
                for off, kind in enumerate(('keys', 'midpoints')):
                    stats = report[side][name][kind]
                    for n, (h, s) in enumerate(poses[off::2]):
                        a = verify.triangles(points, poses[0, 1] @ np.linalg.solve(s, h))
                        pairs = verify.candidates(a, sc, sw, tree, 0.)
                        hit = any(verify.vtkTriangle.TrianglesIntersect(*a[x], *b[y]) for x, y in pairs)
                        self.assertEqual(hit, any(l <= n <= r for l, r in stats['HSruns']))
                    # Direct world distance at each reported minimum.
                    ix = 2*stats['HSfirstMin']+off
                    a = verify.triangles(points, poses[ix, 0])
                    world = verify.triangles(geo[j][0][geo[j][1].ravel()], poses[ix, 1])
                    wc, ww = verify.boxes(world)
                    pairs = verify.candidates(a, wc, ww, verify.cKDTree(wc), stats['HSminMm']+1e-5)
                    distance = min(verify.separation(a[x], world[y]) for x, y in pairs)
                    self.assertLess(abs(distance-stats['HSminMm']), 1e-6)


if __name__ == '__main__':
    unittest.main()
