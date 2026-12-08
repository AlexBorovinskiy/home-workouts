"""Compare CLI outputs to all control rows, orientations and support origins in metres."""
import json
from pathlib import Path
import sys
from importlib.util import module_from_spec, spec_from_file_location

import numpy as np
from scipy.spatial.transform import Rotation

spec = spec_from_file_location('v5d', Path(__file__).with_name('v5d-profile.py'))
v5d = module_from_spec(spec)
spec.loader.exec_module(v5d)
control = v5d.read_control()
baseline, changed, negative = map(Path, sys.argv[1:])
read = lambda path: json.loads(path.read_text())
reports = [read(p / 'run-report.json') for p in (baseline, changed)]
a, b = (read(p / 'world-samples.json') for p in (baseline, changed))
links = a['links']
assert b['links'] == links and len(links) == 43
slots = [next(i for i, m in enumerate(control['meshes']) if m['id'] == k) for k in links]
ref = control['frames']
bottom = 168
for variant in (a, b):
    frames = variant['frames']
    assert len(frames) == len(ref) == 337
    assert [(f['t'], f['holdUntil']) for f in frames] == [(f['t'], f.get('holdUntil')) for f in ref]
    assert frames[bottom]['holdUntil'] == 2.5 and frames[-1]['t'] == 4.5
    assert np.argmax([f['dropMm'] for f in frames]) == bottom
    assert np.array_equal(frames[0]['matrices'], frames[-1]['matrices'])
    assert all(np.array_equal(f['matrices'], g['matrices']) for f, g in zip(frames, reversed(frames)))
assert read(negative / 'run-report.json')['status'] == 'infeasible'
assert not (negative / 'world-samples.json').exists()

def matrices(rows):
    return np.asarray(rows).reshape(len(rows), len(links), 4, 4).swapaxes(-1, -2)

reference = matrices([[f['matrices'][i] for i in slots] for f in ref])
def world(variant):
    return matrices([f['matrices'] for f in variant['frames']])

def distances(a, b):
    pos = np.linalg.norm(a[..., :3, 3] - b[..., :3, 3], axis=-1) * 1000
    rot = a[..., :3, :3].swapaxes(-1, -2) @ b[..., :3, :3]
    ang = np.degrees(Rotation.from_matrix(rot.reshape(-1, 3, 3)).magnitude()).reshape(pos.shape)
    return pos, ang

pos, ang = distances(world(a), reference)
print('baseline all links max origin mm / orientation deg:', pos.max(), ang.max())
print('baseline pelvis root max origin mm / orientation deg:', pos[:, 0].max(), ang[:, 0].max())
depth_error = max(abs(f['dropMm'] - r['pelvisDropMm']) for f, r in zip(a['frames'], ref))
print('baseline max depth error mm:', depth_error)
print('bottom depth mm / knee deg:', [(v['peakDepthMm'], v['peakKneeDeg']) for v in reports])
assert pos.max() < .05 and ang.max() < .05 and depth_error < .05
assert abs(reports[0]['peakKneeDeg'] - reports[1]['peakKneeDeg'] - 5.7) < 1e-6
# An off-grid changed bottom cannot be obtained by selecting another control row.
assert min(abs(f['kneeDeg'] - reports[1]['peakKneeDeg']) for f in a['frames']) > .1
assert reports[0]['peakDepthMm'] - reports[1]['peakDepthMm'] > 1
for variant, report in zip((a, b), reports):
    w = world(variant)
    support = [links.index(s) for s in report['supports']]
    assert len(support) == 20
    p, r = distances(w[:, support], w[:1, support])
    print('20 supports max origin mm / orientation deg:', p.max(), r.max())
    assert p.max() < 1e-6 and r.max() < 1e-6
    assert report['maxStage2ClosureResidualMm'] < .5
# Calibrate each hip landmark once in the neutral pelvis and femur. Re-evaluate
# both sides using independent links, including the mirrored leg, at every time.
landmarks = json.loads(v5d.blob(v5d.CLAUDE, v5d.PACKAGE + '/results/squat_frames_v5d_r5.json'))['frames'][0]['pelvis']
for variant in (a, b):
    w = world(variant)
    residuals = []
    for side, name in [('r', 'right'), ('l', 'left')]:
        centre = np.r_[landmarks['hip_centre_' + name], 1]
        femur = links.index('femur-' + side)
        root_point = w[:, 0] @ np.linalg.solve(reference[0, 0], centre)
        leg_point = w[:, femur] @ np.linalg.solve(reference[0, femur], centre)
        residuals.append(np.max(np.linalg.norm(root_point - leg_point, axis=1)) * 1000)
    print('hip closure max right / left mm:', *residuals)
