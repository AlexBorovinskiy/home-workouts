"""ANATOMY-ANKLE-01D (7592242121): is the abrupt mortise gap drop at the stage-1 boundary a proxy discontinuity?
The solver gap (fast.Faster, Chain3.gaps3) is a nearest-VERTEX distance whose sign is the nearest vertex's normal, evaluated
on a FIXED sample set (Faster subsets chosen once at init). Directions: g1 talus samples -> tibia, g2 tibia samples -> talus,
g3 talus samples -> fibula, g4 fibula samples -> talus (fibula in the moved frame when FIB_EXC is set).
Talus relative to the tibia depends on the talocrural scalar only (rel3: Rn @ A0[2]); the bracket [k_A, k_B] is swept in
0.025 deg steps of rot with the same fixed samples. Per step and direction: proxy min, winning sample id, unsigned distance,
sign, nearest target vertex id and its normal. For the 30 lowest proxy samples of each direction, the exact unsigned
point-to-triangle distance to the full target mesh (certified pruning, ENGINEER 7599259788) and an inside test by generalized winding number (closed mesh) give an
exact signed distance; reported alongside. Env as the source squat. Run: KA=25.75 KB=26 ROT0=... OUT=... python3 analysis/gap_discontinuity.py"""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); ROOT = os.path.join(HERE, '..')
os.environ.setdefault('ANKLE_DATA', os.path.join(ROOT, 'data_sym'))
import chain as _chain
_chain.STJ_CHOICE['r'] = [-0.862, -0.5, 0.088]
from squat_sym import *
from geom import surf
C, _, _ = setup(); J = C.J
ROT0 = float(os.environ['ROT0']); KA, KB = float(os.environ['KA']), float(os.environ['KB'])
tibS, fibS, talS = surf('tibia', 'r'), surf('fibula', 'r'), surf('talus', 'r')
def closest_tri(P, A, B, Cc):   # vectorised Ericson closest point on triangles (A,B,Cc: m x 3) to points P (m x 3)
    ab, ac, ap = B - A, Cc - A, P - A
    d1, d2 = (ab * ap).sum(1), (ac * ap).sum(1); bp = P - B; d3, d4 = (ab * bp).sum(1), (ac * bp).sum(1); cp = P - Cc; d5, d6 = (ab * cp).sum(1), (ac * cp).sum(1)
    va = d3 * d6 - d5 * d4; vb = d5 * d2 - d1 * d6; vc = d1 * d4 - d3 * d2
    den = va + vb + vc; den = np.where(np.abs(den) < 1e-30, 1e-30, den); v = vb / den; w = vc / den
    Q = A + ab * v[:, None] + ac * w[:, None]
    def sel(mask, val):
        nonlocal Q; Q = np.where(mask[:, None], val, Q)
    sel((vb <= 0) & (d2 - d6 >= 0) & (d5 - d6 <= 0) & False, Q)
    m = (va <= 0) & ((d4 - d3) >= 0) & ((d5 - d6) >= 0); t = (d4 - d3) / np.where((d4 - d3) + (d5 - d6) == 0, 1, (d4 - d3) + (d5 - d6)); sel(m, B + (Cc - B) * t[:, None])
    m = (vb <= 0) & (d2 >= 0) & (d6 <= 0); t = d2 / np.where(d2 - d6 == 0, 1, d2 - d6); sel(m, A + ac * t[:, None])
    m = (vc <= 0) & (d1 >= 0) & (d3 <= 0); t = d1 / np.where(d1 - d3 == 0, 1, d1 - d3); sel(m, A + ab * t[:, None])
    sel((d6 >= 0) & (d5 <= d6), Cc); sel((d3 >= 0) & (d4 <= d3), B); sel((d1 <= 0) & (d2 <= 0), A)
    return Q
def winding(p, T):   # generalized winding number of point p w.r.t. triangles T (n x 3 x 3)
    a, b, c = T[:, 0] - p, T[:, 1] - p, T[:, 2] - p; la, lb, lc = (np.linalg.norm(x, axis=1) for x in (a, b, c))
    num = np.einsum('ij,ij->i', a, np.cross(b, c)); den = la * lb * lc + (a * b).sum(1) * lc + (b * c).sum(1) * la + (c * a).sum(1) * lb
    return float(np.arctan2(num, den).sum() / (2 * np.pi))
def exact_signed(P, Sm, M):   # points P (world), target surf Sm placed by M
    # certified pruning (ENGINEER 7599259788): U = distance to the triangle of the nearest centroid (an upper bound); every
    # triangle with ||p - c|| - r <= U is evaluated, r = max enclosing radius of the mesh's triangles (<= 0.96 mm here)
    V, N, F = Sm; T = tf(M, V)[F]; cen = T.mean(1); rmax = float(np.linalg.norm(T - cen[:, None], axis=2).max()); from scipy.spatial import cKDTree; tr = cKDTree(cen); out = []
    for p in P:
        j = tr.query(p)[1]; U = float(np.linalg.norm(closest_tri(p[None], T[j:j + 1, 0], T[j:j + 1, 1], T[j:j + 1, 2])[0] - p))
        idx = np.array(tr.query_ball_point(p, U + rmax))
        Q = closest_tri(np.repeat(p[None], len(idx), 0), T[idx, 0], T[idx, 1], T[idx, 2]); d = np.linalg.norm(Q - p, axis=1)
        inside = winding(p, T) > 0.5; out.append((-1 if inside else 1) * float(d.min()))
    return np.array(out)
