"""SHOULDER-01. In-memory pivot substitutions on one pinned replay. Scalar output only."""
import argparse
from hashlib import sha256
import io
import json
from pathlib import Path
from subprocess import run
from zipfile import ZipFile

import numpy as np
from scipy.optimize import least_squares

from . import audit, surfaces
from .pivot_surfaces import sweep
from .audit import mm, require

ORACLE = 'c7bc73d76b3b766d51ddb4579bad5b9bc4401a3d'
REPORT = 'ee027ddab3cf3526b10d675812c10822a0a1cf4808286eedae54b56eeedfca76'
THREE = '1e71e71b8384bdd161d29b0ccb2663b81535612d55df393ed01a344a8aa9218b'
# #7784443698. Same B replay and surfaces, phase-matched, not the same viewer.
QA = {'left': (190, 190, 100.520, 100.376), 'right': (208, 208, 89.414, 89.286)}
SAMPLES = [0, 81, 113, 240, 367, 399, 480]


def pinned(raw, digest, what):
    require(sha256(raw).hexdigest() == digest, what + ' SHA-256')
    return raw


def fit(mesh, gh):
    """#7784196588. Once per side, after the existing loader's one local reflection."""
    p, f = mesh
    ids = np.unique(f[:48])
    require(len(ids) == 36, 'H0-47 vertex count')
    v = p[ids] * 1000
    opt = least_squares(lambda x: np.linalg.norm(v-x[:3], axis=1)-x[3],
                        np.r_[gh[:3]*1000, 25.], bounds=([-np.inf]*3+[0.], np.inf),
                        ftol=1e-12, xtol=1e-12, gtol=1e-12)
    q = np.r_[opt.x[:3]/1000, 1.]
    stats = [opt.x[3], np.sqrt(np.mean(opt.fun**2)), mm(q-gh)]
    require(opt.success and np.allclose(stats, [23.369758, .370223, 2.432],
                                        rtol=0, atol=.0005), 'fit / GH0 / units')
    return q, dict(zip(('radiusMm', 'inSampleRmsMm', 'fromGH0mm'), stats, strict=True))


def key_shift(h, s, anchor):
    # A fixed anchor in the H frame follows its standing position carried by S.
    delta = (s @ np.linalg.solve(s[0], h[0] @ anchor) - h @ anchor)[:, :3]
    require(np.max(abs(delta[:, 2])) < 1e-10 and np.max(abs(delta[[0, -1]])) < 1e-10,
            'planar motion / closure')
    delta[:, 2] = 0
    delta[[0, -1]] = 0
    return delta


def arm_slots(meshes, side, i):
    slots = [n for n, mesh in enumerate(meshes) if mesh['group'] in ('arm', 'hand')
             and json.loads(mesh['id'])[1] == side]
    require(slots == list(range(i, i+30)) and all(meshes[n]['mirrorZ'] is (side == 'left')
            for n in slots) and meshes[i+3]['group'] == 'hand'
            and json.loads(meshes[i+3]['id'])[2] == side[0].upper()+'A3C', 'arm/hand IDs')
    return slice(i, i+30)


def check_move(orig, trial, slots, shift):
    d = trial-orig
    d[:, slots, :3, 3] -= shift[:, None]
    require(np.max(abs(d)) < 1e-13 and np.array_equal(orig[:, :, :, :3], trial[:, :, :, :3]),
            'arm/hand translation only')


def sample_clock(frames):
    t = np.array([f['t'] for f in frames])
    start = np.array([f.get('holdUntil', f['t']) for f in frames[:-1]])
    require(len(t) == 481 and np.array_equal(np.flatnonzero(start != t[:-1]), [240])
            and t[240] == 2 and start[240] == 2.5 and (start < t[1:]).all(), 'hold / clock')
    return (start+t[1:])/2


# Execute only the pinned player's TRS, equality shortcut and clock expressions in Node.
# Frames, geometries and candidate coordinates never go to disk or into the report.
JS = r"""
const {lib, viewer, frames, times} = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
const lines = viewer.split('\n');
const part = (a,b) => lines.slice(a-1,b).join('\n');
const program = lib + '\n' + part(204,209) + `
  const objects = frames[0].matrices.map(() => ({matrix:new THREE.Matrix4()}));
  function phase(next, playbackTime) { ${part(261,263)} return alpha; }
  if (phase(240, 2.25) !== 0) throw Error("hold");
  times.map((time, i) => {
    const alpha = phase(i,time), frame = frames[i], next = frames[i+1];
    if (Math.abs(alpha - .5) > 1e-10) throw Error("phase");
    ${part(222,230)}
    return objects.map(o => o.matrix.toArray());
  });
`;
const mid = require('node:vm').runInNewContext(program, {frames,times});
process.stdout.write(JSON.stringify(mid));
"""


