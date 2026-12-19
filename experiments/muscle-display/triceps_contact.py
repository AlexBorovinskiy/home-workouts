"""MUSCLE-04 (#7839862365, Nord #7844953430): all three triceps neighbour pairs - soleus, gastroc_med, gastroc_lat - with an explicit
master order, volume re-preservation, material-point slip and a final check of ALL pairs on the final geometry.
Visual deformation only - not a physical model, no forces (force=none stays). Extends pair_contact.py (bce0250).

Rules (explicit assumptions):
  1. Master order SOL > GM > GL (display choice, not anatomy): SOL is never moved; GM is pushed out of SOL; GL is pushed out of SOL
     and out of the already resolved GM. A slave vertex is moved to the closest point of the master's actual triangulated surface
     (inside test: generalised winding number of the closed master mesh). No clearance is added (no micro-gaps).
  2. Fixed surfaces: legacy page (no rim) - the last `subdivision` converging rings are not tested/moved; MUSCLE-04 rim page (rimRadiiM,
     or MUSCLE04_EMULATE_RIM=1 for method tests) - only the common rim ring and the caps stay fixed, the transition rings are tested and
     moved (QA #7850866996: a fully locked transition keeps crossings). Points whose closest master point is on fixed faces are ignored.
  1b. v4 default (PUSH['mode']='radial'): every correction SHRINKS the slave along its own ring radii (towards the ring centre) just
     until the point leaves the master (bisection on the winding number); rings stay star-shaped, so pushing from two masters cannot
     fold GL (v3 'closest' mode, kept for reproduction, folded GL in the SOL/GM wedge). Mixed faces to the fixed rim are sampled too.
  1c. v5 default (PUSH['mode']='smooth'): v4 radial shrink, but the log-shrink field is shared with neighbouring slots (min of the
     required field and 1.5x its 5x5 ring-grid blur: no crease), and every movable ring's cross-section area (about its centre) is
     restored by a smooth sideways bulge (v5.1: weight 0 on shrunk slots, 1-exp(-d/2.5) with angular slot distance d, blurred along
     rings; factor <= 1.8) before the small global k. Fixed rim/cap untouched.
  1d. v5.2 (SMOOTH['continuous']=True, default): bulge and global weights are continuous functions of the shrink field
     (c = clip(-log-shrink/0.05, 0, 1); W = (1-c)(1-clip(2*blur(c)))), no binary shrunk/contact mask -> no jump when a slot
     starts or stops being shrunk (QA #7859130028, Codex #7858294823).
  1e. v5.3 (SMOOTH['bary']=True, default): the reverse step (master vertex inside the slave) shrinks the slave face's vertices with
     their barycentric weights of the closest point and a barycentric ring centre, so a switch of the closest face across a shared
     edge is continuous (Codex #7859788571, #7860726139).
  2b. Facet samples: edge midpoints and centroids of slave facets inside a master are pushed out by moving that facet's vertices
     (vertex-only tests miss chords across a convex master).
  3. Volume: after the push the free non-junction ring vertices of the slave are scaled radially about their ring centre by one factor so the
     closed-mesh volume equals that of its uncontacted triceps_deform surface at the same key; push/scale is iterated until no slave
     vertex is inside any of its masters.
  4. Material labels: a vertex is (ring, angle index); a surface point is labelled by barycentric interpolation of its triangle's
     labels; a labelled point is evaluated on the current surface by bilinear interpolation of the ring grid. Slip of a slave material
     point = distance on the current master between the master point it touches now and the one it touched at first contact.
  5. Final check, every key: each ordered pair (A vertices inside B mesh) on the final geometry after the last correction, all 6.
     Order control (bottom and a nearby intermediate key): the same pushes in the order GL<-SOL, GM<-SOL, GL<-GM (no re-iteration),
     to show whether a later push reopens an earlier one.
Usage: python3 triceps_contact.py <index.html> <frames.json> <triceps_deform.json> PART.json [key_from key_to]   (private part)
       python3 triceps_contact.py merge <index.html> <frames.json> <triceps_deform.json> OUT.json PART.json...  (slip + summary)"""
import sys, os, json, hashlib
import numpy as np
from scipy.spatial import cKDTree
from pair_contact import load_layer, skin, volume, SIDES, SUB

NAMES = ('soleus', 'gastroc_med', 'gastroc_lat')
MODE = {'transition': False}  # True when the page has the MUSCLE-04 common rim: only the rim ring and cap stay fixed

def last_movable(n):
    """Highest ring index that contact may test/move: legacy = before the converging rings; rim mode = all but the fixed rim ring."""
    return n - 2 if MODE['transition'] else n - SUB

def prepare(layer):
    """Rim mode on a page with rimRadiiM; MUSCLE04_EMULATE_RIM=1 adds the C rim to a legacy (MUSCLE-03) page for method tests only:
    semi-axes = first display-tendon ring of makeSkin (u = 1/32): width (lateral) = scale*(.91+.91*(31/32)**4), depth = .68*scale."""
    if os.environ.get('MUSCLE04_EMULATE_RIM') and 'rimRadiiM' not in layer:
        sc = layer['scale']; layer['rimRadiiM'] = [sc * (.91 + .91 * (31 / 32) ** 4), .68 * sc]; layer['rimEmulated'] = True
    MODE['transition'] = 'rimRadiiM' in layer
    return layer

