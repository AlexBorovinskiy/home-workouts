"""AB/BA on one native Bottom per page. Serve original files from a verified ZIP in memory."""
import argparse
import hashlib
import io
import json
import platform
import time
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright

from pose_play import CONTEXT, Recorder, WATCH
from pose_summary import ms, read
from render_batch import VIEWER, max_diff
from repro import BUILD, HERE, MANIFEST, ZIP, pinned, require
from warm import INFO, WAIT

PLAN = 'ABBA'
TARGET = {'A': (0, 4523166), 'B': (79, 1411521)}
DISPLAY = 'Display::FrameDisplayed'
TOKEN = 'start=performance.now(); live=true;'
OBSERVE = WATCH.replace(TOKEN, TOKEN+' trial.begin(start);')


def commands(refs, arm, result):
    """Validate every WebGL command against the first full submission."""
    require(result['intact'] and result['restored'], 'Range mutation or restoration failure')
    calls = result['calls']
    require(result['frames'] == len(calls) == 1 and 0 <= calls[0][0] <= calls[0][1],
            'Expected exactly one renderer call')
    full = refs.setdefault('commands', result['draws'])
    require(len(full) == len(result['draws']) == 161, 'Draw count')
    triangles = changed = lines = 0
    for a, b in zip(full, result['draws'], strict=True):
        expected = a.copy()
        k = {'drawElements': 2, 'drawArrays': 3}[a[0]]
        if a[1] == 4:  # TRIANGLES
            require(a[k] > 0 and not a[k] % 3, 'Triangle alignment')
            if arm == 'B' and a[k] >= 30000:
                expected[k] = 3*(a[k]//12)
                changed += 1
            triangles += b[k]//3
        else:
            require(a[1] == 1 and a[k] % 2 == 0, 'Unexpected primitive')
            lines += b[k]//2
        require(b == expected, 'Unexpected GL mode, order, offset, type or count')
    require((changed, triangles) == TARGET[arm] and changed == result['changed']
            and result['three'] == [len(full), triangles, lines, 0] and lines == 50,
            'WebGL and Three.js counters disagree')
    return dict(changed=changed, renders=len(calls), frameDelta=result['frames'],
                draws=len(full), triangles=triangles, lines=lines, restored=result['restored'],
                renderEntryReturnMs=list(map(ms, calls[0])))


def check_state(refs, tag, state):
    expected = refs.setdefault(tag, state)
    diffs = {k: max_diff(state[k], expected[k]) for k in ('pose', 'camera', 'orbit')}
    diffs['vsKey'] = state['keyError']
    require(not any(diffs.values()) and len(state['pose']) == 2560, 'Pose or framing mismatch')
    stable = {k: v for k,v in state.items() if k not in ('pose', 'endpoint', 'keyError')}
    require(stable == refs.setdefault('stable', stable), 'Changed buffers, materials, scene or camera')
    x,y,w,h,*style = state['css']
    require(state['endpoint'] == expected['endpoint'] and state['endpoint'][3] is False
            and state['endpoint'][:2] == ([0,0] if tag == 'before' else [240,2]), 'Endpoint')
    require(not state['visibilityChanges'] and not state['lost'] and state['ratio'] == 1
            and state['viewport'] == [0,0,446,308] and state['samples'] == 4
            and [w,h] == [446,308] and x < 480 and x+w > 0 and y < 480 and y+h > 0
            and style == ['block','visible','1'] and state['counts'][1] == 160, 'Visibility or buffer')
    return diffs


def measure(page, version, log, refs, n, arm):
    log(['start', BUILD, ZIP, True, n, 'bottom', platform.system(), platform.machine(), version])
    initial = page.evaluate('getCtReplayState().camera')
    page.locator('canvas').click(position={'x':24, 'y':55}, timeout=60000)
    button = page.locator('#bottom')
    button.scroll_into_view_if_needed()
    ready = page.evaluate(INFO)
    log(['ready', ready['nowMs']])
    page.wait_for_timeout(WAIT)
    ctx = page.evaluate(CONTEXT)
    log(['context', ctx])
    require(ctx == refs.setdefault('context', ctx) and ctx['view'] is None
            and ctx['buffer'] == [446,308] and ctx['viewport'] == [480,480] and ctx['dpr'] == 1
            and ctx['visible'] == 'visible' and ctx['context']['antialias']
            and 'SwiftShader' in ctx['renderer'], 'Unmatched WebGL context')
    require(page.evaluate('getCtReplayState().camera') == initial, 'Pointer moved camera')
    before = page.evaluate('trial.state()')
    pre = check_state(refs, 'before', before)
    recorder = Recorder(page)
    page.evaluate('reduced=>trial.prepare(reduced)', arm == 'B')
    page.on('console', lambda m: log(json.loads(m.text[10:])) if m.text.startswith('pose-play ') else None)
    end = page.evaluate_handle(OBSERVE, 'bottom')
    recorder.start()
    log(['request', page.evaluate('performance.now()')])
    button.click(timeout=60000)
    page.wait_for_timeout(WAIT)
    end.evaluate('fn=>fn()')
    end.dispose()
    result = page.evaluate('trial.finish()')
    recorder.end(log)
    log(['draw', commands(refs, arm, result)])
    after = page.evaluate('trial.state()')
    post = check_state(refs, 'after', after)
    require(page.evaluate(CONTEXT) == ctx, 'Context changed after click')
    log(['checks', dict(maxAbs={k:max(pre[k],post[k]) for k in pre}, arraysMeshesMaterials=after['counts'],
                        css=after['css'], cameraValues=len(after['camera']), orbitValues=len(after['orbit']),
                        flags=len(after['scene']), visible=sum(x[1] for x in after['scene']),
                        samples=after['samples'], poseValues=len(after['pose']))])
    log(['end', 240, 2, False, after['lost']])


def trial(pw, z, refs, n, arm, log):
    allowed = {p for p in z.namelist() if p == 'index.html' or p.endswith('.js')}
    served, errors = set(), []
    class Local(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            name = self.path[1:]
            if name not in allowed:
                self.send_error(404)
                return
            body = z.read(name)
            self.send_response(200)
            self.send_header('Content-Type', 'application/javascript' if name.endswith('.js')
                             else 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            served.add(name)

    with ThreadingHTTPServer(('127.0.0.1',0), Local) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        origin = f'http://127.0.0.1:{server.server_port}/'
        browser = pw.chromium.launch(executable_path='/usr/bin/chromium',
            args=['--no-sandbox', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'])
        try:
            page = browser.new_page(viewport={'width':480, 'height':480})
            def local(r):
                if r.request.url.startswith(origin):
                    return r.continue_()
                errors.append('external request')
                r.abort()
            page.route('**/*', local)
            page.on('pageerror', lambda _: errors.append('page error'))
            page.add_init_script(path=HERE/'triangle_probe.js')
            nav = page.goto(origin+'index.html', timeout=90000)
            require(nav.status == 200 and nav.body() == z.read('index.html'), 'Entry mismatch')
            page.wait_for_function("typeof getCtReplayState==='function'", timeout=90000)
            require(page.evaluate('!!(trial.renderer && trial.orbit && trial.camera)'), 'Scene unavailable')
            measure(page, browser.version, log, refs, n, arm)
            require(not errors and served == allowed and len(served) == 17, 'Page or network error')
            log(['complete', arm, nav.status, len(served)])
        finally:
            browser.close()
            server.shutdown()


def run(archive, folder):
    raw = pinned(archive, ZIP)
    pinned(HERE/'manifest.json', MANIFEST)
    require(WATCH.count(TOKEN) == 1, 'Observer changed')
    folder.mkdir(mode=0o700)
    refs = {}
    with zipfile.ZipFile(io.BytesIO(raw)) as z, sync_playwright() as pw:
        require(hashlib.sha256(z.read('viewer.js')).hexdigest() == VIEWER, 'Unexpected viewer')
        for n,arm in enumerate(PLAN, 1):
            print('begin', n, arm, flush=True)
            with (folder/f'{n}.jsonl').open('x') as journal:
                started = time.monotonic()
                def log(row):
                    print(json.dumps([ms((time.monotonic()-started)*1000),row], allow_nan=False),
                          file=journal, flush=True)
                trial(pw, z, refs, n, arm, log)
            print('complete', n, arm, flush=True)
    pinned(archive, ZIP)
    pinned(HERE/'manifest.json', MANIFEST)
    (folder/'complete').write_text(PLAN+'\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('zip', type=Path)
    parser.add_argument('folder', type=Path)
    args = parser.parse_args()
    run(args.zip, args.folder)
