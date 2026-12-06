"""Load the pinned Claude frame contract without solving the leg poses again."""

import hashlib
import json
from pathlib import Path
import sys

import numpy as np

from export import DATA, DISTAL, MIRROR, ROOT, geometry_source, matrix_list, rotation_z, shift


SOURCE_COMMIT = '01717f7f568d9c03990b8d25de9eb3b5b095019c'
SOURCE_SHA256 = 'b8eeb0ba2d091b0da93d0e43f55bc53758c925ac4cf9f5f574c7ea41b0c61d16'
BONES = {'tibia', 'fibula', 'talus', 'calcaneus', 'forefoot', 'femur', 'patella'}
MIRROR_SIGNS = np.outer(np.diag(MIRROR), np.diag(MIRROR)).T.reshape(-1)


def matrix(values):
    return np.asarray(values, dtype=float).reshape((4, 4), order='F')


def pelvis_reference():
    track = json.loads((ROOT / 'data_sym' / 'axial-track.json').read_bytes())
    hips = json.loads((DATA / 'ct-hip.json').read_bytes())['sides']['r']
    index = next(i for i, key in enumerate(track['meshKeys']) if json.loads(key)[4] == 'HIP_RIGHT.stl')
    mesh = matrix(track['frames'][0]['matrices'][index])
    rest = matrix(hips['meshes']['pelvis']['restToWorld'])
    anchor = np.array([*hips['centerM'], 1.0])
    return mesh @ np.linalg.inv(rest), anchor


def export(source, output):
    raw = source.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('Invalid SHA-256 for the pinned Claude r3 input')
    parsed = json.loads(raw)
    if parsed['schema']['name'] != 'claude-squat-frames/1' or parsed['schema']['revision'] != 3:
        raise ValueError('Expected Claude v5d frames revision 3')
    points, buffers, meshes = geometry_source(include_patella=True)
    pelvis_base, pelvis_anchor = pelvis_reference()
    pelvis_pivot = (pelvis_base @ pelvis_anchor)[:3]
    frames = []
    max_hip_error = 0.0
    hold_frames = []
    source_frames = parsed['frames']
    for i, row in enumerate(source_frames):
        if i and row['t'] <= source_frames[i - 1]['t']:
            raise ValueError('Non-increasing source frame times')
        if set(row['bones_right']) != BONES or set(row['bones_left']) != BONES:
            raise ValueError('Unexpected bone inventory in r3')
        for bone in BONES:
            left = np.asarray(row['bones_left'][bone])
            right = np.asarray(row['bones_right'][bone])
            if left.shape != (16,) or right.shape != (16,) or not np.isfinite(right).all():
                raise ValueError(f'Invalid r3 matrix for {bone} at sample {i}')
            np.testing.assert_array_equal(left, right * MIRROR_SIGNS)
        hip = np.asarray(row['pelvis']['hip_centre_right'])
        left_hip = np.asarray(row['pelvis']['hip_centre_left'])
        trunk = row['pelvis']['trunk_pitch_deg']
        # Full pitch reproduces the observed pelvis pose choice of the earlier preview.
        # The spine will supply its own pelvis/lumbar share through the same bounds.
        pelvis_pitch = row['pelvis']['pelvis_pitch_deg_bounds'][1]
        pelvis = shift(hip) @ rotation_z(-np.radians(pelvis_pitch)) @ shift(-pelvis_pivot) @ pelvis_base
        max_hip_error = max(max_hip_error, float(np.linalg.norm((pelvis @ pelvis_anchor)[:3] - hip) * 1000))
        guide_sagittal = np.radians(trunk)
        guide = 0.34 * np.array([np.sin(guide_sagittal), np.cos(guide_sagittal), 0])
        matrices = []
        for mesh in meshes:
            name = mesh['geometry']
            if mesh['group'] == 'pelvis':
                matrices.append(matrix_list(pelvis))
                continue
            side = 'bones_left' if mesh['mirrorZ'] else 'bones_right'
            matrices.append(row[side]['forefoot' if name in DISTAL else name])
        frame = dict(t=row['t'], phase='descent' if row['direction'] == 'descent' else 'return',
                     matrices=matrices, pelvisDropMm=row['pelvis_drop_mm'], kneeFlexDeg=row['joints']['knee_flex_deg'],
                     patellaFlexDeg=row['joints']['patellar_flexion_deg'], trunkDeg=trunk, pelvisPitchDeg=pelvis_pitch,
                     hipR=hip.tolist(), hipL=left_hip.tolist(), shoulderR=(hip + guide).tolist(),
                     shoulderL=(left_hip + guide).tolist())
        if 'hold_until' in row:
            if not i + 1 < len(source_frames) or not row['t'] < row['hold_until'] < source_frames[i + 1]['t']:
                raise ValueError('Invalid hold boundary in r3')
            frame['holdUntil'] = row['hold_until']
            hold_frames.append(i)
        frames.append(frame)

    bottom = max(range(len(frames)), key=lambda index: frames[index]['pelvisDropMm'])
    exact_return = frames[0]['matrices'] == frames[-1]['matrices']
    forefoot = [i for i, mesh in enumerate(meshes) if mesh['geometry'] in DISTAL]
    exact_forefoot = all(frame['matrices'][i] == frames[0]['matrices'][i] for frame in frames for i in forefoot)
    if len(frames) != 85 or hold_frames != [bottom] or not exact_return or not exact_forefoot or max_hip_error > 1e-6:
        raise ValueError('R3 playback did not preserve the checked pelvis anchor, support or cycle')
    sole_y = []
    for i, mesh in enumerate(meshes):
        name = mesh['geometry']
        if not mesh['mirrorZ'] and (name in DISTAL or name == 'calcaneus'):
            pose = matrix(frames[0]['matrices'][i])
            sole_y.append(float(np.min(points[name] @ pose[1, :3] + pose[1, 3])))
    report = dict(sourceCommit=SOURCE_COMMIT, sourceSha256=SOURCE_SHA256, revision=3, frames=len(frames),
                  meshes=len(meshes), bottomIndex=bottom, bottomTime=frames[bottom]['t'],
                  bottomHoldUntil=frames[bottom]['holdUntil'], duration=frames[-1]['t'],
                  peakDropMm=frames[bottom]['pelvisDropMm'], peakPatellaFlexDeg=frames[bottom]['patellaFlexDeg'],
                  exactReturn=exact_return, forefootMatricesIdentical=exact_forefoot, maxPelvisHipAnchorErrorMm=max_hip_error,
                  pelvisPitch='100% of r3 trunk target, the upper bound of the supplied pitch range',
                  legMatrices='Direct copy of r3. Distal meshes share the designated forefoot block matrix.')
    payload = dict(schema='claude-v5d-ct-replay-v1', modelRevision=3, sourceCommit=SOURCE_COMMIT,
                   geometry=buffers, meshes=meshes, frames=frames, floorY=min(sole_y) - 0.010)
    output.mkdir(parents=True, exist_ok=True)
    (output / 'replay-data.js').write_text('window.CT_REPLAY = ' + json.dumps(payload, separators=(',', ':'), allow_nan=False) + ';\n')
    (output / 'replay-report.json').write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit('Usage: python replay/export_r3.py SQUAT_FRAMES_V5D_R3_JSON OUTPUT_DIRECTORY')
    export(Path(sys.argv[1]), Path(sys.argv[2]))
