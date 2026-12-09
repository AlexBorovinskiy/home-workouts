"""Timing for claude-squat-frames (BALANCE-SUPPORT-02; ENGINEER 7536977534, 7543566350).
path_times(frames, T): cosine ease over the path q = [COM height / 0.1 m, trunk pitch / 60 deg]; repeated poses (zero path)
are removed so time is strictly increasing without epsilons; the bottom lands exactly at T.
CLI: python3 analysis/retime_frames.py IN.json OUT.json  - re-times an exported file (descent keyframes, hold, mirrored ascent)
and prints min dt and the COM vertical acceleration range before/after."""
import sys, json
import numpy as np
def path_q(f): return [-f['com'][1] / 0.1, f['pelvis']['trunk_pitch_deg'] / 60.0]
def path_times(frames, T):
    q = np.array([path_q(f) for f in frames]); seg = np.linalg.norm(np.diff(q, axis=0), axis=1)
    keep = [0] + [i + 1 for i in range(len(seg)) if seg[i] > 1e-12]
    q = q[keep]; sp = np.r_[0, np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]; sp /= sp[-1]
    return keep, T * np.arccos(np.clip(1 - 2 * sp, -1, 1)) / np.pi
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
    D['frames'] = seq; D['timing'] = dict(tm, mode='path: cosine ease over [COM height/0.1 m, trunk/60 deg], zero-path guard (analysis/retime_frames.py)')
    json.dump(D, open(sys.argv[2], 'w')); after = com_acc(seq)
    print('frames %d -> %d | min dt %.4f -> %.4f s | COM a %.2f..%.2f -> %.2f..%.2f m/s2' % (len(F), len(seq), before[0], after[0], before[1], before[2], after[1], after[2]))
