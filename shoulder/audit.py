"""Pinned bilateral shoulder diagnostic. Emit scalar evidence, never donor coordinates."""
import argparse
from hashlib import sha256
import io
import json
from pathlib import Path
from subprocess import check_output
from zipfile import ZipFile

import fcl
import numpy as np
from scipy.spatial.transform import Rotation

from . import player, surfaces

SOFT = '56f095c74a9af70a5d6ab3796c7ba8d635734cc8'
BUILDS = {
    'c07s': ('e2ff8610f7ae7a05cd8df418d4fe26fcaa8c7ca2',
             '4ed958ad87af63d93f3b952bd9983042b554972ccf9127e204ef995b795ccc35'),
    'soft': (SOFT, '571a9e7dce273f34b92ff22ffa4686959208c697b73112e3b2c79843c7542f1c'),
}
OLD = '44cbce772fdd6dd9e725359963a8c4114645a08d'
FIT = '3844e39a665f6ffedd9b9ff9f134deb3607e8290'
C05 = '3b8ebf3f0bc864300eb6eed2d1e644ac2e5d598c'
SOURCE = 'experiments/ankle-recalibration/results/'
VIEWER = '7181bde93b164b4faf481e4805c64f7a5dad8b897b416f696244d8c4ad342da3'
SIDES = {'left': (42, 130, 129), 'right': (72, 132, 131)}  # H, S, C
CHEST = 159
KEYS = [0, 113, 240]


def require(ok, name):
    if not ok:
        raise ValueError(name)


def blob(commit, name):
    return check_output(['git', 'cat-file', 'blob', commit + ':' + name])


def replay(z):
    raw = z.read('replay-data.js')
    d = json.loads(raw[raw.index(b'{'):raw.rindex(b'}') + 1])
    check_ids(d['meshes'])
    m = np.array([f['matrices'] for f in d['frames']], float)
    require(m.shape[1:] == (160, 16) and np.isfinite(m).all(), 'matrix shape')
    return d, m.reshape(-1, 160, 4, 4).swapaxes(-1, -2), sha256(raw).hexdigest()


def check_ids(meshes):
    require(len({m['id'] for m in meshes}) == len(meshes) == 160, 'mesh count')
    for side, slots in SIDES.items():
        for i, suffix in zip(slots, ('A1H', 'A_scapula', 'A_clavicle'), strict=True):
            hum = suffix == 'A1H'

            def key(which):
                file = ('humerus_l.vtp' if which == 'left' else 'humerus.vtp') if hum else None
                return ['AAH' if hum else 'CTShoulder', which, which[0].upper()+suffix, None, file, 'mesh']

            mesh = meshes[i]
            require(json.loads(mesh['id']) == key(side) and json.loads(mesh['geometry']) == key('right')
                    and mesh['mirrorZ'] is (side == 'left')
                    and mesh['group'] == ('arm' if hum else 'shoulder'), f'identity at {i}')
    require(json.loads(meshes[CHEST]['id'])[2] == 'sternum' and
            meshes[CHEST]['group'] == 'thorax', 'thorax carrier')


def shards(z):
    return [sha256(z.read(f'ct-geometry-{i:02d}.js')).digest() for i in range(13)]


def local_probes():
    # GH0 is an existing model marker only. Never estimate a socket or a new centre.
    ref = json.loads(blob(SOFT, 'sagittal-refinement/landmarks.json'))
    fitted = json.loads(blob(FIT, SOURCE+'shoulder_girdle_11403d5.json'))
    with ZipFile(io.BytesIO(blob(OLD, 'fitted-girdle/squat-mvp-r5-fitted-girdle.zip'))) as z:
        _, m, digest = replay(z)
        hashes = shards(z)
    require(digest == ref['landmarkFittingReplaySha256'], 'historical binding')
    q = {s: np.r_[np.array(ref['landmarksLocalMm'][s+'GhLocal'])/1000, 1.] for s in SIDES}
    require(np.array_equal(q['left'], q['right'] * [1, 1, -1, 1]), 'legacy mirror')
    expected = fitted['sides']['R']['info']['landmarks_thorax_mm']['GH0']
    b57 = json.loads(blob(FIT, SOURCE+'shoulder_girdle_b57.json'))
    require(expected == b57['sides']['R']['info']['landmarks_thorax_mm']['GH0'], 'GH0 provenance')
    actual = np.linalg.solve(m[0, CHEST], m[0, 72] @ q['right'])[:3] * 1000
    require(np.linalg.norm(actual - expected) < 1e-6, 'legacy frame / units')
    with ZipFile(io.BytesIO(blob(C05, 'frontal-chain-c05/squat-r5-frontal-c05.zip'))) as z:
        _, base, checksum = replay(z)
        require(shards(z) == hashes and checksum ==
                '30f58b971346b3e755d990900dded15d4df61f61bd72b5264e603cb5664a5e35', 'c05 control')
    history = {}
    for commit, poses in ((OLD, m), (C05, base)):
        require(len(poses) == 337, 'historical key count')
        history[commit] = {}
        for side, (h, s, _) in SIDES.items():
            u = np.linalg.inv(poses[:, s]) @ poses[:, h] @ q[side]
            history[commit][side] = float(mm(u-u[0]).max())
    return q, hashes, history


