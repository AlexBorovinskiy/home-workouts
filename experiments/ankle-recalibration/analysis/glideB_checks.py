"""ANATOMY 7674690483 checks for ANKLE-GLIDE B (diagnostic, not release):
(1) talus landmark (talus mesh centroid) trajectory in the tibia frame for A (squat_frames_tripod_sup), B (squat_frames_glideB),
    C (squat_frames_tripod_sup_fib1), and B-A at the same talocrural k (k = joints.talocrural_rot_deg - stance value);
(2) roof (superior articular) distance: min signed distance of the talus 'roof' proxy faces' vertices to the tibia (proxy as
    fixed_pose_roi.py: talus face centroids with x in [p25, p75) and y >= median, tibia-local of the stance pose) for A and B at
    the same k -> distraction check;
(3) clinical talocrural angle recomputed from the exported matrices (Chain.J.clinical on inv(T_tibia) T_talus placed at A0[0]);
(4) intermediate player poses: midpoints between consecutive exported keyframes (translation lerp + rotation slerp per bone, world
    matrices) for all B coupled pairs with k >= 25.5 and the coupled/free-trunk transition, whole-mesh crossing talus vs tibia/fibula;
(5) A/B/C at equal pelvic depth (descent): knee offset from the heel->MT2 line, knee flexion, trunk pitch, clinical TC angle;
    plateau (free-trunk) span; one-sided velocities at the coupled->free-trunk transition.
Writes results/glideB_checks.json."""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); ROOT = os.path.join(HERE, '..')
os.environ.setdefault('ANKLE_DATA', os.path.join(ROOT, 'data_sym'))
import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation as Rot, Slerp
import chain as _chain
_chain.STJ_CHOICE['r'] = [-0.862, -0.5, 0.088]
from squat_sym import setup
from geom import surf
from common import tf
src = open(os.path.join(HERE, 'tri_crossing.py')).read(); ns = dict(np=np, cKDTree=cKDTree, MARGIN=0.0005)
exec(src[src.index('def seg_tri'):src.index('mat = lambda')], ns); crossing = ns['crossing']
C, _, _ = setup(); A0 = C.A0
mat = lambda v: np.array(v, float).reshape(4, 4).T
S = {n: surf(n, 'r') for n in ('tibia', 'fibula', 'talus')}
FR = {k: json.load(open(os.path.join(ROOT, 'results', f)))['frames'] for k, f in (('A', 'squat_frames_tripod_sup.json'), ('B', 'squat_frames_glideB.json'), ('C', 'squat_frames_tripod_sup_fib1.json'))}
talc = S['talus'][0].mean(0)
def rel(f, b): return A0[0] @ np.linalg.inv(mat(f['bones_right']['tibia'])) @ mat(f['bones_right'][b])   # bone in the tibia reference frame
def tib_local(p): return tf(np.linalg.inv(A0[0]), p)                                                     # -> tibia mesh-local (mm later)
# roof proxy on talus faces (stance pose of A)
V, N, Ft = S['talus']; cen0 = tib_local(tf(rel(FR['A'][0], 'talus'), V[Ft].mean(1)))
x25, x75 = np.percentile(cen0[:, 0], [25, 75]); y50 = np.median(cen0[:, 1]); roof = np.flatnonzero((cen0[:, 0] >= x25) & (cen0[:, 0] < x75) & (cen0[:, 1] >= y50))
roofV = np.unique(Ft[roof].ravel())
Tt = tf(A0[0], S['tibia'][0])[S['tibia'][2]]; tfn = np.cross(Tt[:, 1] - Tt[:, 0], Tt[:, 2] - Tt[:, 0]); tfn /= np.linalg.norm(tfn, axis=1, keepdims=True); ttree = cKDTree(Tt.mean(1))
g2 = open(os.path.join(HERE, 'gap_discontinuity.py')).read(); ns2 = dict(np=np); exec(g2[g2.index('def closest_tri'):g2.index('def winding')], ns2); ctri = ns2['closest_tri']
def roof_gap(Mtal):
    P = tf(Mtal, V[roofV]); _, idx = ttree.query(P, k=12); best = np.full(len(P), np.inf); sg = np.ones(len(P))
    for j in range(idx.shape[1]):
        T = Tt[idx[:, j]]; Q = ctri(P, T[:, 0], T[:, 1], T[:, 2]); d = np.linalg.norm(Q - P, axis=1); m = d < best
        best[m] = d[m]; sg[m] = np.sign(((P - Q) * tfn[idx[:, j]]).sum(1))[m]
    s = sg * best; return float(s.min() * 1000), float(np.median(s) * 1000)
