"""Evaluate the saved Claude v5d parameters on the original symmetric CT inputs."""

import base64
import hashlib
import json
import os
from pathlib import Path
import sys

import numpy as np
from scipy.spatial import cKDTree


SOURCE_COMMIT = 'ec3719a19d590fa33bcc8db076a003affad42cda'
SQUAT_SHA256 = '9cba1fe996c226d886af279fd155dc264e65419a5774136d694516568a65ca30'
STANDING_SHA256 = '08b002f45f2ed4f9908a3dfb848b90756628e136cbcaf9e6a57a21992c6bfc9c'
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'
MIRROR = np.diag([1., 1., -1., 1.])
DISTAL = (
    'navicular', 'cuboid', 'medial_cuneiform', 'intermediate_cuneiform', 'lateral_cuneiform',
    *(f'metatarsal_{i}' for i in range(1, 6)),
    *(f'phalange_foot_{i}' for i in range(1, 6)),
)


def load_pinned(file, expected):
    raw = (ROOT / 'results' / file).read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError(f'SHA-256 mismatch for {file}')
    return json.loads(raw)


def shift(point):
    result = np.eye(4)
    result[:3, 3] = point
    return result


def matrix_list(matrix):
    return matrix.T.reshape(-1).tolist()


def rotation_y(angle):
    cosine, sine = np.cos(angle), np.sin(angle)
    return np.array([[cosine, 0, sine, 0], [0, 1, 0, 0], [-sine, 0, cosine, 0], [0, 0, 0, 1]])


def rotation_z(angle):
    cosine, sine = np.cos(angle), np.sin(angle)
    return np.array([[cosine, -sine, 0, 0], [sine, cosine, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]])


def geometry_source(include_patella=False):
    groups = {'femur': 'femur', 'tibia': 'lower', 'fibula': 'lower', 'talus': 'foot', 'calcaneus': 'foot'}
    groups.update((name, 'foot') for name in DISTAL)
    sources = {name: DATA / f'{name}_r.npy' for name in ('tibia', 'fibula', 'talus', 'calcaneus')}
    sources.update((name, DATA / 'foot' / f'{name}_r.npy') for name in DISTAL)
    sources['femur'] = DATA / 'vhm' / 'femur_right_world.npy'
    if include_patella:
        groups['patella'] = 'patella'
        sources['patella'] = DATA / 'vhm' / 'patella_right_world.npy'
    pelvis = {
        'pelvis-r': DATA / 'vhm' / 'hip_right_world.npy',
        'pelvis-l': DATA / 'vhm' / 'hip_left_world.npy',
        'sacrum': DATA / 'vhm' / 'sacrum_world.npy',
    }
    geometry = {}
    buffers = []
    for name, file in (sources | pelvis).items():
        points = np.load(file, allow_pickle=False)
        if points.dtype != np.dtype('<f4') or points.ndim != 2 or points.shape[1] != 3 or len(points) % 3:
            raise ValueError(f'Expected an original triangle soup in {file}')
        if not len(points) or not np.isfinite(points).all():
            raise ValueError(f'Invalid geometry in {file}')
        geometry[name] = points
        data = points.tobytes(order='C')
        buffers.append(dict(id=name, positionsF32LE=base64.b64encode(data).decode('ascii'),
                            positionCount=len(points), positionsSha256=hashlib.sha256(data).hexdigest()))
    meshes = [dict(id=f'{name}-{side}', geometry=name, mirrorZ=(side == 'l'), group=groups[name])
              for side in ('r', 'l') for name in sources]
    meshes.extend(dict(id=name, geometry=name, mirrorZ=False, group='pelvis') for name in pelvis)
    return geometry, buffers, meshes


def neighbor_gap(first, second, unique_surface, sampled_gap):
    def nearby(a, b):
        distance = cKDTree(b[0]).query(a[0], distance_upper_bound=.015)[0]
        return a[0][np.isfinite(distance)], a[1][np.isfinite(distance)]

    a, b = unique_surface(first), unique_surface(second)
    a_near, b_near = nearby(a, b), nearby(b, a)
    if not len(a_near[0]) or not len(b_near[0]):
        raise ValueError('The reported terminal gap has no nearby sample')
    return float(sampled_gap(a_near, b_near)[0])


