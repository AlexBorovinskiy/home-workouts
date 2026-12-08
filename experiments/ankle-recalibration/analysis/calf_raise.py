"""Bilateral calf raise on the v5d mechanism + a new MTP hinge (TRAINER-REF-01 fixture, e6f54d2).

Kinematics per fixture row (synthetic targets, not measured):
  1. leg chain at talocrural rot = rot0 - ankle_pf (plantarflexion) with the v5d standing subtalar/heel-roll state and the
     forefoot planted (state2, same machinery as the squat);
  2. everything except the phalanges rotates about the MTP axis (oblique MT1->MT5 head-centre axis, CT) by the hindfoot
     pitch -> heel rises, phalanges stay on the floor (MTP extension = pitch);
  3. trunk pitch solved so that the whole-body COM lies over the forefoot support (MTP line + COM_AHEAD_MM).
Checks: heel height vs the fixture proxy, shank forward tilt (= pitch - pf), MT head -> proximal phalanx congruence
(signed gap), toe floor contact unchanged, foot contacts per the fixture schedule, COM over support.
Output: results/calf_raise_v1.json (claude-squat-frames/1-like rows: right bones + left mirror, plus 'phalanges').
"""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); ROOT = os.path.join(HERE, '..')
os.environ.setdefault('ANKLE_DATA', os.path.join(ROOT, 'data_sym'))
import chain as _chain
_chain.STJ_CHOICE['r'] = [-0.862, -0.5, 0.088]
from squat_sym import *
from scipy.optimize import least_squares, brentq
from scipy.spatial import cKDTree
FIX = json.load(open(os.environ.get('FIXTURE', '/home/claude/work/calf.json')))
COM_AHEAD = float(os.environ.get('COM_AHEAD_MM', '5')) / 1000
STJ_INV = float(os.environ.get('STJ_INV_DEG', '0'))   # subtalar rotation towards inversion at peak pitch (30 deg), proportional to pitch
OUT_NAME = os.environ.get('OUT', 'calf_raise_v1.json')
SRC = json.load(open(os.path.join(ROOT, 'results', 'squat_v5_A-24_knee2_dense_hz.json'))); SV = SRC['standing']
C, _, _ = setup(); HEEL = tf(C.L.Tcal, C.heel_local)
def Ry(t): a = np.radians(-t); c, s_ = np.cos(a), np.sin(a); R = np.eye(4); R[:3, :3] = [[c, 0, s_], [0, 1, 0], [-s_, 0, c]]; return R
def sh(v): T = np.eye(4); T[:3, 3] = v; return T
STANCE = sh(HEEL + np.array([0, 0, SV['stance_dz_mm'] / 1000])) @ Ry(SV['extra_toe_out_deg']) @ sh(-HEEL)
S = np.diag([1.0, 1.0, -1.0, 1.0]); cm = lambda A: [float(x) for x in np.asarray(A).T.reshape(-1)]
FOOT = os.path.join(ROOT, 'data_sym', 'foot')
ld = lambda n: np.load(os.path.join(FOOT, n + '_r.npy')).astype(float).reshape(-1, 3)
FF = STANCE @ C.L.Tcal                                        # forefoot block (incl. phalanges) world pose, planted
if os.environ.get('FOREFOOT_LEVEL'):                          # midtarsal forefoot levelling (results/forefoot_level.json)
    FF = np.array(json.load(open(os.path.join(ROOT, 'results', 'forefoot_level.json')))['matrix_world_correction']).reshape(4, 4).T @ FF
