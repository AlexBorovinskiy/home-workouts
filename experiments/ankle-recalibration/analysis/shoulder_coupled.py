"""P0 SHOULDER-01 (owner #7809709734, Codex contract shoulder01.coupled/1 #7809833957): coupled shoulder girdle + arms and
the re-solved trunk/balance on the B-s3soft + LP2 control. kind = "sensitivity" until GH0 is accepted (ANATOMY/QA).

Inputs (nothing modified; PROFILE=soft (B-s3soft+LP2, 481 keys) or par (B-s3soft-par+LP2, 571 keys)):
  BASE_DIR    extracted B-s3soft + LP2 control, reproduced from git with bs3soft.build at 56f095c
              (replay-data.js SHA-256 must equal bd0ed3a9...; checked)
  BUILDER_DIR a clean checkout of 56f095c (c07s/c07 builders: pose_change, c05 registration) - used to recompute the trunk
              and lumbar matrices for re-solved lumbopelvic rows exactly as the control builder does (verified on the control)
  results/    squat_frames_glideBs3soft.json, trunk_arms_glideBs3soft.json, lumbopelvic_glideBs3soft_lp2.json (pins below)

Model (per side, in the sternum-mesh frame; the girdle is rigid with the sternum in the control - checked):
  candidate landmarks from the control's own meshes at row 0: SC/AC = clavicle PCA extremes, scapula AI/AA/TS, GH = sphere
  fit to the proximal AAH humerus (coarse mesh, 309 vertices) - CANDIDATE, NOT the accepted GH0.
  rhythm (ASSUMPTION, gain RHYTHM_GAIN): humerothoracic elevation h from the humerus long axis; e = max(0, h - 30);
  ST upward = e/3, posterior tilt = 0.12 e, SC retraction/elevation/posterior axial = Ludewig 30->70 slopes as passed by
  ANATOMY (#7463817956), linearly extended. GAIN 0 = girdle fixed to the thorax but the humeral head kept in the glenoid.
  chain: clavicle about SC; scapula orientation target, its position follows the moved AC; GH attached to the glenoid.
  arm: rigid (humerus+radius+ulna+hand), world orientation = control schedule (arms_forward_ramp), translated so the
  humeral head centre stays at the glenoid: hands move, the arm is NOT deformed to keep old hand endpoints.
  balance: the arm translation (sagittal part, mean of both sides, in the thorax frame) is fed per row into the lumbopelvic
  solver (pelvis unchanged by construction, lumbar re-solved for COM over support); iterated to a fixed point; then the
  articulated full-body COP (fullbody_cop) with both spin brackets.
Output (private): shoulder01.coupled/1 JSON, one row per control key, deltas D (column-major, world of the control key -> world of the
candidate key, M_new = D @ M_base). Public: summary only (no rows, no geometry).
"""
import os, sys, json, hashlib, importlib.util, subprocess
import numpy as np
from scipy.optimize import least_squares
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..')); sys.path.insert(0, HERE)
sys.path.insert(0, os.path.abspath(os.path.join(ROOT, '..', 'physics')))
BASE_DIR = os.environ.get('BASE_DIR', '/tmp/bspriv/x'); BUILDER_DIR = os.environ.get('BUILDER_DIR', '/tmp/bsw')
RHYTHM_GAIN = float(os.environ.get('RHYTHM_GAIN', '1.0')); TILT_SLOPE = 0.12
SC_SLOPE = dict(ret=2.824 / 40, elev=2.224 / 40, axial=8.296 / 40)
PROFILES = dict(
    soft=dict(base='bd0ed3a9191d32a681f2f06d1601d30298e33baa5cd34bdc0d8ae79f27dd25d0', builder='56f095c74a9af70a5d6ab3796c7ba8d635734cc8',
              pins=dict(squat_frames=('squat_frames_glideBs3soft.json', 'a32b4f95139f226bc43dcde38c171bcc09d69156'),
                        trunk_arms=('trunk_arms_glideBs3soft.json', '8bdba06ec201bf730e5530a4a7f48571bb10c9a9'),
                        lumbopelvic=('lumbopelvic_glideBs3soft_lp2.json', 'bf1dc4766cb3c434503455a8b8e091ce81eee452'))),
    par=dict(base='d7bbda7e7f5c13cee52cf670ec9ba0e657feba956e6c377d794a8bc01c08d662', builder='368d3b457df0e29b4f6a1fcdadd59a3671d813f2',
             pins=dict(squat_frames=('squat_frames_glideBs3par.json', '643b9b0ca99fe01cfcf00577054637bb0aa9ea2f'),
                       trunk_arms=('trunk_arms_glideBs3par.json', '183cf8ec791235d2ee717efc020c150ad0237bbd'),
                       lumbopelvic=('lumbopelvic_glideBs3par_lp2.json', '25e3f991596a0315fa88af70d2e71460b161cb2f'))))