def labels(S):
    n = S['count']; V = S['V']; ring = np.zeros(len(V)); ang = np.zeros(len(V))
    ring[0], ring[-1] = 0, n; ring[1:-1] = np.repeat(np.arange(1, n), SIDES); ang[1:-1] = np.tile(np.arange(SIDES), n - 1)
    centre = np.zeros_like(V); centre[1:-1] = np.repeat(S['C'][1:n], SIDES, axis=0)
    fr = ring[S['F']]; excl = (fr.max(1) > last_movable(n) + (1 if MODE['transition'] else 0)) | (fr.min(1) < 1)  # fixed rim/junction and caps
    return ring, ang, centre, excl

import ctypes, subprocess
_LIB = None
def _clib():
    """C kernel (winding.c next to this file), compiled once to /tmp; falls back to NumPy if no compiler."""
    global _LIB
    if _LIB is None:
        src = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'winding.c'); so = '/tmp/libwinding_%s.so' % hashlib.sha256(open(src, 'rb').read()).hexdigest()[:12]
        try:
            if not os.path.exists(so): subprocess.run(['gcc', '-O3', '-march=native', '-shared', '-fPIC', '-o', so, src, '-lm'], check=True)
            _LIB = ctypes.CDLL(so); _LIB.winding.restype = None
        except Exception: _LIB = False
    return _LIB

def winding(P, V, F):
    if len(P) == 0: return np.zeros(0)
    lib = _clib()
    if lib:
        P_ = np.ascontiguousarray(P, np.float64); V_ = np.ascontiguousarray(V, np.float64); F_ = np.ascontiguousarray(F, np.int64); out = np.empty(len(P_))
        dp = ctypes.POINTER(ctypes.c_double)
        lib.winding(P_.ctypes.data_as(dp), ctypes.c_long(len(P_)), V_.ctypes.data_as(dp), F_.ctypes.data_as(ctypes.POINTER(ctypes.c_long)), ctypes.c_long(len(F_)), out.ctypes.data_as(dp))
        return np.abs(out)
    out = np.empty(len(P))
    for s in range(0, len(P), 256):
        Q = P[s:s + 256]; a, b, c = (V[F[:, k]][None] - Q[:, None] for k in range(3))
        la, lb, lc = (np.linalg.norm(x, axis=2) for x in (a, b, c))
        det = np.einsum('pfi,pfi->pf', a, np.cross(b, c))
        den = la * lb * lc + np.einsum('pfi,pfi->pf', a, b) * lc + np.einsum('pfi,pfi->pf', b, c) * la + np.einsum('pfi,pfi->pf', c, a) * lb
        out[s:s + 256] = 2 * np.arctan2(det, den).sum(1) / (4 * np.pi)
    return np.abs(out)

KNN = 48
NEAR = 0.008       # m; candidate radius (max raw penetration ~3 mm + vertex spacing)
ON_SURFACE = 1e-6  # m; a vertex placed on the master surface is on it, not inside (numerical, not a clearance)
def closest(P, V, F):
    """Closest point on triangle mesh (Ericson) among the KNN faces with nearest centroids; returns point, face, barycentrics."""
    Q = np.empty((len(P), 3)); fi = np.zeros(len(P), int); bc = np.zeros((len(P), 3))
    if len(P) == 0: return Q, fi, bc
    cen = V[F].mean(1); _, nb = cKDTree(cen).query(P, k=min(KNN, len(F)))
    for s in range(0, len(P), 128):
        idx = nb[s:s + 128]; A, B, C = V[F[idx, 0]], V[F[idx, 1]], V[F[idx, 2]]
        p = P[s:s + 128][:, None]; ab, ac, ap = B - A, C - A, p - A
        d1, d2 = (ab * ap).sum(-1), (ac * ap).sum(-1); bp = p - B; d3, d4 = (ab * bp).sum(-1), (ac * bp).sum(-1)
        cp = p - C; d5, d6 = (ab * cp).sum(-1), (ac * cp).sum(-1)
        va = d3 * d6 - d5 * d4; vb = d5 * d2 - d1 * d6; vc = d1 * d4 - d3 * d2
        den = va + vb + vc; den = np.where(den == 0, 1e-300, den); v = vb / den; w = vc / den
        sel = lambda m, vv, ww: (np.where(m, vv, v), np.where(m, ww, w))
        u_ = lambda x, y: np.clip(x / np.where(y == 0, 1e-300, y), 0, 1)
        m = (vc <= 0) & (d1 >= 0) & (d3 <= 0); v, w = sel(m, u_(d1, d1 - d3), 0 * v)
        m = (vb <= 0) & (d2 >= 0) & (d6 <= 0); v, w = sel(m, 0 * v, u_(d2, d2 - d6))
        m = (va <= 0) & ((d4 - d3) >= 0) & ((d5 - d6) >= 0); t = u_(d4 - d3, (d4 - d3) + (d5 - d6)); v, w = sel(m, 1 - t, t)
        m = (d1 <= 0) & (d2 <= 0); v, w = sel(m, 0 * v, 0 * w)
        m = (d3 >= 0) & (d4 <= d3); v, w = sel(m, 1 + 0 * v, 0 * w)
        m = (d6 >= 0) & (d5 <= d6); v, w = sel(m, 0 * v, 1 + 0 * w)
        X = A + ab * v[..., None] + ac * w[..., None]; d = np.linalg.norm(p - X, axis=2); k = d.argmin(1); r = np.arange(len(k))
        Q[s:s + 128] = X[r, k]; fi[s:s + 128] = idx[r, k]; bc[s:s + 128] = np.c_[1 - v[r, k] - w[r, k], v[r, k], w[r, k]]
    return Q, fi, bc

