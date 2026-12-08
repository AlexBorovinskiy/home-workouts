"""ENGINE-01A/B contract sample (CODEX LEAD READY on fc6e625): joint definitions of the squat lower-limb + foot chain,
extracted from the actual control replay (e91dccb, MVP-11) in the ENGINE contract
    B = inverse(W0_parent) . W0_child,   W_child = W_parent . Delta . B   (column-major, metres, degrees, seconds).
Delta(t) = inverse(W_parent(t)) . W_child(t) . inverse(B) is expressed in PARENT-LOCAL coordinates (parent bind frame).
Each Delta is decomposed as  Delta = T(p + d(t)) . R(axis, angle) . T(-p)  with a fixed pivot p (parent-local, least
squares over the cycle) and a residual pivot translation d(t) (mm) that a pure hinge/ball cannot carry.
Neutral = row 0 of the replay. Supports: floorY plane; the forefoot (metatarsals + phalanges) is planted (world constant).
Checks: (1) reconstruction of every child world matrix from the root (pelvis R) through the tree, (2) S.M.S mirror of
the left side, (3) support residual (planted bones), (4) negative control: wrong order Delta.B vs B.Delta.
Env: REPLAY (replay-data.js), OUT. Writes results/engine_leg_contract_<tag>.json."""
import os, sys, json
import numpy as np
from scipy.spatial.transform import Rotation as Rot
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..')
SRC = os.environ.get('REPLAY', '/home/claude/work/e91/x/replay-data.js')
s = open(SRC).read(); D = json.loads(s[s.index('{'):s.rindex('}') + 1])
ids = [m['id'] for m in D['meshes']]; PEL = '["CTPelvis","fhs","pelvis","R","HIP_RIGHT.stl","mesh"]'
mat = lambda v: np.array(v, float).reshape(4, 4).T; cm = lambda A: [float(x) for x in np.asarray(A).T.reshape(-1)]
def W(fi, mid): return mat(D['frames'][fi]['matrices'][ids.index(mid)])
NF = len(D['frames'])
r = lambda n: n + '-r'
JOINTS = [('hip', PEL, r('femur')), ('knee', r('femur'), r('tibia')), ('patellofemoral', r('femur'), r('patella')), ('tibiofibular', r('tibia'), r('fibula')),
          ('talocrural', r('tibia'), r('talus')), ('subtalar', r('talus'), r('calcaneus')), ('talonavicular', r('talus'), r('navicular')), ('calcaneocuboid', r('calcaneus'), r('cuboid'))]
JOINTS += [('naviculocuneiform_%d' % i, r('navicular'), r(k)) for i, k in enumerate(['medial_cuneiform', 'intermediate_cuneiform', 'lateral_cuneiform'], 1)]
JOINTS += [('tmt_%d' % i, r(p), r('metatarsal_%d' % i)) for i, p in enumerate(['medial_cuneiform', 'intermediate_cuneiform', 'lateral_cuneiform', 'cuboid', 'cuboid'], 1)]
JOINTS += [('mtp_%d' % i, r('metatarsal_%d' % i), r('phalange_foot_%d' % i)) for i in range(1, 6)]
S = np.diag([1.0, 1.0, -1.0, 1.0])
out = dict(schema='claude-engine-joint-contract/1', source=dict(replay=SRC, modelRevision=D.get('modelRevision'), sourceCommit=D.get('sourceCommit'), frames=NF, floorY=D.get('floorY')),
           convention='column-major 4x4 local->world, metres; B = inv(W0_parent) W0_child; W_child = W_parent . Delta . B; Delta in parent-local; angles deg; residuals mm/deg',
           root=dict(id=PEL, note='root world matrices per frame are an input (from MVP-11 pelvis composition, verified by NORD f57849d)'),
           supports=dict(floor='floorY plane, +Y up', planted=[r('metatarsal_%d' % i) for i in range(1, 6)] + [r('phalange_foot_%d' % i) for i in range(1, 6)]),
           mirror='left = S.W_right.S, S=diag(1,1,-1,1); Delta_left = S.Delta_right.S; B_left = S.B_right.S', joints=[])
