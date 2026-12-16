"""Controlled ticks of the real B-s3soft + LP2 viewer. Only scalar evidence on stdout."""
import argparse
import hashlib
import io
import json
import math
from pathlib import Path
import zipfile

import numpy as np
from playwright.sync_api import sync_playwright

from . import build
from c07s.build import chain, payload
from c07s.lp2_preflight import check

BASE = '56f095c74a9af70a5d6ab3796c7ba8d635734cc8'
ZIP = '571a9e7dce273f34b92ff22ffa4686959208c697b73112e3b2c79843c7542f1c'
STEPS_MS = (5, 1, .25)
ENTRY = 'http://127.0.0.1/index.html'
REMOVAL = b',"holdUntil":2.5'

# As in c07s/upper_hold.py at beaa4e7, intercept only the named tick and
# the clock origin of the trusted Play click. Keep the actual render calls.
CLOCK = """button => {
  const native = window.requestAnimationFrame;
  let pending, trusted = false, id = 0;
  window.requestAnimationFrame = fn => {
    if (fn.name !== 'tick') return native.call(window, fn);
    if (pending) throw Error('Extra tick');
    pending = fn;
    return ++id;
  };
  button.addEventListener('click', e => {
    trusted = e.isTrusted;
    Object.defineProperty(performance,'now',{value:()=>0,configurable:true});
  },{capture:true,once:true});
  button.addEventListener('click',()=>{delete performance.now},{once:true});
  window.probeTick = ms => {
    if (!trusted || !pending || Object.hasOwn(performance,'now')) throw Error('Clock setup');
    const tick = pending; pending = null;
    tick(ms);
    const s = getCtReplayState();
    if (!pending || !s.playing || s.playbackTime !== ms/1000 ||
        !s.drawCalls || !s.triangles || s.matrices.length !== 160) throw Error('Tick state');
    return {ms, t:s.playbackTime, i:s.index, depth:s.depthMm, matrices:s.matrices};
  };
}"""


def archive_bytes(path):
    raw = path.read_bytes()
    check(hashlib.sha256(raw).hexdigest() == ZIP, 'diagnostic ZIP SHA-256 mismatch')
    return raw


def times(frames):
    a, b, c = frames[239:242]
    check((a['t'], b['t'], b['holdUntil'], c['t']) ==
          (1.912775928478405, 2, 2.5, 2.587224071521595), 'boundary keys')
    return sorted([a['t']*1000, 2000, 2250, 2500, c['t']*1000] +
                  [edge+sign*h for edge in (2000, 2500) for sign in (-1, 1) for h in STEPS_MS])


def sample_page(browser, archive, stamps, negative):
    context = browser.new_context(viewport={'width': 480, 'height': 480}, service_workers='block')
    names = {ENTRY[:-10]+name: name for name in archive.namelist()
             if name == 'index.html' or name.endswith('.js')}
    errors, served = [], set()

    def route(r):
        name = names.get(r.request.url)
        if not name or r.request.method != 'GET':
            errors.append('unexpected request')
            return r.abort()
        body = archive.read(name)
        if negative and name == 'replay-data.js':
            check(body.count(REMOVAL) == 1, 'negative control requires one hold')
            body = body.replace(REMOVAL, b'')
        r.fulfill(status=200, body=body, headers={'Cache-Control': 'no-store'},
                  content_type='text/html; charset=utf-8' if name == 'index.html'
                  else 'application/javascript; charset=utf-8')
        served.add(name)

    context.route('**/*', route)
    page = context.new_page()
    page.on('pageerror', lambda _: errors.append('page error'))
    try:
        response = page.goto(ENTRY, timeout=90000)
        check(response.status == 200 and response.body() == archive.read('index.html')
              and served == set(names.values()), 'incomplete loopback entry')
        check(page.evaluate("""() => {
          const s=getCtReplayState();
          return s.playbackTime===0 && !s.playing && s.index===0 && s.frameCount===481;
        }"""), 'standing state')
        check(page.evaluate('CT_REPLAY.frames[240].holdUntil ?? null') == (None if negative else 2.5),
              'unexpected hold flag')
        play = page.locator('#play')
        play.evaluate(CLOCK)
        play.click(timeout=90000)
        samples = [page.evaluate('ms=>probeTick(ms)', stamp) for stamp in stamps]
        renderer = page.evaluate("""() => {
          const gl=document.querySelector('canvas').getContext('webgl2');
          const ext=gl.getExtension('WEBGL_debug_renderer_info');
          return !gl.isContextLost() && ext && gl.getParameter(ext.UNMASKED_RENDERER_WEBGL);
        }""")
        check(renderer and not errors, 'WebGL, script or request failure')
        return renderer, samples
    finally:
        context.close()