MIDFOOT = os.environ.get('MIDFOOT')                          # ANATOMY-FOOT-01: per-bone planted midfoot/forefoot (results/midfoot_cycle_<TAG>.json)
FFB = {n: FF for n in ['navicular', 'cuboid', 'medial_cuneiform', 'intermediate_cuneiform', 'lateral_cuneiform'] + ['metatarsal_%d' % i for i in range(1, 6)] + ['phalange_foot_%d' % i for i in range(1, 6)]}
if MIDFOOT:
    assert not os.environ.get('FOREFOOT_LEVEL'), 'MIDFOOT replaces FOREFOOT_LEVEL'
    FFB = {n: np.array(v, float).reshape(4, 4).T for n, v in json.load(open(MIDFOOT))['matrices_right'].items()}
    os.environ['MODE'] = 'none'; import midfoot_chain as MCH
MT = {i: tf(FFB['metatarsal_%d' % i], ld('metatarsal_%d' % i)) for i in range(1, 6)}; PH = {i: tf(FFB['phalange_foot_%d' % i], ld('phalange_foot_%d' % i)) for i in range(1, 6)}
def head(i):
    d = cKDTree(PH[i]).query(MT[i])[0]; H = MT[i][d < 0.012]
    return least_squares(lambda x: np.linalg.norm(H - x[:3], axis=1) - x[3], np.r_[H.mean(0), 0.008]).x
HD = {i: head(i) for i in range(1, 6)}
MTP_MODE = os.environ.get('MTP_MODE', 'shared')             # shared: MT1-MT5 hinge, toes planted (v1); highgear: MT1-MT2 transverse axis, per-ray toes
P1 = HD[1][:3]; AX = (HD[5][:3] if MTP_MODE == 'shared' else HD[2][:3]) - P1; AX /= np.linalg.norm(AX)
def rot_about(p, a, deg):
    t = np.radians(deg); K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]]); R = np.eye(3) + np.sin(t) * K + (1 - np.cos(t)) * K @ K
    T = np.eye(4); T[:3, :3] = R; T[:3, 3] = p - R @ p; return T
if tf(rot_about(P1, AX, 10), tf(STANCE, HEEL)[None])[0][1] < tf(STANCE, HEEL)[None][0][1]: AX = -AX
TAL = mesh('talus', 'r').reshape(-1, 3).mean(0)
def com_x_of(s, rot, phi, psi, th, Mm):
    Ta = C.world3(rot, phi, psi)[1]; A = tf(Mm @ STANCE @ Ta, TAL); H = tf(Mm @ STANCE, s['H']); K = tf(Mm @ STANCE, s['K']); t = np.radians(th)
    hat = H + HAT_COM * np.array([np.sin(t), np.cos(t), 0]); m = MASS
    return (m['hat'] * hat + m['thigh'] * (H + 0.433 * (K - H)) + m['shank'] * (K + 0.433 * (A - K))) / (m['hat'] + m['thigh'] + m['shank']), H
# phalanx-congruence helper (signed gap: MT head surface vs proximal phalanx base, nearest vertices + normals)
def soup(n): return np.load(os.path.join(FOOT, n + '_r.npy')).astype(float)
def surf(P):
    tri = P.reshape(-1, 3, 3); q = np.round(P.reshape(-1, 3) * 1e6).astype(np.int64); u, inv = np.unique(q, axis=0, return_inverse=True); inv = inv.ravel(); V = u / 1e6
    fn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]); N = np.zeros_like(V)
    for j in range(3): np.add.at(N, inv[j::3], fn)
    N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-15; return V, N
SURF = {i: (surf(soup('metatarsal_%d' % i).reshape(-1, 3)), surf(soup('phalange_foot_%d' % i).reshape(-1, 3))) for i in range(1, 6)}
TOE_POSE = {}
def mtp_gap(Mm):
    out = []
    for i, ((Vm, Nm), (Vp, Np)) in SURF.items():
        A = (Mm @ FFB['metatarsal_%d' % i]); Vmw = Vm @ A[:3, :3].T + A[:3, 3]; Nmw = Nm @ A[:3, :3].T; TP = TOE_POSE.get(i, FFB['phalange_foot_%d' % i]) if TOE_POSE else FFB['phalange_foot_%d' % i]; Vpw = Vp @ TP[:3, :3].T + TP[:3, 3]; Npw = Np @ TP[:3, :3].T
        T = cKDTree(Vpw); d, j = T.query(Vmw); sd = np.einsum('ij,ij->i', Vmw - Vpw[j], Npw[j]); g1 = np.where(sd < 0, -d, d)
        T2 = cKDTree(Vmw); d2, j2 = T2.query(Vpw); sd2 = np.einsum('ij,ij->i', Vpw - Vmw[j2], Nmw[j2]); g2 = np.where(sd2 < 0, -d2, d2)
        out.append(float(min(g1.min(), g2.min()) * 1000))
    return out
