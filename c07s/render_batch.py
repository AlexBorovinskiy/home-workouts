"""Bounded c07s UI experiment. Only instrument an ephemeral verified copy."""
import argparse
import hashlib
import io
import json
import math
import platform
import tempfile
import time
import zipfile
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright

from cadence import Quiet
from pose_play import CONTEXT, Recorder, WATCH
from repro import BUILD, HERE, MANIFEST, ZIP, pinned, require
from warm import INFO, WAIT

VIEWER = '7181bde93b164b4faf481e4805c64f7a5dad8b897b416f696244d8c4ad342da3'
# Reverse the action order and arm order on the second repetition.
PLAN = [('original', 'bottom'), ('batch', 'bottom'),
        ('batch', 'play'), ('original', 'play'), ('extra', 'bottom')]

# Run in the private mount closure. No pose or camera arrays are logged.
PROBE = r"""
    let sample = null;
    const realDraw = renderer.render;
    renderer.render = function(...args) {
      if (!sample) return realDraw.apply(this, args);
      const row = [performance.now() - sample.start, null, sample.ticks.length,
                   playbackTime, index];
      sample.calls.push(row);
      const value = realDraw.apply(this, args);
      row[1] = performance.now() - sample.start;
      return value;
    };
    const framing = () => {
      const o = orbit, c = camera;
      return {
        camera: [...c.position.toArray(), ...c.quaternion.toArray(), ...c.up.toArray(),
          ...c.scale.toArray(), c.zoom, c.fov, c.aspect, c.near, c.far,
          ...c.matrix.toArray(), ...c.matrixWorld.toArray(), ...c.matrixWorldInverse.toArray(),
          ...c.projectionMatrix.toArray(), ...c.projectionMatrixInverse.toArray()],
        orbit: [...o.target.toArray(), ...o.target0.toArray(), ...o.position0.toArray(),
          o.zoom0, o.getAzimuthalAngle(), o.getPolarAngle(), o.getDistance(),
          o.minDistance, o.maxDistance, +o.enabled, +o.enablePan, o.state,
          ...o._lastPosition.toArray(), ...o._lastQuaternion.toArray(),
          ...o._lastTargetPosition.toArray(), ...o._panOffset.toArray(),
          o._spherical.radius, o._spherical.phi, o._spherical.theta, o._scale,
          o._sphericalDelta.radius, o._sphericalDelta.phi, o._sphericalDelta.theta],
        preset: [+(activeView==='oblique'),
          ...viewButtons.map(b=>+(b.getAttribute('aria-pressed')==='true'))]
      };
    };
    window.__batchState = () => {
      const state = getCtReplayState(), frame = frames[index];
      const pose = state.matrices.flat(), reference = frame.matrices.flat();
      if (pose.length !== reference.length || !pose.length) throw Error('pose length');
      return {framing: framing(), pose,
        keyError: pose.reduce((e,v,k)=>Math.max(e,Math.abs(v-reference[k])),0),
        endpoint: [index,playbackTime,renderedAlpha,depthMm,+state.playing],
        source: [frame.t,frame.pelvisDropMm,frames[240].t,frames[240].holdUntil,
                 frames.at(-1).t,frames.length]};
    };
    window.__batchStart = start => {
      sample = {start, frame:renderer.info.render.frame, helpers:0, calls:[], ticks:[],
                throughUpdates:[], clickCalls:null, firstFraming:null, skipped:0};
    };
    window.__batchClickEnd = () => { sample.clickCalls = sample.calls.length; };
    window.__batchUpdate = () => {
      sample.throughUpdates.push(sample.calls.length);
      if (!sample.firstFraming) sample.firstFraming = framing();
    };
    window.__batchEnd = () => {
      const {start,frame,firstFraming,...counts} = sample;
      counts.threeFrames = renderer.info.render.frame - frame;
      sample = null;
      return {firstFraming,counts};
    };
"""