def observe(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as z, sync_playwright() as pw:
        check(hashlib.sha256(z.read('viewer.js')).hexdigest() == build.VIEWER, 'viewer mismatch')
        stamps = times(payload(z)['frames'])
        browser = pw.chromium.launch(executable_path='/usr/bin/chromium',
                                     args=['--use-angle=swiftshader', '--enable-unsafe-swiftshader'])
        try:
            renderer, live = sample_page(browser, z, stamps, False)
            other, control = sample_page(browser, z, [2000, 2250], True)
            check(renderer == other, 'renderer changed')
            env = dict(chromium=browser.version, renderer=renderer, entry=ENTRY, trustedPlay=True,
                       clock='controlled tick milliseconds', externalPageRequests=0)
            return env, live, control
        finally:
            browser.close()


ARMS = {'left': (42, 45), 'right': (72, 75)}
LUMBAR = (106, 105, 104, 103, 102)
PELVIS = (107, 127, 128)
TRACKED = [42, 45, 72, 75, *LUMBAR, *PELVIS]


def matrices(values):
    m = np.asarray(values, dtype=float)
    check(m.shape == (160, 16) and np.isfinite(m).all(), 'invalid world matrices')
    return m.reshape(160, 4, 4).transpose(0, 2, 1)


def landmarks(leg, lp, geom):
    """Explicit sagittal world points for registration and checks at real keys only."""
    marks = {}
    for side, (humerus, capitate) in ARMS.items():
        marks[side+'Shoulder'] = (humerus, np.r_[lp['shoulder'], 0.])
        marks[side+'Hand'] = (capitate, np.r_[lp['hand'], 0.])
    links = chain(lp, geom)
    marks['S1'] = (106, links[0][0])
    for j, slot in enumerate(LUMBAR):
        marks['L'+str(5-j)] = (slot, links[j][1])
    marks['sacralS1'] = (107, np.r_[lp['S1'], 0.])
    mid = np.mean([leg['pelvis']['hip_centre_'+s] for s in ARMS], axis=0)
    for slot in (127, 128):
        marks['midHip'+str(slot)] = (slot, mid)
    return marks


def registration(data, geom):
    def read(commit, path):
        return build.pf.blob(commit, path, build.SUPPORT[commit, path])
    with zipfile.ZipFile(io.BytesIO(read(build.SHELL, 'frontal-chain-c05/squat-r5-frontal-c05.zip'))) as z:
        base = payload(z)
    prefix = build.pf.PREFIX
    lp = json.loads(read(build.REG, prefix+'lumbopelvic_r5.json'))['rows']['control_95_5'][0]
    leg = json.loads(read(build.REG, prefix+'squat_frames_v5d_r5.json'))['frames'][0]
    check(lp['t'] == leg['t'] == base['frames'][0]['t'] == 0, 'standing registration')
    check(data['meshes'] == base['meshes'], 'c05 slot order')
    check([json.loads(data['meshes'][i]['id'])[2] for i in TRACKED] ==
          ['LA1H', 'LA3C', 'RA1H', 'RA3C', 'lumbar5', 'lumbar4', 'lumbar3', 'lumbar2',
           'lumbar1', 'sacrum', 'pelvis', 'pelvis'], 'marker bodies')
    m0 = matrices(base['frames'][0]['matrices'])
    local = {k: (slot, np.linalg.solve(m0[slot], np.r_[xyz, 1.]))
             for k, (slot, xyz) in landmarks(leg, lp, geom).items()}
    axes = {i: np.linalg.solve(m0[i], [0., 1., 0., 0.]) for i in (102, 107)}

    def live(m):
        points = {k: (m[slot] @ v)[:3] for k, (slot, v) in local.items()}
        def turn(i):
            x, y = (m[i] @ axes[i])[:2]
            return math.degrees(math.atan2(x, y))
        angles = dict(pelvis=lp['pelvis_pitch_deg']+turn(107),
                      lumbar=lp['lumbar_flex_deg']+turn(102)-turn(107))
        for side in ARMS:
            dx, dy = (points[side+'Hand'] - points[side+'Shoulder'])[:2]
            angles[side+'Arm'] = math.degrees(math.atan2(dx, -dy))
        return points, angles
    return live


def changes(a, b):
    p, angles = a
    q, other = b
    return ({n: math.dist(p[n], q[n])*1000 for n in p},
            {n: other[n]-angles[n] for n in angles})


def matrix_deltas(m, bottom):
    changed = np.any(m != bottom, axis=(1, 2))
    delta = (m-bottom)[TRACKED]
    return [int(changed.sum()), int(changed[TRACKED].sum()),
            float(np.max(np.abs(delta[:, :3, :3]))),
            float(np.max(np.linalg.norm(delta[:, :3, 3], axis=1))*1000)]


def rates(a, b, observations, seconds):
    dt = seconds[b]-seconds[a]
    check(dt > 0, 'non-positive observed interval')
    mm, deg = changes(observations[a], observations[b])
    return dict(fromMs=a, toMs=b, actualDtS=dt,
                mmPerS={k: round(v/dt, 9) for k, v in mm.items()},
                degPerS={k: round(v/dt, 9) for k, v in deg.items()})


def summarize(raw, env, live, control):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        data = payload(z)
    selected = build.select()
    check(data['inputProvenance'] == json.loads(selected.provenance), 'source provenance')
    legs, arms, lp, geom = selected.tables()
    frames = data['frames']
    marker = registration(data, geom)
    check([s['ms'] for s in live] == times(frames) and [s['ms'] for s in control] == [2000, 2250],
          'incomplete sampling')
    check(all(s['t'] == s['ms']/1000 for s in live+control), 'playhead mismatch')
    sec = {s['ms']: s['t'] for s in live}
    world = {s['ms']: matrices(s['matrices']) for s in live}
    obs = {t: marker(m) for t, m in world.items()}
    bottom = world[2000]
    samples, keys = [], []
    held = [s for s in live if 2 <= s['t'] <= 2.5]
    for s in live:
        t, ms = s['t'], s['ms']
        i = 239 if t < 2 else 240 if t < frames[241]['t'] else 241
        check(s['i'] == i, 'unexpected viewer index')
        delta = matrix_deltas(world[ms], bottom)
        samples.append([ms, t, i, *delta])
        if t == frames[i]['t']:
            check(s['matrices'] == frames[i]['matrices'] and s['depth'] == frames[i]['pelvisDropMm']
                  and t == lp[i]['t'] == arms[i]['t'] == legs['frames'][i]['t'], 'real key mismatch')
            target = landmarks(legs['frames'][i], lp[i], geom)
            angles = dict(pelvis=lp[i]['pelvis_pitch_deg'], lumbar=lp[i]['lumbar_flex_deg'],
                          leftArm=arms[i]['shoulder_flexion_deg'], rightArm=arms[i]['shoulder_flexion_deg'])
            mm, deg = changes(({k: v for k, (_, v) in target.items()}, angles), obs[ms])
            check(max(mm.values()) < 1e-5, 'registered key marker error')  # c07s/audit.py
            keys.append(dict(index=i, exportSeconds=frames[i]['t'], actualSeconds=t, equalMatrices=160,
                             maxPointErrorMm=max(mm.values()), maxAngleErrorDeg=max(map(abs, deg.values()))))
    check([k['index'] for k in keys] == [239, 240, 241], 'key coverage')
    drift = max(max(changes(obs[2000], obs[s['ms']])[0].values()) for s in held)
    check(len(held) == 9 and drift == 0 and all(np.array_equal(world[s['ms']], bottom)
          and s['depth'] == frames[240]['pelvisDropMm'] for s in held), 'hold drift')
    edges, inside = [], []
    for h in STEPS_MS:
        check(not np.array_equal(world[2000-h], bottom) and not np.array_equal(world[2500+h], bottom),
              'missing approach or departure')
        start = rates(2000, 2000+h, obs, sec)
        end = rates(2500-h, 2500, obs, sec)
        inside.extend([start, end])
        edges.append(dict(stepMs=h, approach=rates(2000-h, 2000, obs, sec),
                          insideStartDtS=start['actualDtS'], insideEndDtS=end['actualDtS'],
                          departure=rates(2500, 2500+h, obs, sec)))

    a, b = control
    ma, mb = [matrices(r['matrices']) for r in control]
    neg_mm, neg_deg = changes(marker(ma), marker(mb))
    check(a['i'] == b['i'] == 240 and np.array_equal(ma, bottom)
          and not np.array_equal(mb, bottom) and min(neg_mm.values()) > 0
          and b['depth'] < a['depth'], 'missed no-hold control')
    negative = dict(removed='holdUntil', actualSeconds=[a['t'], b['t']], indices=[a['i'], b['i']],
                    depthDeltaMm=b['depth']-a['depth'], matrixDeltas=matrix_deltas(mb, bottom),
                    shiftMm=neg_mm, changeDeg=neg_deg)
    return dict(build=BASE, zipSha256=ZIP, viewerSha256=build.VIEWER, browser=env, tracked=TRACKED,
                exactKeys=keys, sampleColumns=['requestedMs', 'actualSeconds', 'index',
                'changedOf160', 'changedTracked', 'maxTrackedLinearElementDelta',
                'maxTrackedTranslationNormMm'], samples=samples,
                hold=dict(samples=len(held), equalMatricesPerSample=160, maxMarkerDriftMm=drift,
                          maxInsideMmPerS=max(v for r in inside for v in r['mmPerS'].values()),
                          maxInsideDegPerS=max(abs(v) for r in inside for v in r['degPerS'].values())),
                edges=edges, temporaryNoHold=negative)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('zip', type=Path)
    args = parser.parse_args()
    raw = archive_bytes(args.zip)
    print(json.dumps(summarize(raw, *observe(raw)), allow_nan=False, indent=2))


if __name__ == '__main__':
    main()