rot0, phi0, psi0, f0 = SV['rot'], SV['stj'], SV['heel_roll'], SV['knee_f']
heel_w0 = tf(STANCE, HEEL)
s0 = state2(C, rot0, phi0, psi0, f0, 0.0); com0, _ = com_x_of(s0, rot0, phi0, psi0, 0.0, np.eye(4))
gap0 = mtp_gap(np.eye(4))
from scipy.spatial.transform import Rotation as Rot
_T0 = C.world3(rot0, phi0, psi0); T0t = _T0[0]; R0rel = np.linalg.inv(_T0[0][:3, :3]) @ _T0[2][:3, :3]
rows = []
def femur_lean(s, Mm):
    H = tf(Mm @ STANCE, s['H']); K = tf(Mm @ STANCE, s['K']); d = H - K; return float(np.degrees(np.arctan2(d[0], d[1])))
def phi_of(pitch): return phi0 - STJ_INV * pitch / 30.0
def pose(pf, pitch):
    rot = rot0 - pf; s = state2(C, rot, phi_of(pitch), psi0, f0, 0.0); Mm = rot_about(P1, AX, pitch)
    th = femur_lean(s, Mm) - femur_lean(s0, np.eye(4))         # hip flexion held at standing (fixture: hip 0, trunk 0 -> trunk follows the thigh)
    return rot, s, Mm, th
