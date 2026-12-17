"""Local-only verification and historical paired marker registration."""
from dataclasses import dataclass
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import zipfile

import numpy as np

HERE = Path(__file__).resolve().parent
BASE = '56f095c74a9af70a5d6ab3796c7ba8d635734cc8'
ADAPTER = 'db4d44f232530da61d390a6ef22261e0165674df'
ZIP = '5af02516d1e3a4566272c5bb545b92b227893de697d6c4c78bb4b1b2f9495f56'
REPLAY = 'bd0ed3a9191d32a681f2f06d1601d30298e33baa5cd34bdc0d8ae79f27dd25d0'
VIEWER = 'c9aaaccd60165ca0505f3034a27efa1a44dfe29f25fa7c58046bf3322abd0dec'
THREE = '1e71e71b8384bdd161d29b0ccb2663b81535612d55df393ed01a344a8aa9218b'
MESH_TABLE = '41d7784059b522a1b600914099927cf0fe3c15ab2918a87b6e7cfd73451c01c8'
SOURCE = '049a2611b435b381e3facdc54cf79068f8ba36cd'
SIDES = {'L': (42, 130, 129, 45), 'R': (72, 132, 131, 75)}  # humerus, scapula, clavicle, capitate
T = 159  # sternum
PELVIS = (107, 127, 128)
LOWER = tuple(range(42))
PARTS = tuple(f'ct-geometry-{i:02d}.js' for i in range(13))
SCRIPT_NAMES = {'viewer.js', 'three-offline.js', 'replay-data.js', *PARTS}
UNITS = dict(translation='m', depth='mm', time='s', layout='column-major local-to-world',
             axes='+X forward, +Y up, +Z right')
BLOBS = {
    'squat-mvp-r5-fitted-girdle.zip': '0c870680f25db6a8267785e1ad5139c1f68cc7a2',
    'shoulder_girdle_b57.json': 'e95851e03e6961c5caf0e63156a5ae21cae540dc',
    'landmarks.json': 'c5e4a86ed6e01d5b07fb5d7e42fc99de248fd9b2',
    'squat-r5-frontal-c05.zip': 'bdb796e4981658004197f34541ecdd5084b69aea',
    'lumbopelvic_r5.json': '0de37631ba7479eb6f0c37a2c475519e8ebd4657',
    'squat_frames_v5d_r5.json': '85bf52bb3bce6464895726c453cdebf07c8142df',
}


class Unknown(Exception):
    """Fixed reasons only. No local paths, matrix data or untrusted text."""


