"""Synthetic fixtures only. No private data, browser launch, real adapter or Play."""
import io
import json
import unittest
from unittest.mock import Mock, patch
import zipfile

import hardware_runner as hw
from hardware_gate import Blocked, check


def synthetic():
    # Fabricated identities for testing the gate. Never used by the runner.
    name = 'NVIDIA GeForce RTX 4070'
    renderer = f'ANGLE (NVIDIA, {name} (0x00002786) Direct3D11 vs_5_0 ps_5_0, D3D11)'
    gpu = dict(devices=[dict(vendorId=0x10de, deviceId=0x2786, deviceString=name)],
               auxAttributes=dict(glRenderer=renderer, glImplementationParts='(gl=egl-angle,angle=d3d11)'),
               featureStatus=dict(webgl='enabled', webgl2='enabled', gpu_compositing='enabled'))
    info = dict(gpu=gpu, commandLine='chrome --disable-software-rasterizer')
    process = dict(processInfo=[dict(type='GPU', id=123)])
    ctx = dict(renderer=renderer, version='WebGL 2.0', context={'antialias': True}, lost=False,
               buffer=[446, 308], viewport=[480, 480], dpr=1, view='oblique', visible='visible')
    return info, process, ctx, {(0x10de, 0x2786)}


class SyntheticOnly(unittest.TestCase):
    def test_synthetic_positive_not_hardware_evidence(self):
        info, proc, ctx, local = synthetic()
        self.assertEqual(check(info, proc, ctx, local)[1]['deviceId'], 0x2786)
        ctx['renderer'] = info['gpu']['auxAttributes']['glRenderer'] = (
            'ANGLE (NVIDIA, NVIDIA GeForce RTX 4070, OpenGL 4.6)')
        self.assertEqual(check(info, proc, ctx, local)[0], 123)
        with self.assertRaisesRegex(Blocked, 'ambiguous-model'):
            check(info, proc, ctx, local | {(0x10de, 0x2684)})

    def test_reject_software_even_with_enabled_flags_and_gpu_process(self):
        captured = json.loads((hw.HERE/'pose-play-results.json').read_bytes())[0]['context']['renderer']
        self.assertIn('SwiftShader', captured)
        for name in [captured, 'llvmpipe', 'lavapipe', 'softpipe', 'WARP', 'Microsoft Basic Render Driver',
                     'SwiftShader', 'SwANGLE', 'unknown', '']:
            with self.subTest(renderer=name):
                info, proc, ctx, local = synthetic()
                ctx['renderer'] = info['gpu']['auxAttributes']['glRenderer'] = name
                with self.assertRaises(Blocked):
                    check(info, proc, ctx, local)

    def test_reject_mismatch_or_missing_proof(self):
        with self.assertRaisesRegex(Blocked, 'missing-live-webgl2'):
            check({}, synthetic()[1], {}, set())
        for key, value in [('webgl', 'unavailable_software'), ('webgl2', 'disabled_off'),
                           ('gpu_compositing', 'disabled_software'), ('vendorId', 0),
                           ('deviceId', 0xffff), ('deviceId', 0x2684), ('active', False),
                           ('deviceString', 'NVIDIA GeForce RTX 4090'), ('vendorString', 'Intel'),
                           ('glImplementationParts', 'ANGLE_SWIFTSHADER'), ('glImplementationParts', 'ANGLE_NULL'), ('softwareRendering', True),
                           ('glRenderer', 'ANGLE (NVIDIA, NVIDIA GeForce RTX 4090, OpenGL 4.6)'),
                           ('lost', True), ('version', 'WebGL 1.0'), ('processInfo', []),
                           ('commandLine', 'chrome --disable-software-rasterizer --use-angle=swiftshader'),
                           ('commandLine', 'chrome --disable-software-rasterizer --enable-unsafe-swiftshader')]:
            with self.subTest(key=key, value=value):
                info, proc, ctx, local = synthetic()
                gpu = info['gpu']
                for obj in [info, proc, ctx, gpu['featureStatus'], gpu['auxAttributes'], gpu['devices'][0]]:
                    if key in obj or (obj is gpu['devices'][0] and key in ('vendorString', 'active')) or (
                            obj is gpu['auxAttributes'] and key == 'softwareRendering'):
                        obj[key] = value
                        break
                else:
                    self.fail('Unknown fixture field')
                with self.assertRaises(Blocked):
                    check(info, proc, ctx, local)
        info, proc, ctx, local = synthetic()
        with self.assertRaisesRegex(Blocked, 'os-adapter-mismatch'):
            check(info, proc, ctx, {(0x10de, 0x2684)})
        ctx['renderer'] = info['gpu']['auxAttributes']['glRenderer'] = ctx['renderer'].replace('2786', '2684')
        with self.assertRaisesRegex(Blocked, 'renderer-device-id-mismatch'):
            check(info, proc, ctx, local)

    def test_no_swiftshader_launch_default_or_fallback(self):
        self.assertFalse(hw.LAUNCH['headless'])
        self.assertTrue(hw.LAUNCH['chromium_sandbox'])
        self.assertIn('--enable-unsafe-swiftshader', hw.LAUNCH['ignore_default_args'])
        self.assertIn('--disable-software-rasterizer', hw.LAUNCH['args'])
        self.assertNotIn('swiftshader', ' '.join(hw.LAUNCH['args']))

    def test_wrong_input_stops_before_browser(self):
        with patch.object(hw, 'sync_playwright') as pw, self.assertRaisesRegex(Blocked, 'sha256-mismatch'):
            hw.run(hw.HERE/'manifest.json', self.fail)
        pw.assert_not_called()

    def test_only_exact_local_requests(self):
        with zipfile.ZipFile(io.BytesIO(), 'w') as z:
            z.writestr('index.html', b'synthetic')
            z.writestr('private.txt', b'not served')
            route = hw.Local(z)
            for url in [hw.ENTRY, hw.ENTRY+'?q=1', 'http://127.0.0.1/private.txt',
                        'http://127.0.0.1.example.invalid/index.html']:
                req = Mock()
                req.request.url, req.request.method = url, 'GET'
                route.serve(req)
                if url == hw.ENTRY:
                    self.assertEqual(req.fulfill.call_args.kwargs['body'], b'synthetic')
                else:
                    req.abort.assert_called_once()
                    req.fulfill.assert_not_called()
            self.assertEqual(route.denied, 3)

    def test_synthetic_session_rechecks_before_and_after_every_action(self):
        info, proc, ctx, local = synthetic()
        browser = Mock(version='synthetic')
        browser.new_browser_cdp_session.return_value.send.side_effect = {
            'SystemInfo.getInfo': info, 'SystemInfo.getProcessInfo': proc}.__getitem__
        context = browser.new_context.return_value
        page = context.new_page.return_value
        request = Mock()
        request.request.method, request.request.url = 'GET', hw.ENTRY
        context.route.side_effect = lambda glob, handler: handler(request)
        page.goto.return_value.status = 200
        page.goto.return_value.body.return_value = b'synthetic'
        page.evaluate_handle.return_value.evaluate.return_value = True
        start, end, bottom = [0, 0, False], [480, 4.5, False], [240, 2, False]
        states = iter([start, start, end, start, end, start, bottom])
        page.evaluate.side_effect = lambda code: (next(states)+[481, 240, 160, False]
                                                   if code == hw.STATE else ctx.copy())
        sample = lambda page, action: dict(action=action, complete=True)
        with zipfile.ZipFile(io.BytesIO(), 'w') as z, patch.object(hw, 'measure', side_effect=sample) as m:
            z.writestr('index.html', b'synthetic')
            logs = []
            hw.session(browser, z, local, logs.append)
            self.assertEqual([r['action'] for r in logs[1:]], ['play', 'play', 'bottom'])
            self.assertEqual(m.call_count, 3)
            m.reset_mock()
            states = iter([start, start])
            with self.assertRaisesRegex(Blocked, 'os-adapter-mismatch'):
                hw.session(browser, z, {(0x10de, 0x2684)}, self.fail)
            m.assert_not_called()
            ctx['renderer'] = 'SwiftShader'
            with self.assertRaisesRegex(Blocked, 'software-or-unknown-renderer'):
                hw.session(browser, z, local, self.fail)
            m.assert_not_called()

            states = iter([start, start, end])
            ctx['renderer'] = info['gpu']['auxAttributes']['glRenderer']
            def drift(page, action):
                proc['processInfo'][0]['id'] += 1
                return sample(page, action)
            m.side_effect = drift
            with self.assertRaisesRegex(Blocked, 'device-or-context-changed'):
                hw.session(browser, z, local, logs.append)
            m.assert_called_once()

    def test_synthetic_mac_model(self):
        info, proc, ctx, _ = synthetic()
        gpu = info['gpu']
        gpu['devices'] = [dict(vendorId=0x106b, deviceId=1234, deviceString='Apple M3 Pro')]
        gpu['auxAttributes']['glImplementationParts'] = '(gl=egl-angle,angle=metal)'
        ctx['renderer'] = gpu['auxAttributes']['glRenderer'] = (
            'ANGLE (Apple, ANGLE Metal Renderer: Apple M3 Pro, Unspecified Version)')
        self.assertEqual(check(info, proc, ctx, {(0x106b, 'apple m3 pro')})[1]['match'], 'apple-model')
        with self.assertRaisesRegex(Blocked, 'apple-model-mismatch'):
            check(info, proc, ctx, {(0x106b, 'apple m3')})

    def test_distinct_clocks_and_hold_without_updates(self):
        rows = [(20, ['click', 900, True]), (25, ['handlerReturn', 3]), (26, ['armed', 4]),
                (135, ['update', 106, .1, 3]), (4535, ['update', 4502, 4.5, 480]),
                (4540, ['stop', 4503]), (4800, ['clocks', [[100, 95, .1, 3], [2100, 2095, 2.1, 240],
                                                          [2290, 2285, 2.29, 240]], []]),
                (4805, ['final', 4770, 4.5, 480])]
        events = [('pose-start', 1000000, 0, 1, 'I'), ('Display::FrameDisplayed', 5600000, 0, 1, 'I')]
        result = hw.summarize('play', rows, events, True)
        self.assertTrue(result['complete'])
        self.assertEqual((result['holdRafSamples'], result['holdUpdateCount']), (2, 0))
        self.assertEqual((result['buttonResetMs'], result['hostClickToResetReceiptMs']), (4503, 4520))
        self.assertEqual(result['cdpMs']['lastDisplayMinusResetMs'], 97)
        self.assertEqual(result['rafMs']['intervals']['maximum'], 2000)
        for trace, done in [(events, False), (events[:1], True), (events[1:], True)]:
            self.assertFalse(hw.summarize('play', rows, trace, done)['complete'])
        self.assertFalse(hw.summarize('play', rows[:-1], events, True)['complete'])


if __name__ == '__main__':
    unittest.main()