def mm(v):
    return 1000 * np.linalg.norm(v[..., :3], axis=-1)


def angle(a, b):
    """Rotation of b in a, relative to the first key. Cancel fixed registration first."""
    t = np.linalg.inv(a) @ b
    dr = (t @ np.linalg.inv(t[0]))[:, :3, :3]
    return np.rad2deg(Rotation.from_matrix(dr).magnitude())


def source_check(name, data, m):
    # Independently reconstruct the two deltas, using actual output stance as time zero.
    soft = name == 'soft'
    src = ('049a2611b435b381e3facdc54cf79068f8ba36cd' if soft
           else '37f43f8822f8504c379a03f24c4a7acb0d34f2b9')
    require(data['sourceCommit'] == src, 'output source')
    stem = '_glideBs3soft' if soft else '_glideBs3'
    arm = json.loads(blob(src, SOURCE+'trunk_arms'+stem+'.json'))['rows']
    arm = [r for r in arm if r['schedule'] == 'arms_forward_ramp']
    lp = json.loads(blob(src, SOURCE+'lumbopelvic'+stem+('_lp2' if soft else '')+'.json'))['rows']['candidate']
    frames = data['frames']
    require(len(frames) == 481 and all(f['t'] == a['t'] == l['t']
            for f, a, l in zip(frames, arm, lp, strict=True)), 'source clock')
    drop = np.array([f['pelvisDropMm'] for f in frames])
    require(drop.argmax() == 240 and abs(drop[:240]-drop.max()/2).argmin() == 113, 'pose keys')
    ramp = np.array([a['shoulder_flexion_deg'] for a in arm])
    pitch = np.array([l['trunk_up_deg'] for l in lp])
    shoulder = np.array([l['shoulder'] for l in lp])
    anchor = np.r_[shoulder[0], 0., 1.]
    residuals = {}
    for label, groups, count, angles, pos in [
            ('armHand', ('arm', 'hand'), 60, ramp-ramp[0], shoulder),
            ('girdleSternum', ('shoulder',), 5, pitch[0]-pitch, np.array([l['L1'] for l in lp]))]:
        ids = [i for i, mesh in enumerate(data['meshes']) if mesh['group'] in groups]
        if label == 'girdleSternum':
            ids.append(CHEST)
        require(len(ids) == count, 'group membership')
        transform = np.tile(np.eye(4), (len(m), 1, 1))
        transform[:, :3, :3] = Rotation.from_euler('z', angles[:, None], degrees=True).as_matrix()
        transform[:, :2, 3] = pos - transform[:, :2, :2] @ pos[0]
        residuals[label] = float(np.abs(m[:, ids] - transform[:, None] @ m[0, ids]).max())
        require(residuals[label] < 1e-10, 'source motion '+label)
        require(np.max(np.abs((transform @ anchor)[:, :2]-shoulder)) < 1e-10, 'LP pivot')
    return anchor, ramp-ramp[0]+pitch-pitch[0], residuals


