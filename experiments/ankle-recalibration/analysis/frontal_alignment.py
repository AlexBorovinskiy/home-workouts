"""MVP-12 frontal component: lateral list of the donor spine and a minimal correction.
Input: a replay-data.js (REPLAY env; default the 11403d5 thorax-mirror build) + upper assets (UPPER env).
Vertebral mesh centroids at row 0 (world, +Z right, pelvic plane z=0). The correction is a uniform left lateral bend at
the four lumbar joints L5-L4 .. L2-L1 (planar, frontal plane) so that T1 returns to the pelvic midline AND the total
rotation cancels the thorax roll measured from the rib-pair plane (3.03 deg). Writes results/frontal_alignment_11403d5.json."""
import os, sys, json
import numpy as np
from scipy.optimize import fsolve
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import shoulder_girdle as G
ROLL = float(os.environ.get('THORAX_ROLL_DEG', '3.03'))   # from the rib-pair plane normal (thorax_mirror / girdle_mirror_left)
ids = [m['id'] for m in G.RP['meshes']]
N = ['lumbar%d' % i for i in range(5, 0, -1)] + ['thoracic%d' % i for i in range(12, 0, -1)] + ['cerv%d' % i for i in range(7, 0, -1)]
C3 = np.array([G.pose(0, k, G.local(k)).mean(0) for k in [[i for i in ids if '"%s"' % n in i][0] for n in N]]); C = C3[:, [1, 2]]
LUMB = ['lumbar4', 'lumbar3', 'lumbar2', 'lumbar1']
def apply(al):
    P = C.copy()
    for i, n in enumerate(N):
        if n in LUMB:
            piv = (P[i - 1] + P[i]) / 2; t = np.radians(al); R = np.array([[np.cos(t), np.sin(t)], [-np.sin(t), np.cos(t)]]); P[i:] = (P[i:] - piv) @ R.T + piv
    return P
al = float(fsolve(lambda x: [apply(x[0])[N.index('thoracic1')][1]], [0.5])[0]); P = apply(al)
seg = np.diff(C, axis=0); incl = np.degrees(np.arctan2(seg[:, 1], seg[:, 0]))
out = dict(source=os.environ.get('REPLAY', '11403d5 replay'), names=N, centroid_z_mm_before=(C[:, 1] * 1000).round(1).tolist(), centroid_z_mm_after=(P[:, 1] * 1000).round(1).tolist(),
           segment_frontal_inclination_deg=incl.round(2).tolist(), correction=dict(joints=['L5-L4', 'L4-L3', 'L3-L2', 'L2-L1'], left_lateral_bend_deg_each=al, total_deg=4 * al,
           thorax_roll_deg=ROLL, convention='rotation about the joint AP axis (+X), moving the upper body to -Z (left); constant over the cycle (posture offset, like the sagittal MVP-12 offsets)'))
json.dump(out, open(os.path.join(HERE, '..', 'results', 'frontal_alignment_11403d5.json'), 'w'), indent=1)
print('per-joint %.2f deg, total %.2f deg (thorax roll %.2f)' % (al, 4 * al, ROLL)); [print('%-11s z %6.1f -> %6.1f mm' % (n, C[i, 1] * 1000, P[i, 1] * 1000)) for i, n in enumerate(N) if n in ('lumbar1', 'thoracic12', 'thoracic5', 'thoracic1', 'cerv1')]
