"""Frontal-plane straightening of the whole axial chain sacrum -> skull on an accepted squat candidate (owner request
2026-12-08). Per-level constant lateral-bend offsets (rotation about each joint's AP axis, fixed in the parent vertebra)
are composed down the chain exactly like the sagittal MVP-12 offsets, so the accepted sagittal posture, the squat cycle,
the lumbopelvic rhythm, the shoulder girdle and the arm symmetry are kept (girdle/arms/sternum follow T4, ribs follow
their own thoracic vertebra, jaw follows the skull).

Angles: minimise sum(z_i^2) of the vertebral-body centroids (row 0, world +Z = right, pelvic midline z = 0) plus a
smoothness and magnitude penalty, per-level bounds LIM_TL (lumbar/thoracic) and LIM_C (cervical). Planar solve in the
frontal plane, exact 3D application to all 337 rows.
Checks: adjacent spine pairs, rib k - rib k+1 and rib k - T(k-1)/T(k+1) per side, signed gap + penetrating vertices
(KD-tree, nearest-normal) before vs after at rows 0 / 84 / 168; centroid z before/after; hand shift.
Run: REPLAY=<candidate replay-data.js> UPPER=<upper assets dir> python3 analysis/frontal_chain.py
Writes results/frontal_chain_e91dccb.json (+ patch matrices) and results/frontal_chain_e91dccb_front.png."""
import os, sys, json
import numpy as np
from scipy.optimize import minimize
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); RES = os.path.join(HERE, '..', 'results')
import shoulder_girdle as G
LIM_TL = float(os.environ.get('LIM_TL', '1.5')); LIM_C = float(os.environ.get('LIM_C', '3.0'))
W_SMOOTH = float(os.environ.get('W_SMOOTH', '2.0')); W_MAG = float(os.environ.get('W_MAG', '0.3'))
TAG = os.environ.get('TAG', 'e91dccb')
RP = G.RP; IDS = [m['id'] for m in RP['meshes']]; NF = len(RP['frames'])
def kid(n): return [i for i in IDS if '"%s"' % n in i][0]
CHAIN = ['sacrum'] + ['lumbar%d' % i for i in range(5, 0, -1)] + ['thoracic%d' % i for i in range(12, 0, -1)] + ['cerv%d' % i for i in range(7, 0, -1)] + ['skull']
KEY = {n: kid(n) for n in CHAIN}
ATTACH = {}
for k in range(1, 13):
    for s in 'LR': ATTACH[kid('rib%d_%s' % (k, s))] = 'thoracic%d' % k
ATTACH[kid('sternum')] = 'thoracic4'; ATTACH[kid('jaw')] = 'skull'
for m in RP['meshes']:
    if m['group'] in ('shoulder', 'arm', 'hand'): ATTACH[m['id']] = 'thoracic4'
LOC = {}
def loc(k):
    if k not in LOC: LOC[k] = G.local(k)
    return LOC[k]
M0 = {n: G.Mrow(0, KEY[n]) for n in CHAIN}
CEN = np.array([(loc(KEY[n]) @ M0[n][:3, :3].T + M0[n][:3, 3]).mean(0) for n in CHAIN])      # world centroids, row 0
PIV = (CEN[:-1] + CEN[1:]) / 2                                                                # joint j between CHAIN[j] and CHAIN[j+1]
NJ = len(CHAIN) - 1
LIM = np.array([LIM_C if (CHAIN[j + 1].startswith('cerv') or CHAIN[j + 1] == 'skull') else LIM_TL for j in range(NJ)])

def planar(a):
    """centroids (y,z) after applying frontal rotations a (deg, + moves the upper part to -z / left)."""
    P = CEN[:, 1:].copy(); piv = PIV[:, 1:].copy()
    for j in range(NJ):
        t = np.radians(a[j]); R = np.array([[np.cos(t), np.sin(t)], [-np.sin(t), np.cos(t)]])
        P[j + 1:] = (P[j + 1:] - piv[j]) @ R.T + piv[j]; piv[j + 1:] = (piv[j + 1:] - piv[j]) @ R.T + piv[j]
    return P
def cost(a):
    z = planar(a)[:, 1] * 1000; return float((z ** 2).sum() + W_SMOOTH * (np.diff(a) ** 2).sum() + W_MAG * (a ** 2).sum())
ZERO = set(x for x in os.environ.get('ZERO_JOINTS', '').split(',') if x)      # child names whose joint angle is fixed at 0
BOUNDS = [(0.0, 0.0) if CHAIN[j + 1] in ZERO else (-l, l) for j, l in enumerate(LIM)]
sol = minimize(cost, np.zeros(NJ), bounds=BOUNDS, method='L-BFGS-B')
ANG = sol.x
# sign check: + angle must move the upper part to -z: verify with the planar model, then use the same sign in 3D
def axis_rot(ax, deg):
    a = ax / np.linalg.norm(ax); t = np.radians(deg); K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]]); return np.eye(3) + np.sin(t) * K + (1 - np.cos(t)) * K @ K
