"""One isolated B-s3soft + LP2 diagnostic profile. Run from the repository root."""
import argparse
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import zipfile

from c07s import lp_input_guard as guard
from c07s import lp2_preflight as pf
from c07s.lp2_preflight import check

GUARD = 'f4f84728d9376d8b00a85356c4350079174354d4'
LOWER = 'ce3834969e983154ebcfc791b783a2047335c30b'
UPPER = '049a2611b435b381e3facdc54cf79068f8ba36cd'
PROFILE = 'B-s3soft + LP2 diagnostic'
ROLES = ('lower', 'ramp', 'lp')
NAMES = ('squat_frames', 'trunk_arms', 'lumbopelvic')
PINS = (
    (LOWER, 'squat_frames_glideBs3soft.json', 'a32b4f95139f226bc43dcde38c171bcc09d69156'),
    (UPPER, 'trunk_arms_glideBs3soft.json', '8bdba06ec201bf730e5530a4a7f48571bb10c9a9'),
    (UPPER, 'lumbopelvic_glideBs3soft_lp2.json', 'bf1dc4766cb3c434503455a8b8e091ce81eee452'),
)
SHELL = '3b8ebf3f0bc864300eb6eed2d1e644ac2e5d598c'
REG = '30e58d4082af49b1647e159bde86184be10ba068'
SUPPORT = {
    (SHELL, 'frontal-chain-c05/squat-r5-frontal-c05.zip'): 'bdb796e4981658004197f34541ecdd5084b69aea',
    (REG, pf.PREFIX+'lumbopelvic_r5.json'): '0de37631ba7479eb6f0c37a2c475519e8ebd4657',
    (REG, pf.PREFIX+'squat_frames_v5d_r5.json'): '85bf52bb3bce6464895726c453cdebf07c8142df',
}
CLOCK = '64e883f9b709a7bc312d506d0d467c5ff775e945896968d25011266d96c8dbb0'
VIEWER = '7181bde93b164b4faf481e4805c64f7a5dad8b897b416f696244d8c4ad342da3'


def encode(obj):
    return json.dumps(obj, separators=(',', ':'), allow_nan=False).encode()


def timing(frames, hold):
    return hashlib.sha256(encode([[f['t'], f.get(hold)] for f in frames])).hexdigest()


def select():
    """Read only explicit commit:path tuples. Reuse the guard's immutable handoff."""
    check(__debug__, 'use normal Python, the pinned builder requires assertions')
    for commit, path, oid in [
        (GUARD, 'c07s/lp_input_guard.py', '56dbde4298e94a54c7ef7037ea98c202af21ddd7'),
        (GUARD, 'c07s/lp2_preflight.py', '3ca25b74f610536a0caf952a5d870987965b494f'),
        (pf.BASE, 'c07s/build.py', '57a85e6f76ebe2c05604f8e9fc08a3c0182d13a8'),
        (pf.BASE, 'c07/build.py', '9a1cdedae75e81605f4aa693a321f2a4ea0748ad'),
    ]:
        check((pf.ROOT/path).read_bytes() == pf.blob(commit, path, oid), 'changed helper: '+path)
    meta = dict(schema='bs3soft.lp2-inputs/1', variant=PROFILE, contract=pf.BASE,
                schedule='arms_forward_ramp', lp_rows='candidate')
    raw = []
    for role, (commit, name, oid) in zip(ROLES, PINS, strict=True):
        path = pf.PREFIX + name
        meta[role] = dict(commit=commit, path=path, blob=oid)
        try:
            raw.append(pf.blob(commit, path, oid))
        except (ValueError, subprocess.CalledProcessError) as exc:
            raise ValueError('unverified '+role+' input: '+name) from exc
    # The viewer has one sourceCommit slot. UPPER must also contain this exact lower.
    check(pf.blob(UPPER, meta['lower']['path'], PINS[0][2]) == raw[0], 'incoherent snapshot')
    arms, lp = map(json.loads, raw[1:])
    check(arms['source'] == lp['source']['frames'] == 'results/'+PINS[0][1]
          and lp['source']['trunk'] == 'results/'+PINS[1][1], 'upstream filenames')
    check(lp['params']['candidate']['PEL_SHARE'] == 1 and lp['params']['candidate']['R'] == .5,
          'LP2 parameters')
    selected = guard.VerifiedInputs(encode(meta).decode(), *raw)
    legs, ramp, rows, _ = selected.tables()
    pf.validate(legs['frames'], ramp, rows)
    check(timing(legs['frames'], 'hold_until') == CLOCK, 'unexpected soft schedule')
    return selected


def assemble(selected, path):
    """Run the original build(output) in a private module with one-shot verified inputs."""
    spec = importlib.util.spec_from_file_location('_soft_diagnostic', pf.ROOT/'c07s/build.py')
    engine = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(engine)
    lower, ramp, rows, geometry = selected.tables()
    bundle = dict(squat_frames=lower, trunk_arms=dict(rows=ramp),
                  lumbopelvic=dict(rows=dict(candidate=rows), params=dict(geometry=geometry)))
    refs = SUPPORT.copy()

    def support(commit, name):
        check((commit, name) in refs, 'unexpected registration or shell request')
        return pf.blob(commit, name, refs.pop((commit, name)))

    # Neither module is the shared c07s.build. Leave its pins and files alone.
    engine.source = bundle.pop
    engine.base.blob = support
    with contextlib.redirect_stdout(io.StringIO()):
        engine.build(path)
    check(not bundle and not refs, 'builder did not consume all verified inputs')