ROT0 = float(os.environ.get('ROT0', '22.64067272628008'))   # stance talocrural rot (solver k = 0); the first exported row is solver k = 0.25 (solver k = 0 dropped by export, NORD 7675958792)
def kval(F, f): return f['joints']['talocrural_rot_deg'] - ROT0
out = dict(landmark={}, roof={}, clinical={}, interp={}, equal_depth={}, transition={})
# (1)(2)(3)
for key in 'ABC':
    F = FR[key]; rows = []
    for f in F:
        if f['direction'] != 'descent' or f['phase'] != 'coupled': continue
        Mt = rel(f, 'talus'); rows.append(dict(k=kval(F, f), t=f['t'], landmark_tibia_local_mm=(tib_local(tf(Mt, talc[None]))[0] * 1000).tolist(), clinical_from_matrices=float(C.J.clinical(Mt)), clinical_exported=f['joints']['talocrural_clinical_deg']))
    out['landmark'][key] = rows
for key in 'AB':
    out['roof'][key] = [dict(k=r['k'], roof_min_mm=rg[0], roof_median_mm=rg[1]) for r, f in zip(out['landmark'][key], [f for f in FR[key] if f['direction'] == 'descent' and f['phase'] == 'coupled']) for rg in [roof_gap(rel(f, 'talus'))] if abs(r['k'] * 4 - round(r['k'] * 4)) < 1e-6 and round(r['k'] * 4) % 4 == 0 or r['k'] > 25]
A_by_k = {round(r['k'], 4): r for r in out['landmark']['A']}
out['B_minus_A_same_k'] = [dict(k=r['k'], d_landmark_mm=(np.array(r['landmark_tibia_local_mm']) - np.array(A_by_k[round(r['k'], 4)]['landmark_tibia_local_mm'])).tolist()) for r in out['landmark']['B'] if round(r['k'], 4) in A_by_k]
out['clinical_max_abs_diff_matrices_vs_exported'] = {k: max(abs(r['clinical_from_matrices'] - r['clinical_exported']) for r in v) for k, v in out['landmark'].items()}
# (4) midpoints
def interp(f0, f1, b, s=0.5):
    M0, M1 = mat(f0['bones_right'][b]), mat(f1['bones_right'][b]); R = Slerp([0, 1], Rot.from_matrix([M0[:3, :3], M1[:3, :3]]))([s]).as_matrix()[0]
    M = np.eye(4); M[:3, :3] = R; M[:3, 3] = (1 - s) * M0[:3, 3] + s * M1[:3, 3]; return M
FB = FR['B']; mids = []
for i in range(len(FB) - 1):
    f0, f1 = FB[i], FB[i + 1]
    if f0['direction'] != 'descent': continue
    if not (kval(FB, f0) >= 25.5 or f0['phase'] != f1['phase']): continue
    if f0['phase'] == 'free-trunk' and f1['phase'] == 'free-trunk': continue
    Tt_ = interp(f0, f1, 'tibia'); Ta_ = interp(f0, f1, 'talus'); Tf_ = interp(f0, f1, 'fibula')
    tal = A0[0] @ np.linalg.inv(Tt_) @ Ta_; fib = A0[0] @ np.linalg.inv(Tt_) @ Tf_
    TT = tf(tal, S['talus'][0])[S['talus'][2]]
    c = {n: crossing(TT, tf(M, S[n][0])[S[n][2]])[0] for n, M in (('tibia', A0[0]), ('fibula', fib))}
    mids.append(dict(i=i, t0=f0['t'], t1=f1['t'], k0=kval(FB, f0), k1=kval(FB, f1), crossings=c))
