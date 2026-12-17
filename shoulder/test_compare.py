"""Synthetic controls. Optional control ZIP supplies only the verified JS for TRS tests."""
import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare as tool
import phase_inputs as src


def fixture(maximum=400., power=1):
    """Invented translations on identity frames, no donor coordinates or model files."""
    poses = np.tile(np.eye(4), (481, 160, 1, 1))
    frames = []
    for i in range(481):
        x = min(i, 480-i)/240
        d = maximum*x**power
        t = i/120 if i <= 240 else 2.5+(i-240)/120
        frames.append(dict(t=t, phase='descent' if i <= 240 else 'ascent', pelvisDropMm=d))
        poses[i, src.PELVIS, 1, 3] = -d/1000
    frames[240]['holdUntil'] = 2.5
    for side, z in [('L', -.1), ('R', .1)]:
        poses[:, src.SIDES[side], 2, 3] = z
    return src.Replay(frames, poses, 0., {}, {})


ORIGIN = np.array([0., 0., 0., 1.])
HIPS = {i: ORIGIN for i in src.PELVIS}
MARKS = dict.fromkeys(('ghH', 'ghS', 'acS', 'acC', 'scC', 'scT', 'hand'), ORIGIN)
MARKERS = {s: MARKS for s in src.SIDES}


def pair(a, b):
    return tool.plan(a, b, tool.schedule(a.frames), tool.schedule(b.frames))


def exact_rows(a, b):
    selected = pair(a, b)[:2]  # Standing, then exactly 250 mm descent on these fixtures.
    samples = []
    for _, d, first, second in selected:
        loc = dict(depthMm=d)
        samples.append(((loc, a.poses[first[0]]), (loc, b.poses[second[0]])))
    return tool.matched_rows(selected, samples, MARKERS)