for r in FIX['rows']:
    pitch = r['hindfoot_pitch_deg']
    w = min(1.0, pitch / 5.0)                                   # COM target blends from the standing support to the forefoot over the first 5 deg
    tgt = (1 - w) * com0[0] + w * (P1[0] + COM_AHEAD)
    if pitch <= 0: pf = 0.0
    else: pf = brentq(lambda pf: com_x_of(*pose(pf, pitch)[1:2], rot0 - pf, phi_of(pitch), psi0, pose(pf, pitch)[3], pose(pf, pitch)[2])[0][0] - tgt, -30, 60)
    rot, s, Mm, th = pose(pf, pitch)
    phi = phi_of(pitch); com, H = com_x_of(s, rot, phi, psi0, th, Mm)
    Tt, Ta, Tc, W = C.world3(rot, phi, psi0)
    D = (np.linalg.inv(Tt[:3, :3]) @ Tc[:3, :3]) @ R0rel.T; rw = T0t[:3, :3] @ (Rot.from_matrix(D).as_rotvec() * 180 / np.pi)
    ev = -float(rw @ C.fwd); gmin = float(min(C.gaps3(rot, phi, psi0).values()))
    bones = dict(tibia=Mm @ STANCE @ Tt, fibula=Mm @ STANCE @ W @ C.fib_ref(rot), talus=Mm @ STANCE @ Ta, calcaneus=Mm @ STANCE @ Tc,
                 forefoot=Mm @ FF, phalanges=FF, femur=Mm @ STANCE @ W @ s['Rf'])
    fl0 = min(min(MT[i][:, 1].min() for i in MT), min(PH[i][:, 1].min() for i in PH))
    toes = {}
    for i in range(1, 6):
        if MTP_MODE == 'shared': toes[i] = FFB['phalange_foot_%d' % i]; continue
        hc = tf(Mm, HD[i][:3][None])[0]
        def low(phi): T = rot_about(hc, AX, -phi) @ Mm; return tf(T, PH[i])[:, 1].min() - fl0 - (PH[i][:, 1].min() - fl0)
        phi = pitch if pitch == 0 else (brentq(low, 0, pitch + 40) if low(0) * low(pitch + 40) < 0 else pitch)
        toes[i] = rot_about(hc, AX, -phi) @ Mm @ FFB['phalange_foot_%d' % i]
    bones.update({'toe_%d' % i: toes[i] for i in range(1, 6)})
    mt_h = [float((tf(Mm, MT[i])[:, 1].min() - fl0) * 1000) for i in range(1, 6)]
    toe_h = [float((tf(toes[i], ld('phalange_foot_%d' % i))[:, 1].min() - fl0) * 1000) for i in range(1, 6)]
    if MIDFOOT:
        bones.update({n: Mm @ FFB[n] for n in FFB if not n.startswith('phalange')})
        Mg = {n: Mm @ FFB[n] for n in FFB}; Mg['talus'] = bones['talus']; Mg['calcaneus'] = bones['calcaneus']
        midgaps = {MCH.pname(a, b): MCH.gap(a, b, Mg) for a, b in MCH.PAIRS}
        heel_bone = float((tf(bones['calcaneus'], mesh('calcaneus', 'r').reshape(-1, 3)[::10])[:, 1].min() - fl0) * 1000)
    else: midgaps = {}; heel_bone = None
    heel = tf(Mm, heel_w0[None])[0]
    sh_t = tf(bones['tibia'], mesh('tibia', 'r').reshape(-1, 3)[::50]); ax_t = np.linalg.svd(sh_t - sh_t.mean(0), full_matrices=False)[2][0]; ax_t = ax_t if ax_t[1] > 0 else -ax_t
    rows.append(dict(mt_plantar_above_floor_mm=mt_h, toe_above_floor_mm=toe_h, subtalar_deg=float(phi), calcaneal_eversion_change_deg=ev, foot_min_gap_mm=gmin, ankle_pf_solved_deg=float(pf), t=r['t'], phase=r['phase'], expected=r['expected'], fixture=dict(heel_mm=r['heel_mm'], pitch=pitch, pf=pf, shank=r['shank_forward_deg']),
                     heel_rise_mm=float((heel[1] - heel_w0[1]) * 1000), shank_forward_deg=float(np.degrees(np.arctan2(ax_t[0], ax_t[1]))), trunk_pitch_deg=float(th),
                     com=[float(com[0]), float(com[1]), 0.0], com_ahead_of_mtp_mm=float((com[0] - P1[0]) * 1000), hip_centre_right=H.tolist(),
                     midfoot_gaps_mm=midgaps, heel_bone_above_floor_mm=heel_bone, bones_right={k: cm(v) for k, v in bones.items()}, bones_left={k: cm(S @ v @ S) for k, v in bones.items()}))
