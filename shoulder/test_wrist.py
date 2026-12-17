"""Local controls for compare.py --wrist-diagnostics.

Run python3 -I -B shoulder/test_wrist.py -v. Set SHOULDER_CONTROL_ZIP to use
the pinned JS on invented motions. No modified replay or archive is written.
"""
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare as tool
import phase_inputs as src
import test_compare as fixtures

LEFT, RIGHT = (src.SIDES[s][3] for s in 'LR')
# Nonzero offsets expose accidental substitution of a slot origin.
MARKERS = {s: dict(fixtures.MARKS, hand=np.array([.04, 0., 0., 1.])) for s in src.SIDES}


class WristControls(unittest.TestCase):
    def test_clock_support_is_directed_and_hold_events_are_explicit(self):
        frames = fixtures.fixture().frames
        timing = tool.schedule(frames)

        def at(stage, t):
            return tool.clock_bracket(frames, timing, stage, t)

        for stage, t in [('descent', 2.), ('ascent', 2.5), ('ascent', .2),
                         ('descent', 4.), ('ascent', 4.6), ('descent', -.1),
                         ('holdEntry', 2.5), ('holdExit', 2.)]:
            self.assertIsNone(at(stage, t))
        for stage in ('descent', 'ascent', 'holdEntry', 'holdExit'):
            self.assertIsNone(at(stage, 2.25))
        self.assertEqual(at('holdEntry', 2.), (240, 240, None))
        self.assertEqual(at('holdExit', 2.5), (240, 240, None))
        self.assertEqual(at('ascent', 2.501), (240, 241, None))

    def test_world_and_sternum_and_constant_offset(self):
        ref, changed = fixtures.fixture(), fixtures.fixture()
        changed.poses[:, LEFT, 0, 3] += .011
        changed.poses[21, [src.T, LEFT, RIGHT], 1, 3] += .017

        def points(d, k):
            return tool.observe(d.poses[k], 'L', MARKERS['L'])[0]

        for frame, y in [('handWorld', 17.), ('handInT', 0.)]:
            out = tool.wrist_delta(*(points(d, k)[frame] for k in (21, 0) for d in (ref, changed)))
            np.testing.assert_allclose(out['absoluteDelta']['xyzMm'], [11, y, 0])
            np.testing.assert_allclose(out['stanceRelativeDelta']['xyzMm'], [0, y, 0])

    def test_hold_guard_runs_before_any_wrist_sampling(self):
        a, b, report = fixtures.fixture(), fixtures.fixture(), {}
        b.frames[240].pop('holdUntil')
        with self.assertRaisesRegex(src.Unknown, 'unsupported-ab-bottom-or-hold'):
            tool.compare(a, b, src.control_contract('B'), 'B', None, MARKERS,
                         fixtures.HIPS, report, wrist_diagnostics=True)
        self.assertEqual(report['claims']['hold2to2p5'], 'MISMATCH')
        self.assertNotIn('wristDiagnostics', report)

    def test_opt_in_cli_still_rejects_wrong_archive_or_mixed_modes(self):
        cmd = [sys.executable, '-I', '-B', str(src.HERE / 'compare.py'), '--control', __file__,
               '--self-check', '--mode', 'A', '--wrist-diagnostics']
        for extra, why in [([], 'zip-sha256'), (['--mode', 'B'], 'select-one-common-mode')]:
            out = subprocess.run(cmd+extra, capture_output=True, text=True, timeout=20)
            self.assertEqual(out.returncode, 2)
            r = json.loads(out.stdout)
            self.assertEqual((r['status'], r['reason']), ('UNKNOWN', why))
            self.assertNotIn('wristDiagnostics', r)


