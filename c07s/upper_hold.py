"""Five controlled Play ticks around the c07s upper-chain hold. Scalar output only."""
import argparse
import hashlib
import io
import json
import tempfile
import zipfile
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import numpy as np
from playwright.sync_api import sync_playwright

import arm_world as arm
from arm_world import PIN, BLOBS, SIDES, SLOTS, base, distance_mm, point, require

# Intercept just the viewer's named tick. Start Play with clock zero so t*1000/1000
# recovers the exact binary64 key times. Leave the renderer and pose code alone.
CLOCK = """(button, slots) => {
  const raf = window.requestAnimationFrame;
  let pending = null, trusted = false, count = 0;
  window.requestAnimationFrame = fn => {
    if (fn.name !== 'tick') return raf.call(window,fn);
    if (pending) throw Error('Unexpected second tick');
    pending = fn;
    return ++count;
  };
  button.addEventListener('click', ev => {
    trusted = ev.isTrusted;
    Object.defineProperty(performance,'now',{value:()=>0,configurable:true});
  }, {capture:true,once:true});
  button.addEventListener('click', () => {delete performance.now}, {once:true});
  window.upperTick = t => {
    if (!trusted || !pending || Object.hasOwn(performance,'now')) throw Error('Clock setup');
    const callback=pending;
    pending=null;
    callback(t*1000);
    const s=getCtReplayState();
    if (!pending || !s.playing || s.playbackTime!==t || !s.drawCalls) throw Error('Tick mismatch');
    return {i:s.index,t:s.playbackTime,depth:s.depthMm,click:['play',trusted],
            matrices:slots.map(i=>s.matrices[i])};
  };
}"""


