"""Two real UI poses, c07s virtual arm markers and sagittal reference frames."""
import argparse
import hashlib
import io
import json
import math
import tempfile
import zipfile
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import numpy as np
from playwright.sync_api import sync_playwright
from build import PIN, BLOBS, base, payload, source

BUILD = 'e2ff8610f7ae7a05cd8df418d4fe26fcaa8c7ca2'
ZIP = '4ed958ad87af63d93f3b952bd9983042b554972ccf9127e204ef995b795ccc35'
MANIFEST = '797af5b24fbc2a721998a72946dedf3d27822133eebc33c97f35683d3cd4544f'
REF_BLOB = '0de37631ba7479eb6f0c37a2c475519e8ebd4657'
C05_BLOB = 'bdb796e4981658004197f34541ecdd5084b69aea'
SIDES = {'left': (42, 45), 'right': (72, 75)}
L1, THORAX = 102, 159
SLOTS = [42, 45, 72, 75, L1, THORAX]
CASES = [('standing', 0, 0.0), ('bottom', 240, 2.0)]
EPS_MM = 1e-5  # Existing c07s/audit.py registered-marker check at exact keys.


def require(condition, message):
    if not condition:
        raise ValueError(message)


def checked_blob(commit, path, expected):
    raw = base.blob(commit, path)
    require(hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest() == expected, 'Git object mismatch')
    return raw


def matrix(values):
    return np.asarray(values, dtype=float).reshape((4, 4), order='F')


def point(xy):
    return np.array([xy[0], xy[1], 0.0])