@unittest.skipUnless(os.environ.get('SHOULDER_CONTROL_ZIP'), 'supply local control ZIP for pinned JS')
class PinnedWrist(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, cls.scripts = src.read_archive(Path(os.environ['SHOULDER_CONTROL_ZIP']),
                                          src.control_contract('A'), control=True)

    def comparison(self, a, b, mode='B', *, expected='COMPARED'):
        for d in (a, b):
            fixtures.PinnedTRS.export(d, range(len(d.frames)))
        pins, report = src.control_contract(mode), {}

        def run():
            return tool.compare(a, b, pins, mode, self.scripts, MARKERS,
                                fixtures.HIPS, report, wrist_diagnostics=True)

        if expected == 'UNKNOWN':
            with self.assertRaisesRegex(src.Unknown, 'incomplete-depth-coverage'):
                run()
        else:
            self.assertEqual(run(), expected)
        return report

    def test_early_excursion_invisible_at_all_nine_original_cuts(self):
        a, b = fixtures.fixture(), fixtures.fixture()
        b.poses[[21, 459], LEFT, :3, 3] += [.012, -.004, .003]
        np.testing.assert_array_equal(a.poses[240], b.poses[240])
        r = self.comparison(a, b)
        self.assertEqual(len(r['samples']), 9)
        self.assertTrue(r['lower']['sameLowerKeys'])
        for row in r['samples']:
            delta = row['sides']['L']['candidateMinusControl']['displacement']
            self.assertEqual(delta['handWorld']['normMm'], 0.)
        for method in ('matchedDepth', 'sameClock'):
            block = r['wristDiagnostics'][method]
            for key in ('downEnd', 'upStart'):
                sides = block['samples'][key]['sides']
                for frame in tool.WRIST_FRAMES:
                    for metric in ('absoluteDelta', 'stanceRelativeDelta'):
                        np.testing.assert_allclose(sides['L'][frame][metric]['xyzMm'], [12, -4, 3])
                        self.assertEqual(sides['R'][frame][metric]['normMm'], 0.)
            for key, sign in [('earlyDescent', 1), ('lateAscent', -1)]:
                w = block['secantsXyzMmPerS'][key]
                delta = w['sides']['L']['handWorld']['candidateMinusControl']
                np.testing.assert_allclose(delta, np.array([12, -4, 3])*120*sign)

    def test_time_warp_preserves_phase_but_changes_duration_and_clock_samples(self):
        a, b = fixtures.fixture(), fixtures.fixture()
        for d in (a, b):
            d.poses[21, RIGHT, 0, 3] += .012
        b.frames[21]['t'] += .004
        r = self.comparison(a, b)
        self.assertFalse(r['lower']['sameTimeAtCommonKeys'])
        w = r['wristDiagnostics']
        phase = w['matchedDepth']['samples']['downEnd']
        clock = w['sameClock']['samples']['downEnd']
        self.assertEqual(phase['candidate']['keys'], [21, 21])
        self.assertEqual(phase['sides']['R']['handWorld']['absoluteDelta']['normMm'], 0.)
        self.assertEqual(clock['candidate']['keys'], [20, 21])
        self.assertEqual(clock['control']['modelTimeS'], clock['candidate']['modelTimeS'])
        self.assertLess(clock['candidate']['depthMm'], clock['control']['depthMm'])
        self.assertLess(clock['sides']['R']['handWorld']['absoluteDelta']['xyzMm'][0], 0.)
        sec = w['matchedDepth']['secantsXyzMmPerS']['earlyDescent']
        self.assertAlmostEqual(sec['candidateDtS']-sec['controlDtS'], .004)
        vec = sec['sides']['R']['handWorld']
        self.assertAlmostEqual(vec['candidateMinusControl'][0], 12/(1/120+.004)-12*120)

    def test_rotating_proxy_uses_slerp_and_actual_hold_clock(self):
        a, b = fixtures.fixture(), fixtures.fixture()
        b.poses[240, LEFT, :2, :2] = [[0., -1.], [1., 0.]]
        for mode in 'AB':
            w = self.comparison(a, b, mode)['wristDiagnostics']
            for method, n in [('matchedDepth', 18), ('sameClock', 10)]:
                block = w[method]
                self.assertEqual(block['coverage'], 'COMPLETE')
                self.assertEqual((block['supportedSamples'], block['supportedSecants']), (n, 7))
                rows, windows = block['samples'], block['secantsXyzMmPerS']
                for key, beta in [('inHalf', .625), ('outHalf', .375)]:
                    row = rows[key]
                    loc = row['candidate']
                    alpha = beta if method == 'sameClock' and mode == 'B' else .5
                    self.assertAlmostEqual(loc['alpha'], alpha)
                    if method == 'sameClock':
                        self.assertAlmostEqual(loc['clockFraction'], .5)
                    if method == 'matchedDepth' and mode == 'B':
                        self.assertNotAlmostEqual(loc['clockFraction'], .5)
                    theta = (alpha if key == 'inHalf' else 1-alpha)*math.pi/2
                    delta = row['sides']['L']['handWorld']['absoluteDelta']
                    np.testing.assert_allclose(delta['xyzMm'],
                                               [40*(math.cos(theta)-1), 40*math.sin(theta), 0])
                self.assertEqual(rows['holdEntry']['candidate']['modelTimeS'], 2.)
                self.assertEqual(rows['holdExit']['candidate']['modelTimeS'], 2.5)
                self.assertEqual(rows['outHalf']['control']['supportS'][0], 2.5)
                self.assertEqual(windows['holdOnly']['candidateDtS'], .5)
                self.assertEqual(windows['holdOnly']['sides']['L']['handWorld']['candidate'], [0]*3)
                self.assertAlmostEqual(windows['outgoing']['candidateDtS'], 1/120)
                self.assertAlmostEqual(windows['incoming']['controlDtS'], 1/120)

    def test_rekeyed_depth_is_bracketed_and_claim_mismatch_survives(self):
        a, b = fixtures.fixture(), fixtures.fixture(power=2)
        for d in (a, b):
            for i, f in enumerate(d.frames):
                d.poses[i, RIGHT, 0, 3] = f['pelvisDropMm']/1000
        r = self.comparison(a, b, expected='CLAIM_MISMATCH')
        self.assertEqual(r['claims']['sameLowerKeys'], 'MISMATCH')
        w = r['wristDiagnostics']
        for k in ('downStart', 'downEnd', 'upStart', 'upEnd'):
            row = w['matchedDepth']['samples'][k]
            self.assertNotEqual(row['control']['keys'], row['candidate']['keys'])
            self.assertAlmostEqual(row['control']['depthMm'], row['candidate']['depthMm'])
            self.assertAlmostEqual(row['sides']['R']['handWorld']['absoluteDelta']['normMm'], 0.)
            row = w['sameClock']['samples'][k]
            self.assertGreater(row['sides']['R']['handWorld']['absoluteDelta']['normMm'], 0.)

    def test_peak_mismatch_and_shortened_ascent_do_not_get_filled(self):
        a, b = fixtures.fixture(), fixtures.fixture(maximum=300.)
        for f in b.frames[241:]:
            f['t'] = 2.5+(f['t']-2.5)*.7
        w = self.comparison(a, b, expected='UNKNOWN')['wristDiagnostics']
        phase, clock = w['matchedDepth'], w['sameClock']
        self.assertEqual(phase['coverage'], 'PARTIAL')
        self.assertEqual(clock['coverage'], 'PARTIAL')
        for k in ('holdEntry', 'holdExit'):
            self.assertEqual(phase['samples'][k]['status'], 'UNKNOWN')
            self.assertIsNone(phase['samples'][k]['candidate'])
            self.assertEqual(clock['samples'][k]['status'], 'SAMPLED')
        for k in ('incoming', 'outgoing', 'holdOnly'):
            self.assertEqual(phase['secantsXyzMmPerS'][k]['status'], 'UNKNOWN')
        self.assertEqual(phase['secantsXyzMmPerS']['lateAscent']['status'], 'SAMPLED')
        self.assertEqual(clock['secantsXyzMmPerS']['lateAscent']['status'], 'UNKNOWN')
        self.assertIsNone(clock['samples']['upStart']['candidate'])
        self.assertNotIn('sides', clock['samples']['upStart'])


if __name__ == '__main__':
    unittest.main()