# Only suppress synchronous requests inside the two measured transactions.
# OrbitControls, show, the frame clock and the native tick continue to run.
BATCH = r"""
    let deferPaint = false;
    function requestPaint() {
      if (deferPaint) { sample.skipped++; return; }
      render();
    }
    function deferRequests(fn) {
      deferPaint = true;
      try { fn(); } finally { deferPaint = false; }
    }
"""


def instrument(raw, arm):
    """Exact bytes guard the source line anchors. No viewer is stored in Git."""
    require(arm in ('original', 'batch', 'extra'), 'Unknown experiment arm')
    require(hashlib.sha256(raw).hexdigest() == VIEWER, 'Unexpected viewer SHA-256')
    lines = [''] + raw.decode().splitlines(keepends=True)
    require(lines[46].count('renderer.render(') == 1, 'Missing render helper')
    lines[46] = PROBE + lines[46].replace('=> ', '=> { if (sample) sample.helpers++; return ').replace(');', '); };')
    lines[261] = "      if (sample) sample.ticks.push([performance.now()-sample.start, playbackTime, next]);\n" + lines[261]
    if arm != 'original':
        lines[46] += BATCH
        for n in (177, 187, 249):
            require(lines[n].count('render') == 1, 'Missing render request')
            lines[n] = lines[n].replace('render', 'requestPaint')
        # Keep the reset/initialization path unchanged. Bottom submits once
        # after both the mesh update and the full preset/OrbitControls update.
        lines[270] = lines[270].replace('const seek =', 'const rawSeek =') + """
    const seek = i => {
      if (!sample || i !== bottomIndex) return rawSeek(i);
      deferRequests(() => rawSeek(i));
      render();
    """ + ('  render(); // real duplicate for the negative control\n' if arm == 'extra' else '') + '};\n'
        # From standing the existing first changed tick submits the posed scene.
        lines[278] = '      deferRequests(() => { ' + lines[278].strip() + ' });\n'
    return ''.join(lines).encode()


def observer():
    source = WATCH
    for token, suffix in [
        ('start=performance.now(); live=true;', ' window.__batchStart(start);'),
        ("emit(['handlerReturn',ms()]);", ' window.__batchClickEnd();'),
        ('const time=ms(), s=getCtReplayState();', " if(kind==='update')window.__batchUpdate();"),
    ]:
        require(source.count(token) == 1, 'Observer source mismatch')
        source = source.replace(token, token + suffix)
    return source


def max_diff(values, ref):
    require(len(values) == len(ref) > 0 and all(math.isfinite(x) for x in values + ref),
            'Missing or non-finite state')
    return max(abs(a-b) for a, b in zip(values, ref, strict=True))


def compare(refs, action, stage, state):
    # The first instrumented original is the numeric reference for every arm.
    ref = refs.setdefault((action, stage), state)
    result = {k: max_diff(v, ref['framing'][k]) for k, v in state['framing'].items()}
    if stage != 'first':
        result.update(pose=max_diff(state['pose'], ref['pose']),
                      endpoint=max_diff(state['endpoint'], ref['endpoint']),
                      vsKey=state['keyError'])
        require(state['source'][2:] == [2, 2.5, 4.5, 481], 'Unexpected source timing')
        require(state['endpoint'][1:] == [state['source'][0], 0, state['source'][1], 0],
                'Stopped state differs from key')
    return result


