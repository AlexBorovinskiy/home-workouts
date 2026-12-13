"""ANKLE-GLIDE (ANATOMY 2.0 #3 7673766288), variant B, boundary stage: at fixed talocrural k (fit axis, sup tripod stance, fibula
unchanged), find the MINIMAL talus translation d relative to the tibia (tibia and fibula fixed) that removes all talus-tibia and
talus-fibula contact violations (signed distance >= EPS on both directed point sets), without rotating the talus.
Signed distance: closest point on the closest of the 16 nearest-centroid triangles, sign by that face's outward normal (meshes are
closed, outward oriented: 7600368016); linearised in d (talus points move by d, tibia/fibula points see the talus surface move by d),
solved as a small QP (SLSQP, min |d|^2), re-linearised 4 times; the final pose is verified with the exact whole-mesh triangle
crossing test (tri_crossing.crossing) and the minimum gaps of both pairs are reported (distraction check: tibia gap must not grow
without bound). Output in the tibia frame (mm; +X anterior, +Y superior, +Z lateral right, as fixed_pose_roi.md) and the rig world.
No depth optimisation: the k sweep starts at the last accepted step and stops at the first k where no admissible d with |d| <= DMAX
exists. Env as the source squat (TC_SPACE_MM=1 TC_GLIDE_MM=2 TC_AXIS=fit TC_AXIS_R0=...). Run: K0=25.75 K1=40 python3 analysis/ankle_glide.py"""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); ROOT = os.path.join(HERE, '..')
os.environ.setdefault('ANKLE_DATA', os.path.join(ROOT, 'data_sym'))
import numpy as np
from scipy.spatial import cKDTree
from scipy.optimize import minimize
import chain as _chain
_chain.STJ_CHOICE['r'] = [-0.862, -0.5, 0.088]
from squat_sym import setup
from geom import surf
from common import tf
src = open(os.path.join(HERE, 'tri_crossing.py')).read(); ns = dict(np=np, cKDTree=cKDTree, MARGIN=0.0005)
exec(src[src.index('def seg_tri'):src.index('mat = lambda')], ns); crossing = ns['crossing']
C, _, _ = setup(); A0 = C.A0
ROT0 = float(os.environ.get('ROT0', '22.64067272628008')); K0, K1, KS = float(os.environ.get('K0', '25.75')), float(os.environ.get('K1', '40')), float(os.environ.get('KS', '0.25'))
EPS = float(os.environ.get('EPS', '0.02')) / 1000; DMAX = float(os.environ.get('DMAX', '3.0')) / 1000; NEAR = 0.003
S = {n: surf(n, 'r') for n in ('tibia', 'fibula', 'talus')}
def placed(n, M):
    V, N, F = S[n]; W = tf(M, V); T = W[F]; fn = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); fn /= np.linalg.norm(fn, axis=1, keepdims=True) + 1e-30
    return dict(V=W, T=T, fn=fn, tree=cKDTree(T.mean(1)))
def closest(P, tgt):
    _, idx = tgt['tree'].query(P, k=16); best_d = np.full(len(P), np.inf); best_s = np.zeros(len(P)); best_n = np.zeros((len(P), 3))
    for j in range(idx.shape[1]):
        T = tgt['T'][idx[:, j]]; Q = ns_closest(P, T[:, 0], T[:, 1], T[:, 2]); d = np.linalg.norm(Q - P, axis=1)
        m = d < best_d; n = tgt['fn'][idx[:, j]]; best_d[m] = d[m]; best_n[m] = n[m]; best_s[m] = np.sign(((P - Q) * n).sum(1))[m]
    best_s[best_s == 0] = 1; return best_s * best_d, best_n
