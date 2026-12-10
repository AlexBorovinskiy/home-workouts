"""STANCE-TRIPOD-01 (ANATOMY-ANKLE-01C 7583946847, NORD GO 7584445411): can the standing foot rest on ONE explicit floor plane
with all three registered plantar regions (heel, MT1, MT5; both feet by symmetry) within the existing support criterion
(gap 0..gapMm, penetration <= penetrationMm, plantar.json) without changing foot geometry, toe direction or bounds?

World: the solver (rig) world of standing_v5c; the export STANCE transform (stance width dz + toe-out yaw about the vertical
through the heel landmark) preserves y, so the floor plane y = FLOOR_Y is the same in solver and export worlds.
FLOOR_Y (explicit, registered once): the stance-fixed nominal floor of results/plantar_gaps_squat_frames_fitaxis.json
(lowest nominal skin point at t = 0 of the fit export). Skin = region vertex + nominal thickness x region normal.

Whole-foot grounding G (new, diagnostic): rigid transform of the planted forefoot frame (and therefore of the whole leg above
it, which the chain composes from the planted forefoot): rotation about the heel landmark (roll about the horizontal foot
forward direction, pitch about the horizontal lateral direction, yaw about vertical) + vertical translation h. Heel landmark
x,z unchanged; toe-out (yaw of the horizontal projection of C.fwd) held by an explicit residual.

Stage R (rigid): psi (Chopart) and phi (subtalar) held at the control stance -> calcaneus+forefoot geometry fixed (cal->fore
depends on psi only); G solved for the three region contacts; then talocrural rot and knee f re-solved for the standing
conditions; residuals reported.  Stage F: G, rot, phi, psi, f solved jointly with the standing conditions + contacts; phi, psi in
the UNCHANGED solver bounds (stj -10..40, heel_roll -40..40, donor-relative); weak regularisation on stance-relative
excursions. Entire-surface check: every vertex of every foot bone (bone-only) must be above the floor (bone below the skin
floor = penetration), region skins >= -penetrationMm. Joint gaps via Chain3.gaps3 (no new thresholds).
Env as the fit export: TC_SPACE_MM=1 TC_GLIDE_MM=2 SUPPORT_FL=0.42 TC_AXIS=fit TC_AXIS_R0=<control rot>; KNEE_STAND=2, A=-24.
Writes results/standing_tripod.json."""
import os, sys, json, glob
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); ROOT = os.path.join(HERE, '..')
os.environ.setdefault('ANKLE_DATA', os.path.join(ROOT, 'data_sym'))
import chain as _chain
_chain.STJ_CHOICE['r'] = [-0.862, -0.5, 0.088]
from squat_sym import *
from scipy.optimize import least_squares
from support_point import support_point

R4 = json.load(open(os.path.join(ROOT, 'results', 'squat_sym.json'))); cx0 = R4['reference']['comx0']
C, _, _ = setup(); UP = np.array([0, 1.0, 0]); T0 = C.L.Tcal.copy(); HEEL0 = tf(T0, C.heel_local)
SUP0, SUP_INFO = support_point(C, HEEL0, cx0, tf, mesh)
CTRL = json.load(open(os.path.join(ROOT, 'results', 'squat_v5_A-24_knee2_dense_hz_fl0.42_tcA_fitaxis.json')))['standing']
A = -24.0; KST = 2.0
PG = json.load(open(os.path.join(ROOT, 'results', 'plantar_gaps_squat_frames_fitaxis.json')))
FLOOR_Y = PG['morphologies']['nominal']['floor_y_m']; THR = PG['support_thresholds_from_plantar_json']
P = json.load(open(os.path.join(ROOT, 'data_sym', 'plantar.json')))
NOM = P['calibration']['morphologiesMm']['nominal']
REG = {r['zone']: dict(bone='calcaneus' if 'CALC' in r['meshFile'] else 'forefoot',
                       skin=np.array(r['vertices']) + NOM[r['zone']] / 1000 * np.array(r['normal'])) for r in P['regions'] if r['side'] == 'r'}
FOOT = {os.path.basename(f)[:-6]: np.load(f).astype(float).reshape(-1, 3) for f in glob.glob(os.path.join(ROOT, 'data_sym', 'foot', '*_r.npy'))
        if not os.path.basename(f).startswith(('talus',))}
fh = C.fwd - (C.fwd @ UP) * UP; fh /= np.linalg.norm(fh); lh = np.cross(fh, UP)
yaw = lambda v: float(np.degrees(np.arctan2(v[2], v[0])))
def G_of(g):
    roll, pitch, yw, h = g
    R = rot_about(UP, HEEL0, yw) @ rot_about(lh, HEEL0, pitch) @ rot_about(fh, HEEL0, roll); R = R.copy(); R[1, 3] += h / 1000; return R