def export(output):
    source = load_pinned('squat_v5_A-24_knee2.json', SQUAT_SHA256)
    stance = load_pinned(source['standing_file'], STANDING_SHA256)
    settings = source['standing']
    if settings != next(row['x'] for row in stance['rows'] if row['A'] == source['A_stand']):
        raise ValueError('Squat and standing parameters disagree')

    os.environ['ANKLE_DATA'] = str(ROOT / 'data_sym')
    sys.path.insert(0, str(ROOT / 'analysis'))
    import chain
    import chain3
    import squat_sym as model
    from symmetric import REF, sgap, unique_surface

    chain.STJ_CHOICE['r'] = [-0.862, -0.5, 0.088]
    original = chain3.Chain3('r')
    heel_ref = model.tf(original.A0[3], original.heel_local)
    chain3.CJ_CHOICE['r'] = model.unit(original.sc - heel_ref).tolist()
    foot = chain3.Chain3('r')
    transform = model.GS @ REF @ np.linalg.inv(model.GS)
    np.testing.assert_allclose(transform, MIRROR, atol=1e-12, rtol=0)
    heel = model.tf(foot.L.Tcal, foot.heel_local)
    stance_world = (shift(heel + [0, 0, settings['stance_dz_mm'] / 1000])
                    @ rotation_y(-np.radians(settings['extra_toe_out_deg'])) @ shift(-heel))
    forefoot = stance_world @ foot.L.Tcal
    pelvis_rest = model.M(model.HP['sides']['r']['meshes']['pelvis']['restToWorld'])
    pelvis_base = model.axial_mat('HIP_RIGHT.stl') @ np.linalg.inv(pelvis_rest)
    points, buffers, meshes = geometry_source()

    stage1 = [row for row in source['stage1'] if row['min_gap'] >= 0 and max(map(abs, row['residual'])) < 0.5]
    stage2 = [row for row in source['stage2'] if row['trunk'] <= 60 and row['hip_flex'] <= 120
              and row['residual_mm'] < 0.5]
    if not stage1 or not stage2 or source['deepest'] != stage2[-1]:
        raise ValueError('Stored deepest pose differs from the original admissibility checks')
    last_stage1 = stage1[-1]
    descent = []
    heel_positions = []
    hip_errors_r = []
    hip_errors_l = []
    left_socket = np.array(model.HP['sides']['l']['centerM'])
    hip_start = None
    maximum_depth_error = 0.0
    maximum_matrix_error = 0.0
    floor_y = None
    minimum_calcaneal_y = np.inf
    maximum_calcaneal_y = -np.inf
    standing_calcaneal_y = None
    for stage, rows in (('coupled', stage1), ('free-trunk', stage2)):
        for row in rows:
            foot_row = row if stage == 'coupled' else last_stage1
            ankle_rotation = settings['rot'] + foot_row['k']
            phi, roll = foot_row['stj'], foot_row['heel_roll']
            pose = model.state2(foot, ankle_rotation, phi, roll, -row['knee_flex'], row['tibrot'])
            _, talus, _, _ = foot.world3(ankle_rotation, phi, roll)
            hip_r = model.tf(stance_world, pose['H'])
            hip_l = MIRROR[:3, :3] @ hip_r
            if hip_start is None:
                hip_start = hip_r.copy()
            drop = float((hip_start[1] - hip_r[1]) * 1000)
            maximum_depth_error = max(maximum_depth_error, abs(drop - row['pelvis_drop_mm']))
            trunk = np.radians(row['trunk'])
            guide = model.HAT_COM * np.array([np.sin(trunk), np.cos(trunk), 0])
            pelvis = shift(hip_r) @ rotation_z(-trunk) @ shift(-model.H0) @ pelvis_base
            hip_errors_r.append(float(np.linalg.norm(model.tf(pelvis, model.hc) - hip_r) * 1000))
            hip_errors_l.append(float(np.linalg.norm(model.tf(pelvis, left_socket) - hip_l) * 1000))
            right = dict(tibia=stance_world @ pose['Tt'], talus=stance_world @ talus,
                         fibula=stance_world @ pose['W'] @ foot.fib_ref(ankle_rotation),
                         calcaneus=stance_world @ pose['Tc'], femur=stance_world @ pose['W'] @ pose['Rf'])
            right.update((name, forefoot) for name in DISTAL)
            heel_positions.append(model.tf(right['calcaneus'], foot.heel_local))
            calcaneal_y = float(np.min(points['calcaneus'] @ right['calcaneus'][1, :3] + right['calcaneus'][1, 3]))
            minimum_calcaneal_y = min(minimum_calcaneal_y, calcaneal_y)
            maximum_calcaneal_y = max(maximum_calcaneal_y, calcaneal_y)
            if floor_y is None:
                standing_calcaneal_y = calcaneal_y
                sole_y = min(float(np.min(points[name] @ forefoot[1, :3] + forefoot[1, 3])) for name in DISTAL)
                floor_y = min(calcaneal_y, sole_y) - .010
            matrices = []
            for mesh in meshes:
                matrix = pelvis if mesh['group'] == 'pelvis' else right[mesh['geometry']]
                if mesh['mirrorZ']:
                    matrix = MIRROR @ matrix @ MIRROR
                rotation = matrix[:3, :3]
                maximum_matrix_error = max(maximum_matrix_error,
                                           float(np.abs(rotation.T @ rotation - np.eye(3)).max()),
                                           abs(float(np.linalg.det(rotation)) - 1))
                matrices.append(matrix_list(matrix))
            descent.append(dict(stage=stage, matrices=matrices, pelvisDropMm=drop, kneeFlexDeg=row['knee_flex'],
                                trunkDeg=row['trunk'], hipR=hip_r.tolist(), hipL=hip_l.tolist(),
                                shoulderR=(hip_r + guide).tolist(), shoulderL=(hip_l + guide).tolist()))

    top = descent[0]
    terminal = descent[-1]
    matrices = {mesh['id']: model.M(matrix) for mesh, matrix in zip(meshes, terminal['matrices'], strict=True)}
    femur = model.tf(matrices['femur-r'], points['femur'].astype(float))
    tibia = model.tf(matrices['tibia-r'], points['tibia'].astype(float))
    right_pelvis = model.tf(matrices['pelvis-r'], points['pelvis-r'].astype(float))
    contact = dict(femur_tibia=neighbor_gap(femur, tibia, unique_surface, sgap),
                   femur_pelvis_share1=neighbor_gap(femur, right_pelvis, unique_surface, sgap))
    for name, actual in contact.items():
        np.testing.assert_allclose(actual, source['contacts'][name], atol=1e-7, rtol=0, err_msg=name)
    start_gap = min(foot.gaps3(settings['rot'], settings['stj'], settings['heel_roll']).values())
    end_gap = min(foot.gaps3(settings['rot'] + last_stage1['k'], last_stage1['stj'], last_stage1['heel_roll']).values())
    np.testing.assert_allclose([start_gap, end_gap], [stage1[0]['min_gap'], last_stage1['min_gap']], atol=1e-7, rtol=0)
    heel_drift = float(np.linalg.norm(np.asarray(heel_positions) - heel_positions[0], axis=1).max() * 1000)
    distal_slots = [i for i, mesh in enumerate(meshes) if mesh['geometry'] in DISTAL]
    exact_forefoot = all(frame['matrices'][i] == top['matrices'][i] for frame in descent for i in distal_slots)
    # Allow sub-nanometre numeric differences across SciPy/BLAS builds.
    if maximum_depth_error > 1e-6 or maximum_matrix_error > 1e-6 or heel_drift > 1e-6 or not exact_forefoot:
        raise ValueError(f'Export check failed. Depth error {maximum_depth_error:.9g} mm, '
                         f'rigidity error {maximum_matrix_error:.9g}, heel drift {heel_drift:.9g} mm, '
                         f'exact forefoot {exact_forefoot}')

    # Playback gives the saved descent samples a display clock. The return reuses their exact reverse order.
    cycle = descent + descent[-2::-1]
    frames = [dict(frame, t=index / 24, phase='descent' if index < len(descent) else 'return')
              for index, frame in enumerate(cycle)]
    metadata = dict(sourceCommit=SOURCE_COMMIT, sourceResultSha256=SQUAT_SHA256,
                    sourceStandingSha256=STANDING_SHA256, coupledFrames=len(stage1), freeTrunkFrames=len(stage2),
                    cycleFrames=len(frames), sourceDeepestDropMm=source['deepest']['pelvis_drop_mm'],
                    maxDepthErrorMm=maximum_depth_error, maxMatrixError=maximum_matrix_error,
                    forefootMatricesIdentical=exact_forefoot, maxHeelLandmarkDriftMm=heel_drift,
                    exactReturn=frames[-1]['matrices'] == frames[0]['matrices'],
                    firstGapMm=float(start_gap), terminalFootGapMm=float(end_gap),
                    terminalRightContactSamplesMm=contact,
                    standingPelvisRepositionMm=source['contacts']['pelvis_hip_offset_mm'],
                    maximumRightHipCenterMismatchMm=max(hip_errors_r),
                    maximumLeftHipCenterMismatchMm=max(hip_errors_l),
                    extraHeelRollDeg=last_stage1['heel_roll'] - settings['heel_roll'],
                    lowestCalcanealPointChangeFromStandingMm=[(minimum_calcaneal_y - standing_calcaneal_y) * 1000,
                                                               (maximum_calcaneal_y - standing_calcaneal_y) * 1000],
                    minimumCalcaneusToDisplayGridMm=(minimum_calcaneal_y - floor_y) * 1000,
                    displayGrid='10 mm below the lowest standing foot bone. Display reference only.',
                    leftLeg='Reflected right-leg surfaces and poses. Original donor pelvis and sacrum.',
                    returnMotion='Exact reverse of descent samples, display clock at 24 samples/s.',
                    pelvisMotion='Full trunk pitch as in the v5d terminal contact check. Other poses are unverified for hip collision.',
                    trunkGuide='Direction of the lumped trunk mass proxy; no articulated torso.',
                    contactScope='Original signed nearest-normal samples on the right, no full mesh sweep.')
    payload = dict(schema='claude-v5d-ct-replay-v1', geometry=buffers, meshes=meshes,
                   frames=frames, floorY=floor_y, **metadata)
    output.mkdir(parents=True, exist_ok=True)
    (output / 'replay-data.js').write_text('window.CT_REPLAY = ' + json.dumps(payload, separators=(',', ':'), allow_nan=False) + ';\n')
    (output / 'replay-report.json').write_text(json.dumps(metadata, indent=2, allow_nan=False) + '\n')
    print(json.dumps(metadata, indent=2))


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Usage: python replay/export.py OUTPUT_DIRECTORY')
    export(Path(sys.argv[1]))
