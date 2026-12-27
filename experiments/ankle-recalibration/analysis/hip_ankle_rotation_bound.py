"""Feasibility bound for a knee correction by rigid rotation of the lower chain about the hip-ankle line (cf. Lead D.9 #8113527558).
Producer-side, on exported frames (default B, results/squat_frames_glideBs3par.json). For selected keys, femur+patella+tibia+fibula
(and the knee centre) are rotated by theta about the line hip_centre_right -> talocrural centre (selected centre L.c mapped by the
tibia), so hip and ankle centres stay fixed and the knee moves medially. Two foot hypotheses:
  case A: talus/calcaneus/forefoot fixed (pure mortise accommodation) -> tibia-talus, fibula-talus, calcaneus-fibula gaps;
  case B: talus rotates with the tibia, calcaneus/forefoot fixed      -> talus-calcaneus, talus-navicular, calcaneus-fibula gaps.
Knee = producer knee_centre_right; offset lateral of the foot axis as in knee_tracking_B.py. Gaps = signed nearest-vertex
distances as gaps.pair_gap (negative = penetration). Prints aggregates only. Geometric bound, not a motion, force or registered
landmark. Usage (from experiments/ankle-recalibration): python3 analysis/hip_ankle_rotation_bound.py [frames.json]"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
os.environ.setdefault('ANKLE_DATA', os.path.join(HERE, '..', 'data_sym'))
import numpy as np
from geom import surf, signed_gap
from stance import Leg

FR = sys.argv[1] if len(sys.argv) > 1 else 'results/squat_frames_glideBs3par.json'
F = json.load(open(FR))['frames']
M = lambda f, b: np.array(f['bones_right'][b], float).reshape(4, 4).T
tf = lambda Mx, P: P @ Mx[:3, :3].T + Mx[:3, 3]
L = Leg('r'); A0 = L.A0
D = os.path.join(os.environ['ANKLE_DATA'], 'foot')
cal = np.load(os.path.join(D, 'calcaneus_r.npy')).reshape(-1, 3); mt2 = np.load(os.path.join(D, 'metatarsal_2_r.npy')).reshape(-1, 3)
S = {n: surf(n, 'r') for n in ('tibia', 'fibula', 'talus', 'calcaneus', 'navicular')}
mt = S['tibia'][0][:, 1] < -0.33; mf = S['fibula'][0][:, 1] < -0.33


def rot_about(axis, c, th):
    a = axis / np.linalg.norm(axis); K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    R = np.eye(3) + np.sin(th) * K + (1 - np.cos(th)) * K @ K; T = np.eye(4); T[:3, :3] = R; T[:3, 3] = c - R @ c; return T


def gap(a, Ma, b, Mb, ma=None, mb=None):
    g1 = signed_gap(S[a], Ma, S[b], Mb, maskA=ma, maskB=None if mb is None else mb)[0]
    g2 = signed_gap(S[b], Mb, S[a], Ma, maskA=mb, maskB=ma)[0]
    return min(g1.min(), g2.min()) * 1000


def foot_offset(f, k):
    C = tf(M(f, 'calcaneus'), cal); T = tf(M(f, 'forefoot'), mt2); heel = C[np.argmin(C[:, 0])]; head = T[T[:, 0] > np.percentile(T[:, 0], 90)].mean(0)
    a = (head - heel)[[0, 2]]; a /= np.linalg.norm(a); n = np.array([-a[1], a[0]]); return float((k[[0, 2]] - heel[[0, 2]]) @ n * 1000)


ib = int(np.argmax([f['pelvis_drop_mm'] for f in F]))
keys = sorted(set([100, 200, ib]))
print('frames', FR, 'keys', keys)
for i in keys:
    f = F[i]; Mt, Mf, Mta, Mc, Mff = M(f, 'tibia'), M(f, 'fibula'), M(f, 'talus'), M(f, 'calcaneus'), M(f, 'forefoot')
    H = np.array(f['pelvis']['hip_centre_right']); K = np.array(f['knee_centre_right'])
    Ac = tf(Mt @ np.linalg.inv(A0[0]), L.c[None])[0]; ax = Ac - H
    # sign: positive theta moves the knee medially (towards -Z for the right leg, Z = right)
    s = 1.0 if (tf(rot_about(ax, H, 0.01), K[None])[0] - K)[2] < 0 else -1.0
    off0 = foot_offset(f, K)
    print(f'key {i} t {f["t"]:.3f} drop {f["pelvis_drop_mm"]:.1f} knee lateral of foot axis {off0:.1f} mm, hip-ankle line length {np.linalg.norm(ax)*1000:.0f} mm')
    for th in (0, 2, 4, 6, 8, 10):
        R = rot_about(ax, H, s * np.radians(th)); Kr = tf(R, K[None])[0]
        gA = dict(tib_tal=gap('talus', Mta, 'tibia', R @ Mt, mb=mt), fib_tal=gap('talus', Mta, 'fibula', R @ Mf, mb=mf), cal_fib=gap('calcaneus', Mc, 'fibula', R @ Mf, mb=mf))
        gB = dict(tal_cal=gap('talus', R @ Mta, 'calcaneus', Mc), tal_nav=gap('talus', R @ Mta, 'navicular', Mff), cal_fib=gap('calcaneus', Mc, 'fibula', R @ Mf, mb=mf))
        print(f'  theta {th:2d} deg: knee medial shift {off0-foot_offset(f, Kr):5.1f} mm | A fixed talus: ' + ' '.join(f'{k} {v:6.2f}' for k, v in gA.items())
              + ' | B talus with tibia: ' + ' '.join(f'{k} {v:6.2f}' for k, v in gB.items()))