def label(src, dst, meta):
    """Replace the legacy build labels on the private intermediate only."""
    with zipfile.ZipFile(src) as z, zipfile.ZipFile(dst, 'x') as out:
        report = json.loads(z.read('mvp-report.json'))
        report.update(build=PROFILE, source=UPPER, inputProvenance=meta,
                      blobs={n: meta[k]['blob'] for n, k in zip(NAMES, ROLES, strict=True)})
        for info in z.infolist():
            b = z.read(info)
            if info.filename == 'index.html':
                old = 'c07s · B-s3 · 425.945 мм · diagnostic'.encode()
                check(b.count(old) == 2, 'unexpected title or heading')
                b = b.replace(old, PROFILE.encode())
            elif info.filename == 'mvp-report.json':
                b = encode(report)
            elif info.filename == 'replay-data.js':
                data = json.loads(b[b.index(b'{'):b.rindex(b'}')+1])
                data.update(sourceCommit=UPPER, inputProvenance=meta)
                b = b'window.CT_REPLAY = '+encode(data)+b';\n'
            out.writestr(info, b)


def verify(path, selected):
    """Verify actual serialized keys, including the exact hold and first ascent."""
    meta = json.loads(selected.provenance)
    lower, ramp, rows, _ = selected.tables()
    with zipfile.ZipFile(path) as z:
        check(z.testzip() is None, 'archive CRC')
        check(hashlib.sha256(z.read('viewer.js')).hexdigest() == VIEWER, 'viewer changed')
        check(z.read('index.html').count(PROFILE.encode()) == 2, 'diagnostic labels')
        report = json.loads(z.read('mvp-report.json'))
        b = z.read('replay-data.js')
        data = json.loads(b[b.index(b'{'):b.rindex(b'}')+1])
    check(report['inputProvenance'] == data['inputProvenance'] == meta and
          report['source'] == data['sourceCommit'] == UPPER and report['build'] == PROFILE and
          report['blobs'] == {n: p[2] for n, p in zip(NAMES, PINS, strict=True)}, 'output identity')
    check(report['arm'] == meta['schedule'] and report['lumbar'] == meta['lp_rows']
          and report['registration'] == REG and report['base'] == SHELL, 'output registration')
    frames = data['frames']
    check(len(frames) == report['frames'] == 481 and len(data['meshes']) == report['meshCount'] == 160,
          'output shape')
    check(data['floorY'] == lower['floor']['y_m'] == report['floorY'], 'floor')
    for i, (f, leg, arm, lp) in enumerate(zip(frames, lower['frames'], ramp, rows, strict=True)):
        check(f['t'] == leg['t'] == arm['t'] == lp['t'] and f['phase'] == leg['direction']
              and len(f['matrices']) == 160, f'key {i}')
        check(f['pelvisDropMm'] == arm['drop_mm'] == lp['drop_mm'] == leg['pelvis_drop_mm']
              and f['kneeFlexDeg'] == leg['joints']['knee_flex_deg']
              and f['trunkDeg'] == lp['trunk_up_deg'] and f['lumbarFlexDeg'] == lp['lumbar_flex_deg']
              and f['pelvisPitchDeg'] == lp['pelvis_pitch_deg'], f'stream mismatch {i}')
        check(('holdUntil' in f) == (i == 240) and
              f.get('holdUntil') == leg.get('hold_until') == arm.get('hold_until') == lp.get('hold_until'),
              f'hold {i}')
    bottom, first = frames[240:242]
    check(bottom['t'] == 2 and bottom['holdUntil'] == 2.5 and first['phase'] == 'ascent'
          and first['t'] == 2.587224071521595 and first['pelvisDropMm'] < bottom['pelvisDropMm'],
          'first ascent')
    check(timing(frames, 'holdUntil') == CLOCK, 'serialized clock')
    return dict(inputs=meta, keys=len(frames), clockSha256=CLOCK, viewerSha256=VIEWER,
                holdKey=240, holdSeconds=[bottom['t'], bottom['holdUntil']], firstAscentKey=241,
                firstAscentSeconds=first['t'], firstAscentIntervalSeconds=first['t']-bottom['holdUntil'],
                finalSeconds=frames[-1]['t'], diagnosticSha256=hashlib.sha256(path.read_bytes()).hexdigest())


def run(out=None):
    selected = select()
    if out is not None:
        out = out.absolute()
        check(not out.resolve().is_relative_to(pf.ROOT) and out.suffix == '.zip',
              'choose a new private .zip path outside the checkout')
        check(not os.path.lexists(out), 'destination already exists')
    with tempfile.TemporaryDirectory(dir=out.parent if out else None) as folder:
        src, dst = Path(folder)/'intermediate.zip', Path(folder)/'diagnostic.zip'
        assemble(selected, src)
        label(src, dst, json.loads(selected.provenance))
        result = verify(dst, selected)
        if out is not None:
            dst.chmod(0o600)
            os.link(dst, out)  # same filesystem, atomic, never replace
        return dict(result, saved=out is not None)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check', action='store_true', help='build and verify privately, retain no archive')
    mode.add_argument('--out', type=Path, help='save only a verified private diagnostic ZIP')
    args = parser.parse_args(argv)
    try:
        print(encode(run(args.out)).decode())
    except (OSError, ValueError, subprocess.CalledProcessError, zipfile.BadZipFile) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