def observe(archive, times):
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        archive.extractall(tmp)
        with ThreadingHTTPServer(('127.0.0.1', 0), partial(arm.Quiet, directory=tmp)) as server:
            Thread(target=server.serve_forever, daemon=True).start()
            origin = f'http://127.0.0.1:{server.server_port}/'
            browser = pw.chromium.launch(executable_path='/usr/bin/chromium',
                args=['--no-sandbox', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'])
            try:
                page = browser.new_page(viewport={'width': 480, 'height': 480})
                errors = []
                def route(r):
                    if r.request.url.startswith(origin):
                        return r.continue_()
                    errors.append('external request')
                    r.abort()
                page.route('**/*', route)
                page.on('pageerror', lambda _: errors.append('page error'))
                nav = page.goto(origin+'index.html', timeout=90000)
                require(nav.status == 200 and nav.body() == archive.read('index.html'), 'Entry mismatch')
                page.wait_for_function("typeof getCtReplayState==='function'", timeout=90000)
                require(page.evaluate("getCtReplayState().playbackTime===0"), 'Start mismatch')
                play = page.locator('#play')
                play.evaluate(CLOCK, SLOTS)
                play.click(timeout=90000)
                samples = [page.evaluate('t=>upperTick(t)', t) for t in times]
                renderer = page.evaluate("""() => {
                  const gl=document.querySelector('canvas').getContext('webgl2');
                  const e=gl.getExtension('WEBGL_debug_renderer_info');
                  return !gl.isContextLost() && e && gl.getParameter(e.UNMASKED_RENDERER_WEBGL);
                }""")
                require(renderer and not errors, 'WebGL, page or network failure')
                return dict(entry='loopback index.html', chromium=browser.version, renderer=renderer,
                            trustedPlay=True, clock='controlled tick', externalRequests=0), samples
            finally:
                browser.close()
                server.shutdown()


def load_inputs(archive):
    report, data = json.loads(archive.read('mvp-report.json')), arm.payload(archive)
    require(__debug__ and report['source'] == data['sourceCommit'] == PIN
            and report['blobs'] == BLOBS and report['base'] == base.BASE
            and report['registration'] == base.SOURCE and report['arm'] == 'arms_forward_ramp'
            and report['lumbar'] == 'candidate', 'Build or registration mismatch')
    arms = arm.source('trunk_arms')
    ramp = [r for r in arms['rows'] if r['schedule'] == report['arm']]
    lp = arm.source('lumbopelvic')['rows'][report['lumbar']]
    f = data['frames']
    require(len(f) == len(lp) == len(ramp) == 481 and arms['lengths']['arm_length_m'] == .62,
            'Unexpected schedule')
    for i in (239, 240, 241):
        require(f[i]['t'] == lp[i]['t'] == ramp[i]['t'] and
                f[i].get('holdUntil') == lp[i].get('hold_until') == ramp[i].get('hold_until'),
                'Boundary source mismatch')
    start, end = f[240]['t'], f[240]['holdUntil']
    times = [f[239]['t'], start, (start+end)/2, end, f[241]['t']]
    require(times == [1.912813243230413, 2, 2.25, 2.5, 2.587186756769587], 'Time mismatch')
    return f, ramp, lp, arm.registrations(data['meshes']), times


def live(sample, local):
    matrices = {i: arm.matrix(m) for i, m in zip(SLOTS, sample['matrices'], strict=True)}
    points = {k: (matrices[k[0]] @ v)[:3] for k, v in local.items()}
    up = points[arm.THORAX, 'shoulder'] - points[arm.THORAX, 'L1']
    sides = {}
    for side, (i, j) in SIDES.items():
        shoulder, hand = points[i, 'shoulder'], points[j, 'hand']
        sides[side] = (shoulder, hand, arm.world(hand-shoulder), arm.angle(up[0], up[1]))
    return sides, points


def reference(row, lp):
    return (point(row['shoulder']), point(row['hand']), row['shoulder_flexion_deg'],
            row['trunk_pitch_deg']) if not lp else (
            point(row['shoulder']), point(row['hand']), arm.world(point(row['hand'])-point(row['shoulder'])),
            row['trunk_up_deg'])


def secant(a, b, dt):
    return dict(handMmS=distance_mm(a[1], b[1])/dt, shoulderMmS=distance_mm(a[0], b[0])/dt,
                armWorldDegS=(b[2]-a[2])/dt, pitchDegS=(b[3]-a[3])/dt)


def summarize(samples, frames, ramp, lp, local, times):
    indices = [239, 240, 240, 240, 241]
    require([r['t'] for r in samples] == times and [r['i'] for r in samples] == indices,
            'Actual playheads or indices differ')
    for row in samples:
        f = frames[row['i']]
        require(row['depth'] == f['pelvisDropMm'] and
                row['matrices'] == [f['matrices'][i] for i in SLOTS], 'Live key mismatch')
    states, markers = zip(*(live(row, local) for row in samples))
    keys, errors, angles = [], [], []
    for pos in (0, 1, 4):
        i = indices[pos]
        m = arm.measure(samples[pos], frames[i], ramp[i], lp[i], .62, local)
        errors.append(m['maxTrunkAnchorErrorMm'])
        angles.append(abs(m['pitchErrorDeg']))
        rec = dict(index=i, rampPitchDeg=m['rampPitchDeg'], lpPitchDeg=m['lpPitchDeg'],
                   livePitchDeg=m['actualPitchDeg'], rampArmWorldDeg=m['rampWorldDeg'],
                   liveArmWorldDeg={}, liveRelativeDeg={})
        for side, values in m['sides'].items():
            errors.extend(values['errorsMm'].values())
            angles.extend(map(abs, values['errorsDeg'].values()))
            rec['liveArmWorldDeg'][side] = values['worldDeg']
            rec['liveRelativeDeg'][side] = values['relativeDeg']
        keys.append(rec)
    drift = max(distance_mm(markers[j][k], markers[1][k]) for j in (2, 3) for k in local)
    require(drift == 0 and samples[1]['matrices'] == samples[2]['matrices'] == samples[3]['matrices'],
            'Hold not fixed')
    intervals = {}
    for label, a, b in [('in', 0, 1), ('hold', 1, 3), ('out', 3, 4)]:
        dt = samples[b]['t']-samples[a]['t']
        interval = dict(dtS=dt)
        for name, rows, use_lp in [('ramp', ramp, False), ('lp', lp, True)]:
            x, y = (reference(rows[indices[j]], use_lp) for j in (a, b))
            interval[name] = secant(x, y, dt)
        for side in SIDES:
            interval[side] = secant(states[a][side], states[b][side], dt)
        intervals[label] = interval
    # Compare the implied hand travel over the correct interval with the LP chord.
    def mismatch(speed):
        out = intervals['out']
        return abs(speed-out['lp']['handMmS'])*out['dtS']
    wrong_dt = samples[4]['t']-samples[1]['t']
    negative = dict(dtS=wrong_dt, factor=wrong_dt/intervals['out']['dtS'])
    for side in SIDES:
        bad = secant(states[1][side], states[4][side], wrong_dt)
        positive = mismatch(intervals['out'][side]['handMmS'])
        negative[side] = dict(**bad, correctErrorMm=positive, ignoredErrorMm=mismatch(bad['handMmS']))
        require(positive < arm.EPS_MM <= negative[side]['ignoredErrorMm'], 'Hold control inconclusive')
    negative['ramp'] = secant(reference(ramp[240], False), reference(ramp[241], False), wrong_dt)
    return dict(timesS=[s['t'] for s in samples], indices=indices, exactMatricesPerSample=len(SLOTS),
                maxAnchorOrVectorErrorMm=max(errors), maxAngleErrorDeg=max(angles), keys=keys,
                heldMarkerCount=len(local), maxHeldDriftMm=drift, secants=intervals,
                ignoredHoldOffline=negative)


def run(path):
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == arm.ZIP, 'Private ZIP SHA-256 mismatch')
    manifest = Path(__file__).with_name('manifest.json').read_bytes()
    require(hashlib.sha256(manifest).hexdigest() == arm.MANIFEST and
            json.loads(manifest)['browser']['zipSha256'] == arm.ZIP, 'Manifest mismatch')
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        inputs = load_inputs(archive)
        browser, samples = observe(archive, inputs[-1])
    return dict(build=arm.BUILD, zipSHA256=arm.ZIP, manifestSHA256=arm.MANIFEST,
                source=PIN, rampBlob=BLOBS['trunk_arms'], lpBlob=BLOBS['lumbopelvic'],
                armSlots=SIDES, lumbarSlot=arm.L1, thoraxSlot=arm.THORAX, browser=browser,
                markerCheckMm=arm.EPS_MM, **summarize(samples, *inputs))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('zip', type=Path)
    print(json.dumps(run(parser.parse_args().zip), allow_nan=False, indent=1))