def detail(name, pts, tree, P, Nn, ids):
    d, i = tree.query(pts); sd = np.einsum('ij,ij->i', pts - P[i], Nn[i]); g = np.where(sd < 0, -d, d); j = int(np.argmin(g))
    return g, dict(proxy_min_mm=float(g[j] * 1e3), sample_id=int(ids[j]), unsigned_mm=float(d[j] * 1e3), sign=int(np.sign(sd[j]) or 1), target_vertex=int(i[j]), target_normal=P is None or Nn[i[j]].tolist())
fibexc = bool(os.environ.get('FIB_EXC_MM'))
talV, talN = J.talV, J.talN; Vn_ids = np.where(np.isin(np.arange(len(talV)), np.arange(len(talV))))[0]
# map Faster subsets to ids in their parent arrays
talVn_ids = np.array([int(np.where((talV == v).all(1))[0][0]) for v in J.talVn]) if len(J.talVn) < 20000 else None
rows = []
for k in np.round(np.arange(KA, KB + 1e-9, 0.025), 6):
    rot = ROT0 + k; tal = C.rel3(rot, 0.0, 0.0)[0]; Mf_rel = C.fib_ref(rot) @ np.linalg.inv(C.A0[1])
    Mt_fib = np.linalg.inv(Mf_rel) @ tal if fibexc else tal   # talus in the moved-fibula frame (as gaps3)
    tw = tf(tal, J.talVn); twf = tf(Mt_fib, J.talVn); inv_t, inv_f = np.linalg.inv(tal), np.linalg.inv(Mt_fib)
    g1, d1 = detail('g1', tw, J.tT, J.tw, J.tn, talVn_ids); g3, d3 = detail('g3', twf, J.fT, J.fw, J.fn, talVn_ids)
    g2, d2 = detail('g2', tf(inv_t, J.tw2), J.talT, J.talV, J.talN, np.arange(len(J.tw2))); g4, d4 = detail('g4', tf(inv_f, J.fw2), J.talT, J.talV, J.talN, np.arange(len(J.fw2)))
    ex = {}
    for nm, g, pts, Sm, M in (('g1', g1, tw, tibS, C.A0[0]), ('g3', g3, twf, fibS, C.A0[1]), ('g2', g2, J.tw2, talS, tal), ('g4', g4, J.fw2, talS, Mt_fib)):
        o = np.argsort(g)[:30]; e = exact_signed(pts[o], Sm, M); ex[nm] = dict(exact_min_mm=float(e.min() * 1e3), at_sample=int(o[int(np.argmin(e))]), proxy_of_that_sample_mm=float(g[o[int(np.argmin(e))]] * 1e3))
    row = dict(k=float(k), rot=float(rot), tibia_proxy_mm=min(d1['proxy_min_mm'], d2['proxy_min_mm']), fibula_proxy_mm=min(d3['proxy_min_mm'], d4['proxy_min_mm']),
               tibia_exact_mm=min(ex['g1']['exact_min_mm'], ex['g2']['exact_min_mm']), fibula_exact_mm=min(ex['g3']['exact_min_mm'], ex['g4']['exact_min_mm']),
               directions=dict(g1=d1, g2=d2, g3=d3, g4=d4), exact=ex)
    rows.append(row); print('k %.3f | tibia proxy %.3f exact %.3f | fibula proxy %.3f exact %.3f | g1 %s g2 %s g3 %s g4 %s' % (k, row['tibia_proxy_mm'], row['tibia_exact_mm'], row['fibula_proxy_mm'], row['fibula_exact_mm'],
          *[(d['sample_id'], round(d['unsigned_mm'], 3), d['sign']) for d in (d1, d2, d3, d4)]), flush=True)
json.dump(dict(schema='claude-gap-discontinuity/1', rot0=ROT0, bracket=[KA, KB], fib_exc=os.environ.get('FIB_EXC_MM'),
               note='proxy = nearest-vertex distance with nearest-vertex-normal sign on the fixed Faster sample sets; exact = point-to-triangle distance (certified pruning: all triangles with |p-c|-r <= U) with generalized-winding inside test, for the 30 lowest proxy samples per direction; directions g1 talus->tibia, g2 tibia->talus, g3 talus->fibula, g4 fibula->talus',
               rows=rows), open(os.path.join(ROOT, 'results', os.environ['OUT']), 'w'), indent=1, default=lambda o: o.tolist() if hasattr(o, 'tolist') else str(o))