for name, p, c in JOINTS:
    B = np.linalg.inv(W(0, p)) @ W(0, c)
    De = [np.linalg.inv(W(fi, p)) @ W(fi, c) @ np.linalg.inv(B) for fi in range(NF)]
    rv = np.array([Rot.from_matrix(d[:3, :3]).as_rotvec() for d in De]); ang = np.degrees(np.linalg.norm(rv, axis=1))
    # fixed pivot p: R p + t = p  ->  (I - R) p = t, stacked over frames with non-trivial rotation
    sel = [i for i in range(NF) if ang[i] > 0.5]
    if sel:
        A = np.vstack([np.eye(3) - De[i][:3, :3] for i in sel]); b = np.concatenate([De[i][:3, 3] for i in sel]); piv = np.linalg.lstsq(A, b, rcond=None)[0]
    else: piv = (B[:3, 3] * 0)
    dres = np.array([(De[i][:3, :3] @ piv + De[i][:3, 3] - piv) for i in range(NF)]) * 1000
    ax = rv[sel] / np.linalg.norm(rv[sel], axis=1, keepdims=True) if sel else np.zeros((0, 3))
    if len(ax): ax = ax * np.sign(ax @ ax[np.argmax(ang[sel])])[:, None]; mean_ax = ax.mean(0) / np.linalg.norm(ax.mean(0)); spread = float(np.degrees(np.arccos(np.clip(ax @ mean_ax, -1, 1))).max())
    else: mean_ax = np.zeros(3); spread = 0.0
    pivot_world0 = (W(0, p) @ np.r_[piv, 1])[:3]
    out['joints'].append(dict(id=name + '_r', parent=p, child=c, B=cm(B), pivot_parent_local_m=piv.tolist(), pivot_world_neutral_m=pivot_world0.tolist(),
                              angle_deg_range=[float(ang.min()), float(ang.max())], mean_axis_parent_local=mean_ax.tolist(), axis_spread_deg=spread,
                              pivot_residual_mm_max=float(np.linalg.norm(dres, axis=1).max()), kind=('rigid (identity Delta in this control)' if ang.max() < 1e-3 and np.abs(dres).max() < 1e-3 else 'moving'),
                              delta_per_frame=[dict(rotvec_deg_parent_local=(np.degrees(rv[i])).tolist(), pivot_residual_mm=dres[i].tolist()) for i in range(0, NF)]))
# (1) reconstruction from root through the tree
J = {j['child']: j for j in out['joints']}
def rebuild(fi, c, cache):
    if c in cache: return cache[c]
    j = J[c]; Wp = W(fi, PEL) if j['parent'] == PEL else rebuild(fi, j['parent'], cache)
    rvd = np.radians(j['delta_per_frame'][fi]['rotvec_deg_parent_local']); R = Rot.from_rotvec(rvd).as_matrix(); piv = np.array(j['pivot_parent_local_m']); d = np.array(j['delta_per_frame'][fi]['pivot_residual_mm']) / 1000
    De = np.eye(4); De[:3, :3] = R; De[:3, 3] = piv + d - R @ piv
    cache[c] = Wp @ De @ mat(j['B']); return cache[c]
err = 0.0; err_wrong = 0.0; mir = 0.0; sup = 0.0
for fi in range(NF):
    cache = {}
    for c in J:
        Wr = rebuild(fi, c, cache); err = max(err, np.abs(Wr - W(fi, c)).max())
        lid = c[:-2] + '-l'
        if lid in ids: mir = max(mir, np.abs(S @ W(fi, c) @ S - W(fi, lid)).max())
    j = J[r('tibia')]; Wp = W(fi, r('femur')); De = np.linalg.inv(Wp) @ W(fi, r('tibia')) @ np.linalg.inv(mat(j['B']))
    err_wrong = max(err_wrong, np.abs(Wp @ mat(j['B']) @ De - W(fi, r('tibia'))).max())
    for b in out['supports']['planted']: sup = max(sup, np.abs(W(fi, b) - W(0, b)).max())
out['checks'] = dict(reconstruction_max_abs=err, wrong_order_B_Delta_max_abs_negative_control=err_wrong, left_mirror_max_abs=mir, planted_support_max_abs=sup)
tag = os.environ.get('TAG', 'e91dccb')
json.dump(out, open(os.path.join(ROOT, 'results', 'engine_leg_contract_%s.json' % tag), 'w'), default=float)
for j in out['joints']: print('%-22s %-9s angle %6.2f..%6.2f deg axis spread %5.1f pivot res max %6.2f mm' % (j['id'], j['kind'][:6], *j['angle_deg_range'], j['axis_spread_deg'], j['pivot_residual_mm_max']))
print(out['checks'])