g2 = open(os.path.join(HERE, 'gap_discontinuity.py')).read(); ns2 = dict(np=np)
exec(g2[g2.index('def closest_tri'):g2.index('def winding')], ns2); ns_closest = ns2['closest_tri']
def constraints(tal_M, d):
    T = A0[0][:3, :3]; Md = tal_M.copy(); Md[:3, 3] += d
    tal = placed('talus', Md); rows = []
    for n, M in (('tibia', A0[0]), ('fibula', A0[1])):
        tg = placed(n, M)
        P = tal['V'][cKDTree(tg['V']).query(tal['V'], distance_upper_bound=NEAR)[0] < NEAR]       # talus points near target
        if len(P): g, nn = closest(P, tg); rows += [(gi, ni, n, 'talus->' + n) for gi, ni in zip(g, nn)]
        Q = tg['V'][cKDTree(tal['V']).query(tg['V'], distance_upper_bound=NEAR)[0] < NEAR]        # target points near talus
        if len(Q): g, nn = closest(Q, tal); rows += [(gi, -ni, n, n + '->talus') for gi, ni in zip(g, nn)]
    return rows, Md
def solve(tal_M, d0):
    d = d0.copy()
    for it in range(5):
        rows, _ = constraints(tal_M, d)
        G = np.array([r[0] for r in rows]); Nn = np.array([r[1] for r in rows]); act = G < EPS + 0.0005
        if it > 0 and not (G < EPS - 1e-6).any(): break
        A = Nn[G < 0.001]; b = G[G < 0.001]
        cons = [dict(type='ineq', fun=lambda x, A=A, b=b, dd=d: b + A @ (x - dd) - EPS, jac=lambda x, A=A: A)] if len(A) else []
        r = minimize(lambda x: x @ x, d, jac=lambda x: 2 * x, constraints=cons, method='SLSQP', options=dict(maxiter=200, ftol=1e-16))
        d = r.x
        if np.linalg.norm(d) > DMAX: return None
    return d
def tibia_local(v): return np.linalg.inv(A0[0])[:3, :3] @ v
out = []; d = np.zeros(3)
for k in np.round(np.arange(K0, K1 + 1e-9, KS), 4):
    rot = ROT0 + k; tal_M = C.rel3(rot, 0.0, 0.0)[0]
    d = solve(tal_M, d)
    if d is None: print('k %.2f: no admissible translation with |d| <= %.1f mm -> stop' % (k, DMAX * 1000)); out.append(dict(k=float(k), admissible=False)); break
    Md = tal_M.copy(); Md[:3, 3] += d; Tt = placed('talus', Md)['T']
    cr = {n: crossing(Tt, placed(n, M)['T'])[0] for n, M in (('tibia', A0[0]), ('fibula', A0[1]))}
    rows, _ = constraints(tal_M, d); mins = {}
    for r in rows: mins[r[2]] = min(mins.get(r[2], 9), r[0])
    dl = tibia_local(d) * 1000
    rec = dict(k=float(k), rot=float(rot), admissible=bool(cr['tibia'] == 0 and cr['fibula'] == 0), d_world_mm=(d * 1000).tolist(), d_tibia_local_mm=dl.tolist(), d_norm_mm=float(np.linalg.norm(d) * 1000),
               crossings=cr, min_gap_mm={n: float(v * 1000) for n, v in mins.items()})
    out.append(rec); print('k %.2f |d| %.3f mm tibia-local [AP %.3f SI %.3f ML %.3f] | crossings tib %d fib %d | min gap tib %.3f fib %.3f' % (k, rec['d_norm_mm'], dl[0], dl[1], dl[2], cr['tibia'], cr['fibula'], rec['min_gap_mm'].get('tibia', 9e3), rec['min_gap_mm'].get('fibula', 9e3)), flush=True)
    if not rec['admissible']: print('crossing remains -> stop'); break
json.dump(dict(schema='claude-ankle-glide/1', variant='B: talus translation only, fibula fixed, fit axis', rot0=ROT0, eps_mm=EPS * 1000, dmax_mm=DMAX * 1000, rows=out,
               note='tibia-local axes as fixed_pose_roi.md (+X anterior, +Y superior, +Z lateral right); signed distance by closest-triangle face normal, verified by whole-mesh crossing'),
          open(os.path.join(ROOT, 'results', os.environ.get('OUT', 'ankle_glide_B.json')), 'w'), indent=1)