def material_of(lab, F, fi, bc):
    ring, ang, _, _ = lab; r = (ring[F[fi]] * bc).sum(1); a = ang[F[fi]].astype(float)
    a = np.where(a - a[:, :1] > SIDES / 2, a - SIDES, np.where(a - a[:, :1] < -SIDES / 2, a + SIDES, a)); return r, (a * bc).sum(1) % SIDES

def eval_material(V, n, r, a):
    r = np.clip(r, 1, n - 1 - 1e-9); i = np.floor(r).astype(int); ti = r - i; i2 = np.minimum(i + 1, n - 1)
    j = np.floor(a).astype(int) % SIDES; tj = a - np.floor(a); j2 = (j + 1) % SIDES
    g = lambda ii, jj: V[1 + (ii - 1) * SIDES + jj]
    return ((1 - ti) * (1 - tj))[:, None] * g(i, j) + ((1 - ti) * tj)[:, None] * g(i, j2) + (ti * (1 - tj))[:, None] * g(i2, j) + (ti * tj)[:, None] * g(i2, j2)

def inside(Pv, M, Mlab, cand_r):
    """Indices (into Pv) of points inside master mesh M, excluding those whose closest master point is on master junction/caps."""
    d, _ = cKDTree(M['V']).query(Pv); cand = np.where(d < NEAR)[0]  # inside points lie within NEAR of a master vertex
    if len(cand) == 0: return cand, None
    wn = winding(Pv[cand], M['V'], M['F']); ins = cand[wn > 0.5]
    if len(ins) == 0: return ins, None
    Q, fi, bc = closest(Pv[ins], M['V'], M['F']); keep = ~Mlab[3][fi] & (np.linalg.norm(Pv[ins] - Q, axis=1) > ON_SURFACE)
    return ins[keep], (Q[keep], fi[keep], bc[keep])

def resolve(S, Slab, masters, Vtarget, iters=16):
    V = S['V'].copy(); F = S['F']; n = S['count']; ring, _, centre, _ = Slab
    tested = (ring >= 1) & (ring <= last_movable(n)); tid = np.where(tested)[0]; contact = np.zeros(len(V), bool); depth0 = 0.0; k_tot = 1.0
    for it in range(iters):
        moved = False
        for M, Mlab in masters:
            rmax = float(M['R'].max()) + 0.01; ins, q = inside(V[tid], M, Mlab, rmax)
            if len(ins):
                ids = tid[ins]; dd = np.linalg.norm(V[ids] - q[0], axis=1)
                if it == 0: depth0 = max(depth0, float(dd.max()))
                V[ids] = q[0]; contact[ids] = True; moved = True
            # facet samples: slave edge midpoints / centroids inside the master (chords across a convex master) -> push the facet out
            fr_ = ring[F]; fk = np.where((fr_.min(1) >= 1) & (fr_.max(1) <= last_movable(n)))[0]; T_ = V[F[fk]]
            P_ = np.concatenate([(T_[:, 0] + T_[:, 1]) / 2, (T_[:, 1] + T_[:, 2]) / 2, (T_[:, 2] + T_[:, 0]) / 2, T_.mean(1)]); own = np.tile(fk, 4)
            ins, q = inside(P_, M, Mlab, None)
            if len(ins):
                disp = np.zeros_like(V); mag = np.zeros(len(V))
                for d_, f_ in zip(q[0] - P_[ins], own[ins]):
                    for v_ in F[f_]:
                        nd = np.linalg.norm(d_)
                        if tested[v_] and nd > mag[v_]: mag[v_] = nd; disp[v_] = d_
                if mag.any(): V += disp; contact |= mag > 0; moved = True
            # reverse: master vertices left inside the slave (slave facets spanning a convex master) -> pull those slave facets onto them
            mring = Mlab[0]; mt = np.where((mring >= 1) & (mring <= last_movable(M['count'])))[0]
            Scur = dict(S); Scur['V'] = V; ins, q = inside(M['V'][mt], Scur, Slab, None)
            if len(ins):
                disp = np.zeros_like(V); mag = np.zeros(len(V))
                for p_, f_ in zip(M['V'][mt][ins] - q[0], q[1]):
                    for v_ in F[f_]:
                        if tested[v_] and np.linalg.norm(p_) > mag[v_]: mag[v_] = np.linalg.norm(p_); disp[v_] = p_
                if mag.any(): V += disp; contact |= mag > 0; moved = True
        if not moved: break
        free = (ring >= 1) & (ring <= n - SUB) & ~contact; base = V.copy(); lo, hi = 0.9, 1.4  # junction rings untouched: the shared rim stays common
        for _ in range(60):
            mid = (lo + hi) / 2; X = base.copy(); X[free] = centre[free] + (base[free] - centre[free]) * mid
            (lo, hi) = (mid, hi) if volume(X, F) < Vtarget else (lo, mid)
        k = (lo + hi) / 2; V[free] = centre[free] + (base[free] - centre[free]) * k; k_tot *= k
    return V, contact, depth0, k_tot, it