PROFILE = os.environ.get('PROFILE', 'soft'); _PR = PROFILES[PROFILE]
BASE_REPLAY_SHA = _PR['base']; PINS = _PR['pins']; BUILDER_COMMIT = _PR['builder']
ST = 159                                          # sternum mesh slot
SLOTS = dict(L=dict(C=129, S=130, H=42, radius=43, ulna=44, K=list(range(45, 72))), R=dict(C=131, S=132, H=72, radius=73, ulna=74, K=list(range(75, 102))))
LUMBAR = {'L%d' % k: 101 + k for k in range(1, 6)}   # lumbar1..5 = 102..106

def gitblob(b): return hashlib.sha1(b'blob %d\0' % len(b) + b).hexdigest()
def sha256(p): return hashlib.sha256(open(p, 'rb').read()).hexdigest()

# ---------------- control replay and geometry ----------------
import base64, glob
_s = open(os.path.join(BASE_DIR, 'replay-data.js')).read(); RP = json.loads(_s[_s.index('{'):_s.rindex('}') + 1]); NF = len(RP['frames'])
GEO = {}
for _f in sorted(glob.glob(os.path.join(BASE_DIR, 'ct-geometry-*.js'))):
    _dec = json.JSONDecoder(); _t = open(_f).read(); _key = 'window.CT_REPLAY.geometry.push('; _p = _t.find(_key)
    while _p >= 0:
        _q = _p + len(_key)
        while True:
            _g, _q = _dec.raw_decode(_t, _q); GEO[_g['id']] = _g
            if _t[_q] == ',': _q += 1; continue
            break
        _p = _t.find(_key, _q)
def verts(i):
    """Unique vertices in the mesh's local frame AS THE VIEWER USES IT: mirrorZ meshes are reflected in z before M is applied."""
    g = GEO[RP['meshes'][i]['geometry']]; P = np.frombuffer(base64.b64decode(g['positionsF32LE']), '<f4').reshape(-1, 3).astype(float)
    if RP['meshes'][i]['mirrorZ']: P = P * np.array([1.0, 1.0, -1.0])
    return np.unique(np.round(P, 9), axis=0)
def Mb(fi, i): return np.array(RP['frames'][fi]['matrices'][i], float).reshape(4, 4).T
def tf(A, P): return P @ A[:3, :3].T + A[:3, 3]
def H4(R, t): A = np.eye(4); A[:3, :3] = R; A[:3, 3] = t; return A
def T4(t): return H4(np.eye(3), t)
def axis_rot(axis, deg):
    a = np.asarray(axis, float); a = a / np.linalg.norm(a); t = np.radians(deg); K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + np.sin(t) * K + (1 - np.cos(t)) * K @ K

# ---------------- control builder (exact trunk/lumbar mapping) ----------------
def load_builder():
    cwd = os.getcwd(); os.chdir(BUILDER_DIR); sys.path.insert(0, BUILDER_DIR)
    try:
        spec = importlib.util.spec_from_file_location('c07s_build', os.path.join(BUILDER_DIR, 'c07s', 'build.py')); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
        import io, zipfile
        archive = zipfile.ZipFile(io.BytesIO(m.base.blob(m.base.BASE, 'frontal-chain-c05/squat-r5-frontal-c05.zip'))); data = m.payload(archive)
        ref = m.base.source('lumbopelvic_r5')['rows']['control_95_5'][0]
        old = np.array(data['frames'][0]['matrices']).reshape(-1, 4, 4).transpose(0, 2, 1)
        return dict(m=m, ref=ref, old=old, meshes=data['meshes'], hip0=m.base.midhip(m.base.source('squat_frames_v5d_r5')['frames'][0]))
    finally: os.chdir(cwd)