_test = axis_rot(np.array([1.0, 0, 0]), 10) @ np.array([0, 1.0, 0])     # rotating a point above the pivot about +X by +10 deg
SIGN = 1.0 if _test[2] < 0 else -1.0                                     # want + angle -> -z
HINGE = []
for j in range(NJ):
    p = CHAIN[j]; Pi = np.linalg.inv(M0[p]); ax_l = Pi[:3, :3] @ np.array([1.0, 0, 0]); piv_l = Pi[:3, :3] @ PIV[j] + Pi[:3, 3]
    R = axis_rot(ax_l, SIGN * ANG[j]); T = np.eye(4); T[:3, :3] = R; T[:3, 3] = piv_l - R @ piv_l; HINGE.append(T)

def corrections(fi):
    corr = {CHAIN[0]: np.eye(4)}
    for j in range(NJ):
        P = G.Mrow(fi, KEY[CHAIN[j]]); corr[CHAIN[j + 1]] = corr[CHAIN[j]] @ P @ HINGE[j] @ np.linalg.inv(P)
    return corr
def patched(fi):
    c = corrections(fi); out = {}
    for n in CHAIN[1:]: out[KEY[n]] = c[n] @ G.Mrow(fi, KEY[n])
    for k, lvl in ATTACH.items(): out[k] = c[lvl] @ G.Mrow(fi, k)
    return out

# ---------- contacts ----------
def mirror_fix(k, P):
    m = RP['meshes'][IDS.index(k)]
    if m.get('mirrorZ'): P = P.copy(); P[:, 2] *= -1; P = P.reshape(-1, 3, 3)[:, [0, 2, 1]].reshape(-1, 3)
    return P
SURF = {}
def surf(k):
    if k not in SURF:
        m = RP['meshes'][IDS.index(k)]; SURF[k] = G.Surf(G.unique_surface(mirror_fix(k, G.local(m['geometry']))))
    return SURF[k]
PAIRS = [(KEY[CHAIN[j]], KEY[CHAIN[j + 1]], '%s-%s' % (CHAIN[j], CHAIN[j + 1])) for j in range(NJ)]
for s in 'LR':
    for k in range(1, 12): PAIRS.append((kid('rib%d_%s' % (k, s)), kid('rib%d_%s' % (k + 1, s)), 'rib%d-rib%d_%s' % (k, k + 1, s)))
    for k in range(1, 13):
        for t in (k - 1, k + 1):
            if 1 <= t <= 12: PAIRS.append((kid('rib%d_%s' % (k, s)), kid('thoracic%d' % t), 'rib%d_%s-T%d' % (k, s, t)))
def contact_report(fi, mats):
    out = {}
    for a, b, name in PAIRS:
        A = mats.get(a, G.Mrow(fi, a)); B = mats.get(b, G.Mrow(fi, b))
        g, n = G.sgap(surf(a).placed(A[:3, :3], A[:3, 3]), surf(b).placed(B[:3, :3], B[:3, 3])); out[name] = (g, n)
    return out