# gaps and checks at the peak and stance only (mesh queries are slow)
pk = max(range(len(rows)), key=lambda i: FIX['rows'][i]['hindfoot_pitch_deg'])
TOE_POSE = {i: np.array(rows[pk]['bones_right']['toe_%d' % i]).reshape(4, 4).T for i in range(1, 6)}
gap_pk = mtp_gap(rot_about(P1, AX, FIX['rows'][pk]['hindfoot_pitch_deg']))
sh0 = rows[0]['shank_forward_deg']
summ = dict(mtp_axis_world=dict(point=P1.tolist(), direction=AX.tolist()), mt_head_radii_mm=[float(HD[i][3] * 1000) for i in range(1, 6)],
            heel_rise_peak_mm=rows[pk]['heel_rise_mm'], fixture_heel_proxy_mm=FIX['rows'][pk]['heel_mm'],
            shank_forward_peak_rel_stance_deg=rows[pk]['shank_forward_deg'] - sh0, fixture_shank_deg=FIX['rows'][pk]['shank_forward_deg'],
            trunk_pitch_peak_deg=rows[pk]['trunk_pitch_deg'], ankle_pf_solved_peak_deg=rows[pk]['ankle_pf_solved_deg'], fixture_pf_deg=FIX['rows'][pk]['ankle_pf_deg'], com_ahead_of_mtp_peak_mm=rows[pk]['com_ahead_of_mtp_mm'],
            mtp_signed_gap_stance_mm=gap0, mtp_signed_gap_peak_mm=gap_pk, stj_inversion_param_deg=STJ_INV,
            calcaneal_eversion_change_peak_deg=rows[pk]['calcaneal_eversion_change_deg'], mt_plantar_above_floor_stance_mm=rows[0]['mt_plantar_above_floor_mm'], mt_plantar_above_floor_peak_mm=rows[pk]['mt_plantar_above_floor_mm'], min_mt_plantar_over_cycle_mm=min(min(r['mt_plantar_above_floor_mm']) for r in rows), toe_above_floor_peak_mm=rows[pk]['toe_above_floor_mm'], min_toe_over_cycle_mm=min(min(r['toe_above_floor_mm']) for r in rows), mtp_mode=MTP_MODE, forefoot_level=bool(os.environ.get('FOREFOOT_LEVEL')), midfoot=MIDFOOT, foot_min_gap_min_mm=min(r['foot_min_gap_mm'] for r in rows))
tests = {'stance_and_return_equal_standing': abs(rows[0]['heel_rise_mm']) < 1e-6 and abs(rows[-1]['heel_rise_mm']) < 1e-6,
         'shank_forward_within_3deg_of_fixture': abs(summ['shank_forward_peak_rel_stance_deg'] - summ['fixture_shank_deg']) < 3.0,
         'ankle_pf_within_5deg_of_fixture': abs(summ['ankle_pf_solved_peak_deg'] - summ['fixture_pf_deg']) < 5.0,
         'com_over_forefoot_when_heels_up': all(0 <= r['com_ahead_of_mtp_mm'] <= 60 for r in rows if 'HL' not in r['expected'] and r['fixture']['pitch'] > 5),
         'heels_on_floor_when_expected': all(abs(r['heel_rise_mm']) < 1.0 for r in rows if 'HL' in r['expected']),
         'mtp_no_new_penetration': min(gap_pk) >= min(gap0) - 0.5,
         'foot_bones_no_penetration': min(r['foot_min_gap_mm'] for r in rows) >= -0.05,
         'mt_heads_not_below_floor': min(min(r['mt_plantar_above_floor_mm']) for r in rows) >= -0.5,
         'toes_not_below_floor': min(min(r['toe_above_floor_mm']) for r in rows) >= -0.5}
out = dict(schema='claude-calf-raise/1', fixture='TRAINER-REF-01 e6f54d2 bilateral-calf-raise-reference-v01.json', mechanism='v5d + MTP hinge (oblique MT1-MT5 axis)',
           frame='symmetric world (data_sym), metres, +X anterior, +Y up, +Z right; bones as in claude-squat-frames/1; new: forefoot = navicular..metatarsals rotated about MTP, phalanges = toes planted',
           assumptions=['single MTP hinge (heads 2-4 lie 8-14 mm off the MT1-MT5 axis)', 'subtalar inversion STJ_INV deg at peak, proportional to pitch; heel roll held at standing', 'knee and hip flexion held at standing (trunk follows the thigh); ankle plantarflexion SOLVED so that the COM lies MTP + %d mm (the fixture pf/shank are targets to compare, not inputs)' % (COM_AHEAD * 1000)],
           summary=summ, tests=tests, rows=rows)
json.dump(out, open(os.path.join(ROOT, 'results', OUT_NAME), 'w'))
print(json.dumps(summ, indent=1)); print(tests)
