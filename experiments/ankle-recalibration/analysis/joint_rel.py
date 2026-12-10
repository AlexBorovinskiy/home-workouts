"""ANATOMY-ANKLE-01C metrics: parent-relative transforms of STJ (talus->calcaneus), TN (talus->forefoot block: navicular),
CC (calcaneus->forefoot block: cuboid) per exported frame. Q(t) = inv(T_parent(t)) T_child(t) (parent-local).
Stance delta D(t) = Q(t) inv(Q(0)), parent-local: rotation log vector (deg, parent-local axes) and |angle|; translation of the
declared origin = child articular-bone centroid at stance in parent-local (calcaneus / navicular / cuboid), mm.
Signed components along the documented solver axes (subtalar sax for STJ, Chopart cax for CC; both for TN) are given in
parent-local coordinates, not an Euler sum. Donor-relative = same quantities with Q_donor (phi = psi = 0) as reference.
The whole-foot grounding G cancels in every Q (same G on parent and child), so G is not anatomical motion here.
Also: per-frame solver scalars from frames['joints'] (donor-relative) and stance-relative (frame 0).
Run: python3 analysis/joint_rel.py FRAMES.json [...] -> results/joint_rel_<stem>.json"""
import os, sys, json
import numpy as np
from scipy.spatial.transform import Rotation as Rot
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); ROOT = os.path.join(HERE, '..')
os.environ.setdefault('ANKLE_DATA', os.path.join(ROOT, 'data_sym'))
import chain as _chain
_chain.STJ_CHOICE['r'] = [-0.862, -0.5, 0.088]
from squat_sym import setup, mesh
C, _, _ = setup()
mat = lambda v: np.array(v, float).reshape(4, 4).T
inv = np.linalg.inv
cen = lambda f: np.load(os.path.join(ROOT, 'data_sym', 'foot', f)).astype(float).reshape(-1, 3).mean(0)
ORIG = dict(STJ=mesh('calcaneus', 'r').reshape(-1, 3).mean(0), TN=cen('navicular_r.npy'), CC=cen('cuboid_r.npy'))
PAIRS = dict(STJ=('talus', 'calcaneus'), TN=('talus', 'forefoot'), CC=('calcaneus', 'forefoot'))
AXES = dict(STJ=dict(subtalar=inv(C.A0[2])[:3, :3] @ C.sax), CC=dict(chopart=inv(C.A0[3])[:3, :3] @ C.cax),
            TN=dict(subtalar=inv(C.A0[2])[:3, :3] @ C.sax, chopart=inv(C.A0[2])[:3, :3] @ C.cax))
QD = dict(STJ=inv(C.A0[2]) @ C.A0[3], TN=inv(C.A0[2]) @ C.A0[3], CC=np.eye(4))   # donor pose (phi = psi = 0), A0 parent/child frames
def delta(Q, Q0, p0):
    D = Q @ inv(Q0); rv = Rot.from_matrix(D[:3, :3]).as_rotvec() * 180 / np.pi; tr = (D[:3, :3] @ p0 + D[:3, 3] - p0) * 1000
    return rv, tr