out['interp']['B'] = dict(method='per-bone world matrices: translation lerp + rotation slerp, s=0.5', n=len(mids), total={n: sum(m['crossings'][n] for m in mids) for n in ('tibia', 'fibula')}, rows=mids)
# (5) equal depth + transition velocities
mt2 = np.load(os.path.join(ROOT, 'data_sym', 'foot', 'metatarsal_2_r.npy')).astype(float).reshape(-1, 3); cal = np.load(os.path.join(ROOT, 'data_sym', 'calcaneus_r.npy')).astype(float).reshape(-1, 3)
for key, F in FR.items():
    B0 = F[0]['bones_right']; M2 = tf(mat(B0['forefoot']), mt2); C0 = tf(mat(B0['calcaneus']), cal); dd = M2.mean(0) - C0.mean(0); dd[1] = 0; dd /= np.linalg.norm(dd)
    toe = M2[np.argmax(M2 @ dd)]; heel = C0[np.argmin(C0 @ dd)]; fw = toe - heel; fw[1] = 0; fw /= np.linalg.norm(fw); lat = np.cross(fw, [0, 1.0, 0]); lat = lat if lat[2] > 0 else -lat
    desc = [f for f in F if f['direction'] == 'descent']; D = np.array([f['pelvis_drop_mm'] for f in desc])
    vals = dict(knee_off=[float((np.array(f['knee_centre_right']) - heel) @ lat * 1000) for f in desc], knee=[f['joints']['knee_flex_deg'] for f in desc], trunk=[f['pelvis']['trunk_pitch_deg'] for f in desc], tc=[f['joints']['talocrural_clinical_deg'] for f in desc], shank=[f['joints']['shank_inclination_deg'] for f in desc])
    out['equal_depth'][key] = {str(z): ({n: float(np.interp(z, D, v)) for n, v in vals.items()} if z <= D.max() + 1e-9 else None) for z in (100, 200, 300, 333, 424)}
    ft = [f['t'] for f in F if f['phase'] != 'coupled']; i = max(j for j, f in enumerate(F) if f['phase'] == 'coupled' and f['direction'] == 'descent')
    v = lambda a, b, q: (q(F[b]) - q(F[a])) / (F[b]['t'] - F[a]['t'])
    qs = dict(shank=lambda f: f['joints']['shank_inclination_deg'], knee=lambda f: f['joints']['knee_flex_deg'], trunk=lambda f: f['pelvis']['trunk_pitch_deg'])
    out['transition'][key] = dict(t=F[i]['t'], depth_mm=F[i]['pelvis_drop_mm'], plateau_s=[min(ft), max(ft)], before_deg_s={n: v(i - 1, i, q) for n, q in qs.items()}, after_deg_s={n: v(i, i + 1, q) for n, q in qs.items()})
json.dump(out, open(os.path.join(ROOT, 'results', 'glideB_checks.json'), 'w'), indent=1)
print('clinical diff', out['clinical_max_abs_diff_matrices_vs_exported'])
print('interp B', out['interp']['B']['n'], out['interp']['B']['total'])
for k in 'AB': r = out['roof'][k]; print('roof', k, [(round(q['k'], 2), round(q['roof_min_mm'], 3)) for q in r if q['k'] in (0.0, 10.0, 20.0, 25.75) or q['k'] > 25][:3], '...', [(round(q['k'], 2), round(q['roof_min_mm'], 3)) for q in r][-3:])
bm = out['B_minus_A_same_k']; print('B-A landmark', [(round(q['k'], 2), [round(x, 3) for x in q['d_landmark_mm']]) for q in bm if q['k'] in (0.0, 20.0, 25.0, 25.75)])
for k in 'ABC': print('eq', k, {z: (None if v is None else {n: round(x, 1) for n, x in v.items()}) for z, v in out['equal_depth'][k].items()})
for k in 'ABC': print('trans', k, {a: (round(b, 3) if isinstance(b, float) else b) for a, b in out['transition'][k].items() if a in ('t', 'depth_mm')}, [round(x, 2) for x in out['transition'][k]['plateau_s']], {n: (round(out['transition'][k]['before_deg_s'][n], 1), round(out['transition'][k]['after_deg_s'][n], 1)) for n in ('shank', 'knee', 'trunk')})