PUSH = {'mode': 'smooth'}  # 'radial' (v4, default): contact shrinks the slave along its own ring radii (keeps every ring star-shaped,
                           # no fold from projecting onto two masters); 'closest' (v3): move onto the closest master point

def _exit_fraction(P, Cc, M):
    """Smallest t in (0,1] with P + t (Cc - P) outside master M (bisection on the winding number); NaN if the centre is inside M."""
    wc = winding(Cc, M['V'], M['F']); t = np.full(len(P), np.nan); ok = wc <= 0.5
    if not ok.any(): return t
    lo, hi = np.zeros(ok.sum()), np.ones(ok.sum()); p, c = P[ok], Cc[ok]
    for _ in range(30):
        mid = (lo + hi) / 2; w = winding(p + (c - p) * mid[:, None], M['V'], M['F']) > 0.5; lo = np.where(w, mid, lo); hi = np.where(w, hi, mid)
    t[ok] = hi; return t

def resolve_radial(S, Slab, masters, Vtarget, iters=40):
    V = S['V'].copy(); F = S['F']; n = S['count']; ring, _, centre, _ = Slab
    tested = (ring >= 1) & (ring <= last_movable(n)); tid = np.where(tested)[0]; contact = np.zeros(len(V), bool); depth0 = 0.0; k_tot = 1.0
    fr_ = ring[F]; fk = np.where((fr_.min(1) >= 1) & (fr_.max(1) <= n - 1) & (fr_.min(1) <= last_movable(n)))[0]  # incl. mixed faces to the rim
    it = 0
    for it in range(iters):
        moved = False
        for M, Mlab in masters:
            shrink = np.zeros(len(V))  # per-vertex fraction of its radius to remove
            ins, q = inside(V[tid], M, Mlab, None)
            if len(ins):
                ids = tid[ins]
                if it == 0: depth0 = max(depth0, float(np.linalg.norm(V[ids] - q[0], axis=1).max()))
                t = _exit_fraction(V[ids], centre[ids], M); bad = np.isnan(t)
                V[ids[bad]] = q[0][bad]; contact[ids[bad]] = True; moved |= bool(bad.any())  # centre inside master: closest-point fallback
                shrink[ids[~bad]] = np.maximum(shrink[ids[~bad]], t[~bad])
            T_ = V[F[fk]]; P_ = np.concatenate([(T_[:, 0] + T_[:, 1]) / 2, (T_[:, 1] + T_[:, 2]) / 2, (T_[:, 2] + T_[:, 0]) / 2, T_.mean(1)])
            own = np.tile(fk, 4); ins, q = inside(P_, M, Mlab, None)
            if len(ins):
                cf = centre[F[own[ins]]].mean(1); t = _exit_fraction(P_[ins], cf, M); t = np.where(np.isnan(t), 0, t)
                for t_, f_ in zip(t, own[ins]):
                    for v_ in F[f_]:
                        if tested[v_]: shrink[v_] = max(shrink[v_], t_)
            mring = Mlab[0]; mt = np.where((mring >= 1) & (mring <= last_movable(M['count'])))[0]
            Scur = dict(S); Scur['V'] = V; ins, q = inside(M['V'][mt], Scur, Slab, None)
            if len(ins):
                for p_, q_, f_ in zip(M['V'][mt][ins], q[0], q[1]):
                    cf = centre[F[f_]].mean(0); t_ = min(1.0, (np.linalg.norm(q_ - p_) + 1e-9) / max(np.linalg.norm(q_ - cf), 1e-9))
                    for v_ in F[f_]:
                        if tested[v_]: shrink[v_] = max(shrink[v_], t_)
            sv = np.where(shrink > 0)[0]
            if len(sv):
                V[sv] = centre[sv] + (V[sv] - centre[sv]) * (1 - shrink[sv])[:, None]; contact[sv] = True; moved = True
        if not moved: break
        free = (ring >= 1) & (ring <= n - SUB) & ~contact; base = V.copy(); lo, hi = 0.9, 1.6
        for _ in range(60):
            mid = (lo + hi) / 2; X = base.copy(); X[free] = centre[free] + (base[free] - centre[free]) * mid
            (lo, hi) = (mid, hi) if volume(X, F) < Vtarget else (lo, mid)
        k = (lo + hi) / 2; V[free] = centre[free] + (base[free] - centre[free]) * k; k_tot *= k
    return V, contact, depth0, k_tot, it