def need(ok, reason):
    if not ok:
        raise Unknown(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def unique(pairs):
    d = dict(pairs)
    need(len(d) == len(pairs), 'duplicate-json-key')
    return d


def parse(data):
    def invalid(_):
        raise Unknown('nonfinite-json')
    return json.loads(data, object_pairs_hook=unique, parse_constant=invalid)


def read_contract(path, mode):
    d = parse(path.read_bytes())
    need(d['schema'] == 'shoulder01-candidate/1', 'candidate-contract-version')
    need(d['mode'] == mode and mode in ('A', 'B'), 'mode-mismatch')
    need(d['units'] == UNITS, 'units-or-basis')
    for k in ('zipSha256', 'replaySha256', 'viewerSha256'):
        need(isinstance(d[k], str) and re.fullmatch('[0-9a-f]{64}', d[k]), 'missing-pin')
    claims = d.get('claims', {})
    need(isinstance(claims, dict) and set(claims) <= {'sameLowerKeys', 'samePelvisKeys', 'hold2to2p5'}
         and all(v is None or type(v) is bool for v in claims.values()), 'ambiguous-claims')
    return d


def control_contract(mode):
    return dict(schema='shoulder01-candidate/1', mode=mode, units=UNITS, zipSha256=ZIP,
                viewerSha256=VIEWER, replaySha256=REPLAY,
                claims=dict(sameLowerKeys=True, samePelvisKeys=True, hold2to2p5=True))


def unpack(js):
    prefix = b'window.CT_REPLAY = '
    need(js.startswith(prefix) and js.rstrip().endswith(b';'), 'replay-envelope')
    d = parse(js.rstrip()[len(prefix):-1])
    need(d['schema'] == 'claude-v5d-ct-replay-v1' and d['geometry'] == [], 'unsupported-replay')
    table = json.dumps(d['meshes'], sort_keys=True, separators=(',', ':')).encode()
    need(sha(table) == MESH_TABLE, 'bone-ids-order-geometry-or-mirror')
    return d


def matrices(data):
    if isinstance(data, list):
        need(all(type(v) in (int, float) for frame in data for row in frame for v in row),
             'non-numeric-matrix')
    a = np.asarray(data)
    need(a.ndim == 3 and a.shape[1:] == (160, 16) and a.dtype.kind in 'iuf' and np.isfinite(a).all(),
         'matrix-shape-or-finiteness')
    m = a.astype(float, copy=False).reshape(-1, 160, 4, 4).swapaxes(-1, -2)
    need(np.all(m[:, :, 3] == [0, 0, 0, 1]), 'non-affine-or-transposed')
    r = m[:, :, :3, :3]
    # Reject a change of scale/shear or reflection before interpreting rotations.
    # One binary32 epsilon is a numerical format guard only.
    need(np.all(np.linalg.det(r) > 0)
         and np.max(abs(r.swapaxes(-1, -2) @ r - np.eye(3))) <= np.finfo('float32').eps,
         'unsupported-scale-shear-or-reflection')
    return m


@dataclass
class Replay:
    frames: list
    poses: np.ndarray
    floor: float
    hashes: dict
    sources: dict


def read_archive(path, pins, *, control=False, verified=None):
    # Keep separately verified identities even if a later compatibility check fails.
    if verified is None:
        verified = {}

    def verify(k, data, reason):
        digest = sha(data)
        need(digest == pins[k], reason)
        verified[k] = digest

    raw = path.read_bytes()
    verify('zipSha256', raw, 'zip-sha256')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names = z.namelist()
        need(len(set(names)) == len(names) and {k for k in names if k.endswith('.js')} == SCRIPT_NAMES,
             'duplicate-or-unknown-script')
        js = z.read('replay-data.js')
        verify('replaySha256', js, 'replay-sha256')
        viewer, three = z.read('viewer.js'), z.read('three-offline.js')
        verify('viewerSha256', viewer, 'viewer-sha256')
        need(verified['viewerSha256'] == VIEWER and sha(three) == THREE, 'unverified-ab-player-or-trs')
        verified['threeSha256'] = THREE
        index = z.read('index.html')
        extra = {k: sha(z.read(k)) for k in PARTS}
        # A new build may relabel its title. No change to scripts or markup.
        extra['entry'] = sha(re.sub(rb'<(title|h1)>[^<>]*</\1>', rb'<\1></\1>', index))
    d = unpack(js)
    need(type(d['floorY']) in (int, float) and np.isfinite(d['floorY']), 'floor-missing')
    need(re.fullmatch('[0-9a-f]{40}', d['sourceCommit']), 'source-commit')
    need(d['modelRevision'] == 5, 'unsupported-registration')
    fs = d['frames']
    need(isinstance(fs, list) and all(type(f[k]) in (int, float) and np.isfinite(f[k])
         for f in fs for k in ('kneeFlexDeg', 'trunkDeg')), 'missing-viewer-fields')
    if control:
        need((verified['zipSha256'], verified['replaySha256'], d['sourceCommit'])
             == (ZIP, REPLAY, SOURCE), 'control-provenance')
    verified.update(indexSha256=sha(index), sourceCommit=d['sourceCommit'])
    return Replay(fs, matrices([x['matrices'] for x in fs]), d['floorY'], extra, verified), (
        dict(three=three.decode(), viewer=viewer.decode()) if control else None)


def blob(name, folder):
    """Read exact historical inputs without network or checkout. No archive extraction."""
    oid = BLOBS[name]
    if folder is not None:
        p = folder / name
        need(p.is_file(), 'missing-source/' + name)
        raw = p.read_bytes()
    else:
        proc = subprocess.run(['git', 'cat-file', 'blob', oid], cwd=HERE,
                              env=dict(os.environ, GIT_NO_LAZY_FETCH='1', GIT_NO_REPLACE_OBJECTS='1'),
                              capture_output=True, timeout=30)
        need(proc.returncode == 0, 'missing-source/' + name)
        raw = proc.stdout
    header = ('blob %d\0' % len(raw)).encode()
    need(hashlib.sha1(header+raw).hexdigest() == oid, 'source-blob/' + name)
    return raw


def registration(folder, control):
    """Historical paired GH, AC, SC bindings and the existing c05/r5 sagittal hand proxy."""
    def get(name):
        return parse(blob(name, folder))

    def stance(name, digest):
        with zipfile.ZipFile(io.BytesIO(blob(name, folder))) as z:
            js = z.read('replay-data.js')
            need(sha(js) == digest and all(sha(z.read(n)) == control.hashes[n] for n in PARTS),
                 'historical-replay-or-geometry')
        start = unpack(js)['frames'][0]
        need(start['t'] == 0, 'registration-stance')
        return matrices([start['matrices']])[0]

    ref = get('landmarks.json')
    old = stance('squat-mvp-r5-fitted-girdle.zip', ref['landmarkFittingReplaySha256'])
    base = stance('squat-r5-frontal-c05.zip',
                  '30f58b971346b3e755d990900dded15d4df61f61bd72b5264e603cb5664a5e35')
    b57 = get('shoulder_girdle_b57.json')['sides']
    lp = get('lumbopelvic_r5.json')['rows']['control_95_5'][0]
    leg = get('squat_frames_v5d_r5.json')['frames'][0]
    need(lp['t'] == leg['t'] == 0, 'r5-stance')
    hip = np.r_[np.mean([leg['pelvis']['hip_centre_'+s] for s in ('left', 'right')], axis=0), 1.]
    hips = {i: np.linalg.solve(base[i], hip) for i in PELVIS}

    def chest(side, name):
        return np.r_[np.array(b57[side]['info']['landmarks_thorax_mm'][name])/1000, 1.]

    def right(i, name):
        return np.linalg.solve(old[i], old[T] @ chest('R', name))

    markers = {}
    for side, label in [('L', 'left'), ('R', 'right')]:
        # Only shared donor-local markers are mirrored. SC on T is side-specific.
        mirror = np.array([1, 1, -1 if side == 'L' else 1, 1])
        gh = np.r_[np.array(ref['landmarksLocalMm'][label+'GhLocal'])/1000, 1.]
        need(np.allclose(gh, right(72, 'GH0')*mirror, atol=1e-12, rtol=0), 'historical-gh0')
        k = SIDES[side][3]
        markers[side] = dict(ghH=gh, ghS=right(132, 'GH0')*mirror, acS=right(132, 'AC')*mirror,
                             acC=right(131, 'AC')*mirror, scC=right(131, 'SC')*mirror, scT=chest(side, 'SC'),
                             hand=np.linalg.solve(base[k], np.r_[lp['hand'], 0., 1.]))
    return markers, hips


def check_units_and_sides(data, hips):
    # Existing c07s/audit.py registered-point arithmetic check, in mm.
    depth = np.array([r['pelvisDropMm'] for r in data.frames])
    residual = 0.
    for i, marker in hips.items():
        y = (data.poses[:, i] @ marker)[:, 1]
        residual = max(residual, float(np.max(abs((y[0]-y)*1000-depth))))
    need(residual < 1e-5, 'pelvis-marker-depth-units-or-registration')
    # Slot origins are used ONLY for detecting unsupported ordering in this export.
    # They never define a landmark, the direction of the arm or a gap.
    for a, b in zip(SIDES['L'], SIDES['R']):
        need(np.all(data.poses[:, a, 2, 3] < data.poses[:, b, 2, 3]), 'ambiguous-side-order')
    return residual
