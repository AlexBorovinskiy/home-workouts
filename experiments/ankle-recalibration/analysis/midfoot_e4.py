"""ANATOMY-FOOT-01 E4 (ANATOMY reply #3 7527587494 to E3 7519150586 / 7520920754).
Changes vs E3 (analysis/midfoot_chain.py, reused for kinematics):
  * HARD angle bounds: each rotation vector is parameterised u -> L*tanh(|u|/L)*u/|u|, so |TN|<=12, |CC|<=6, |NC|<=6,
    |K2-K3|<=K3_CAP (sweep 0/1/2/3 deg) can never be exceeded; pf1 in [0,3] the same way. Soft penalty pulls K2-K3 to zero.
  * Facet coverage loss: for each joint, a FIXED anatomical facet mask = control vertices of each bone within ROI_MM (3 mm)
    of the partner (bidirectional). Area-weighted (vertex area = 1/3 of incident triangle areas) signed normal distances
    d_i. Coverage C(t) = sum A_i [0<=d_i<=t] / sum A_i at t = 1,1.5,2,2.5,3 mm; penetration area = sum A_i [d_i<0].
    Proximity deficit = integral_1^3 max(0, C_ctrl(t) - C(t)) dt / 2 mm  (smooth sigmoid indicator inside the solver).
    The old exact metric (min signed gap, deviation from control) and the old 2-mm >10 pp diagnostic are still reported.
  * Support proxies: registered plantar patches (calcaneal tuberosity, MT1 head, MT5 head; bone vertices within 3 mm of the
    lowest point of that region at control stance) with ASSUMED effective tissue offsets t_eff (synthetic, versioned):
    gap_k = n.(W p) - floor - t_eff_k, n = +Y, one fixed floor for both feet and all frames (set at stance as the lowest
    proxy, never re-zeroed per frame). Only the heel-minus-forefoot offset DT_HEEL_MM matters for the solve.
    Bone heights are reported separately. Heel contact is NOT validated by this (ANATOMY).
Env: K3_CAP (deg), DT_HEEL_MM (assumed heel pad minus MT pad, default 0), W_COV, OUT, STARTS.
Run: K3_CAP=2 OUT=midfoot_stance_E4_k2.json python3 analysis/midfoot_e4.py"""
import os, sys, json, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); ROOT = os.path.join(HERE, '..')
os.environ['MODE'] = 'none'; os.environ.setdefault('K3_MAX', '3')
import numpy as np
from scipy.optimize import least_squares
import midfoot_chain as MC

K3_CAP = float(os.environ.get('K3_CAP', '2')); DT_HEEL = float(os.environ.get('DT_HEEL_MM', '0'))
W_COV = float(os.environ.get('W_COV', '20')); ROI = 0.003; TS = np.array([1.0, 1.5, 2.0, 2.5, 3.0])
CAP = dict(TN=12.0, CC=6.0, NC=6.0, K3=K3_CAP)

# ---------- vertex areas + facet masks ----------
def vertex_area(n):
    P = (np.load(os.path.join(MC.FOOT, n + '_r.npy')).astype(float) if n not in ('talus', 'calcaneus') else MC.mesh(n, 'r')).reshape(-1, 3)
    tri = P.reshape(-1, 3, 3); q = np.round(P * 1e6).astype(np.int64); u, inv = np.unique(q, axis=0, return_inverse=True); inv = inv.ravel()
    a = 0.5 * np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1); A = np.zeros(len(u))
    for j in range(3): np.add.at(A, inv[j::3], a / 3)
    assert len(A) == len(MC.SF[n][0]); return A
AREA = {n: vertex_area(n) for n in MC.SF}
def signed(p, idx, q, M):
    V, Nn, Tq = MC.SF[q]; X = (MC.SF[p][0][idx] @ M[p][:3, :3].T + M[p][:3, 3] - M[q][:3, 3]) @ M[q][:3, :3]
    d, j = Tq.query(X); sd = np.einsum('ij,ij->i', X - V[j], Nn[j]); return np.where(sd < 0, -d, d) * 1000
MASK = {}
for a, b in MC.PAIRS:
    ia, ib = MC.PI[(a, b)]
    da = signed(a, ia, b, MC.W0); db = signed(b, ib, a, MC.W0)
    MASK[(a, b)] = (ia[da <= ROI * 1000], ib[db <= ROI * 1000])