SMOOTH = {'width': 2, 'ring_area': True, 'gmax': 1.8}

def _blur_ring_grid(u, n, w):
    """Separable box blur of a per-slot field u[(n-1),32] (circular in angle, clamped along rings)."""
    if w <= 0: return u
    out = u.copy()
    acc = sum(np.roll(out, k, axis=1) for k in range(-w, w + 1)) / (2 * w + 1); out = acc
    pad = np.concatenate([np.repeat(out[:1], w, 0), out, np.repeat(out[-1:], w, 0)])
    return sum(pad[w + k: w + k + len(out)] for k in range(-w, w + 1)) / (2 * w + 1)

def resolve_smooth(S, Slab, masters, Vtarget, iters=60):
    """v5: radial shrink (v4) with (a) the shrink field spread over neighbouring slots (log-factor min with its blur, so required
    shrink is kept and neighbours share it: no crease), (b) per-ring cross-section area restored on the unshrunk slots of the same
    ring (sideways bulge instead of a uniform global inflation), (c) global k on free slots for the remaining volume."""
    F = S['F']; n = S['count']; ring, _, centre, _ = Slab; V0 = S['V'].copy(); R0 = V0 - centre
    tested = (ring >= 1) & (ring <= last_movable(n)); tid = np.where(tested)[0]; slot = np.arange(1, 1 + (n - 1) * SIDES)
    lu = np.zeros(len(V0))  # log radial factor per vertex relative to the raw surface
    fr_ = ring[F]; fk = np.where((fr_.min(1) >= 1) & (fr_.max(1) <= n - 1) & (fr_.min(1) <= last_movable(n)))[0]
    contact = np.zeros(len(V0), bool); depth0 = 0.0; k_glob = 1.0; Vcur = lambda: centre + R0 * np.exp(lu)[:, None]
    nj = n - 1; A0 = None; body = (ring >= 1) & (ring <= n - SUB)
    def ring_area(Vx):
        Rr = (Vx[slot] - centre[slot]).reshape(nj, SIDES, 3); return 0.5 * np.linalg.norm(np.cross(Rr, np.roll(Rr, -1, 1)), axis=2).sum(1)
    A0 = ring_area(V0); it = 0
    for it in range(iters):
        V = Vcur(); need = np.zeros(len(V0)); moved = False
        for M, Mlab in masters:
            ins, q = inside(V[tid], M, Mlab, None)
            if len(ins):
                ids = tid[ins]
                if it == 0: depth0 = max(depth0, float(np.linalg.norm(V[ids] - q[0], axis=1).max()))
                t = _exit_fraction(V[ids], centre[ids], M); t = np.where(np.isnan(t), 1 - 1e-3, t)
                need[ids] = np.minimum(need[ids], np.log(np.maximum(1 - t, 1e-3)))
            T_ = V[F[fk]]; P_ = np.concatenate([(T_[:, 0] + T_[:, 1]) / 2, (T_[:, 1] + T_[:, 2]) / 2, (T_[:, 2] + T_[:, 0]) / 2, T_.mean(1)])
            own = np.tile(fk, 4); ins, q = inside(P_, M, Mlab, None)
            if len(ins):
                cf = centre[F[own[ins]]].mean(1); t = _exit_fraction(P_[ins], cf, M); t = np.where(np.isnan(t), 0, t)
                for t_, f_ in zip(t, own[ins]):
                    for v_ in F[f_]:
                        if tested[v_]: need[v_] = min(need[v_], np.log(max(1 - t_, 1e-3)))
            mring = Mlab[0]; mt = np.where((mring >= 1) & (mring <= last_movable(M['count'])))[0]
            Scur = dict(S); Scur['V'] = V; ins, q = inside(M['V'][mt], Scur, Slab, None)
            if len(ins):
                for p_, q_, f_, bc_ in zip(M['V'][mt][ins], q[0], q[1], q[2]):
                    if SMOOTH.get('bary', True):  # v5.3: barycentric weights + barycentric centre -> continuous when the closest face switches
                        cf = (centre[F[f_]] * bc_[:, None]).sum(0); t_ = min(1 - 1e-3, (np.linalg.norm(q_ - p_) + 1e-9) / max(np.linalg.norm(q_ - cf), 1e-9))
                        wsum = max(float(bc_.max()), 1e-12)
                        for v_, b_ in zip(F[f_], bc_):
                            if tested[v_] and b_ > 0: need[v_] = min(need[v_], np.log(1 - t_ * min(1.0, b_ / wsum)))
                    else:
                        cf = centre[F[f_]].mean(0); t_ = min(1 - 1e-3, (np.linalg.norm(q_ - p_) + 1e-9) / max(np.linalg.norm(q_ - cf), 1e-9))
                        for v_ in F[f_]:
                            if tested[v_]: need[v_] = min(need[v_], np.log(1 - t_))
        if (need < 0).any():
            moved = True; d = np.zeros(len(V0)); d[tested] = need[tested]
            g = d[slot].reshape(nj, SIDES); gb = _blur_ring_grid(np.minimum(g, 0), nj, SMOOTH['width'])
            spread = np.minimum(g, 1.5 * gb)  # keep the required shrink, share a part with neighbours
            add = np.zeros(len(V0)); add[slot] = spread.ravel(); add[~tested] = 0
            lu = lu + add; contact |= add < 0
        if not moved: break
        if SMOOTH['ring_area']:  # restore each movable ring's area by a SMOOTH sideways bulge: weight 0 on shrunk slots, rising with
            # angular distance from them (1 - exp(-d/w)), blurred along rings, so no step between shrunk and bulged slots (v5.1)
            V = Vcur(); A = ring_area(V); top = last_movable(n) if SMOOTH.get('transition_area', True) else n - SUB
            if SMOOTH.get('continuous', True):  # v5.2: weight continuous in the shrink field (no mask bit), see QA #7859130028
                c = np.clip(-lu[slot] / SMOOTH.get('s0', 0.05), 0, 1).reshape(nj, SIDES)
                cb = _blur_ring_grid(_blur_ring_grid(c, nj, 2), nj, 2); W = (1 - c) * (1 - np.clip(cb * SMOOTH.get('reach', 2.0), 0, 1))
            else:
                shr = (lu[slot] < 0).reshape(nj, SIDES); W = np.zeros((nj, SIDES)); idx = np.arange(SIDES)
                for i in range(nj):
                    c_ = np.where(shr[i])[0]
                    if len(c_) == 0: W[i] = 1.0; continue
                    dd = np.abs(idx[:, None] - c_[None]); dd = np.minimum(dd, SIDES - dd).min(1); W[i] = np.where(shr[i], 0, 1 - np.exp(-dd / SMOOTH.get('bulge_w', 2.5)))
                W = _blur_ring_grid(W, nj, 1) * (~shr)
            for i in range(1, top + 1):
                row = slot[(i - 1) * SIDES: i * SIDES]; w = W[i - 1]
                if w.sum() < (1e-9 if SMOOTH.get('continuous', True) else 1.0) or A[i - 1] >= A0[i - 1]: continue
                lo, hi = 0.0, np.log(SMOOTH['gmax']) / max(w.max(), 1e-9); base = lu[row].copy()
                for _ in range(40):
                    mid = (lo + hi) / 2; lu[row] = base + mid * w
                    (lo, hi) = (mid, hi) if ring_area(Vcur())[i - 1] < A0[i - 1] else (lo, mid)
                lu[row] = base + (lo + hi) / 2 * w
        if SMOOTH.get('continuous', True):
            wg = np.zeros(len(V0)); wg[body] = 1 - np.clip(-lu[body] / SMOOTH.get('s0', 0.05), 0, 1)
        else:
            wg = (body & ~contact).astype(float)
        lo, hi = 0.8, 1.6; base = lu.copy()
        for _ in range(60):
            mid = (lo + hi) / 2; lu = base + np.log(mid) * wg
            (lo, hi) = (mid, hi) if volume(Vcur(), F) < Vtarget else (lo, mid)
        k = (lo + hi) / 2; lu = base + np.log(k) * wg; k_glob *= k
    V = Vcur(); return V, contact, depth0, k_glob, it

