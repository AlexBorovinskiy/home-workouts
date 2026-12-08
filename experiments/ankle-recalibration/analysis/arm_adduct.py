"""Stance arm adduction (owner request 2026-12-07: the arms hang too far from the body at stance).
Rotates the whole right arm (humerus, forearm, hand) about the thorax AP axis through the humeral head centre by
-c(s), c(s) = C0 * (1 - smoothstep(s / S_FADE)), s = pelvis drop / max drop; the left arm is the thorax-plane mirror
(girdle_mirror_left.py). The GH centre does not move, so the shoulder-girdle solution is unchanged; the correction fades out
before the arms come forward (s >= S_FADE), so the bottom pose and the hand path at depth are unchanged.
Input REPLAY = 44cbce7 replay. Output: results/arm_adduct_R.json (right package) -> girdle_mirror_left.py -> both sides."""
import os, sys, json
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); RES = os.path.join(HERE, '..', 'results'); sys.path.insert(0, HERE)
import shoulder_girdle as G
TARGET = float(os.environ.get('TARGET_ABD_DEG', '6')); S_FADE = float(os.environ.get('S_FADE', '0.6'))
sd = G.Side('R'); RP = G.RP; NF = G.NF
Dmax = max(f['pelvisDropMm'] for f in RP['frames'])
def abd(fi):
    d = sd.wrist_build[fi] - sd.gh_build[fi]; return float(np.degrees(np.arctan2(d[2], -d[1])))
C0 = abd(0) - TARGET
def sm(x): x = min(max(x, 0.0), 1.0); return x * x * (3 - 2 * x)
frames = []; rows = []
for fi, f in enumerate(RP['frames']):
    s = f['pelvisDropMm'] / Dmax; c = C0 * (1 - sm(s / S_FADE))
    R = G.axis_rot([1, 0, 0], c)                          # about thorax +X: positive moves +Z (lateral) towards -Y... checked below
    gh = sd.gh_build[fi]; T = np.eye(4); T[:3, :3] = R; T[:3, 3] = gh - R @ gh
    Sf = G.Mrow(fi, G.KST); M = Sf @ T @ np.linalg.inv(Sf)
    frames.append([[round(float(v), 9) for v in (M @ G.Mrow(fi, k)).T.reshape(-1)] for k in sd.arm_keys])
    w = R @ (sd.wrist_build[fi] - gh) + gh; d = w - gh
    rows.append(dict(t=f['t'], s=s, correction_deg=c, abduction_before_deg=abd(fi), abduction_after_deg=float(np.degrees(np.arctan2(d[2], -d[1]))),
                     wrist_shift_mm=float(np.linalg.norm(w - sd.wrist_build[fi]) * 1000)))
json.dump(dict(schema='claude-shoulder-girdle-matrices/1', source='44cbce7 replay', meshIds=sd.arm_keys, t=[f['t'] for f in RP['frames']], frames=frames,
               params=dict(target_abduction_deg=TARGET, C0_deg=C0, s_fade=S_FADE), rows=rows), open(os.path.join(RES, 'arm_adduct_R.json'), 'w'))
for r in rows[0:169:24] + [rows[168]]: print('t %.2f s %.2f corr %5.1f  abd %5.1f -> %5.1f  wrist shift %5.1f mm' % (r['t'], r['s'], r['correction_deg'], r['abduction_before_deg'], r['abduction_after_deg'], r['wrist_shift_mm']))
