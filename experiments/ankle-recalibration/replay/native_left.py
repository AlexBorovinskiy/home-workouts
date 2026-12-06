"""Transfer the saved v5d left poses to the original left CT registration."""

import base64
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

from export import DATA, DISTAL, MIRROR, ROOT, SOURCE_COMMIT, matrix_list, neighbor_gap


def load_json(path):
    return json.loads(path.read_bytes())


def matrix(values):
    return np.asarray(values, dtype=float).reshape((4, 4), order='F')


def apply(pose, points):
    return points @ pose[:3, :3].T + pose[:3, 3]


def standing_poses(track):
    keys = [json.loads(key) for key in track['meshKeys']]
    return {(key[2], key[4]): matrix(value)
            for key, value in zip(keys, track['frames'][0]['matrices'], strict=True)}


def left_source(name):
    if name == 'femur':
        return DATA / 'vhm' / 'femur_left_world.npy'
    if name in DISTAL:
        return DATA / 'foot' / f'{name}_l.npy'
    return DATA / f'{name}_l.npy'


def legacy_key(name):
    if name == 'femur':
        return ('femur_l', None)
    if name in DISTAL or name == 'calcaneus':
        return ('calcn_l', 'CALCANEUS_LEFT.stl')
    body = 'talus_l' if name == 'talus' else 'tibia_l'
    return (body, f'{name.upper()}_LEFT.stl')


def read_control(file):
    text = file.read_text()
    prefix = 'window.CT_REPLAY = '
    if not text.startswith(prefix) or not text.endswith(';\n'):
        raise ValueError('Expected the checked v5d replay-data.js as input')
    return json.loads(text[len(prefix):-2])