def interleave(keys, frames, times, scripts):
    payload = [dict(t=f['t'], holdUntil=f.get('holdUntil'), matrices=m.swapaxes(1, 2).reshape(-1, 16).tolist())
               for f, m in zip(frames, keys, strict=True)]
    proc = run(['node', '-e', JS], capture_output=True, timeout=45,
               input=json.dumps(dict(**scripts, frames=payload, times=times.tolist()), allow_nan=False).encode())
    require(proc.returncode == 0, 'pinned viewer TRS / phase / Node')
    mid = np.array(json.loads(proc.stdout)).reshape(len(times), -1, 4, 4).swapaxes(2, 3)
    require(mid.shape == keys[:-1].shape and np.isfinite(mid).all(), 'midpoint shape')
    result = np.empty((len(keys)*2-1, *keys.shape[1:]))
    result[::2], result[1::2] = keys, mid
    return result


def travel(h, s, q):
    path = np.linalg.inv(s) @ h @ q
    return mm(path - path[0])


def arm_metrics(poses, ref, shift, marker, gh, axis, angles, rod):
    h, s, _, hand, _ = poses
    require(np.array_equal(poses[:, :, :, :3], ref[:, :, :, :3])
            and np.array_equal(poses[[1, 2, 4]], ref[[1, 2, 4]]), 'angles and girdle')
    delta = hand[:, :3, 3]-ref[3, :, :3, 3]
    require(np.max(abs(delta[::2]-shift)) < 1e-12 and
            np.max(abs(delta[1::2]-(shift[1:]+shift[:-1])/2)) < 1e-12 and
            np.max(abs(delta-(h[:, :3, 3]-ref[0, :, :3, 3]))) < 1e-12, 'capitate shift')
    drift, legacy = travel(h, s, marker), travel(h, s, gh)
    radius = 1000*np.linalg.norm((h[0] @ marker - axis)[:2])
    chord = 2*radius*abs(np.sin(np.deg2rad(angles)/2))
    require(np.max(abs(chord-drift[::2])) < 1e-5, 'fixed marker / pivot chord')
    # The LP endpoint is a virtual rod. Its mismatch is not a wrist landmark.
    reach = rod+delta[::2, :2]
    tilt = np.rad2deg(np.arctan2(reach[:, 0], -reach[:, 1]))
    length = np.linalg.norm(reach, axis=1)*1000
    rows = np.column_stack((drift[::2], mm(delta[::2]), length, tilt))[SAMPLES]
    angle_error = np.max(abs(tilt-np.rad2deg(np.arctan2(rod[:, 0], -rod[:, 1]))))
    summary = dict(radiusToH047mm=radius, minLPReachMm=length.min(), maxLPReachMm=length.max(),
                   maxLPDirectionChangeDeg=angle_error)
    for label, off in [('keys', 0), ('midpoints', 1)]:
        summary[label] = dict(maxH047mm=drift[off::2].max(), maxGH0mm=legacy[off::2].max(),
                              maxHandShiftMm=mm(delta[off::2]).max())
    return summary, rows


def unchanged(poses, angles, lp, rod):
    h, s, c, _, trunk = poses
    for fixed in (s, c):
        rel = np.linalg.inv(trunk) @ fixed
        require(np.max(abs(rel[::2]-rel[0])) < 1e-10 and
                np.max(abs(rel[1::2]-rel[0])) < 1e-6, 'girdle relative to trunk')
    world = h @ np.linalg.inv(h[0])
    turn = np.rad2deg(np.arctan2(world[:, 1, 0], world[:, 0, 0]))
    hs = audit.angle(s, h)
    require(np.max(abs(hs[::2]-abs(angles))) < 1e-6 and
            np.max(abs(turn[::2]-np.rad2deg(np.arctan2(rod[:, 0], -rod[:, 1])))) < 1e-6 and
            np.max(abs(np.linalg.norm(rod, axis=1)-.62)) < 1e-8, 'angle / LP rod')
    stationary = np.linalg.solve(h[0], lp)
    require(travel(h, s, stationary)[::2].max() < 1e-6, 'LP axis')
    return np.column_stack((turn[::2], hs[::2]))[SAMPLES]