def poses(g, rot, phi, psi):
    C.L.Tcal = G_of(g) @ T0; Tt, Ta, Tc, W = C.world3(rot, phi, psi); return dict(calcaneus=Tc, forefoot=C.L.Tcal, talus=Ta, tibia=Tt, W=W)
def region_gaps(B):
    return {z: (float(tf(B[R['bone']], R['skin'])[:, 1].min()) - FLOOR_Y) * 1000 for z, R in REG.items()}
def surface_min(B):
    out = {k: (float(tf(B['calcaneus' if k.startswith('calcaneus') else 'forefoot'], V)[:, 1].min()) - FLOOR_Y) * 1000 for k, V in FOOT.items()}
    k = min(out, key=out.get); return out[k], k
def ang_tr(a, b):
    p = lambda v: (v - (v @ UP) * UP) / np.linalg.norm(v - (v @ UP) * UP); a, b = p(a), p(b)
    d = float(np.degrees(np.arctan2(np.cross(a, b) @ UP, a @ b))); return d - 180 if d > 90 else d + 180 if d < -90 else d
TAL = mesh('talus', 'r').reshape(-1, 3).mean(0)
# export/standing STANCE transform (stance width dz + toe-out yaw about the vertical through the heel landmark), as standing_v5c to_world
def _Ry(t): a = np.radians(-t); c_, s_ = np.cos(a), np.sin(a); R = np.eye(4); R[:3, :3] = [[c_, 0, s_], [0, 1, 0], [-s_, 0, c_]]; return R
def _sh(v): T = np.eye(4); T[:3, 3] = v; return T
STANCE_T = _sh(HEEL0 + np.array([0, 0, CTRL['stance_dz_mm'] / 1000])) @ _Ry(CTRL['extra_toe_out_deg']) @ _sh(-HEEL0)
AW = float(os.environ.get('A_W', '0.1')); KOFW = float(os.environ.get('KOF_W', '0.3'))   # weights of the control standing run (reproduce its residuals)
def stand_res(g, rot, phi, psi, f):
    B = poses(g, rot, phi, psi); s = state2(C, rot, phi, psi, f, 0.0); G = G_of(g)
    ST = STANCE_T; Aw = tf(ST @ B['talus'], TAL); H, K = tf(ST, s['H']), tf(ST, s['K']); m = MASS
    cm = (m['hat'] * (H + HAT_COM * UP) + m['thigh'] * (H + 0.433 * (K - H)) + m['shank'] * (K + 0.433 * (Aw - K))) / (m['hat'] + m['thigh'] + m['shank'])
    supw = tf(ST @ G, SUP0); heel = tf(G, HEEL0)
    r = [f + KST, AW * (ang_tr(C.lat, s['W'][:3, :3] @ C.L.ax) - A), (H[2] - H0[2]) * 1000 / 10, (cm[0] - supw[0]) * 1000 / 10, KOFW * ((s['K'] - heel) @ C.lat) * 1000 / 10]
    return np.array(r), B, G
def toe_res(G): return yaw(G[:3, :3] @ C.fwd) - yaw(C.fwd)
def report(tag, g, rot, phi, psi, f, extra=None):
    r, B, G = stand_res(g, rot, phi, psi, f); gp = region_gaps(B); smin, sk = surface_min(B); jg = C.gaps3(rot, phi, psi)
    ok_reg = all(-THR['penetrationMm'] <= v <= THR['gapMm'] for v in gp.values()); ok_surf = smin >= -THR['penetrationMm']
    rec = dict(stage=tag, weights=dict(A_W=AW, KOF_W=KOFW), grounding=dict(zip(['roll_deg', 'pitch_deg', 'yaw_deg', 'h_mm'], map(float, g))), toe_out_change_deg=float(toe_res(G)),
               x=dict(rot=float(rot), stj=float(phi), heel_roll=float(psi), knee_f=float(f)),
               stance_relative=dict(rot=float(rot - CTRL['rot']), stj=float(phi - CTRL['stj']), heel_roll=float(psi - CTRL['heel_roll']), knee_f=float(f - CTRL['knee_f'])),
               standing_residuals=dict(zip(['shank_or_knee_deg', 'A_deg', 'hip_z_cm', 'COM_support_cm', 'knee_over_foot_cm'], map(float, r))),
               region_gaps_mm=gp, region_criterion_met=bool(ok_reg), surface_min_mm=smin, surface_min_bone=sk, surface_no_penetration=bool(ok_surf),
               joint_gaps_mm={k: float(v) for k, v in jg.items()}, joint_min_gap_mm=float(min(jg.values())), joint_limiter=min(jg, key=jg.get),
               active_bounds=[n for n, v, lo, hi in (('stj', phi, -10, 40), ('heel_roll', psi, -40, 40)) if min(v - lo, hi - v) < 0.05])
    if extra: rec.update(extra)
    print(tag, json.dumps({k: rec[k] for k in ('grounding', 'stance_relative', 'standing_residuals', 'region_gaps_mm', 'surface_min_mm', 'surface_min_bone', 'joint_min_gap_mm', 'joint_limiter', 'active_bounds')}, default=lambda o: round(o, 3)), flush=True)
    return rec