def check_all(Sk, labs):
    """All ordered pairs on final geometry: count and max depth (distance to master surface) of A vertices inside B, junction excluded."""
    res = {}
    for a in NAMES:
        ring = labs[a][0]; n = Sk[a]['count']; tid = np.where((ring >= 1) & (ring <= last_movable(n)))[0]
        for b in NAMES:
            if a == b: continue
            ins, q = inside(Sk[a]['V'][tid], Sk[b], labs[b], float(Sk[b]['R'].max()) + 0.01)
            d = float(np.linalg.norm(Sk[a]['V'][tid][ins] - q[0], axis=1).max()) * 1000 if len(ins) else 0.0
            res[f'{a}_in_{b}'] = (int(len(ins)), d)
    return res

def build(layer, f, d):
    Mtib = np.reshape(f['bones_right']['tibia'], (4, 4), order='F')
    return {k: skin(layer, k, d['bellies'][k]['points'], d['bellies'][k]['radii'], Mtib) for k in NAMES}

def run_key(layer, f, d, order_control=False):
    Sk = build(layer, f, d); labs = {k: labels(Sk[k]) for k in NAMES}; Vt = {k: volume(Sk[k]['V'], Sk[k]['F']) for k in NAMES}
    raw = check_all(Sk, labs)
    out = dict(raw=raw)
    gm = dict(Sk['gastroc_med']); V, cg, dg, kg, ig = {'radial': resolve_radial, 'closest': resolve, 'smooth': resolve_smooth}[PUSH['mode']](gm, labs['gastroc_med'], [(Sk['soleus'], labs['soleus'])], Vt['gastroc_med']); gm['V'] = V
    gl = dict(Sk['gastroc_lat']); W, cl, dl, kl, il = {'radial': resolve_radial, 'closest': resolve, 'smooth': resolve_smooth}[PUSH['mode']](gl, labs['gastroc_lat'], [(Sk['soleus'], labs['soleus']), (gm, labs['gastroc_med'])], Vt['gastroc_lat']); gl['V'] = W
    fin = {'soleus': Sk['soleus'], 'gastroc_med': gm, 'gastroc_lat': gl}
    out.update(final=check_all(fin, labs), V=dict(gastroc_med=volume(V, gm['F']) / Vt['gastroc_med'] - 1, gastroc_lat=volume(W, gl['F']) / Vt['gastroc_lat'] - 1),
               k=dict(gastroc_med=kg, gastroc_lat=kl), depth0=dict(gastroc_med=dg * 1000, gastroc_lat=dl * 1000), iters=max(ig, il),
               contact=dict(gastroc_med=np.where(cg)[0], gastroc_lat=np.where(cl)[0]), fin=fin, labs=labs)
    if order_control:
        a = dict(Sk['gastroc_lat']); a['V'] = resolve(a, labs['gastroc_lat'], [(Sk['soleus'], labs['soleus'])], Vt['gastroc_lat'])[0]
        b = dict(Sk['gastroc_med']); b['V'] = resolve(b, labs['gastroc_med'], [(Sk['soleus'], labs['soleus'])], Vt['gastroc_med'])[0]
        a['V'] = resolve(a, labs['gastroc_lat'], [(b, labs['gastroc_med'])], Vt['gastroc_lat'], iters=1)[0]
        out['order_control'] = check_all({'soleus': Sk['soleus'], 'gastroc_med': b, 'gastroc_lat': a}, labs)
    return out