def registrations(meshes):
    # Register once in c05 standing space, before looking at the measured poses.
    old = checked_blob(base.BASE, 'frontal-chain-c05/squat-r5-frontal-c05.zip', C05_BLOB)
    with zipfile.ZipFile(io.BytesIO(old)) as archive:
        c05 = payload(archive)
    ref = json.loads(checked_blob(base.SOURCE, base.PREFIX+'lumbopelvic_r5.json',
                                  REF_BLOB))['rows']['control_95_5'][0]
    require(ref['t'] == c05['frames'][0]['t'] == 0, 'Standing reference mismatch')
    roles = ['LA1H', 'LA3C', 'RA1H', 'RA3C', 'lumbar1', 'sternum']
    for i, role in zip(SLOTS, roles, strict=True):
        require(meshes[i] == c05['meshes'][i] and json.loads(meshes[i]['id'])[2] == role,
                'Unexpected marker registration')
    def local(i, key):
        world = np.r_[point(ref[key]), 1.]
        return np.linalg.solve(matrix(c05['frames'][0]['matrices'][i]), world)
    slots = [(i, key) for pair in SIDES.values() for i, key in zip(pair, ('shoulder', 'hand'))]
    slots += [(L1, 'L1'), (THORAX, 'L1'), (THORAX, 'shoulder')]
    return {(i, key): local(i, key) for i, key in slots}


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def observe(archive):
    """No clock override, seeks via buttons, no captures or viewer edits."""
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        root = Path(tmp)
        archive.extractall(root)
        with ThreadingHTTPServer(('127.0.0.1', 0), partial(Quiet, directory=tmp)) as server:
            Thread(target=server.serve_forever, daemon=True).start()
            origin = f'http://127.0.0.1:{server.server_port}/'
            browser = pw.chromium.launch(executable_path='/usr/bin/chromium',
                args=['--no-sandbox', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'])
            page = browser.new_page(viewport={'width': 480, 'height': 480})
            external, errors = [], []
            def allow_local(route):
                if route.request.url.startswith(origin):
                    route.continue_()
                else:
                    external.append(True)
                    route.abort()
            page.route('**/*', allow_local)
            entry = 'loopback index.html'
            page.on('pageerror', lambda _: errors.append(True))
            page.goto(origin+'index.html', timeout=90000)
            page.wait_for_function("typeof getCtReplayState==='function'", timeout=90000)
            observed = []
            for name, index, t in CASES:
                button = page.locator('#'+name)
                button.evaluate("""b => b.addEventListener('click', e => {
                  window.__armClick = [b.id,e.isTrusted];
                }, {once:true,passive:true})""")
                button.click(timeout=90000)
                s = page.evaluate("""ids => {
                  const s=getCtReplayState();
                  return {click:window.__armClick,i:s.index,t:s.playbackTime,depth:s.depthMm,
                          playing:s.playing, draws:s.drawCalls,
                          matrices:ids.map(i=>s.matrices[i])};
                }""", SLOTS)
                require(s['click'] == [name, True] and s['i'] == index and s['t'] == t and
                        not s['playing'] and s['draws'] > 0, 'Button did not reach the requested key')
                observed.append(s)
            renderer = page.evaluate("""() => {
              const gl=document.querySelector('canvas').getContext('webgl2');
              const ext=gl.getExtension('WEBGL_debug_renderer_info');
              return gl.isContextLost()?null:gl.getParameter(ext.UNMASKED_RENDERER_WEBGL);
            }""")
            require(renderer and not external and not errors, 'Viewer or network error')
            platform = dict(entry=entry, chromium=browser.version, renderer=renderer, externalRequests=0)
            browser.close()
            server.shutdown()
            return platform, observed


def angle(x, y):
    return math.degrees(math.atan2(x, y))


def world(v):
    return angle(v[0], -v[1])


def distance_mm(a, b):
    return 1000 * math.dist(a, b)


def measure(sample, exported, ramp, lp, length, local):
    actual = {i: matrix(a) for i, a in zip(SLOTS, sample['matrices'], strict=True)}
    require(all(np.array_equal(m, matrix(exported['matrices'][i])) for i, m in actual.items()),
            'Runtime differs from exported key')
    def at(i, key):
        return (actual[i] @ local[i, key])[:3]
    lumbar = at(L1, 'L1')
    chest = at(THORAX, 'shoulder') - at(THORAX, 'L1')
    pitch = angle(chest[0], chest[1])
    a = ramp['shoulder_flexion_deg']
    p = ramp['trunk_pitch_deg']
    q = lp['trunk_up_deg']
    rv = np.subtract(ramp['hand'], ramp['shoulder'])
    lv = point(lp['hand']) - point(lp['shoulder'])
    require(sample['t'] == exported['t'] == ramp['t'] == lp['t'] and
            sample['depth'] == ramp['drop_mm'] == lp['drop_mm'] and
            exported['trunkDeg'] == q and lp['theta_target_deg'] == p,
            'Source rows do not match the measured key')
    torso_errors = [distance_mm(lumbar, point(lp['L1'])),
                     distance_mm(at(THORAX, 'L1'), point(lp['L1'])),
                     distance_mm(at(THORAX, 'shoulder'), point(lp['shoulder']))]
    require(max(torso_errors) < EPS_MM, 'Thorax reference mismatch')
    rows = {}
    for side, (i, j) in SIDES.items():
        shoulder, hand = at(i, 'shoulder'), at(j, 'hand')
        v = hand - shoulder
        w = world(v)
        # Signed angle from the measured down-trunk axis to the arm.
        dx, dy = -chest[:2]
        relative = angle(dx*v[1]-dy*v[0], dx*v[0]+dy*v[1])
        errors = dict(shoulder=distance_mm(shoulder, point(lp['shoulder'])),
                      hand=distance_mm(hand, point(lp['hand'])),
                      armVsRamp=distance_mm(v, rv), armVsLP=distance_mm(v, lv),
                      trunkClosure=distance_mm(shoulder-lumbar, chest))
        require(max(errors.values()) < EPS_MM, 'Registered anchor or vector mismatch')
        # Offline counterfactual only. Treat a as a trunk-relative angle.
        wrong = math.radians(a-pitch)
        bad = length*np.array([math.sin(wrong), -math.cos(wrong), 0.])
        miss = distance_mm(shoulder+bad, point(lp['hand']))
        rows[side] = dict(vectorMm=(1000*v).tolist(), lengthMm=1000*math.hypot(*v),
            worldDeg=w, relativeDeg=relative, errorsMm=errors,
            errorsDeg=dict(worldVsRamp=w-a, worldVsLP=w-world(lv), relativeVsLP=relative-(a+q),
                           relativeIdentity=relative-(w+pitch)),
            rampMinusLPShoulderDistanceMm=distance_mm(shoulder, ramp['shoulder']),
            relativeMinusRampContextDeg=relative-(a+p),
            wrongLocal=dict(predictedWorldDeg=a-pitch, worldErrorDeg=world(bad)-w,
                            handErrorMm=miss, detected=miss >= EPS_MM))
    return dict(t=sample['t'], index=sample['i'], click=sample['click'], exactRuntimeMatrices=len(actual),
                rampWorldDeg=a, rampVectorDeg=world(rv), rampPitchDeg=p, rampRelativeDeg=a+p,
                lpWorldDeg=world(lv), lpPitchDeg=q, lpRelativeDeg=a+q,
                actualPitchDeg=pitch, pitchErrorDeg=pitch-q, maxTrunkAnchorErrorMm=max(torso_errors),
                sides=rows)


def main(path):
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == ZIP, 'Private ZIP SHA-256 mismatch')
    manifest = Path(__file__).with_name('manifest.json').read_bytes()
    require(hashlib.sha256(manifest).hexdigest() == MANIFEST and
            json.loads(manifest)['browser']['zipSha256'] == ZIP, 'Manifest mismatch')
    require(__debug__, 'Run with source blob checks enabled (no -O)')
    arms = source('trunk_arms')
    ramp = [r for r in arms['rows'] if r['schedule'] == 'arms_forward_ramp']
    lp = source('lumbopelvic')['rows']['candidate']
    length = arms['lengths']['arm_length_m']
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        report, data = json.loads(z.read('mvp-report.json')), payload(z)
        require(report['source'] == data['sourceCommit'] == PIN and report['blobs'] == BLOBS and
                report['base'] == base.BASE and report['registration'] == base.SOURCE and
                report['arm'] == 'arms_forward_ramp' and report['lumbar'] == 'candidate' and
                len(ramp) == len(lp) == len(data['frames']) == 481 and length == .62, 'Build mismatch')
        local = registrations(data['meshes'])
        browser, samples = observe(z)
    rows = [measure(s, data['frames'][s['i']], ramp[s['i']], lp[s['i']], length, local) for s in samples]
    out = dict(build=BUILD, zipSHA256=ZIP, manifestSHA256=MANIFEST, pin=PIN,
               rampBlob=BLOBS['trunk_arms'], lpBlob=BLOBS['lumbopelvic'],
               registrationCommit=base.SOURCE, registrationBlob=REF_BLOB,
               c05Commit=base.BASE, c05Blob=C05_BLOB, armSlots=SIDES,
               lumbarSlot=L1, thoraxSlot=THORAX, browser=browser, markerCheckMm=EPS_MM, samples=rows)
    require(all(r['wrongLocal']['detected'] for s in rows for r in s['sides'].values()),
            'World-as-local control was not detected')
    print(json.dumps(out, allow_nan=False, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('zip', type=Path)
    main(parser.parse_args().zip)