class Controls(unittest.TestCase):
    def test_no_mode_mixing_or_implicit_choice(self):
        for modes in ([], ['--mode', 'A', '--mode', 'B'], ['--mode', 'AB'],
                      ['--mode', 'B', '--control', 'other']):
            text = io.StringIO()
            with contextlib.redirect_stdout(text):
                self.assertEqual(tool.main(['--control', 'unused', '--self-check', *modes]), 2)
            self.assertEqual(json.loads(text.getvalue())['status'], 'UNKNOWN')

    def test_contract(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)/'pins.json'
            c = src.control_contract('A')
            p.write_text(json.dumps(c))
            self.assertEqual(src.read_contract(p, 'A'), c)
            for patch, why in [({'mode': 'B'}, 'mode-mismatch'), ({'zipSha256': '123'}, 'missing-pin'),
                               ({'units': dict(src.UNITS, translation='mm')}, 'units-or-basis'),
                               ({'claims': {'sameLowerKeys': 1}}, 'ambiguous-claims')]:
                p.write_text(json.dumps(dict(c, **patch)))
                with self.assertRaisesRegex(src.Unknown, why):
                    src.read_contract(p, 'A')
            with self.assertRaisesRegex(src.Unknown, 'zip-sha256'):
                src.read_archive(p, c)
            with self.assertRaisesRegex(src.Unknown, 'duplicate-json-key'):
                src.parse('{"mode":"A","mode":"B"}')

    def test_descriptor_order(self):
        # Even valid JSON and the expected schema cannot authorize a different bone list.
        d = dict(schema='claude-v5d-ct-replay-v1', geometry=[], meshes=['R', 'L'])
        with self.assertRaisesRegex(src.Unknown, 'bone-ids-order'):
            src.unpack(b'window.CT_REPLAY = '+json.dumps(d).encode()+b';')

    def test_matrix_shape_basis_and_units(self):
        m = fixture()
        self.assertAlmostEqual(src.check_units_and_sides(m, HIPS), 0.)
        m.poses[:, src.PELVIS, 1, 3] *= 1000.
        with self.assertRaisesRegex(src.Unknown, 'depth-units'):
            src.check_units_and_sides(m, HIPS)
        flat = np.tile(np.eye(4).reshape(16), (1, 160, 1))
        for slot, value in [(0, -1.), (5, 1.2), (7, 1.), (9, np.nan)]:
            data = flat.copy()
            data[0, 0, slot] = value
            with self.assertRaises(src.Unknown):
                src.matrices(data)

    def test_swapped_sides(self):
        data = fixture()
        for i, j in zip(src.SIDES['L'], src.SIDES['R']):
            data.poses[75, [i, j]] = data.poses[75, [j, i]]
            with self.assertRaisesRegex(src.Unknown, 'ambiguous-side-order'):
                src.check_units_and_sides(data, HIPS)
            data.poses[75, [i, j]] = data.poses[75, [j, i]]

    def test_wrong_phase_and_ambiguous_keys(self):
        for patch, why in [({'phase': 'ascent'}, 'phase-label'), ({'t': 0.}, 'key-clock'),
                           ({'pelvisDropMm': 0.}, 'nonunique-depth')]:
            data = fixture()
            data.frames[1].update(patch)
            with self.assertRaisesRegex(src.Unknown, why):
                tool.schedule(data.frames)

    def test_hold_missing_or_truncated(self):
        for change in ({}, {'holdUntil': 2.49}):
            a, b, report = fixture(), fixture(), {}
            del b.frames[240]['holdUntil']
            b.frames[240].update(change)
            with self.assertRaisesRegex(src.Unknown, 'unsupported-ab-bottom-or-hold'):
                tool.compare(a, b, src.control_contract('A'), 'A', None, MARKERS, HIPS, report)
            self.assertEqual(report['claims']['hold2to2p5'], 'MISMATCH')
            self.assertNotIn('samples', report)

    def test_depth_not_time_or_index(self):
        a, b = fixture(), fixture(power=2)
        tasks = pair(a, b)
        self.assertEqual(tasks[1][2], (150, 150, 0.))
        self.assertEqual(tasks[7][2], (330, 330, 0.))
        for stage, target, first, second in tasks[1:4]+tasks[5:8]:
            self.assertNotEqual(first[0], second[0])
            for data, (i, j, alpha) in ((a, first), (b, second)):
                self.assertEqual(data.frames[i]['phase'], stage)
                interp = sum(data.frames[k]['pelvisDropMm']*w for k, w in ((i, 1-alpha), (j, alpha)))
                self.assertAlmostEqual(interp, target)
        self.assertEqual([r[0] for r in pair(a, fixture(300)) if r[3] is None],
                         ['descent', 'descent', 'bottom', 'ascent', 'ascent'])

    def test_retiming_and_changed_lower(self):
        a, b = fixture(), fixture()
        b.frames[80]['t'] += .001
        def audit():
            return tool.lower_audit(a, b, tool.schedule(a.frames), tool.schedule(b.frames))
        self.assertTrue(audit()['sameLowerKeys'])
        self.assertFalse(audit()['sameTimeAtCommonKeys'])
        b.poses[123, 19, 0, 3] += .001
        self.assertEqual(audit()['changedLowerKeys'], 1)
        self.assertFalse(audit()['sameLowerKeys'])
        self.assertTrue(audit()['samePelvisKeys'])
        self.assertEqual(tool.claim_status(False, None), 'NOT_CLAIMED')

    def test_one_hand_only_and_no_stance_alignment(self):
        a, b = fixture(), fixture()
        b.poses[:, src.SIDES['L'][3], 0, 3] += .012
        for row in exact_rows(a, b):
            self.assertTrue(row['lowerExact'])
            for s, mm in [('L', 12.), ('R', 0.)]:
                data = row['sides'][s]
                delta = data['candidateMinusControl']['displacement']
                for key in ('handWorld', 'handInT'):
                    self.assertAlmostEqual(delta[key]['xyzMm'][0], mm)
                    self.assertEqual(data['candidate']['fromOwnStance']['displacement'][key]['normMm'], 0.)
                self.assertEqual(delta['ghH_inS']['normMm'], 0.)

    def test_body_motion_and_humerus_in_scapula(self):
        a, b = fixture(), fixture()
        b.poses[150, [src.T, *src.SIDES['L']], 0, 3] += .01
        h, s, c, _ = src.SIDES['L']
        b.poses[150, s, 1, 3] += .004
        b.poses[150, c, 1, 3] += .003
        b.poses[150, h, :2, :2] = [[0., -1.], [1., 0.]]
        side = exact_rows(a, b)[1]['sides']['L']
        delta = side['candidateMinusControl']['displacement']
        self.assertAlmostEqual(delta['handWorld']['normMm'], 10.)
        self.assertAlmostEqual(delta['handInT']['normMm'], 0.)
        self.assertAlmostEqual(delta['ghH_inS']['xyzMm'][1], -4.)
        self.assertAlmostEqual(delta['acS_inT']['xyzMm'][1], 4.)
        self.assertAlmostEqual(delta['scC_inT']['xyzMm'][1], 3.)
        self.assertAlmostEqual(side['pairChange']['AC_inS']['xyzMm'][1], -1.)
        self.assertAlmostEqual(side['candidateMinusControl']['rotationDeg']['H_inS'], 90.)