def slip_pass(layer, frames, D, rows):
    """Sequential material-point slip (rule 4) from the resolved vertices of all keys, in key order."""
    first = {'gastroc_med': {}, 'gastroc_lat': {}}; out = []
    for r in rows:
        ki = r['key']; Sk = build(layer, frames[ki], D[ki]); labs = {k: labels(Sk[k]) for k in NAMES}
        fin = {'soleus': Sk['soleus'], 'gastroc_med': dict(Sk['gastroc_med'], V=np.array(r['gastroc_med_vertices'])),
               'gastroc_lat': dict(Sk['gastroc_lat'], V=np.array(r['gastroc_lat_vertices']))}
        slip = {}
        for sl, masters in (('gastroc_med', ['soleus']), ('gastroc_lat', ['soleus', 'gastroc_med'])):
            vals = []
            for vid in r['contact'][sl]:
                p = fin[sl]['V'][vid][None]; best = None
                for m in masters:
                    Q, fi, bc = closest(p, fin[m]['V'], fin[m]['F']); dd = float(np.linalg.norm(Q[0] - p[0]))
                    if best is None or dd < best[0]: best = (dd, m, fi, bc)
                _, m, fi, bc = best; mr, ma = material_of(labs[m], fin[m]['F'], fi, bc)
                r0, a0 = first[sl].setdefault((int(vid), m), (mr[0], ma[0]))
                x = eval_material(fin[m]['V'], fin[m]['count'], np.r_[mr[0], r0], np.r_[ma[0], a0])
                vals.append((m, int(vid), float(np.linalg.norm(x[0] - x[1])) * 1000))
            slip[sl] = vals
        out.append(dict(key=ki, slip=slip, centroid={s: (fin[s]['V'][r['contact'][s]].mean(0).tolist() if len(r['contact'][s]) else None) for s in ('gastroc_med', 'gastroc_lat')}))
    return out

def main(index_html, frames_path, deform_path, out, k0=None, k1=None):
    layer = prepare(load_layer(index_html)); frames = json.load(open(frames_path))['frames']; D = json.load(open(deform_path))['rows']
    k0 = int(k0) if k0 is not None else 0; k1 = int(k1) if k1 is not None else len(D)
    rows, per = [], []
    for ki in range(k0, k1):
        r = run_key(layer, frames[ki], D[ki], order_control=ki in (154, 120))
        fin = r['fin']
        per.append(dict(key=ki, raw=r['raw'], final=r['final'], V=r['V'], k=r['k'], depth0=r['depth0'], iters=r['iters'],
                        contact={s: len(v) for s, v in r['contact'].items()}, order_control=r.get('order_control')))
        rows.append(dict(key=ki, t=D[ki]['t'], gastroc_med_vertices=fin['gastroc_med']['V'].tolist(), gastroc_lat_vertices=fin['gastroc_lat']['V'].tolist(),
                         contact={s: v.tolist() for s, v in r['contact'].items()}))
        print(ki, r['final'], r['iters'], file=sys.stderr, flush=True)
    json.dump(dict(rows=rows, per_key=per), open(out, 'w'), separators=(',', ':'))

