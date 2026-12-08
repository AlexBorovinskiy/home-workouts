"""Run the pinned v5d mechanisms privately. Only neutral and timing enter from the control."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile

import numpy as np
from scipy.spatial.transform import Rotation

CLAUDE = 'f3a5a607dc7fe99ad9018e5f69f1261878ec3343'
CONTROL = 'e91dccb109bcef1b7f5bbb61a1977845700087db'
PACKAGE = 'experiments/ankle-recalibration'
ARCHIVE = 'mvp11-lumbopelvic/squat-r5-mvp11-lumbopelvic.zip'


def blob(revision, path):
    return subprocess.check_output(['git', 'show', f'{revision}:{path}'])


def read_control():
    with zipfile.ZipFile(io.BytesIO(blob(CONTROL, ARCHIVE))) as archive:
        script = archive.read('replay-data.js')
    return json.loads(script[script.index(b'{'):script.rindex(b'}') + 1])


def generate(data, scratch, excursion):
    # Isolate upstream module-level file writes, including output from imported scripts.
    analysis = scratch / 'analysis'
    results = scratch / 'results'
    analysis.mkdir()
    results.mkdir()
    files = subprocess.check_output(['git', 'ls-tree', '-r', '--name-only', CLAUDE, PACKAGE], text=True)
    for name in files.splitlines():
        path = Path(name).relative_to(PACKAGE)
        if (path.parent == Path('analysis') and path.suffix == '.py') or path.name in {
            'standing_v5c_knee2.json', 'squat_sym.json', 'tcn_search_r.json', 'symplane.json',
        }:
            (scratch / path).write_bytes(blob(CLAUDE, name))
    for name in ['data', 'data_sym']:
        (scratch / name).symlink_to((data / name).resolve(), target_is_directory=True)
    os.environ['ANKLE_DATA'] = str(scratch / 'data_sym')
    sys.path.insert(0, str(analysis))
    env = dict(os.environ, A_STAND='-24', C_COUPLE='0.5', KNEE_DRIFT_MM='60', K_STEP='0.25',
               F_STEP=str(excursion / 32), HIPZ_W='10', STANDING_FILE='standing_v5c_knee2.json',
               TAG='_probe', T_DOWN='2', T_HOLD='0.5', T_UP='2', SH_DX_MM='0')
    def run(name, **options):
        subprocess.run([sys.executable, str(analysis / name)], env=dict(env, **options),
                       check=True, stdout=sys.stderr, cwd=scratch)
    run('squat_v5.py')
    source = json.loads((results / 'squat_v5_A-24_probe.json').read_text())
    selected = source['stage2'][:33]
    if len(selected) < 33 or any(r['hip_flex'] > 120 or r['trunk'] > 60 or r['residual_mm'] >= .5 for r in selected):
        return {'status': 'infeasible', 'reason': 'requested free-trunk knee excursion exceeds v5d envelope'}
    source['stage2'] = selected
    (results / 'selected.json').write_text(json.dumps(source))
    run('export_frames.py', SRC='selected.json', OUT='legs.json')
    run('trunk_arms.py', FRAMES='legs.json', OUT='arms.json')
    frames = json.loads((results / 'legs.json').read_text())['frames']
    arms = [r for r in json.loads((results / 'arms.json').read_text())['rows'] if r['schedule'] == 'arms_forward_ramp']
    import lumbopelvic as lp
    depth = max(f['pelvis_drop_mm'] for f in frames)
    descent = [(f['pelvis_drop_mm'] / depth, r['trunk_pitch_deg']) for f, r in zip(frames, arms) if f['direction'] == 'descent']
    fractions, pitches = zip(*sorted(descent))
    first = frames[0]
    hip0 = np.array(first['pelvis']['hip_centre_right'])
    legs0 = first['com'][0] * lp.M_TOT - lp.M_HAT * (hip0[0] + lp.HAT_COM * np.sin(np.radians(first['pelvis']['trunk_pitch_deg'])))
    offset = (legs0 + lp.hat_com_x(hip0[:2], 0, 0, 0, 0)[0]) / lp.M_TOT - first['com'][0]
    rows = lp.run(dict(lp.DEFAULT, _Dmax=depth, _theta_of=lambda s: np.interp(s, fractions, pitches), _com_offset=offset),
                  frames, arms, lambda f: 90 * f['pelvis_drop_mm'] / depth)
    control = read_control()
    contract = json.loads(blob(CLAUDE, PACKAGE + '/results/engine_leg_contract_e91dccb.json'))
    root = contract['root']['id']
    parents = {root: None}
    for side in 'rl':
        for j in contract['joints']:
            p = j['parent']
            parents[j['child'][:-1] + side] = root if p == root else p[:-1] + side
    slots = {m['id']: i for i, m in enumerate(control['meshes'])}
    neutral = {k: control['frames'][0]['matrices'][slots[k]] for k in parents}
    base = np.array(neutral[root]).reshape(4, 4).T
    tracks = []
    if len(frames) != len(control['frames']):
        raise ValueError(f'v5d key count mismatch: {len(frames)}')
    for f, row, clock in zip(frames, rows, control['frames']):
        hip = np.array(f['pelvis']['hip_centre_right'])
        turn = Rotation.from_euler('z', -row['pelvis_pitch_deg'], degrees=True).as_matrix()
        pelvis = base.copy()
        pelvis[:3, :3] = turn @ base[:3, :3]
        pelvis[:3, 3] = hip + turn @ (base[:3, 3] - hip0)
        world = {root: pelvis.T.flatten().tolist()}
        for k in list(parents)[1:]:
            name, side = k.rsplit('-', 1)
            bones = f['bones_right' if side == 'r' else 'bones_left']
            # In v5d all other contract links belong to the rigid planted forefoot.
            if name in bones:
                world[k] = bones[name]
            else:
                field = 'bones_right' if side == 'r' else 'bones_left'
                forefoot = np.array(bones['forefoot']).reshape(4, 4).T
                forefoot0 = np.array(first[field]['forefoot']).reshape(4, 4).T
                rest = np.array(neutral[k]).reshape(4, 4).T
                world[k] = (forefoot @ np.linalg.solve(forefoot0, rest)).T.flatten().tolist()
        tracks.append(dict(t=clock['t'], holdUntil=clock.get('holdUntil'), world=world,
                           dropMm=f['pelvis_drop_mm'], kneeDeg=f['joints']['knee_flex_deg']))
    return dict(status='solved', neutral=neutral, parents=parents, frames=tracks,
                maxStage2ClosureResidualMm=max(r['residual_mm'] for r in selected),
                minFootPairGapMm=min(f['foot_min_gap_mm'] for f in frames),
                supports=[k[:-1] + side for side in 'rl' for k in contract['supports']['planted']])


if __name__ == '__main__':
    data, scratch, excursion = sys.argv[1:]
    out = generate(Path(data), Path(scratch), float(excursion))
    (Path(scratch) / 'profile.json').write_text(json.dumps(out, allow_nan=False))