def side_report(side, m, geo, q, pivot, predicted, cameras, height):
    i, j, k = SIDES[side]
    h, s, c, t = (m[:, n] for n in (i, j, k, CHEST))
    hs = angle(s, h)
    require(np.max(abs(hs-abs(predicted))) < 1e-6, 'relative rotation')
    u = np.linalg.inv(s) @ h @ q
    drift = mm(u-u[0])
    radius = 1000 * np.linalg.norm((h[0] @ q - pivot)[:2])
    chord = 2 * radius * abs(np.sin(np.deg2rad(predicted)/2))
    error = float(np.max(abs(drift-chord)))
    require(error < 1e-5, 'pivot chord')
    locked = {}
    for key, a, b in [('S/T', t, s), ('C/T', t, c), ('C/S', s, c)]:
        rel = np.linalg.inv(a) @ b
        locked[key] = float(np.abs(rel-rel[0]).max())
        require(locked[key] < 1e-10, 'nonrigid pair '+key)
    intervals = surfaces.sweep(geo[i], geo[j], h, s)
    poses = []
    for n in KEYS:
        H, S, C = (surfaces.model(geo[idx], m[n, idx]) for idx in (i, j, k))
        crossing = surfaces.intersect(H, S)
        require(crossing == any(lo <= n <= hi for lo, hi in intervals), 'world / registered intersection')
        # Project the moving marker vs its standing location carried with the current scapula.
        pair = np.stack([h[n] @ q, s[n] @ u[0]])[:, :3]
        px = {v: player.projected_separation(v, eye, height, pair) for v, eye in cameras.get(n, {}).items()}
        poses.append(dict(key=n, humerusInScapulaDeg=round(float(hs[n]), 6),
                          modelMarkerTravelMm=round(float(drift[n]), 6),
                          projectionPx={v: round(x, 3) for v, x in px.items()} or None,
                          HSintersect=crossing, HSmm=round(surfaces.gap(H, S), 6),
                          HCmm=round(surfaces.gap(H, C), 6), SCmm=round(surfaces.gap(S, C), 6)))
    return dict(poses=poses, fixedPairMaxAbs=locked, HSintersectionRuns=intervals,
                modelMarkerAxisRadiusMm=round(float(radius), 6), maxChordErrorMm=error), u, hs


def audit(name, path, q, hashes, live):
    commit, target = BUILDS[name]
    raw = path.read_bytes()
    require(sha256(raw).hexdigest() == target, name+' ZIP SHA-256')
    with ZipFile(io.BytesIO(raw)) as z:
        data, m, digest = replay(z)
        require(sha256(z.read('viewer.js')).hexdigest() == VIEWER and shards(z) == hashes,
                'viewer / geometry version')
        geo, ids = surfaces.buffers(z, data['meshes'], sum(SIDES.values(), ()))
        pivot, angles, errors = source_check(name, data, m)
        cameras, ui = player.observe(z, data, KEYS) if live else ({}, {})
    out = dict(commit=commit, zipSha256=target, replaySha256=digest, sourceMaxAbs=errors,
               player=ui or None, keys=[dict(key=k, seconds=data['frames'][k]['t'],
               depthMm=data['frames'][k]['pelvisDropMm']) for k in KEYS])
    samples = {}
    for side in SIDES:
        out[side], u, hs = side_report(side, m, geo, q[side], pivot, angles, cameras, ui.get('canvasHeight'))
        samples[side] = u, hs
    return out, ids, samples


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('c07s', type=Path)
    p.add_argument('soft', type=Path)
    p.add_argument('--skip-browser', action='store_true', help='report null for live checks and projections')
    args = p.parse_args()
    q, hashes, history = local_probes()
    out = dict(schema='shoulder-relative/1', pythonFcl=fcl.__version__, viewerSha256=VIEWER,
               historicalMaxMarkerTravelMm=history, anatomicalHeadToGlenoidMm=None,
               blocker='No independently verified glenoid reference paired to a verified head centre.')
    a, ids, old = audit('c07s', args.c07s, q, hashes, not args.skip_browser)
    b, ids2, new = audit('soft', args.soft, q, hashes, not args.skip_browser)
    require(ids == ids2, 'surface mismatch')
    out.update(buffers=ids, c07s=a, soft=b, comparisons={})
    for side in SIDES:
        u, alpha = old[side]
        v, beta = new[side]
        out['comparisons'][side] = [dict(key=n, relativeAngleDeltaDeg=round(float(beta[n]-alpha[n]), 6),
            markerPositionDifferenceMm=round(float(mm(v[n]-u[n])), 6),
            travelDeltaMm=round(float(mm(v[n]-v[0])-mm(u[n]-u[0])), 6)) for n in KEYS]
    print(json.dumps(out, ensure_ascii=False, allow_nan=False, indent=2))


if __name__ == '__main__':
    main()