def merge(index_html, frames_path, deform_path, out, *parts):
    layer = prepare(load_layer(index_html)); frames = json.load(open(frames_path))['frames']; D = json.load(open(deform_path))['rows']
    rows, per = [], []
    for p in parts: d = json.load(open(p)); rows += d['rows']; per += d['per_key']
    rows.sort(key=lambda r: r['key']); per.sort(key=lambda r: r['key']); assert [r['key'] for r in rows] == list(range(len(D)))
    sl = slip_pass(layer, frames, D, rows)
    pairs = list(per[0]['final'].keys()); summ = dict(keys=len(rows), order=list(NAMES))
    summ['raw_max'] = {k: [max(p['raw'][k][0] for p in per), max(p['raw'][k][1] for p in per)] for k in pairs}
    summ['final_max'] = {k: [max(p['final'][k][0] for p in per), max(p['final'][k][1] for p in per)] for k in pairs}
    summ['final_keys_with_any'] = sum(any(p['final'][k][0] for k in pairs) for p in per)
    summ['order_control'] = {p['key']: dict(iterated=p['final'], alternative=p['order_control']) for p in per if p['order_control']}
    for s in ('gastroc_med', 'gastroc_lat'):
        mx = {}
        for x in sl:
            for m, vid, v in x['slip'][s]: mx[(m, vid)] = max(mx.get((m, vid), 0.0), v)
        byM = {}
        for (m, vid), v in mx.items(): byM.setdefault(m, []).append(v)
        cents = [np.array(x['centroid'][s]) for x in sl if x['centroid'][s] is not None]
        summ[s] = dict(V_rel=[min(p['V'][s] for p in per), max(p['V'][s] for p in per)], k=[min(p['k'][s] for p in per), max(p['k'][s] for p in per)],
                       depth_before_mm=max(p['depth0'][s] for p in per), contact_vertices=[min(p['contact'][s] for p in per), max(p['contact'][s] for p in per)],
                       slip_mm={m: dict(n=len(v), max=float(max(v)), p95=float(np.percentile(v, 95)), median=float(np.median(v))) for m, v in byM.items()},
                       centroid_migration_mm_NOT_slip=float(max(np.linalg.norm(c - cents[0]) for c in cents) * 1000) if cents else 0.0,
                       contact_at_last_key=per[-1]['contact'][s])
    summ['max_iters'] = max(p['iters'] for p in per)
    Vs = {s: [np.array(r[s + '_vertices']) for r in rows] for s in ('gastroc_med', 'gastroc_lat')}
    summ['max_vertex_step_mm'] = {s: float(max(np.linalg.norm(b - a, axis=1).max() for a, b in zip(v, v[1:])) * 1000) for s, v in Vs.items()}
    raw0 = build(layer, frames[-1], D[-1]); summ['return_equals_uncontacted'] = {s: float(np.abs(Vs[s][-1] - raw0[s]['V']).max()) for s in Vs}
    h = lambda path: hashlib.sha256(open(path, 'rb').read()).hexdigest()
    f32 = lambda a: hashlib.sha256(np.asarray(a, '<f4').tobytes()).hexdigest()
    topo = {s: dict(vertices=len(raw0[s]['V']), faces=len(raw0[s]['F']), faces_int32_sha256=hashlib.sha256(raw0[s]['F'].astype('<i4').tobytes()).hexdigest(),
                    ring_layout='vertex 0 = proximal apex, 1+(i-1)*32+j = ring i (1..count-1), angle j (0..31), last = distal cap centre',
                    rings=raw0[s]['count'] - 1) for s in ('gastroc_med', 'gastroc_lat')}
    out_rows = []
    for r in rows:
        src = build(layer, frames[r['key']], D[r['key']])
        out_rows.append(dict(key=r['key'], t=r['t'], **{s + '_vertices': r[s + '_vertices'] for s in ('gastroc_med', 'gastroc_lat')},
                             corrected={s: r['contact'][s] for s in ('gastroc_med', 'gastroc_lat')},
                             source_float32_sha256={s: f32(src[s]['V']) for s in ('gastroc_med', 'gastroc_lat')}))
    tm = json.load(open(frames_path)).get('timing', {}); td = tm.get('T_DOWN')
    hold = [dict(key=i, t=f['t'], until=td + tm['T_HOLD']) for i, f in enumerate(frames) if td is not None and abs(f['t'] - td) < 1e-12]
    times = [f['t'] for f in frames]
    contract = dict(units='m', frame='world', axes={'+X': 'anterior', '+Y': 'up', '+Z': 'right'}, side='R', key_count=len(rows), key_times_s=[times[0], times[-1]],
                    hold=hold, junction='rimRadiiM (MUSCLE-04 withJunction)' if 'rimRadiiM' in layer else 'none (MUSCLE-03 skin)',
                    topology=topo, corrected_meaning='vertex ids moved by contact (push, reverse pull); other non-junction ring vertices scaled radially by one k; junction rings, apex and cap unchanged',
                    inputs=dict(page_sha256=h(index_html), frames_sha256=h(frames_path), deform_sha256=h(deform_path)))
    b = json.dumps(dict(schema='muscle-04/triceps-contact-display-v2', order=list(NAMES), contract=contract,
                        assumptions=__doc__.split('Rules (explicit assumptions):')[1].split('Usage:')[0].strip(), rows=out_rows),
                   separators=(',', ':')).encode()
    open(out, 'wb').write(b); summ['private_sha256'] = hashlib.sha256(b).hexdigest()
    return summ

if __name__ == '__main__':
    if sys.argv[1] == 'merge': print(json.dumps(merge(*sys.argv[2:]), indent=1, default=lambda o: o.tolist() if hasattr(o, 'tolist') else str(o)))
    else: main(*sys.argv[1:])