def side_report(side, data, m, geo, gh, lp, angles, rod, times, scripts, prior):
    i, j, k = audit.SIDES[side]
    slots = arm_slots(data['meshes'], side, i)
    marker, stats = fit(geo[i], gh)
    result = dict(fit=stats)
    baseline = original = None
    for name, anchor in [('LP', None), ('GH0', gh), ('H047', marker)]:
        shift = np.zeros((len(m), 3)) if anchor is None else key_shift(m[:, i], m[:, j], anchor)
        trial = m.copy()
        trial[:, slots, :3, 3] += shift[:, None]
        check_move(m, trial, slots, shift)
        poses = interleave(trial[:, [i, j, k, i+3, audit.CHEST]], data['frames'], times,
                           scripts).swapaxes(0, 1)
        if anchor is None:
            original = poses
            result['worldAndRelativeDeg'] = unchanged(poses, angles, lp, rod).tolist()
        axis = lp if anchor is None else m[0, i] @ anchor
        metrics, rows = arm_metrics(poses, original, shift, marker, gh, axis, angles, rod)
        hits, contacts, dist = sweep((geo[i], geo[j], geo[k]), poses[:3], [2*n for n in SAMPLES],
                                     prior if anchor is None else None, QA[side], baseline)
        if anchor is None:
            baseline = hits
            require(all(abs(metrics[key]['maxH047mm'] - expected) < .0005
                        for key, expected in zip(('keys', 'midpoints'), QA[side][2:], strict=True)),
                    'QA H0-47 drift')
            expected = [2.42, 35.04, 69.29] if side == 'left' else [2.41, 29.45, 60.85]
            require(np.max(abs(dist[[0, 2, 3], 2] - expected)) < .005, 'fixed subsets #7784055323')
        else:
            require(travel(*poses[:2], anchor)[::2].max() < 1e-7, 'anchor at keys')
        for label in contacts:
            metrics[label].update(contacts[label])
        metrics['samples'] = np.column_stack((rows, dist)).tolist()
        result[name] = metrics
    return result


def experiment(path):
    raw = pinned(path.read_bytes(), audit.BUILDS['soft'][1], 'ZIP')
    ref = json.loads(pinned(audit.blob(ORACLE, 'shoulder/report.json'), REPORT, 'oracle'))
    base = ref['soft']
    with ZipFile(io.BytesIO(raw)) as z:
        scripts = dict(lib=pinned(z.read('three-offline.js'), THREE, 'three').decode(),
                       viewer=pinned(z.read('viewer.js'), audit.VIEWER, 'viewer').decode())
        data, m, digest = audit.replay(z)
        geo, hashes = surfaces.buffers(z, data['meshes'], sum(audit.SIDES.values(), ()))
    require((base['commit'], base['zipSha256']) == audit.BUILDS['soft'] and
            base['replaySha256'] == digest and hashes == ref['buffers'], 'pinned B / buffers')
    lp, angles, _ = audit.source_check('soft', data, m)
    src = data['sourceCommit']
    rows = json.loads(audit.blob(src, audit.SOURCE+'lumbopelvic_glideBs3soft_lp2.json'))['rows']['candidate']
    rod = np.array([np.subtract(r['hand'], r['shoulder']) for r in rows])
    landmarks = json.loads(audit.blob(audit.SOFT, 'sagittal-refinement/landmarks.json'))['landmarksLocalMm']
    times = sample_clock(data['frames'])
    out = dict(schema='shoulder-pivot/1', role='engineering counterfactual only', build=audit.SOFT, zipSha256=base['zipSha256'],
               replaySha256=digest, viewerSha256=audit.VIEWER, threeSha256=THREE,
               oracle=ORACLE, reportSha256=REPORT, lpSource=src, historicalOnly=audit.C05,
               evidence=dict(mask=7784055323, fit=7784196588, baselineMidpoints=7784443698),
               samplesAtKeys=SAMPLES, columns=['H047mm', 'handShiftMm', 'LPReachMm', 'LPDirectionDeg',
                                               'HSmm', 'HCmm', 'H23S947mm'],
               clock=dict(keys=481, midpoints=480, hold=[2., 2.5], firstUpMidpoint=times[240]),
               glenoidAndRim=None, AAHtoCTValidation=None, clinicalGapMm=None, browserTest=None)
    for side in audit.SIDES:
        gh = np.r_[np.array(landmarks[side+'GhLocal'])/1000, 1.]
        out[side] = side_report(side, data, m, geo, gh, lp, angles, rod, times, scripts, base[side])
    return out


def rounded(obj):
    if isinstance(obj, dict):
        return {k: rounded(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [rounded(v) for v in obj]
    return round(float(obj), 8) if isinstance(obj, float) else obj


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('soft_zip', type=Path)
    print(json.dumps(rounded(experiment(parser.parse_args().soft_zip)), indent=2, allow_nan=False))
