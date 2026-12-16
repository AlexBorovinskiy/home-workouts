"""Measure the pinned private c07s ZIP in local, headed Chrome. No fallback."""
import argparse
import io
import json
from pathlib import Path
import platform
import sys
import time
import zipfile

from hardware_gate import Blocked, adapters, check, require
from repro import BUILD, HERE, MANIFEST, ZIP, pinned
from pose_play import WATCH, CONTEXT, Recorder, sync_playwright
from pose_summary import ms, spacing

ENTRY = 'http://127.0.0.1/index.html'
LAUNCH = dict(channel='chrome', headless=False, chromium_sandbox=True,
              ignore_default_args=['--enable-unsafe-swiftshader'],
              args=['--disable-software-rasterizer', '--disable-background-networking',
                    '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1'])
# The counter can stay unchanged during hold. Extend only the observer's rAF log.
ROW = 'frames.push([wall,stamp-start]);'
OBSERVE = WATCH.replace(ROW, """const s=getCtReplayState();
    frames.push([wall,stamp-start,s.playbackTime,s.index]);""")
STATE = """() => {
 const s=getCtReplayState(), canvas=document.querySelector('canvas');
 return [s.index,s.playbackTime,s.playing,s.frameCount,s.bottomIndex,s.meshCount,
         canvas.getContext('webgl2').isContextLost()];
}"""
GUARD = """() => {
 const canvas=document.querySelector('canvas');
 let valid=!!canvas && !document.hidden && typeof getCtReplayState==='function';
 document.addEventListener('visibilitychange',()=>valid=false);
 canvas?.addEventListener('webglcontextlost',()=>valid=false);
 return ()=>valid && document.querySelector('canvas')===canvas;
}"""
CDP_EVENTS = ('DrawFrame', 'DirectRenderer::DrawFrame', 'SkiaRenderer::SwapBuffers',
              'Display::FrameDisplayed', 'FramePresented', 'AnimationFrame::Presentation')


class Local:
    """Route exact GETs from the verified bytes. Never open a listening socket."""
    def __init__(self, archive):
        self.archive = archive
        self.files = {ENTRY.removesuffix('index.html') + p: p for p in archive.namelist()
                      if p == 'index.html' or p.endswith('.js')}
        self.seen = set()
        self.denied = 0

    def serve(self, route):
        req = route.request
        name = self.files.get(req.url)
        if req.method != 'GET' or not name:
            self.denied += 1
            return route.abort()
        route.fulfill(body=self.archive.read(name), status=200,
                      content_type='text/html; charset=utf-8' if name == 'index.html'
                      else 'application/javascript; charset=utf-8', headers={'Cache-Control': 'no-store'})
        self.seen.add(name)


def snapshot(page, cdp, local, guard, route):
    require(not route.denied and guard.evaluate('fn => fn()'), 'page-hidden-lost-or-blocked')
    state = page.evaluate(STATE)
    ctx = page.evaluate(CONTEXT)
    ctx['lost'] = state[-1]
    identity = check(cdp.send('SystemInfo.getInfo'), cdp.send('SystemInfo.getProcessInfo'), ctx, local)
    require(state[3:6] == [481, 240, 160] and ctx['view'] == 'oblique'
            and ctx['visible'] == 'visible' and ctx['viewport'] == [480, 480]
            and ctx['buffer'] == [446, 308] and ctx['dpr'] == 1, 'unexpected-viewer-or-buffer')
    return (identity, ctx), state[:3]


def trace_summary(events, complete, reset):
    starts = [t for n, t, *_ in events if n == 'pose-start']
    if len(starts) != 1:
        return {'complete': False, 'alignment': 'missing-or-ambiguous'}
    result = {'complete': complete}
    for name in CDP_EVENTS:
        times = sorted(ms((t-starts[0])/1000) for n, t, _, _, phase in events
                       if n == name and t >= starts[0] and phase not in ('E', 'e'))
        result[name] = spacing(times)
    last = result['Display::FrameDisplayed']['last']
    result['lastDisplayMinusResetMs'] = ms(last-reset) if last is not None and reset is not None else None
    if not any(result[n]['samples'] for n in CDP_EVENTS):
        result['complete'] = False
    return result