def measure(page, recorder, path, arm, order, action, refs, started, version, viewer_hash):
    with path.open('x') as journal:
        def log(row):
            print(json.dumps([round(1000*(time.monotonic()-started), 3), row], allow_nan=False),
                  file=journal, flush=True)

        def receive(msg):
            if msg.text.startswith('pose-play '):
                log(json.loads(msg.text[10:]))

        log(['start', BUILD, ZIP, False, order, action, platform.system(), platform.machine(), version])
        log(['arm', arm, viewer_hash])
        if order:
            page.locator('#standing').click(timeout=60000)
        page.locator('#play').scroll_into_view_if_needed()
        ready = page.evaluate(INFO)
        require(ready['index'] == 0 and ready['t'] == 0 and not ready['playing'], 'Standing reset failed')
        log(['ready', ready['nowMs']])
        page.wait_for_timeout(WAIT)
        ctx = page.evaluate(CONTEXT)
        log(['context', ctx])
        require(ctx['view'] == 'oblique' and ctx['buffer'] == [446, 308] and
                ctx['viewport'] == [480, 480] and ctx['visible'] == 'visible' and
                ctx['dpr'] == 1 and 'SwiftShader' in ctx['renderer'], 'Unexpected render context')
        before = page.evaluate('window.__batchState()')
        initial_error = compare(refs, action, 'initial', before)
        page.on('console', receive)
        end = page.evaluate_handle(observer(), action)
        recorder.start()
        log(['request', page.evaluate('performance.now()')])
        page.locator('#' + action).click(timeout=60000)
        page.wait_for_timeout(25000)
        end.evaluate('fn=>fn()')
        end.dispose()
        recorder.end(log)
        page.remove_listener('console', receive)
        probe = page.evaluate('window.__batchEnd()')
        log(['counts', probe['counts']])
        after = page.evaluate('window.__batchState()')
        first_error = compare(refs, action, 'first', {'framing': probe['firstFraming']})
        final_error = compare(refs, action, 'final', after)
        log(['checks', dict(initial=initial_error, first=first_error, final=final_error,
                            matrixScalars=len(after['pose']),
                            sizes={k: len(v) for k, v in after['framing'].items()})])
        lost = page.evaluate("document.querySelector('canvas').getContext('webgl2').isContextLost()")
        i, t, _, _, playing = after['endpoint']
        log(['end', i, t, bool(playing), lost])
        require([i, t, playing, lost] == ([240, 2, 0, False] if action == 'bottom' else [480, 4.5, 0, False]),
                'Unexpected final state or lost context')


def run(archive, folder):
    original = pinned(archive, ZIP)
    pinned(HERE/'manifest.json', MANIFEST)
    folder.mkdir(mode=0o700)
    refs = {}
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        with zipfile.ZipFile(io.BytesIO(original)) as z:
            z.extractall(tmp)
        path = Path(tmp)/'viewer.js'
        pristine = pinned(path, VIEWER)
        handler = partial(Quiet, directory=tmp)
        with ThreadingHTTPServer(('127.0.0.1', 0), handler) as server:
            Thread(target=server.serve_forever, daemon=True).start()
            origin = f'http://127.0.0.1:{server.server_port}/'
            for pair, (arm, first) in enumerate(PLAN, 1):
                path.write_bytes(instrument(pristine, arm))
                viewer_hash = hashlib.sha256(path.read_bytes()).hexdigest()
                root = folder/str(pair)
                root.mkdir()
                started = time.monotonic()
                b = pw.chromium.launch(executable_path='/usr/bin/chromium',
                    args=['--no-sandbox', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'])
                try:
                    page = b.new_page(viewport={'width': 480, 'height': 480})
                    page.route('**/*', lambda r: r.continue_() if r.request.url.startswith(origin) else r.abort())
                    page.goto(origin + 'index.html', timeout=90000)
                    page.wait_for_function("typeof getCtReplayState==='function' && typeof __batchState==='function'",
                                           timeout=90000)
                    recorder = Recorder(page)
                    actions = [first] if arm == 'extra' else [first, 'play' if first == 'bottom' else 'bottom']
                    for order, action in enumerate(actions):
                        print('begin', pair, arm, action, flush=True)
                        measure(page, recorder, root/(action+'.jsonl'), arm, order, action,
                                refs, started, b.version, viewer_hash)
                        print('completed', pair, arm, action, flush=True)
                finally:
                    b.close()
            server.shutdown()
    pinned(archive, ZIP)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('zip', type=Path)
    parser.add_argument('folder', type=Path)
    args = parser.parse_args()
    run(args.zip, args.folder)