if __name__ == '__main__':
    after = planar(ANG)
    print('angles (deg):', ' '.join('%s %.2f' % (CHAIN[j + 1].replace('thoracic', 'T').replace('lumbar', 'L').replace('cerv', 'C'), ANG[j]) for j in range(NJ)))
    print('z before:', np.round(CEN[:, 2] * 1000, 1).tolist()); print('z after :', np.round(after[:, 1] * 1000, 1).tolist())
    # 3D check of the centroids after the exact application at rows 0 and 168
    cz = {}
    for fi in (0, 168):
        P = patched(fi); cz[fi] = [float(((loc(KEY[n]) @ (P[KEY[n]] if n != 'sacrum' else G.Mrow(fi, KEY[n]))[:3, :3].T) + (P[KEY[n]] if n != 'sacrum' else G.Mrow(fi, KEY[n]))[:3, 3]).mean(0)[2] * 1000) for n in CHAIN]
    print('3D z after row 0  :', np.round(cz[0], 1).tolist()); print('3D z after row 168:', np.round(cz[168], 1).tolist())
    # hands: wrist proxy = centroid of the capitate
    hand = {}
    for s in ('RA3C', 'LA3C'):
        k = kid(s); P = patched(168)[k]; Q = G.Mrow(168, k); L = loc(RP['meshes'][IDS.index(k)]['geometry'])
        hand[s] = float(np.linalg.norm((L @ P[:3, :3].T + P[:3, 3]).mean(0) - (L @ Q[:3, :3].T + Q[:3, 3]).mean(0)) * 1000)
    print('hand shift at the bottom (mm):', hand)
    FOCUS = [x for x in os.environ.get('FULL_CYCLE_PAIRS', '').split(',') if x]
    if FOCUS:
        sel = [p for p in PAIRS if p[2] in FOCUS]; fc = {}
        for fi in range(NF):
            P = patched(fi)
            for a, b, name in sel:
                A0 = G.Mrow(fi, a); B0 = G.Mrow(fi, b); A1 = P.get(a, A0); B1 = P.get(b, B0)
                g0 = G.sgap(surf(a).placed(A0[:3, :3], A0[:3, 3]), surf(b).placed(B0[:3, :3], B0[:3, 3]))[0]
                g1 = G.sgap(surf(a).placed(A1[:3, :3], A1[:3, 3]), surf(b).placed(B1[:3, :3], B1[:3, 3]))[0]
                fc.setdefault(name, []).append((g0, g1))
        full_cycle = {n: dict(min_before_mm=min(x[0] for x in v), min_after_mm=min(x[1] for x in v), frames_newly_negative=sum(1 for x in v if x[0] >= 0 and x[1] < 0),
                              frames_negative_before=sum(1 for x in v if x[0] < 0), frames_negative_after=sum(1 for x in v if x[1] < 0)) for n, v in fc.items()}
        for n, v in full_cycle.items(): print('FULL CYCLE', n, {k: (round(x, 2) if isinstance(x, float) else x) for k, x in v.items()})
    else: full_cycle = None
    rows = (0, 84, 168); contacts = {}
    for fi in rows:
        before = contact_report(fi, {}); aft = contact_report(fi, patched(fi))
        contacts[fi] = {name: dict(before_gap_mm=before[name][0], before_verts=before[name][1], after_gap_mm=aft[name][0], after_verts=aft[name][1]) for name in before}
    new = sorted({n for fi in rows for n, v in contacts[fi].items() if v['before_verts'] == 0 and v['after_verts'] > 0})
    worse = sorted({n for fi in rows for n, v in contacts[fi].items() if v['before_verts'] > 0 and v['after_verts'] > v['before_verts'] * 1.2 + 20})
    better = sorted({n for fi in rows for n, v in contacts[fi].items() if v['before_verts'] > 0 and v['after_verts'] < v['before_verts'] * 0.8 - 20})
    print('NEW crossings:', new); print('worse (>20% and >20 verts):', worse); print('better:', better)
    # patch matrices for all rows (replay order, column-major), only changed meshes
    changed = [KEY[n] for n in CHAIN[1:]] + list(ATTACH)
    frames = []
    for fi in range(NF):
        P = patched(fi); frames.append([[round(float(v), 9) for v in P[k].T.reshape(-1)] for k in changed])
    json.dump(dict(schema='claude-frontal-chain/1', source=os.environ.get('REPLAY'), angles_deg={CHAIN[j] + '-' + CHAIN[j + 1]: float(ANG[j]) for j in range(NJ)},
                   limits=dict(lumbar_thoracic=LIM_TL, cervical=LIM_C, zero_joints=sorted(ZERO)), full_cycle_pairs=full_cycle, centroid_z_before_mm=(CEN[:, 2] * 1000).tolist(), centroid_z_after_mm=dict(row0=cz[0], row168=cz[168]),
                   names=CHAIN, hand_shift_bottom_mm=hand, contacts={str(k): v for k, v in contacts.items()}, new_crossings=new, worse=worse, better=better,
                   convention='4x4 local->world column-major, replay order of meshIds; replaces exactly these matrices', meshIds=changed, t=[f['t'] for f in RP['frames']], frames=frames),
              open(os.path.join(RES, 'frontal_chain_%s.json' % TAG), 'w'))
    # front render (row 0 and 168), before / after
    import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    show = [KEY[n] for n in CHAIN] + [kid('rib%d_%s' % (k, s)) for k in range(1, 13) for s in 'LR'] + [kid('sternum'), kid('jaw')] + [k for k in ATTACH if RP['meshes'][IDS.index(k)]['group'] == 'shoulder']
    show += [kid('pelvis","R'), kid('pelvis","L')] if False else []
    fig, ax = plt.subplots(1, 4, figsize=(16, 8), sharey=False)
    for c, (fi, use, title) in enumerate(((0, False, 'stance - before'), (0, True, 'stance - after'), (168, False, 'bottom - before'), (168, True, 'bottom - after'))):
        P = patched(fi) if use else {}
        for k in show:
            M = P.get(k, G.Mrow(fi, k)); L = mirror_fix(k, G.local(RP['meshes'][IDS.index(k)]['geometry']))[::30]; Wp = L @ M[:3, :3].T + M[:3, 3]
            col = '#7c6fd6' if any(s in k for s in ('lumbar', 'thoracic', 'cerv', 'sacrum')) else '#c9c1f2' if 'rib' in k or 'sternum' in k else '#8fb8e8' if 'CTShoulder' in k else '#d9d2f7'
            ax[c].scatter(Wp[:, 2], Wp[:, 1], s=0.15, c=col)
        ax[c].axvline(0, color='#d1242f', lw=0.7); ax[c].set_aspect('equal'); ax[c].set_title(title); ax[c].set_xlabel('z (right), m'); ax[c].invert_xaxis()
    plt.suptitle('Frontal axial chain, %s (red: pelvic midline z = 0; viewer faces the model)' % TAG); plt.tight_layout()
    plt.savefig(os.path.join(RES, 'frontal_chain_%s_front.png' % TAG), dpi=90)