@unittest.skipUnless(os.environ.get('SHOULDER_CONTROL_ZIP'), 'supply local control ZIP for pinned JS')
class PinnedTRS(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, cls.scripts = src.read_archive(Path(os.environ['SHOULDER_CONTROL_ZIP']),
                                          src.control_contract('A'), control=True)

    @staticmethod
    def export(data, keys):
        for i in set(keys):
            data.frames[i]['matrices'] = data.poses[i].swapaxes(1, 2).reshape(160, 16).tolist()

    def test_equal_phase_different_time(self):
        d = fixture()
        h, s, _, _ = src.SIDES['L']
        d.poses[240, h, :2, :2] = [[0., -1.], [1., 0.]]
        self.export(d, [239, 240, 241])
        phases = [(239, 240, .5), (240, 241, .5)]
        a, b = (tool.sample(d, phases, self.scripts, mode) for mode in ('A', 'B'))
        for (one, m), (two, n) in zip(a, b):
            self.assertNotEqual(one['modelTimeS'], two['modelTimeS'])
            self.assertEqual(one['depthMm'], two['depthMm'])
            np.testing.assert_array_equal(m, n)
            self.assertAlmostEqual(tool.angle(m[h], m[s]), 45.)
        self.assertLess(b[0][0]['modelTimeS'], a[0][0]['modelTimeS'])
        self.assertGreater(b[1][0]['modelTimeS'], a[1][0]['modelTimeS'])
        self.assertGreater(a[1][0]['modelTimeS'], 2.5)

    def comparison(self, a, b, claimed=True):
        for col, d in [(2, a), (3, b)]:
            self.export(d, [i for row in pair(a, b) if row[col] for i in row[col][:2]])
        pins, report = src.control_contract('B'), {}
        if not claimed:
            pins.pop('claims')
        report['status'] = tool.compare(a, b, pins, 'B', self.scripts, MARKERS, HIPS, report)
        return report

    def test_hand_only_then_changed_lower(self):
        a, b = fixture(), fixture()
        b.poses[150, src.SIDES['L'][3], 0, 3] += .012
        out = self.comparison(a, b)
        self.assertEqual(out['status'], 'COMPARED')
        self.assertEqual(out['claims']['sameLowerKeys'], 'PRESERVED')
        for idx, row in enumerate(out['samples']):
            for side in 'LR':
                delta = row['sides'][side]['candidateMinusControl']['displacement']
                for k in ['handWorld', 'handInT']:
                    self.assertAlmostEqual(delta[k]['normMm'], 12. if idx == 1 and side == 'L' else 0.)
        b.poses[33, 19, 0, 3] += .002  # A key outside the nine report cuts.
        out = self.comparison(a, b)
        self.assertEqual(out['status'], 'CLAIM_MISMATCH')
        self.assertEqual(out['claims']['sameLowerKeys'], 'MISMATCH')
        self.assertEqual(out['lower']['changedLowerKeys'], 1)
        self.assertEqual(out['lower']['firstChangedLower']['controlKey'], 33)
        self.assertEqual(out['lower']['firstChangedLower']['slots'], [19])

    def test_nonuniform_phase_grid(self):
        out = self.comparison(fixture(), fixture(power=2), claimed=False)
        self.assertEqual(out['status'], 'COMPARED')
        self.assertEqual(out['claims']['sameLowerKeys'], 'NOT_CLAIMED')
        for row in out['samples']:
            a, b = row['control'], row['candidate']
            self.assertAlmostEqual(a['depthMm'], b['depthMm'])
            if row['stage'] in ('descent', 'ascent'):
                self.assertNotEqual(a['modelTimeS'], b['modelTimeS'])
                self.assertNotEqual(a['keys'], b['keys'])

    def test_partial_depth_no_extrapolation(self):
        a, b = fixture(), fixture(300.)
        with self.assertRaisesRegex(src.Unknown, 'incomplete-depth-coverage'):
            self.comparison(a, b, claimed=False)


if __name__ == '__main__':
    unittest.main()