def transfer(control_file, output):
    control = read_control(control_file)
    if control['sourceCommit'] != SOURCE_COMMIT or control['schema'] != 'claude-v5d-ct-replay-v1' or control.get('variant'):
        raise ValueError('Input must be the pinned symmetric v5d control')

    donor = load_json(DATA / 'axial-track.json')
    symmetrical = load_json(ROOT / 'data_sym' / 'axial-track.json')
    shared_frame = matrix(symmetrical['symmetricFrame']['transform'])
    donor_poses = standing_poses(donor)
    symmetric_poses = standing_poses(symmetrical)
    hips = load_json(DATA / 'ct-hip.json')['sides']
    left_knee = load_json(DATA / 'ct-knee.json')['sides']['l']
    heel = next(region for region in load_json(DATA / 'plantar.json')['regions'] if region['id'] == 'l-heel')
    tibia_stl = matrix(left_knee['meshes']['tibia']['restToWorld'])
    knee_world = np.asarray(left_knee['centerM'])
    knee_tibia_local = apply(np.linalg.inv(tibia_stl), knee_world)
    hip_world = np.asarray(hips['l']['centerM'])
    heel_local = np.asarray(heel['centerLocalM'])
    femur_anchor_length = np.linalg.norm(hip_world - knee_world)

    buffers = list(control['geometry'])
    meshes = [dict(mesh) for mesh in control['meshes']]
    indices = {mesh['id']: index for index, mesh in enumerate(meshes)}
    corrections = {}
    native_positions = {}
    for index, mesh in enumerate(meshes):
        if not mesh['mirrorZ']:
            continue
        name = mesh['geometry']
        key = legacy_key(name)
        base_sym = symmetric_poses[key]
        base_donor = shared_frame @ donor_poses[key]
        if name == 'femur':
            right_to_world = matrix(hips['r']['meshes']['femur']['restToWorld'])
            left_to_world = matrix(hips['l']['meshes']['femur']['restToWorld'])
            base_sym = base_sym @ MIRROR @ np.linalg.inv(right_to_world) @ MIRROR
            base_donor = base_donor @ np.linalg.inv(left_to_world)
        correction = np.linalg.solve(base_sym, base_donor)
        rotation = correction[:3, :3]
        np.testing.assert_allclose(rotation.T @ rotation, np.eye(3), atol=1e-6, rtol=0)
        np.testing.assert_allclose(np.linalg.det(rotation), 1, atol=1e-6, rtol=0)
        np.testing.assert_allclose(base_sym @ correction, base_donor, atol=1e-12, rtol=0)
        corrections[index] = correction

        file = left_source(name)
        positions = np.load(file, allow_pickle=False)
        if positions.dtype != np.dtype('<f4') or positions.shape != (len(positions), 3) or len(positions) % 3:
            raise ValueError(f'Expected an original triangle soup in {file}')
        if not len(positions) or not np.isfinite(positions).all():
            raise ValueError(f'Invalid geometry in {file}')
        data = positions.tobytes(order='C')
        key = f'{name}-native-l'
        buffers.append(dict(id=key, positionsF32LE=base64.b64encode(data).decode('ascii'),
                            positionCount=len(positions), positionsSha256=hashlib.sha256(data).hexdigest()))
        mesh.update(geometry=key, mirrorZ=False)
        native_positions[name] = positions

    frames = []
    samples = []
    heel_start = None
    for frame in control['frames']:
        poses = list(frame['matrices'])
        for index, correction in corrections.items():
            poses[index] = matrix_list(matrix(poses[index]) @ correction)
        femur = matrix(poses[indices['femur-l']])
        tibia = matrix(poses[indices['tibia-l']])
        pelvis = matrix(poses[indices['pelvis-l']])
        calcaneus = matrix(poses[indices['calcaneus-l']])
        socket = apply(pelvis, hip_world)
        tibial_knee = apply(tibia, knee_tibia_local)
        hip_offset = apply(femur, hip_world) - socket
        knee_offset = apply(femur, knee_world) - tibial_knee
        heel_world = apply(calcaneus, heel_local)
        if heel_start is None:
            heel_start = heel_world
        sample = dict(t=frame['t'], hipCenterMm=float(np.linalg.norm(hip_offset) * 1000),
                      kneeCenterMm=float(np.linalg.norm(knee_offset) * 1000),
                      heelShiftMm=float(np.linalg.norm(heel_world - heel_start) * 1000),
                      heelVerticalMm=float((heel_world[1] - heel_start[1]) * 1000),
                      femurTargetLengthResidualMm=float((np.linalg.norm(tibial_knee - socket) - femur_anchor_length) * 1000))
        samples.append(sample)
        frames.append(dict(frame, matrices=poses, nativeLeft=sample))

    distal_slots = [indices[f'{name}-l'] for name in DISTAL]
    fixed_forefoot = all(sample['matrices'][index] == frames[0]['matrices'][index]
                         for sample in frames for index in distal_slots)
    exact_return = frames[0]['matrices'] == frames[-1]['matrices']
    if not fixed_forefoot or not exact_return or len(corrections) != 20:
        raise ValueError('Left transfer changed fixed forefoot matrices, return or mesh inventory')

    # Reuse the published nearest-normal contact indicator at two poses only.
    sys.path.insert(0, str(ROOT / 'analysis'))
    from symmetric import sgap, unique_surface

    bottom = max(range(len(frames)), key=lambda index: frames[index]['pelvisDropMm'])
    native_pelvis = np.load(DATA / 'vhm' / 'hip_left_world.npy', allow_pickle=False).astype(float)
    clearances = {}
    for label, index in (('standing', 0), ('bottom', bottom)):
        poses = frames[index]['matrices']
        femur = apply(matrix(poses[indices['femur-l']]), native_positions['femur'].astype(float))
        tibia = apply(matrix(poses[indices['tibia-l']]), native_positions['tibia'].astype(float))
        pelvis = apply(matrix(poses[indices['pelvis-l']]), native_pelvis)
        clearances[label] = dict(femurTibiaMm=neighbor_gap(femur, tibia, unique_surface, sgap),
                                 femurPelvisMm=neighbor_gap(femur, pelvis, unique_surface, sgap))

    audit = dict(sourceCommit=SOURCE_COMMIT, controlSha256=hashlib.sha256(control_file.read_bytes()).hexdigest(),
                 frameCount=len(frames), originalLeftMeshes=len(corrections),
                 bottomIndex=bottom, standing=samples[0], bottom=samples[bottom],
                 maximumHipCenterMm=max(row['hipCenterMm'] for row in samples),
                 maximumKneeCenterMm=max(row['kneeCenterMm'] for row in samples),
                 maximumHeelShiftMm=max(row['heelShiftMm'] for row in samples),
                 nativeFemurAnchorLengthMm=float(femur_anchor_length * 1000),
                 nativeLeftForefootFixed=fixed_forefoot, exactReturn=exact_return,
                 sampledNativeLeftClearancesMm=clearances,
                 method='Per-mesh rigid transfer relative to the archived donor and symmetric standing matrices.',
                 supportScope='Original left heel landmark and distal mesh matrices.',
                 contactScope='Original left femur against tibia and pelvis, signed nearest-normal samples in standing and bottom.',
                 samples=samples)
    used = {mesh['geometry'] for mesh in meshes}
    view = {key: control[key] for key in ('schema', 'floorY', 'sourceCommit')}
    view.update(variant='native-left', geometry=[row for row in buffers if row['id'] in used], meshes=meshes, frames=frames)
    output.mkdir(parents=True, exist_ok=True)
    (output / 'replay-data.js').write_text('window.CT_REPLAY = ' + json.dumps(view, separators=(',', ':'), allow_nan=False) + ';\n')
    (output / 'native-left-report.json').write_text(json.dumps(audit, indent=2, allow_nan=False) + '\n')
    print(json.dumps({key: value for key, value in audit.items() if key != 'samples'}, indent=2))


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit('Usage: python replay/native_left.py SYMMETRIC_REPLAY_DATA_JS OUTPUT_DIRECTORY')
    transfer(Path(sys.argv[1]), Path(sys.argv[2]))
