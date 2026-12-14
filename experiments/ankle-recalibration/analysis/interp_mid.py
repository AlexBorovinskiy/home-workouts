"""PHYSICS-07: intermediate poses a player would show between exported keyframes.

For every pair of consecutive DESCENT keyframes (the ascent is the exact mirror in time) the pose at u in U (default
0.5) is built per bone the way a generic player does it: world rotation by quaternion slerp, world translation linear
(bone matrices are rigid, column-major local->world, metres). Scalars needed downstream (t, pelvis_drop_mm, trunk pitch,
hip/knee centres, com) are linear in u. Output has the frames schema subset used by tri_crossing.py / plantar checks.
Usage: FRAMES=squat_frames_glideBs3.json OUT=squat_frames_glideBs3_mid.json U=0.5 python3 analysis/interp_mid.py
"""
import os, json
import numpy as np
from scipy.spatial.transform import Rotation as Rot, Slerp
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
mat = lambda v: np.array(v, float).reshape(4, 4).T
flat = lambda M: M.T.reshape(-1).tolist()


def interp_bone(A, B, u):
    A, B = mat(A), mat(B); s = Slerp([0, 1], Rot.from_matrix([A[:3, :3], B[:3, :3]]))
    M = np.eye(4); M[:3, :3] = s([u]).as_matrix()[0]; M[:3, 3] = (1 - u) * A[:3, 3] + u * B[:3, 3]; return flat(M)


def lin(a, b, u): return ((1 - u) * np.array(a, float) + u * np.array(b, float)).tolist()


if __name__ == '__main__':
    src = os.environ.get('FRAMES', 'squat_frames_glideBs3.json'); U = [float(x) for x in os.environ.get('U', '0.5').split(',')]
    F = json.load(open(os.path.join(ROOT, 'results', src)))['frames']
    D = [f for f in F if f['direction'] == 'descent' or f.get('hold_until') is not None]
    keys, out = [], []
    for f in D:   # unique keyframes only (export duplicates each key; dedup on the bone set)
        k = json.dumps(f['bones_right'], sort_keys=True)
        if not keys or k != keys[-1][0]: keys.append((k, f))
    for (_, a), (_, b) in zip(keys, keys[1:]):
        for u in U:
            g = dict(t=lin([a['t']], [b['t']], u)[0], direction='descent', phase='interp', interp=dict(u=u, t0=a['t'], t1=b['t']),
                     pelvis_drop_mm=lin([a['pelvis_drop_mm']], [b['pelvis_drop_mm']], u)[0],
                     pelvis=dict(hip_centre_right=lin(a['pelvis']['hip_centre_right'], b['pelvis']['hip_centre_right'], u),
                                 hip_centre_left=lin(a['pelvis']['hip_centre_left'], b['pelvis']['hip_centre_left'], u),
                                 trunk_pitch_deg=lin([a['pelvis']['trunk_pitch_deg']], [b['pelvis']['trunk_pitch_deg']], u)[0]),
                     knee_centre_right=lin(a['knee_centre_right'], b['knee_centre_right'], u), com=lin(a['com'], b['com'], u),
                     bones_right={n: interp_bone(a['bones_right'][n], b['bones_right'][n], u) for n in a['bones_right']},
                     bones_left={n: interp_bone(a['bones_left'][n], b['bones_left'][n], u) for n in a['bones_left']})
            out.append(g)
    json.dump(dict(schema='claude-squat-frames-interp/1', source='results/' + src, U=U, n_keys=len(keys), frames=out),
              open(os.path.join(ROOT, 'results', os.environ.get('OUT', 'squat_frames_interp.json')), 'w'))
    print('keys', len(keys), 'intermediate poses', len(out))