def summarize(action, rows, trace, complete):
    def group(kind):
        return [r[1:] for _, r in rows if r[0] == kind]
    def stamp(kind):
        hits = group(kind)
        return ms(hits[0][0]) if len(hits) == 1 else None
    trusted = len(group('click')) == 1 and group('click')[0][1] is True
    armed, reset, handler = stamp('armed'), stamp('stop'), stamp('handlerReturn')
    host = {r[0]: t for t, r in rows}
    raf = [f for frames, _ in group('clocks') for f in frames]
    updates = group('update')
    play = action == 'play'
    final = stamp('final')
    stop = None if reset is None or 'click' not in host else ms(host['stop']-host['click'])
    cdp = trace_summary(trace, complete, reset)
    ok = bool(trusted and handler is not None and updates and raf and cdp['complete']
              and final is not None and final >= ms(raf[-1][0])
              and (not play or (armed is not None and reset is not None and armed <= reset <= final)))
    return dict(action=action, complete=ok, trustedClick=trusted, handlerReturnMs=handler,
                armedMs=armed, buttonResetMs=reset, hostClickToResetReceiptMs=stop,
                observationEndMs=final, lastPoseUpdateMs=ms(updates[-1][0]) if updates else None,
                updates=[[ms(t), s, i] for t, s, i, *_ in updates],
                raf=[[ms(t), ms(stamp), s, i] for t, stamp, s, i in raf],
                holdRafSamples=sum(2 <= f[2] <= 2.5 for f in raf) if play else None,
                holdUpdateCount=sum(2 <= u[1] <= 2.5 for u in updates) if play else None,
                rafMs=spacing([ms(f[0]) for f in raf]),
                lastRafToEndMs=ms(final-raf[-1][0]) if final is not None and raf else None, cdpMs=cdp)


def measure(page, action):
    # No screenshots, raw traces, console text, GL buffers or transforms leave memory.
    rows, trace, lost = [], {}, []
    def receive(msg):
        if msg.text.startswith('pose-play '):
            rows.append((time.monotonic_ns()/1e6, json.loads(msg.text[10:])))
    recorder = Recorder(page)
    recorder.cdp.on('Tracing.tracingComplete', lambda m: lost.append(m.get('dataLossOccurred', False)))
    page.on('console', receive)
    observer = page.evaluate_handle(OBSERVE, action)
    recorder.start()
    page.locator('#'+action).click(timeout=15000)
    page.wait_for_timeout(10000)
    observer.evaluate('fn => fn()')
    observer.dispose()
    recorder.end(lambda row: trace.update({row[0]: row[1]}))
    page.remove_listener('console', receive)
    recorder.cdp.detach()
    return summarize(action, rows, trace['trace'], trace['traceInfo'] and lost == [False])


def session(browser, archive, local, emit):
    context = browser.new_context(viewport={'width': 480, 'height': 480}, device_scale_factor=1,
                                  service_workers='block', accept_downloads=False)
    route = Local(archive)
    context.route('**/*', route.serve)
    page = context.new_page()
    cdp = browser.new_browser_cdp_session()
    response = page.goto(ENTRY, timeout=90000)
    require(response and response.status == 200 and response.body() == archive.read('index.html')
            and route.seen == set(route.files.values()), 'incomplete-local-entry')
    guard = page.evaluate_handle(GUARD)
    def inspect():
        return snapshot(page, cdp, local, guard, route)
    baseline, state = inspect()
    require(state == [0, 0, False], 'unexpected-start')
    (_, device), ctx = baseline
    emit(dict(status='preflight', browser=browser.version, system=platform.system(),
              device=device, buffer=ctx['buffer'], view=ctx['view'], context=ctx['context']))
    for n, action in enumerate(('play', 'play', 'bottom'), 1):
        if n > 1:
            page.locator('#standing').click(timeout=15000)
        page.locator('#'+action).scroll_into_view_if_needed()
        page.wait_for_timeout(2000)
        require(inspect() == (baseline, [0, 0, False]), 'device-or-start-changed')
        result = measure(page, action)
        expected = [480, 4.5, False] if action == 'play' else [240, 2, False]
        same, end = inspect()
        require(same == baseline, 'device-or-context-changed')
        result['complete'] &= end == expected
        emit(dict(status='sample', number=n, end=end, **result))
        require(result['complete'], 'incomplete-observation')
    context.close()


def run(path, emit):
    try:
        manifest = json.loads(pinned(HERE/'manifest.json', MANIFEST))
        require(manifest['browser']['zipSha256'] == ZIP, 'manifest-delivery-mismatch')
        raw = pinned(path, ZIP)
    except SystemExit:
        raise Blocked('sha256-mismatch') from None
    require(WATCH.count(ROW) == 1, 'observer-version')
    emit(dict(status='verified-input', build=BUILD, zipSha256=ZIP, manifestSha256=MANIFEST))
    local = adapters()
    require(local, 'no-supported-local-display-adapter')
    with zipfile.ZipFile(io.BytesIO(raw)) as archive, sync_playwright() as pw:
        browser = pw.chromium.launch(**LAUNCH)
        try:
            session(browser, archive, local, emit)
        finally:
            browser.close()
    emit(dict(status='complete', actions=3))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('zip', type=Path)
    parser.add_argument('new_jsonl', type=Path)
    args = parser.parse_args()
    with args.new_jsonl.open('x', encoding='utf-8') as out:
        def emit(data):
            print(json.dumps(data, allow_nan=False, separators=(',', ':')), file=out, flush=True)
        try:
            run(args.zip, emit)
        except Exception as exc:
            code = str(exc) if isinstance(exc, Blocked) else type(exc).__name__
            emit(dict(status='BLOCKED', reason=code))
            print('BLOCKED', code, file=sys.stderr)
            return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