def builder_mats(B, lp, geom, idx):
    """Control-builder matrices (local->world, 4x4) for the trunk ('else' group) and lumbar slots of one lumbopelvic row."""
    m, ref, old = B['m'], B['ref'], B['old']; links0 = m.chain(ref, geom); links = m.chain(lp, geom); out = {}
    for i in idx:
        body = json.loads(B['meshes'][i]['id'])[2]
        if body.startswith('lumbar'):
            j = 5 - int(body[-1]); args = links0[j][0], links[j][0], links0[j][2] - links[j][2]
        else: args = np.r_[ref['L1'], 0.], np.r_[lp['L1'], 0.], ref['trunk_up_deg'] - lp['trunk_up_deg']
        out[i] = m.base.pose_change(old[i], *args)
    return out

# ---------------- per-side girdle model (sternum frame, mirrored so that lateral = +z for both sides) ----------------
class Side:
    def __init__(s, side, S_T0):
        s.side = side; s.S = np.diag([1.0, 1.0, 1.0 if side == 'R' else -1.0]); sl = SLOTS[side]
        thx = lambda i: tf(np.linalg.inv(S_T0) @ Mb(0, i), verts(i)) @ s.S    # mirrored sternum frame, row 0
        clav, scap = thx(sl['C']), thx(sl['S'])
        c = clav.mean(0); ax = np.linalg.svd(clav - c, full_matrices=False)[2][0]; ax = ax if ax[2] > 0 else -ax
        p = (clav - c) @ ax; s.SC = clav[p < p.min() + 0.006].mean(0); s.AC = clav[p > p.max() - 0.006].mean(0)
        h = np.ptp(scap[:, 1]); y0 = scap[:, 1].min(); s.AI = scap[np.argmin(scap[:, 1])]
        top = scap[scap[:, 1] > scap[:, 1].max() - 0.25 * h]; s.AA = top[np.argmax(top[:, 2] - top[:, 0])]
        mid = scap[(scap[:, 1] > y0 + 0.55 * h) & (scap[:, 1] < y0 + 0.8 * h)]; s.TS = mid[np.argmin(mid[:, 2])]
        n = np.cross(s.AA - s.TS, s.AI - s.TS); n /= np.linalg.norm(n); s.n_plane = -n if n[0] > 0 else n
        # humeral head centre (humerus local), proximal end = the end nearest the scapula at row 0
        Hl = verts(sl['H']); hc = Hl.mean(0); hax = np.linalg.svd(Hl - hc, full_matrices=False)[2][0]; pr = (Hl - hc) @ hax
        from scipy.spatial import cKDTree
        Sw = cKDTree(tf(Mb(0, sl['S']), verts(sl['S']))); ends = [Hl[pr < pr.min() + 0.03], Hl[pr > pr.max() - 0.03]]
        dmin = [Sw.query(tf(Mb(0, sl['H']), E))[0].min() for E in ends]; head = ends[int(np.argmin(dmin))]; s.distal_sign = 1.0 if np.argmin(dmin) == 0 else -1.0
        s.hax_local = hax * s.distal_sign                     # proximal -> distal
        f = lambda P, x0: least_squares(lambda x: np.linalg.norm(P - x[:3], axis=1) - x[3], x0).x
        x = f(head, np.r_[head.mean(0), 0.022])
        for _ in range(3): sel = head[np.abs(np.linalg.norm(head - x[:3], axis=1) - x[3]) < 0.004]; x = f(sel, x)
        s.gh_local, s.head_r = x[:3], float(x[3]); s.head_fit_rms_mm = float(np.sqrt(np.mean((np.linalg.norm(sel - x[:3], axis=1) - x[3]) ** 2)) * 1000)
        s.GH0 = s.gh_thx(0, S_T0)

    def gh_world_base(s, fi): return tf(Mb(fi, SLOTS[s.side]['H']), s.gh_local[None])[0]
    def gh_thx(s, fi, S_T):                                   # control GH in the (mirrored) frame of a given sternum pose
        return s.S @ tf(np.linalg.inv(S_T), s.gh_world_base(fi)[None])[0]
    def elev(s, fi, S_T):
        d = s.S @ (np.linalg.inv(S_T)[:3, :3] @ (Mb(fi, SLOTS[s.side]['H'])[:3, :3] @ s.hax_local)); d /= np.linalg.norm(d)
        return float(np.degrees(np.arccos(-d[1])))
    def angles(s, h):
        e = max(0.0, h - 30.0) * RHYTHM_GAIN
        return dict(ret=SC_SLOPE['ret'] * e, elev=SC_SLOPE['elev'] * e, axial=SC_SLOPE['axial'] * e, up=e / 3.0, tilt=TILT_SLOPE * e, ir=0.0)
    def chain(s, a):
        clax = s.AC - s.SC; clax /= np.linalg.norm(clax)
        Rc = axis_rot([0, 1, 0], -a['ret']) @ axis_rot([1, 0, 0], -a['elev']) @ axis_rot(clax, -a['axial']); AC1 = s.SC + Rc @ (s.AC - s.SC)
        ml = s.AA - s.TS; ml /= np.linalg.norm(ml)
        Rs = axis_rot([0, 1, 0], a['ir']) @ axis_rot(ml, a['tilt']) @ axis_rot(s.n_plane, a['up'])
        ts = AC1 - Rs @ s.AC; tc = s.SC - Rc @ s.SC
        G = lambda R, t: H4(s.S @ R @ s.S, s.S @ t)          # back to the real (unmirrored) sternum frame
        return dict(Gc=G(Rc, tc), Gs=G(Rs, ts), GH=s.S @ (Rs @ s.GH0 + ts), AC1=AC1, AI=Rs @ s.AI + ts)
    def sign_checks(s):
        z = dict(ret=0, elev=0, axial=0, up=0, tilt=0, ir=0); c0 = s.chain(z)
        return dict(elevation_raises_AC_mm=float((s.chain(dict(z, elev=10))['AC1'] - c0['AC1'])[1] * 1000),
                    upward_moves_AI_lateral_mm=float((s.chain(dict(z, up=10))['AI'] - c0['AI'])[2] * 1000),
                    tilt_moves_AI_anterior_mm=float((s.chain(dict(z, tilt=10))['AI'] - c0['AI'])[0] * 1000))

