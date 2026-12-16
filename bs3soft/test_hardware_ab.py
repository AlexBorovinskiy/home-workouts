"""Synthetic tests and optional offline ZIP checks. No Chrome or hardware runs."""
import contextlib
from copy import deepcopy
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import hardware_ab as ab
from hardware_ab import Blocked, hw
from test_hardware_runner import synthetic

LEFT, ENTER, LEAVE, RIGHT = ab.EDGES
TIMES = [LEFT*i/239 for i in range(239)] + [LEFT, ENTER, RIGHT]
TIMES += [RIGHT+(4.5-RIGHT)*i/239 for i in range(1, 239)] + [4.5]
TRACE = [('pose-start', 1000000, 0, 1, 'I'), ('Display::FrameDisplayed', 5550000, 0, 1, 'I')]


def fixture(mode='B', action='play', fault=None):
    params = dict(mode=mode, action=action, fault=fault, times=TIMES, edges=ab.EDGES, watch=hw.OBSERVE)
    data = json.loads(subprocess.check_output(['node', str(HERE/'synthetic_watch.cjs')],
                                             input=json.dumps(params).encode(), timeout=10))
    return data['ready'], data['rows'], data['panel']


def fake_browser():
    info, process, context_data, local = synthetic()
    z = Mock()
    z.namelist.return_value = ['index.html']
    z.read.return_value = b'fixture'
    browser = Mock(version='synthetic')
    browser.new_browser_cdp_session.return_value.send.side_effect = {
        'SystemInfo.getInfo': info, 'SystemInfo.getProcessInfo': process}.__getitem__
    context = browser.new_context.return_value
    page = context.new_page.return_value
    request = Mock()
    request.request.method, request.request.url = 'GET', hw.ENTRY
    context.route.side_effect = lambda glob, handler: handler(request)
    page.goto.return_value.status = 200
    page.goto.return_value.body.return_value = b'fixture'
    page.evaluate_handle.return_value.evaluate.return_value = True
    state = {'mode': 'A', 'run': ab.START, 'drift': False}

    def read(code, arg=None):
        if code == hw.STATE:
            return state['run'] + [481, 240, 160, False]
        if code == hw.CONTEXT:
            return context_data.copy()
        if code == ab.PANEL:
            return state['mode'] == arg['mode']
        raise AssertionError('unexpected code')

    def locate(selector):
        node = Mock()
        def click(**kwargs):
            if selector == '#standing':
                state['run'] = ab.START
            if selector.startswith('#ab-'):
                state['mode'] = selector[-1].upper()
        node.click.side_effect = click
        return node

    def observe(p, action, mode, times):
        state['run'] = ab.END[action]
        if state['drift']:
            process['processInfo'][0]['id'] += 1
        return dict(complete=True, action=action)

    page.evaluate.side_effect = read
    page.locator.side_effect = locate
    return browser, z, local, state, observe, context_data


