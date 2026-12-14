"""Timing for claude-squat-frames (BALANCE-SUPPORT-02; ENGINEER 7536977534, 7543566350).
path_times(frames, T): cosine ease over the path q = [COM height / 0.1 m, trunk pitch / 60 deg] plus small (x0.1) joint-angle terms;
only frames whose full pose repeats the previous one are removed (bottom pose kept); zero path raises. Bottom lands exactly at T.
CLI: python3 analysis/retime_frames.py IN.json OUT.json  - re-times an exported file (descent keyframes, hold, mirrored ascent)
and prints min dt and the COM vertical acceleration range before/after."""
import sys, json
import numpy as np
def path_q(f):
    j = f['joints']   # main terms: COM height, trunk; small secondary terms so any joint change gets time (NORD 7546518012)
    return [-f['com'][1] / 0.1, f['pelvis']['trunk_pitch_deg'] / 60.0, 0.1 * j['knee_flex_deg'] / 30.0, 0.1 * j['shank_inclination_deg'] / 20.0,
            0.1 * j['tibial_rotation_deg'] / 10.0, 0.1 * j['subtalar_deg'] / 10.0, 0.1 * j['heel_roll_deg'] / 10.0, 0.1 * j['talocrural_rot_deg'] / 20.0]
def same_pose(a, b, tol=1e-12):
    # both sides compared explicitly (QA 7552244652): a left-only change must never be dropped
    for side in ('bones_right', 'bones_left'):
        if set(a.get(side, {})) != set(b.get(side, {})): return False
        for k in a.get(side, {}):
            if np.max(np.abs(np.array(a[side][k]) - np.array(b[side][k]))) > tol: return False
    return a['pelvis']['trunk_pitch_deg'] == b['pelvis']['trunk_pitch_deg']
def path_times(frames, T):
    # drop only frames whose FULL pose equals the previous kept one; the last (bottom) pose always survives
    keep = [0]
    for i in range(1, len(frames)):
        if not same_pose(frames[i], frames[keep[-1]]): keep.append(i)
        elif i == len(frames) - 1: keep[-1] = i
    q = np.array([path_q(frames[i]) for i in keep]); seg = np.linalg.norm(np.diff(q, axis=0), axis=1)
    if len(keep) < 2 or seg.sum() <= 0: raise ValueError('zero path: no motion to time')
    if (seg <= 0).any(): raise ValueError('pose differs but path step is zero at keyframes %s' % [keep[i + 1] for i in np.where(seg <= 0)[0]])
    sp = np.r_[0, np.cumsum(seg)]; sp /= sp[-1]
    import os
    if os.environ.get('EASE', 'cosine') == 'minjerk':   # PHYSICS-01: min-jerk s(u)=10u^3-15u^4+6u^5 -> zero velocity AND acceleration at both ends (hold edges)
        ug = np.linspace(0, 1, 20001); sg = 10 * ug**3 - 15 * ug**4 + 6 * ug**5; u = np.interp(sp, sg, ug)
    else:
        u = np.arccos(np.clip(1 - 2 * sp, -1, 1)) / np.pi
    u[0], u[-1] = 0.0, 1.0      # normalised ease, exact endpoints (QA 7549209690)
    t = T * u; t[-1] = T
    if not np.all(np.isfinite(t)) or not np.all(np.diff(t) > 0):                       # QA 7547718555: floating-point collapse
        bad = np.where(~(np.diff(t) > 0))[0]
        raise ValueError('infeasible timing: timestamps not strictly increasing/finite at keyframes %s' % [keep[i + 1] for i in bad])
    return keep, t
def com_acc(F):
    t = np.array([f['t'] for f in F]); y = np.array([f['com'][1] for f in F]); i = np.r_[True, np.diff(t) > 0]
    t, y = t[i], y[i]; a = np.gradient(np.gradient(y, t), t); return float(np.diff(t).min()), float(a[1:-1].min()), float(a[1:-1].max())
if __name__ == '__main__':
    D = json.load(open(sys.argv[1])); F = D['frames']; tm = D.get('timing', {}); T_DOWN, T_HOLD, T_UP = tm.get('T_DOWN', 2.0), tm.get('T_HOLD', 0.5), tm.get('T_UP', 2.0)
    before = com_acc(F); desc = [f for f in F if f['direction'] == 'descent']
    keep, tt = path_times(desc, T_DOWN); desc = [desc[i] for i in keep]; seq = []
    for f, t in zip(desc, tt): g = dict(f); g['t'] = float(t); g.pop('hold_until', None); seq.append(g)
    for f, t in zip(reversed(desc[:-1]), reversed(tt[:-1])): g = dict(f); g['t'] = float(T_DOWN + T_HOLD + T_UP - t * T_UP / T_DOWN); g['direction'] = 'ascent'; g.pop('hold_until', None); seq.append(g)
    seq[len(desc) - 1]['hold_until'] = T_DOWN + T_HOLD
    D['frames'] = seq; D['timing'] = dict(tm, mode='path: cosine ease over [COM height/0.1 m, trunk/60 deg, 0.1 x joint angles], full-pose duplicate guard (analysis/retime_frames.py)')
    json.dump(D, open(sys.argv[2], 'w')); after = com_acc(seq)
    print('frames %d -> %d | min dt %.4f -> %.4f s | COM a %.2f..%.2f -> %.2f..%.2f m/s2' % (len(F), len(seq), before[0], after[0], before[1], before[2], after[1], after[2]))