def facet(a, b, M, smooth=None):
    """returns coverage C(TS), penetration area fraction, area-weighted quantiles (p05,p50,p95) of signed distance"""
    ia, ib = MASK[(a, b)]; d = np.concatenate([signed(a, ia, b, M), signed(b, ib, a, M)]); A = np.concatenate([AREA[a][ia], AREA[b][ib]])
    if len(d) == 0: return dict(C=np.zeros(len(TS)), pen=0.0, q=[np.nan] * 3, n=0)
    if smooth:
        s = lambda x: 1 / (1 + np.exp(-x / smooth))
        C = np.array([(A * s(d) * s(t - d)).sum() for t in TS]) / A.sum(); pen = float((A * s(-d)).sum() / A.sum())
    else:
        C = np.array([(A * ((d >= 0) & (d <= t))).sum() for t in TS]) / A.sum(); pen = float((A * (d < 0)).sum() / A.sum())
    o = np.argsort(d); cw = np.cumsum(A[o]) / A.sum(); q = [float(d[o][np.searchsorted(cw, p)]) for p in (0.05, 0.5, 0.95)]
    return dict(C=C, pen=pen, q=q, n=int(len(d)))
def deficit(Cc, C): return float(np.trapezoid(np.maximum(0, Cc - C), TS) / 2.0)
COV_CTRL = {MC.pname(a, b): facet(a, b, MC.W0) for a, b in MC.PAIRS}
COV_CTRL_S = {MC.pname(a, b): facet(a, b, MC.W0, smooth=0.15) for a, b in MC.PAIRS}

# ---------- registered plantar support proxies ----------
def proxy(n, sel):
    V = MC.world(n, MC.W0[n]); i = sel(V); y0 = V[i, 1].min(); return i[V[i, 1] <= y0 + 0.003]
_Vc = MC.world('calcaneus', MC.W0['calcaneus']); _post = np.where(_Vc[:, 0] < np.percentile(_Vc[:, 0], 35))[0]
def _head(n):
    V = MC.world(n, MC.W0[n]); c = V.mean(0); ax = np.linalg.svd(V - c, full_matrices=False)[2][0]; ax = ax if ax[0] > 0 else -ax
    return np.where((V - c) @ ax > np.percentile((V - c) @ ax, 80))[0]
PROXY = dict(heel=('calcaneus', proxy('calcaneus', lambda V: _post)), MT1=('metatarsal_1', proxy('metatarsal_1', lambda V: _head('metatarsal_1'))),
             MT5=('metatarsal_5', proxy('metatarsal_5', lambda V: _head('metatarsal_5'))))
T_EFF = dict(heel=DT_HEEL, MT1=0.0, MT5=0.0)      # mm, ASSUMED (synthetic proxy, versioned by DT_HEEL_MM)
def support_y(M):
    return {k: float(MC.world(n, M[n])[idx][:, 1].min() * 1000 - T_EFF[k]) for k, (n, idx) in PROXY.items()}

# ---------- hard-bounded parameterisation ----------
def bound(u, L):
    n = np.linalg.norm(u); return u * 0 if n < 1e-12 or L <= 0 else u * (L * np.tanh(n / L) / n)
def x_of(u):   # u: [TN3, CC3, NC3, pf1, K3(3)] -> midfoot_chain x (14)
    pf = 1.5 * (1 + np.tanh(u[9] / 1.5))            # (0,3)
    return np.r_[bound(u[0:3], CAP['TN']), bound(u[3:6], CAP['CC']), bound(u[6:9], CAP['NC']), pf, 0.0, bound(u[10:13], CAP['K3'])]
def dz(v, lo, hi): return (lo - v) if v < lo else ((v - hi) if v > hi else 0.0)
def residuals(u):
    x = x_of(u); M = MC.pose(x); r = []
    sy = support_y(M); fl = min(sy.values())
    r += [3 * dz(sy[k] - fl, 0, 3) for k in ('heel', 'MT1', 'MT5')]
    h, _ = MC.heights(M); r += [2 * dz(h['metatarsal_%d' % i], 0, 5) for i in (2, 3, 4)]     # bone-floor, MT2-4 0-5 mm
    for a, b in MC.PAIRS:
        k = MC.pname(a, b); g = MC.gap(a, b, M, tau=0.25); c = MC.CTRL[k]
        if k in ('C-N', 'T-C'): r.append(3 * dz(g, min(c, 0) - 0.5, 1e9)); continue
        r.append(3 * dz(g - c, -1.0, 1.0))
        if k in ('C-U',): continue
        f = facet(a, b, M, smooth=0.15); r.append(W_COV * deficit(COV_CTRL_S[k]['C'], f['C'])); r.append(W_COV * max(0.0, f['pen'] - COV_CTRL_S[k]['pen']))
    r += list(0.3 * x[11:14]) + list(0.02 * x[:10])                                            # K2-K3 pulled to zero, small regulariser
    return np.array(r)