# ---------------- main ----------------
def main():
    assert sha256(os.path.join(BASE_DIR, 'replay-data.js')) == BASE_REPLAY_SHA, 'control replay is not bd0ed3a9...'
    raw = {k: open(os.path.join(ROOT, 'results', f), 'rb').read() for k, (f, _) in PINS.items()}
    for k, (f, oid) in PINS.items(): assert gitblob(raw[k]) == oid, 'input blob mismatch: ' + f
    legs = json.loads(raw['squat_frames'])['frames']; TA = json.loads(raw['trunk_arms']); LPD = json.loads(raw['lumbopelvic'])
    trunk_rows = [r for r in TA['rows'] if r['schedule'] == 'arms_forward_ramp']; lp0 = LPD['rows']['candidate']; geom = LPD['params']['geometry']
    assert len(legs) == len(trunk_rows) == len(lp0) == NF
    HOLD = [i for i, f in enumerate(RP['frames']) if f.get('holdUntil') is not None]; assert len(HOLD) == 1; HOLD = HOLD[0]
    B = load_builder(); TRUNK_IDX = [i for i, m in enumerate(RP['meshes']) if i >= 42 and m['group'] not in ('arm', 'hand', 'pelvis') and not json.loads(m['id'])[2].startswith('lumbar') and json.loads(m['id'])[2] != 'sacrum']
    idx = TRUNK_IDX + list(LUMBAR.values())
    # (a) the builder mapping reproduces the control replay
    rep = max(np.abs(builder_mats(B, lp, geom, idx)[i] - Mb(fi, i)).max() for fi, lp in list(enumerate(lp0))[::40] for i in idx)
    rigid = max(np.abs(np.linalg.inv(Mb(fi, ST)) @ Mb(fi, i) - np.linalg.inv(Mb(0, ST)) @ Mb(0, i)).max() for fi in range(0, NF, 40) for i in (129, 130, 131, 132))
    import lumbopelvic as LP
    # lumbopelvic candidate parameters exactly as its main()
    Dmax = max(f['pelvis_drop_mm'] for f in legs); flex_of = lambda f: 90.0 * f['pelvis_drop_mm'] / Dmax
    desc = [(f['pelvis_drop_mm'] / Dmax, r['trunk_pitch_deg']) for f, r in zip(legs, trunk_rows) if f['t'] <= next(q['t'] for q in legs if q['pelvis_drop_mm'] >= Dmax - 1e-9)]
    ss, tt = map(np.array, zip(*sorted(desc))); theta_of = lambda x: float(np.interp(x, ss, tt))
    f0 = legs[0]; H00 = np.array(f0['pelvis']['hip_centre_right'][:2]); LP.ARM_ANCHOR = np.zeros(2)
    legs0 = f0['com'][0] * LP.M_TOT - LP.M_HAT * (H00[0] + LP.HAT_COM * np.sin(np.radians(f0['pelvis']['trunk_pitch_deg'])))
    com_offset = (legs0 + LP.hat_com_x(H00, 0.0, 0.0, 0.0, 0.0)[0]) / LP.M_TOT - f0['com'][0]
    cand = dict(LP.DEFAULT, **{k: v for k, v in LPD['params']['candidate'].items()}, _Dmax=Dmax, _theta_of=theta_of, _com_offset=com_offset)
    def resolve(anchors):
        rows = []
        for f, r, a in zip(legs, trunk_rows, anchors):
            LP.ARM_ANCHOR = np.asarray(a, float); row = LP.solve_frame(f, r['trunk_pitch_deg'], flex_of(f), cand)
            if f.get('hold_until') is not None: row['hold_until'] = f['hold_until']
            rows.append(row)
        LP.ARM_ANCHOR = np.zeros(2); return rows
    zero = resolve([(0.0, 0.0)] * NF)
    lp_repro = max(abs(a[k] - b[k]) for a, b in zip(zero, lp0) for k in ('pelvis_pitch_deg', 'lumbar_flex_deg', 'trunk_up_deg'))
    S_T0 = Mb(0, ST); sides = {s: Side(s, S_T0) for s in 'LR'}
    base_head_vs_scapula = {s: max(float(np.linalg.norm(sides[s].gh_thx(fi, Mb(fi, ST)) - sides[s].GH0) * 1000) for fi in range(NF)) for s in 'LR'}
    # fixed point: thorax pose -> girdle -> GH shift -> lumbar re-solve -> thorax pose
    lp = lp0; hist = []
    for it in range(30):
        WT = [builder_mats(B, r, geom, [ST])[ST] for r in lp]
        per = []; anchors = []
        for fi in range(NF):
            d = {}
            for s, sd in sides.items():
                h = sd.elev(fi, WT[fi]); a = sd.angles(h); c = sd.chain(a)
                ghw_new = tf(WT[fi], c['GH'][None])[0]; d[s] = dict(h=h, a=a, c=c, ghw_new=ghw_new, shift=ghw_new - sd.gh_world_base(fi))
            up = np.radians(lp[fi]['trunk_up_deg']); u = np.array([np.sin(up), np.cos(up)]); n = np.array([np.cos(up), -np.sin(up)])
            m2 = 0.5 * (d['L']['shift'][:2] + d['R']['shift'][:2]); anchors.append((float(m2 @ n), float(m2 @ u))); per.append(d)
        new = resolve(anchors); ch = max(abs(a['lumbar_flex_deg'] - b['lumbar_flex_deg']) for a, b in zip(new, lp)); hist.append(ch); lp = new
        if ch < 1e-6: break
    # balance: articulated full-body COP with the per-row anchors
    import fullbody_cop as FB, foot_contact as FC
    Dfr = json.loads(raw['squat_frames']); floor = Dfr['floor']['y_m']
    def cop_variant(rows, anc):
        """fullbody_cop on rows with a per-row arm anchor: FB.positions calls LP.segments once per (hold-expanded) row, in order."""
        F = FB.expand_hold(legs); L = FB.expand_hold(rows); A = [a for f, a in zip(legs, anc) for _ in ([0] + ([1] if f.get('hold_until') is not None else []))]
        assert len(A) == len(F) == len(L); seg0 = LP.segments; out = {}
        for name, spin in (('point', False), ('rigid_hat_spin', True)):
            def counting(*a_):
                LP.ARM_ANCHOR = np.asarray(A[counting.k], float); counting.k += 1; return seg0(*a_)
            counting.k = 0; LP.segments = counting
            try: xc, fz, _ = FB.cop(F, L, floor, spin)
            finally: LP.segments = seg0; LP.ARM_ANCHOR = np.zeros(2)
            assert counting.k == len(F)
            inf = 0; mm = []
            for i, f in enumerate(F):
                pts = FC.supports(f); iv, _, _ = FC.family(pts, fz[i] / 2, xc[i])
                if iv is None: inf += 1; continue
                mm.append(max(FC.margin(pts, xc[i], z) for z in np.linspace(min(pts[:, 2]), max(pts[:, 2]), 201)) * 1000)
            out[name] = dict(infeasible_frames=inf, min_margin_mm=min(mm) if mm else None)
        return out
    bal_control = cop_variant(lp0, [(0.0, 0.0)] * NF); bal = cop_variant(lp, anchors)
    # deltas
    WT_new = {fi: builder_mats(B, lp[fi], geom, idx) for fi in range(NF)}
    frames = []; hand = {s: [] for s in 'LR'}; lum_change = []
    for fi in range(NF):
        W = WT_new[fi]; DT = W[ST] @ np.linalg.inv(Mb(fi, ST))
        assert all(np.abs(W[i] @ np.linalg.inv(Mb(fi, i)) - DT).max() < 1e-9 for i in TRUNK_IDX)    # one rigid T delta
        delta = dict(T=DT); delta.update({k: W[i] @ np.linalg.inv(Mb(fi, i)) for k, i in LUMBAR.items()})
        for s, sd in sides.items():
            d = per[fi][s]; Wst = Mb(fi, ST); Dg = lambda G: DT @ Wst @ G @ np.linalg.inv(Wst)
            Da = T4(d['ghw_new'] - sd.gh_world_base(fi)); hand[s].append(float(np.linalg.norm(d['shift']) * 1000))
            delta[s] = dict(C=Dg(d['c']['Gc']), S=Dg(d['c']['Gs']), H=Da, radius=Da, ulna=Da, K=Da)
        cm = lambda A: [float(v) for v in A.T.ravel()]
        row = dict(t=RP['frames'][fi]['t'], phase='descent' if fi <= HOLD else 'ascent', pelvisDropMm=RP['frames'][fi]['pelvisDropMm'],
                   trunkDeg=lp[fi]['trunk_up_deg'], lumbarFlexDeg=lp[fi]['lumbar_flex_deg'],
                   delta={k: (cm(v) if not isinstance(v, dict) else {kk: cm(vv) for kk, vv in v.items()}) for k, v in delta.items()})
        if RP['frames'][fi].get('holdUntil') is not None: row['holdUntil'] = RP['frames'][fi]['holdUntil']
        frames.append(row); lum_change.append(lp[fi]['lumbar_flex_deg'] - lp0[fi]['lumbar_flex_deg'])
    def is_I(row): return all(np.allclose(np.array(v).reshape(4, 4), np.eye(4), atol=1e-9) for k, v in row['delta'].items() if not isinstance(v, dict)) and all(np.allclose(np.array(vv).reshape(4, 4), np.eye(4), atol=1e-9) for v in row['delta'].values() if isinstance(v, dict) for vv in v.values())
    def rigid_ok(v): A = np.array(v).reshape(4, 4).T; return np.abs(A[:3, :3] @ A[:3, :3].T - np.eye(3)).max() < 1e-9 and abs(np.linalg.det(A[:3, :3]) - 1) < 1e-9 and np.allclose(A[3], [0, 0, 0, 1])
    allD = [v for r in frames for k, v in r['delta'].items() for v in ([v] if not isinstance(v, dict) else v.values())]
    bot = max(range(NF), key=lambda i: RP['frames'][i]['pelvisDropMm'])
    tests = dict(control_replay_sha256=True, input_blobs=True,
                 builder_reproduces_control_max_abs=float(rep), girdle_rigid_with_sternum_in_control_max_abs=float(rigid),
                 lumbopelvic_reproduces_lp2_with_zero_anchor_deg=float(lp_repro), fixed_point_lumbar_change_deg=hist,
                 rows_match_replay=len(frames) == NF, n_rows=NF, single_hold_at_key=[i for i, r in enumerate(frames) if 'holdUntil' in r] == [HOLD], hold_key=HOLD,
                 stance_row0_identity=is_I(frames[0]), return_last_row_identity=is_I(frames[-1]), all_deltas_rigid=all(rigid_ok(v) for v in allD),
                 sign_checks={s: sides[s].sign_checks() for s in 'LR'},
                 candidate_anchor_fixed_relative_to_scapula_by_construction=True)
    assert rep < 1e-9 and rigid < 1e-12 and lp_repro < 1e-9 and tests['rows_match_replay'] and tests['single_hold_at_key'] and tests['all_deltas_rigid']
    kind = 'sensitivity'
    assumptions = ['GH = sphere-fit centre of the proximal AAH humerus (309 vertices; candidate, not the accepted GH0)',
                   'SC/AC = clavicle PCA extremes; AI/AA/TS from the scapula mesh by extreme-point rules (candidate landmarks)',
                   'rhythm gain %.3g x (ST upward (h-30)/3, tilt 0.12/deg, SC Ludewig 30->70 slopes from ANATOMY #7463817956, linear extension beyond 70 deg); not fitted to old hands' % RHYTHM_GAIN,
                   'rigid straight arm (no elbow coordinate in the control); world arm direction = control arms_forward_ramp; hands move with the humeral head',
                   'balance: sagittal lumbopelvic model, arm mass 0.10 BW (Winter/Dempster proxy), lateral component of the arm shift ignored',
                   'left side handled by reflection of the right-side rules in the sternum frame (donor asymmetry kept in the landmarks)']
    balance = 'RECOMPUTED: lumbar re-solved per row with the arm shift (fixed point %d it.), pelvis unchanged; full-body COP point/rigid_hat_spin infeasible %d/%d, min margin %.2f/%.2f mm (control %.2f/%.2f mm)' % (
        len(hist), bal['point']['infeasible_frames'], bal['rigid_hat_spin']['infeasible_frames'], bal['point']['min_margin_mm'], bal['rigid_hat_spin']['min_margin_mm'],
        bal_control['point']['min_margin_mm'], bal_control['rigid_hat_spin']['min_margin_mm'])
    src = subprocess.run(['git', '-C', HERE, 'log', '-1', '--format=%H', '--', os.path.basename(__file__)], capture_output=True, text=True).stdout.strip()   # last commit of THIS generator (stable across unrelated commits)
    assert len(src) == 40 and not subprocess.run(['git', '-C', HERE, 'status', '--porcelain', '--', os.path.basename(__file__)], capture_output=True, text=True).stdout.strip(), 'commit the generator before producing rows'
    out = dict(schema='shoulder01.coupled/1', kind=kind, baseReplaySha256=BASE_REPLAY_SHA, sourceCommit=src,
               inputs={'replay-data.js': BASE_REPLAY_SHA, **{f: oid for (f, oid) in PINS.values()}, 'builder': BUILDER_COMMIT},
               assumptions=assumptions, balance=balance, frames=frames)
    summary = dict(kind=kind, profile=PROFILE, rhythm_gain=RHYTHM_GAIN, tests=tests, balance=dict(candidate=bal, control=bal_control),
                   hand_shift_mm={s: dict(max=max(hand[s]), bottom=hand[s][bot], stance=hand[s][0], ret=hand[s][-1]) for s in 'LR'},
                   control_head_vs_scapula_max_mm=base_head_vs_scapula,
                   lumbar_change_deg=dict(min=min(lum_change), max=max(lum_change), bottom=lum_change[bot]),
                   bottom=dict(h_deg={s: per[bot][s]['h'] for s in 'LR'}, angles={s: per[bot][s]['a'] for s in 'LR'}),
                   landmarks=dict(head_radius_mm={s: sides[s].head_r * 1000 for s in 'LR'}, head_fit_rms_mm={s: sides[s].head_fit_rms_mm for s in 'LR'}))
    return out, summary

if __name__ == '__main__':
    out, summary = main(); priv = os.environ.get('OUT_PRIVATE', '/tmp/scpriv/shoulder01_coupled_%s_gain%s.json' % (PROFILE, os.environ.get('RHYTHM_GAIN', '1.0')))
    os.makedirs(os.path.dirname(priv), exist_ok=True); b = json.dumps(out, separators=(',', ':'), allow_nan=False).encode(); open(priv, 'wb').write(b)
    summary['private_json_sha256'] = hashlib.sha256(b).hexdigest(); summary['private_json_bytes'] = len(b)
    pub = os.path.join(ROOT, 'results', ('shoulder01_coupled_summary_gain%s.json' if PROFILE == 'soft' else 'shoulder01_coupled_summary_' + PROFILE + '_gain%s.json') % os.environ.get('RHYTHM_GAIN', '1.0'))
    json.dump(summary, open(pub, 'w'), indent=1, default=float); print(json.dumps(summary, indent=1, default=float)[:4000])