OUT = []
c = CTRL; OUT.append(report('control', [0, 0, 0, 0], c['rot'], c['stj'], c['heel_roll'], c['knee_f']))
# Stage R: rigid foot
def rg(g):
    B = poses(g, c['rot'], c['stj'], c['heel_roll']); gp = region_gaps(B); return [gp['heel'], gp['mt1'], gp['mt5'], toe_res(G_of(g))]
gR = least_squares(rg, [0, 0, 0, 0]).x
def rs(v): return stand_res(gR, v[0], c['stj'], c['heel_roll'], v[1])[0]
xR = least_squares(rs, [c['rot'], c['knee_f']], bounds=([0, -60], [45, 10])).x
OUT.append(report('R_rigid_foot', gR, xR[0], c['stj'], c['heel_roll'], xR[1], dict(note='G from the three contacts at control phi/psi; rot,f re-solved')))
# Stage F: existing DOFs within unchanged bounds
WC = float(os.environ.get('CONTACT_W', '1')); CMAX = float(os.environ.get('CONTACT_MAX_MM', THR['gapMm'])); WX = float(os.environ.get('EXC_W', '0.02'))
def rf(v):
    g, rot, phi, psi, f = v[:4], *v[4:]
    r, B, G = stand_res(g, rot, phi, psi, f); gp = region_gaps(B)
    band = [50 * max(0.0, -gp[z] - 0.0) + 10 * max(0.0, gp[z] - CMAX) for z in ('heel', 'mt1', 'mt5')]   # criterion 0..gapMm, no penetration
    return np.r_[r, WC * np.array(band), toe_res(G), WX * np.array([phi - c['stj'], psi - c['heel_roll'], rot - c['rot']])]
best = None
for x0 in ([*gR, xR[0], c['stj'], c['heel_roll'], xR[1]], [0, 0, 0, 0, c['rot'], c['stj'], c['heel_roll'], c['knee_f']], [*gR, c['rot'], 20, 10, c['knee_f']]):
    r = least_squares(rf, x0, bounds=([-30, -30, -30, -60, 0, -10, -40, -60], [30, 30, 30, 60, 45, 40, 40, 10]))
    if best is None or r.cost < best.cost: best = r
v = best.x; OUT.append(report('F_existing_dofs', v[:4], *v[4:], dict(note='G, rot, stj, heel_roll, knee_f jointly; stj/heel_roll bounds unchanged', contact_w=WC, excursion_w=WX, contact_band_mm=[0, CMAX])))
# Local one-sided feasibility (ANATOMY 7585413224): STJ scalar fixed at stance + d, remaining existing DOFs re-solved at the same
# floor and gates. d > 0 lies outside the solver bound when the stance is at 40 deg: derivative only, never a candidate.
for d in [float(q) for q in os.environ.get('PERTURB_STJ', '').split(',') if q]:
    phiF = v[5] + d
    rp_ = lambda w: rf(np.r_[w[:4], w[4], phiF, w[5], w[6]])
    bp = least_squares(rp_, np.r_[v[:5], v[6], v[7]], bounds=([-30, -30, -30, -60, 0, -40, -60], [30, 30, 30, 60, 45, 40, 10]))
    w = bp.x; OUT.append(report('P_stj%+.2f' % d, w[:4], w[4], phiF, w[5], w[6], dict(note='STJ fixed at stance%+.2f deg; %s' % (d, 'outside the 40 deg bound: derivative only' if phiF > 40 else 'inside bounds'), cost=float(bp.cost))))
C.L.Tcal = T0
json.dump(dict(schema='claude-standing-tripod/1', floor=dict(y_m=FLOOR_Y, definition='explicit horizontal plane, stance-fixed nominal floor of the fit export', world='solver world = export world in y'),
               support_thresholds=THR, morphology='nominal', control=c, support=SUP_INFO,
               residual_note='standing residuals: [knee f+2 deg, A deg, hip z cm, COM-support cm, knee-over-foot cm]; region gaps mm above floor', rows=OUT),
          open(os.path.join(ROOT, 'results', 'standing_tripod%s.json' % os.environ.get('OUT_TAG', '')), 'w'), indent=1)