NEG_DEG = float(os.environ.get('NEG_DEG', '1.0'))
for path in sys.argv[1:]:
    F = json.load(open(path))['frames']; rows = []
    Q0 = {j: inv(mat(F[0]['bones_right'][a])) @ mat(F[0]['bones_right'][b]) for j, (a, b) in PAIRS.items()}
    for f in F:
        row = dict(t=f['t'], pelvis_drop_mm=f['pelvis_drop_mm'], joints_donor_relative=f['joints'],
                   joints_stance_relative={k: f['joints'][k] - F[0]['joints'][k] for k in ('talocrural_rot_deg', 'subtalar_deg', 'heel_roll_deg')})
        for j, (a, b) in PAIRS.items():
            Q = inv(mat(f['bones_right'][a])) @ mat(f['bones_right'][b]); p0 = (Q0[j][:3, :3] @ ORIG[j] + Q0[j][:3, 3])
            rv, tr = delta(Q, Q0[j], p0); rvd, trd = delta(Q, QD[j], QD[j][:3, :3] @ ORIG[j] + QD[j][:3, 3])
            row[j] = dict(stance=dict(rotvec_deg=rv.tolist(), angle_deg=float(np.linalg.norm(rv)), transl_mm=tr.tolist(), transl_norm_mm=float(np.linalg.norm(tr)),
                                      along_axis_deg={n: float(rv @ (ax / np.linalg.norm(ax))) for n, ax in AXES[j].items()}),
                          donor=dict(rotvec_deg=rvd.tolist(), angle_deg=float(np.linalg.norm(rvd)), transl_mm=trd.tolist()))
        # ANATOMY 7588644399 invariant: Q_TCUB = Q_STJ*Q_CC (talus->cuboid via calcaneus), Q_NC = inv(Q_TN)*Q_TCUB (navicular->cuboid).
        # With navicular and cuboid on one rigid forefoot block, Q_NC must be the identity at every frame; negative control: cuboid
        # deliberately rotated NEG_DEG about the Chopart axis through the cuboid centroid (forefoot-local) must be detected.
        Tt, Tc, Tf = (mat(f['bones_right'][k]) for k in ('talus', 'calcaneus', 'forefoot'))
        Q_STJ, Q_CC, Q_TN = inv(Tt) @ Tc, inv(Tc) @ Tf, inv(Tt) @ Tf
        def nc(Tcub):
            Q_TCUB = Q_STJ @ (inv(Tc) @ Tcub); Q_NC = inv(Q_TN) @ Q_TCUB
            return float(np.linalg.norm(Rot.from_matrix(Q_NC[:3, :3]).as_rotvec()) * 180 / np.pi), float(np.linalg.norm(Q_NC[:3, :3] @ ORIG['TN'] + Q_NC[:3, 3] - ORIG['TN']) * 1000)
        Rn = np.eye(4); ax = inv(C.A0[3])[:3, :3] @ C.cax; ax /= np.linalg.norm(ax); Rn[:3, :3] = Rot.from_rotvec(np.radians(NEG_DEG) * ax).as_matrix(); Rn[:3, 3] = ORIG['CC'] - Rn[:3, :3] @ ORIG['CC']
        a, t_ = nc(Tf); an, tn = nc(Tf @ Rn)
        row['NC_invariant'] = dict(angle_deg=a, navicular_origin_shift_mm=t_, closure_Q_TCUB_vs_Q_TN_deg=a, negative_control=dict(cuboid_perturbation_deg=NEG_DEG, detected_angle_deg=an, navicular_origin_shift_mm=tn))
        rows.append(row)
    b = max(rows, key=lambda r: r['pelvis_drop_mm'])
    print('  NC invariant max angle %.2e deg, shift %.2e mm; negative control detected %.4f..%.4f deg' % (max(r['NC_invariant']['angle_deg'] for r in rows), max(r['NC_invariant']['navicular_origin_shift_mm'] for r in rows), min(r['NC_invariant']['negative_control']['detected_angle_deg'] for r in rows), max(r['NC_invariant']['negative_control']['detected_angle_deg'] for r in rows)))
    print(os.path.basename(path), 'bottom t=%.2f' % b['t'], {j: (round(b[j]['stance']['angle_deg'], 2), round(b[j]['stance']['transl_norm_mm'], 2), {n: round(v, 2) for n, v in b[j]['stance']['along_axis_deg'].items()}) for j in PAIRS})
    stem = os.path.splitext(os.path.basename(path))[0]
    json.dump(dict(schema='claude-joint-rel/1', frames_file=os.path.basename(path), pairs=PAIRS, origins='child-bone centroid at stance, parent-local (calcaneus/navicular/cuboid)',
                   axes_parent_local={j: {n: (v / np.linalg.norm(v)).tolist() for n, v in a.items()} for j, a in AXES.items()},
                   note='G cancels in parent-relative transforms; donor-relative uses A0 (phi=psi=0); TN/CC child = rigid forefoot block (no independent hinge)', rows=rows),
              open(os.path.join(ROOT, 'results', 'joint_rel_%s.json' % stem), 'w'))