class HardwareAB(unittest.TestCase):
    def test_synthetic_both_modes_and_actions(self):
        for mode in ('A', 'B'):
            for action in ('play', 'bottom'):
                with self.subTest(mode=mode, action=action):
                    ready, rows, panel = fixture(mode, action)
                    self.assertTrue(ready)
                    sample = hw.summarize(action, rows, TRACE, True)
                    ab.check_observations(sample, panel, TIMES, action)
                    if action == 'play':
                        self.assertEqual(sample['edgeInteriorTicks'], [1, 1])
                        self.assertEqual(sample['holdPanelTicks'], 3)
                        self.assertEqual(sample['holdRafSamples'], 3)
                        self.assertEqual(sample['holdPoseChanges'], 1)
                        self.assertEqual(sample['holdUpdateCount'], 1)
                        self.assertEqual(sample['holdPanelSpanMs'], 500)
                        self.assertGreater(sample['rafMs']['samples'], sample['rafUntilResetMs']['samples'])
                        self.assertEqual(sample['cdpMs']['lastDisplayMinusResetMs'], 45)
                        self.assertEqual((len(sample['panelTicks']), sample['poseChanges']), (8, 6))
                        # Index 240 still applies after the hold ends.
                        self.assertEqual(panel['ticks'][5][2:], [240, True])
                    else:
                        self.assertIsNone(sample['holdPanelTicks'])
                        self.assertIsNone(sample['holdRafSamples'])

    def test_wrong_mode_lock_easing_depth_hold_pose_or_user_interference(self):
        for fault in ['mode', 'lock', 'phase', 'depth', 'hold', 'pose', 'interfere']:
            with self.subTest(fault=fault):
                _, rows, panel = fixture(fault=fault)
                self.assertFalse(panel['ok'])
                with self.assertRaisesRegex(Blocked, 'mode-input-view-or-panel-changed'):
                    ab.check_observations(hw.summarize('play', rows, TRACE, True), panel, TIMES, 'play')

    def test_no_observed_hold_is_not_a_display_claim(self):
        _, rows, panel = fixture(fault='skip')
        events = [TRACE[0], ('DrawFrame', 1000001, 0, 1, 'I')]
        sample = hw.summarize('play', rows, events, True)
        ab.check_observations(sample, panel, TIMES, 'play')
        self.assertEqual((sample['holdRafSamples'], sample['holdPanelTicks'], sample['holdPoseChanges']), (0,0,0))
        self.assertEqual((len(sample['updates']), sample['poseChanges']), (3, 2))
        self.assertIsNone(sample['holdPanelSpanMs'])
        self.assertIsNone(sample['cdpMs']['lastDisplayMinusResetMs'])

    def test_no_partial_complete(self):
        _, rows, panel = fixture()
        for drop in ['click', 'armed', 'stop', 'final', 'clocks', 'update', 'handlerReturn']:
            remain = [(w,r) for w,r in rows if r[0] != drop]
            with self.subTest(drop=drop), self.assertRaises(Blocked):
                ab.check_observations(hw.summarize('play', remain, TRACE, True), panel, TIMES, 'play')
        for trace, complete in [(TRACE, False), (TRACE[:1], True), (TRACE[1:], True), (TRACE*2, True)]:
            with self.assertRaises(Blocked):
                ab.check_observations(hw.summarize('play', rows, trace, complete), panel, TIMES, 'play')
        for field in ('updates', 'raf', 'ticks'):
            result, copy = hw.summarize('play', rows, TRACE, True), deepcopy(panel)
            stream = (copy if field == 'ticks' else result)[field]
            stream[-1][1 if field == 'raf' else 0] = -1
            with self.assertRaises(Blocked):
                ab.check_observations(result, copy, TIMES, 'play')
        for i in (0, -1):
            copy = deepcopy(panel)
            del copy['ticks'][i]
            with self.assertRaises(Blocked):
                ab.check_observations(hw.summarize('play', rows, TRACE, True), copy, TIMES, 'play')

    def test_key_and_hold_contract(self):
        frames = [dict(t=t) for t in TIMES]
        frames[240]['holdUntil'] = LEAVE
        self.assertEqual(ab.validate_keys(frames), TIMES)
        for i, key, value in [(239, 't', 1.91), (240, 'holdUntil', 2.49),
                              (241, 't', 2.6), (239, 'holdUntil', 1.99), (480, 't', 5)]:
            f = deepcopy(frames)
            f[i][key] = value
            with self.assertRaises(Blocked):
                ab.validate_keys(f)
        del frames[240]['holdUntil']
        with self.assertRaises(Blocked):
            ab.validate_keys(frames)

    def test_invalid_zip_or_mode_and_exclusive_output(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(hw, 'sync_playwright') as launch, \
                patch.object(hw, 'adapters') as os_check, contextlib.redirect_stderr(io.StringIO()):
            source, log = Path(tmp)/'wrong.zip', Path(tmp)/'result.jsonl'
            with zipfile.ZipFile(source, 'w') as z:
                z.writestr('index.html', b'fixture')
            for opt in [[], ['--mode','AB'], ['--mode','b'], ['--mo','A'], ['--mode','A','--mode','B']]:
                with self.assertRaises(SystemExit) as err:
                    ab.main(opt + [str(source), str(log)])
                self.assertEqual(err.exception.code, 2)
                self.assertFalse(log.exists())
            self.assertEqual(ab.main(['--mode','B',str(source),str(log)]), 2)
            first = log.read_bytes()
            self.assertEqual(json.loads(first), dict(mode='B', status='BLOCKED', reason='zip-sha256-mismatch'))
            self.assertEqual(ab.main(['--mode','A',str(source),str(log)]), 2)
            self.assertEqual(log.read_bytes(), first)
            launch.assert_not_called()
            os_check.assert_not_called()

    def test_selection_gates_and_rechecks(self):
        for fault in (None, 'wrong-initial', 'change', 'software', 'wrong-os', 'missing-press'):
            with self.subTest(fault=fault):
                browser, archive, local, state, observe, ctx = fake_browser()
                logs = []
                page = browser.new_context.return_value.new_page.return_value
                if fault == 'wrong-initial':
                    state['mode'] = 'B'
                if fault == 'change':
                    state['drift'] = True
                if fault == 'software':
                    ctx['renderer'] = 'SwiftShader'
                if fault == 'wrong-os':
                    local = {(0x10de, 0x2684)}
                if fault == 'missing-press':
                    page.locator.side_effect = None
                with patch.object(hw, 'adapters', return_value=local), patch.object(ab, 'observe', side_effect=observe) as m:
                    def run():
                        ab.session(browser, archive, local, 'B', TIMES, logs.append)
                    if fault:
                        with self.assertRaises(Blocked):
                            run()
                        self.assertEqual(m.call_count, int(fault == 'change'))
                        self.assertFalse(any(r['status']=='sample' for r in logs))
                    else:
                        run()
                        self.assertEqual([r['action'] for r in logs if r['status']=='sample'], ['play','play','bottom'])
                        self.assertEqual(m.call_count, 3)
                    browser.new_context.return_value.close.assert_called_once()

    def test_synthetic_session_uses_normal_observers_and_stops_on_loss(self):
        # No ZIP or browser. Use the actual summary and A/B validation paths.
        for mode, loss in [('A', False), ('B', True)]:
            browser, archive, local, state, _, _ = fake_browser()
            page = browser.new_context.return_value.new_page.return_value
            signals = {action: fixture(mode, action) for action in ('play', 'bottom')}
            logs = []

            def handle(code, params=None):
                obj = Mock()
                if code == hw.GUARD:
                    obj.evaluate.return_value = True
                else:
                    self.assertEqual(code, ab.PANEL)
                    self.assertEqual(params['mode'], mode)
                    ready, _, panel = signals[params['action']]
                    obj.evaluate.side_effect = [ready, panel]
                return obj

            def simulate(_, action):
                state['run'] = ab.END[action]
                return hw.summarize(action, signals[action][1], TRACE, not loss)

            page.evaluate_handle.side_effect = handle
            with patch.object(hw, 'adapters', return_value=local), patch.object(hw, 'measure', side_effect=simulate):
                if loss:
                    with self.assertRaisesRegex(Blocked, 'incomplete-observation'):
                        ab.session(browser, archive, local, mode, TIMES, logs.append)
                    self.assertEqual([x['status'] for x in logs], ['preflight', 'observing'])
                else:
                    ab.session(browser, archive, local, mode, TIMES, logs.append)
                    samples = [x for x in logs if x['status'] == 'sample']
                    self.assertEqual([x['holdPanelTicks'] for x in samples], [3, 3, None])
                    self.assertTrue(all(x['complete'] for x in samples))
                    report = json.dumps(logs, allow_nan=False)
                    for key in ['matrices', 'commandLine', 'file_id', 'triangles']:
                        self.assertNotIn(key, report)

    @unittest.skipUnless(os.environ.get('BS3SOFT_TEST_ZIP'), 'optional private archive not supplied')
    def test_exact_archive_route_without_browser(self):
        raw = hw.pinned(Path(os.environ['BS3SOFT_TEST_ZIP']), ab.ZIP)
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            self.assertEqual(len(ab.verify_archive(z)), 481)
            local = hw.Local(z)
            for url,name in local.files.items():
                req = Mock()
                req.request.method, req.request.url = 'GET', url
                local.serve(req)
                actual = req.fulfill.call_args.kwargs['body']
                self.assertEqual(hashlib.sha256(actual).digest(), hashlib.sha256(z.read(name)).digest())
            self.assertEqual(len(local.seen), 17)
            for method,url in [('POST',hw.ENTRY), ('GET',hw.ENTRY+'?x'), ('GET','https://example.invalid/'),
                               ('GET',hw.ENTRY.replace('index.html','START-RU.txt'))]:
                req = Mock()
                req.request.method, req.request.url = method,url
                local.serve(req)
                req.abort.assert_called_once()
                req.fulfill.assert_not_called()
            self.assertEqual(local.denied,4)
            for attr in ('REPLAY','VIEWER'):
                with patch.object(ab, attr, '0'*64), self.assertRaisesRegex(Blocked, 'sha256-mismatch'):
                    ab.verify_archive(z)


if __name__ == '__main__':
    unittest.main()