def evaluate(M, label):
    out = dict(gaps={}, gap_dev={}, coverage={}, deficit={}, pen_area={}, pen_area_ctrl={}, q={}, overlap2_drop_pp={})
    for a, b in MC.PAIRS:
        k = MC.pname(a, b); g = MC.gap(a, b, M); out['gaps'][k] = g; out['gap_dev'][k] = g - MC.CTRL[k]
        f = facet(a, b, M); cc = COV_CTRL[k]; out['coverage'][k] = dict(ctrl=cc['C'].tolist(), new=f['C'].tolist()); out['deficit'][k] = deficit(cc['C'], f['C'])
        out['pen_area'][k] = f['pen']; out['pen_area_ctrl'][k] = cc['pen']; out['q'][k] = dict(ctrl=cc['q'], new=f['q'])
        out['overlap2_drop_pp'][k] = 100 * (cc['C'][2] - f['C'][2])
    sy = support_y(M); fl = min(sy.values()); h, _ = MC.heights(M)
    out['support_gap_mm'] = {k: v - fl for k, v in sy.items()}; out['bone_above_bone_floor_mm'] = {k: h[n] for k, n in (('heel', 'calcaneus'), ('MT1', 'metatarsal_1'), ('MT2', 'metatarsal_2'), ('MT3', 'metatarsal_3'), ('MT4', 'metatarsal_4'), ('MT5', 'metatarsal_5'))}
    out['floor_proxy_y_mm'] = fl; return out

if __name__ == '__main__':
    t0 = time.time(); best = None
    E3 = json.load(open(os.path.join(ROOT, 'results', 'midfoot_stance_E3.json')))['x']
    inv = lambda v, L: np.asarray(v) * (np.arctanh(min(np.linalg.norm(v) / L, 0.999)) * L / max(np.linalg.norm(v), 1e-9)) if L > 0 else np.zeros(3)
    k3 = np.asarray(E3['K3']); k3 = k3 * min(1.0, 0.9 * K3_CAP / max(np.linalg.norm(k3), 1e-9))
    u0 = np.r_[inv(E3['TN'], 12), inv(np.asarray(E3['CC']) * 5.9 / np.linalg.norm(E3['CC']), 6), inv(E3['NC'], 6), -1.5, inv(k3, K3_CAP)]
    for st in [u0, np.r_[u0[:10], np.zeros(3)]][:int(os.environ.get('STARTS', '1'))]:
        sol = least_squares(residuals, st, diff_step=1e-2, x_scale=2.0, max_nfev=int(os.environ.get('NFEV', '250')))
        print('cost %.3f  %.0fs' % (sol.cost, time.time() - t0)); best = sol if best is None or sol.cost < best.cost else best
    x = x_of(best.x); M = MC.pose(x); ev = evaluate(M, 'E4'); ev3 = evaluate(MC.pose(np.r_[E3['TN'], E3['CC'], E3['NC'], E3['pf1'], E3['df45'], E3['K3']]), 'E3')
    ang = dict(TN=float(np.linalg.norm(x[0:3])), CC=float(np.linalg.norm(x[3:6])), NC=float(np.linalg.norm(x[6:9])), pf1=float(x[9]), K3=float(np.linalg.norm(x[11:14])))
    print('angles', {k: round(v, 3) for k, v in ang.items()})
    for nm, e in (('E3', ev3), ('E4', ev)):
        print(nm, 'support', {k: round(v, 2) for k, v in e['support_gap_mm'].items()}, 'bone', {k: round(v, 1) for k, v in e['bone_above_bone_floor_mm'].items()})
        print('   dev>1', {k: round(v, 2) for k, v in e['gap_dev'].items() if abs(v) > 1 and k not in ('C-N', 'T-C')}, 'deficit>0.02', {k: round(v, 3) for k, v in e['deficit'].items() if v > 0.02},
              'drop2>10pp', {k: round(v, 1) for k, v in e['overlap2_drop_pp'].items() if v > 10}, 'pen+', {k: round(e['pen_area'][k] - e['pen_area_ctrl'][k], 3) for k in e['pen_area'] if e['pen_area'][k] - e['pen_area_ctrl'][k] > 0.01})
    out = dict(schema='claude-midfoot-e4/1', k3_cap_deg=K3_CAP, dt_heel_mm_assumed=DT_HEEL, w_cov=W_COV, roi_mm=ROI * 1000, thresholds_mm=TS.tolist(), angles_deg=ang,
               x=dict(TN=x[0:3].tolist(), CC=x[3:6].tolist(), NC=x[6:9].tolist(), pf1=float(x[9]), df45=0.0, K3=x[11:14].tolist()), eval=ev, eval_E3_same_metrics=ev3,
               matrices_right={n: MC.cm(M[n]) for n in MC.FBLOCK}, proxies={k: dict(bone=n, n_vertices=int(len(i)), t_eff_mm=T_EFF[k]) for k, (n, i) in PROXY.items()},
               floor_y=MC.heights(M)[1], above_floor_mm=dict(heel=ev['bone_above_bone_floor_mm']['heel']))
    json.dump(out, open(os.path.join(ROOT, 'results', os.environ.get('OUT', 'midfoot_stance_E4.json')), 'w'), indent=1, default=float)
