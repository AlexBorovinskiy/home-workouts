"""MUSCLE-04 (#7839862365): soleus <-> gastroc_med pair on the c06-R309 cycle - one-sided contact (no interpenetration), volume
re-preservation and MATERIAL-point sliding. Visual deformation only - not a physical model, no forces (force=none stays).

Input: the display profiles (private index.html of a MUSCLE-03/04 build), the pinned motion frames (tibia matrices for the display
frame axes) and the private output of triceps_deform.py (per-key belly control points/radii, world m).
Surfaces: a NumPy port of the build's makeSkin (same Hermite sampling, end rounding, bow, parallel transport, 32 sides), evaluated with
the per-key radii (dynamic radii, see QA #7843061933), not radii cached at construction.

Rules (explicit assumptions):
  1. One-sided: soleus is the master surface and is not moved; penetrating gastroc_med vertices are moved onto the soleus surface
     along the soleus section's radial direction (tube-local elliptic coordinate rho = 1). No clearance is added (no micro-gaps).
  2. The designed common junction is excluded: the last `subdivision` rings of both bellies (they converge to the shared Achilles
     join by construction) are neither tested nor moved.
  3. Volume re-preservation: after the push, the free (non-contact) gastroc_med ring vertices are scaled radially about their ring
     centre by one factor k (cumulative over iterations) so that the closed-mesh volume equals the mesh volume of the uncontacted triceps_deform surface at the
     same key; push/scale is iterated until no tested vertex penetrates.
  4. Material points: a gastroc_med vertex is identified by its (ring, angle) indices - rings keep their arc fraction along the belly
     (triceps_deform rule 1b), so the index pair is a material label of the display surface. The touched soleus point is labelled by
     its material coordinates (arc fraction of the soleus centreline, elliptic angle). Slip of a gastroc material point = distance,
     in the current soleus configuration, between the soleus material point it touches now and the one it touched at its first
     contact key. Migration of the contact-zone centroid is reported separately and is NOT slip.
Usage: python3 pair_contact.py <index.html> <frames.json> <triceps_deform.json> [OUT.json]"""
import sys, json, hashlib
import numpy as np

SIDES, SUB = 32, 9
ANG = 2 * np.pi * np.arange(SIDES) / SIDES

def load_layer(index_html):
    s = open(index_html).read(); j = s.rfind('{"schema":"muscle-0', 0, s.find('"profiles"'))
    return json.JSONDecoder().raw_decode(s, j)[0]

def _cubic(a, b, c, d, u, scalar):
    if scalar:
        sl = lambda x, y: np.where(x * y <= 0, 0.0, 2 * x * y / np.where(x + y == 0, 1, x + y))
    else:
        sl = lambda x, y: (x + y) / 2
    return b + (c - b) * u * u * (3 - 2 * u) + u * (1 - u) * ((1 - u) * sl(b - a, c - b) - u * sl(c - b, d - c))

def _rot(a, b):
    v = np.cross(a, b); c = float(np.dot(a, b)); s2 = float(v @ v)
    if s2 < 1e-30: return np.eye(3)
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + K + K @ K * ((1 - c) / s2)

def skin(layer, kid, ctrl, radii, Mtib):
    """Port of makeSkin(...).update for a belly: returns dict(centers, tangents, width, binorm, radius, verts, faces, count)."""
    n = len(ctrl); count = (n - 1) * SUB; ctrl = np.asarray(ctrl, float); rad = np.asarray(radii, float)
    converges = kid in layer['shared']['achilles']['members']; is_head = kid in ('gastroc_med', 'gastroc_lat')
    cl = lambda k: max(0, min(k, n - 1))
    def sample(i, arr, scalar):
        s = i / SUB; k = int(np.floor(s)); return _cubic(arr[cl(k - 1)], arr[k], arr[cl(k + 1)], arr[cl(k + 2)], s - k, scalar)
    R = np.zeros((count + 1, 2))
    for i in range(1, count):
        r = sample(i, rad, True).astype(float)
        if i < SUB or i > count - SUB:
            edge = min(i, count - i) / SUB; merge = i > count - SUB and converges; nxt = rad[1] if i < SUB else rad[-2]
            r = nxt * (edge if merge else np.sqrt(1 - (1 - edge) ** 2))
        R[i] = r
    td = lambda v: (Mtib[:3, :3] @ np.asarray(v)) / np.linalg.norm(Mtib[:3, :3] @ np.asarray(v))
    up, post, lat = td(layer['upLocal']), td(layer['posteriorLocal']), td(layer['lateralLocal'])
    rise = float((ctrl[0] - ctrl[1]) @ up); bow = max(0.0, rise - 2 * layer['scale']) * .32 if is_head else 0.0
    C = np.zeros((count + 1, 3))
    for i in range(count + 1):
        if converges and i > count - SUB: C[i] = ctrl[-2] + (ctrl[-1] - ctrl[-2]) * (1 - (count - i) / SUB)
        else: C[i] = sample(i, ctrl, False)
        if bow and i < SUB: u = i / SUB; C[i] = C[i] + post * bow * 6.75 * u * (1 - u) ** 2
    Tn = np.array([C[min(count, i + 1)] - C[max(0, i - 1)] for i in range(count + 1)]); Tn /= np.linalg.norm(Tn, axis=1)[:, None]
    mid = int(np.floor(count * .45)); Wd = np.zeros_like(C)
    w = lat - Tn[mid] * (Tn[mid] @ lat); Wd[mid] = w / np.linalg.norm(w)
    for step in (-1, 1):
        i = mid + step
        while 0 < i < count:
            Wd[i] = _rot(Tn[i - step], Tn[i]) @ Wd[i - step]; i += step
    B = np.cross(Tn, Wd)
    V = np.zeros((1 + (count - 1) * SIDES + 1, 3)); V[0] = C[0]; V[-1] = C[count]
    for i in range(1, count):
        V[1 + (i - 1) * SIDES: 1 + i * SIDES] = C[i] + np.outer(np.cos(ANG), Wd[i] * R[i][1]) + np.outer(np.sin(ANG), B[i] * R[i][0])
    tip = len(V) - 1; at = lambda i, j: 1 + (i - 1) * SIDES + (j % SIDES); F = []
    for i in range(1, count):
        for j in range(SIDES):
            a, b = at(i, j), at(i, j + 1)
            if i == 1: F.append((0, b, a))
            if i == count - 1: F.append((a, b, tip))
            else: c, d = at(i + 1, j), at(i + 1, j + 1); F += [(a, b, c), (c, b, d)]
    if converges and 'rimRadiiM' in layer:  # MUSCLE-04 finite common rim (geometry.js withJunction @6d17c9a/fabc8abd)
        width, depth = layer['rimRadiiM']; coords = cap_points(kid); lat_w, post_d = lat * width, post * depth
        rim = ctrl[-1] + np.outer(coords[:, 0], lat_w) + np.outer(coords[:, 1], post_d); centre = rim.mean(0)
        V[-1] = centre; C[count] = centre; start, cap = count - SUB, count - 1; base = V[1 + (start - 1) * SIDES: 1 + start * SIDES].copy()
        for i in range(cap, start, -1):
            u = (i - start) / (cap - start); C[i] = C[start] + (centre - C[start]) * u
            V[1 + (i - 1) * SIDES: 1 + i * SIDES] = rim if i == cap else base + (rim - base) * u
    return dict(C=C, T=Tn, W=Wd, B=B, R=R, V=V, F=np.array(F), count=count)

def cap_points(kid):
    """Port of capPoints (MUSCLE-04 geometry.js): common elliptical cap in (lateral, posterior) order."""
    ring = []
    def arc(a, b):
        for j in range(a, b):
            cl = lambda x: 0.0 if abs(x) < 1e-12 else x; ring.append((cl(np.cos(j * np.pi / 16)), cl(np.sin(j * np.pi / 16))))
    def edge(z, x, dz, dx, n):
        for j in range(n): ring.append((z + dz * j / n, x + dx * j / n))
    if kid == 'gastroc_med': arc(8, 16); edge(-1, 0, 1, 0, 12); edge(0, 0, 0, 1, 12)
    if kid == 'gastroc_lat': arc(0, 8); edge(0, 1, 0, -1, 12); edge(0, 0, 1, 0, 12)
    if kid == 'soleus': arc(16, 32); edge(1, 0, -2, 0, 16)
    off = dict(gastroc_med=25, gastroc_lat=3, soleus=16)[kid]; return np.array(ring[off:] + ring[:off])

def volume(V, F):
    o = V.mean(0); a, b, c = V[F[:, 0]] - o, V[F[:, 1]] - o, V[F[:, 2]] - o
    return float(np.einsum('ij,ij->i', a, np.cross(b, c)).sum() / 6)

def winding_inside(P, V, F):
    """Generalised winding number (control for the tube-local inside test)."""
    a, b, c = (V[F[:, k]][None] - P[:, None] for k in range(3))
    la, lb, lc = (np.linalg.norm(x, axis=2) for x in (a, b, c))
    det = np.einsum('pfi,pfi->pf', a, np.cross(b, c))
    den = la * lb * lc + np.einsum('pfi,pfi->pf', a, b) * lc + np.einsum('pfi,pfi->pf', b, c) * la + np.einsum('pfi,pfi->pf', c, a) * lb
    return np.abs(2 * np.arctan2(det, den).sum(1) / (4 * np.pi)) > 0.5

def tube_coords(S, P):
    """Tube-local coordinates of points P w.r.t. skin S (rings 1..count-1, linear between rings).
    Returns (rho, arc_param in rings, angle, radial unit, centre) per point."""
    C, T, W, B, R, n = S['C'], S['T'], S['W'], S['B'], S['R'], S['count']
    idx = np.arange(1, n); a, b = C[idx[:-1]], C[idx[1:]]; ab = b - a; L2 = np.einsum('ij,ij->i', ab, ab)
    t = np.clip(np.einsum('pfi,fi->pf', P[:, None] - a[None], ab) / L2, 0, 1)
    q = a[None] + t[..., None] * ab[None]; d = np.linalg.norm(P[:, None] - q, axis=2); f = d.argmin(1); tt = t[np.arange(len(P)), f]
    i0 = idx[:-1][f]; lerp = lambda X: X[i0] * (1 - tt)[:, None] + X[i0 + 1] * tt[:, None]
    c = lerp(C); w = lerp(W); bb = lerp(B); r = lerp(R); tg = lerp(T); tg /= np.linalg.norm(tg, axis=1)[:, None]
    w = w - tg * np.einsum('ij,ij->i', w, tg)[:, None]; w /= np.linalg.norm(w, axis=1)[:, None]; bb = np.cross(tg, w)
    x = np.einsum('ij,ij->i', P - c, w); y = np.einsum('ij,ij->i', P - c, bb)
    rho = np.sqrt((x / np.maximum(r[:, 1], 1e-12)) ** 2 + (y / np.maximum(r[:, 0], 1e-12)) ** 2)
    ang = np.arctan2(y / np.maximum(r[:, 0], 1e-12), x / np.maximum(r[:, 1], 1e-12))
    return rho, i0 + tt, ang, c, w, bb, r

def surface_at(S, s, ang):
    """Soleus surface point at material coords (ring param s, elliptic angle)."""
    i0 = np.clip(np.floor(s).astype(int), 1, S['count'] - 2); tt = s - i0
    lerp = lambda X: X[i0] * (1 - tt)[:, None] + X[i0 + 1] * tt[:, None]
    c, w, b, r = lerp(S['C']), lerp(S['W']), lerp(S['B']), lerp(S['R'])
    return c + w * (r[:, 1] * np.cos(ang))[:, None] + b * (r[:, 0] * np.sin(ang))[:, None]

def resolve(G, S, tested, Vtarget, iters=12):
    """One-sided push of tested gastroc vertices onto soleus + radial rescale of free vertices to Vtarget."""
    V = G['V'].copy(); F = G['F']; n = G['count']
    ring = np.full(len(V), -1); ring[1:-1] = np.repeat(np.arange(1, n), SIDES)
    centre = np.zeros_like(V); centre[1:-1] = np.repeat(G['C'][1:n], SIDES, axis=0)
    contact = np.zeros(len(V), bool); depth0 = None; ktot = 1.0
    for it in range(iters):
        rho, s, ang, c, w, b, r = tube_coords(S, V[tested])
        pen = (rho < 1) & (s > 1) & (s < S['count'] - SUB)  # inside the soleus tube proper, junction rings excluded
        if depth0 is None:
            rad = np.linalg.norm(V[tested] - c, axis=1); depth0 = np.where(pen, rad / np.maximum(rho, 1e-12) * (1 - rho), 0.0)
        if not pen.any() and it > 0: break
        ids = np.where(tested)[0][pen]
        V[ids] = c[pen] + (V[ids] - c[pen]) / rho[pen][:, None]  # onto rho = 1 along the section radial direction
        contact[ids] = True
        free = (ring > 0) & ~contact
        base = V.copy()
        def vol_k(k):
            X = base.copy(); X[free] = centre[free] + (base[free] - centre[free]) * k; return volume(X, F), X
        lo, hi = 0.9, 1.2
        for _ in range(60):
            mid = (lo + hi) / 2
            if vol_k(mid)[0] < Vtarget: lo = mid
            else: hi = mid
        k = (lo + hi) / 2; V = vol_k(k)[1]; ktot *= k
    rho, s, ang, c, *_ = tube_coords(S, V[tested]); pen = (rho < 1 - 1e-9) & (s > 1) & (s < S['count'] - SUB)
    return V, contact, depth0, int(pen.sum()), ktot

def main(index_html, frames_path, deform_path, out=None):
    layer = load_layer(index_html); frames = json.load(open(frames_path))['frames']; D = json.load(open(deform_path))['rows']
    assert len(frames) == len(D)
    Mt = lambda f: np.reshape(f['bones_right']['tibia'], (4, 4), order='F')
    rows, ctrl_checks = [], []
    first = {}  # gastroc material vertex -> soleus material coords at first contact
    slip_max = {}; mig = []; Vrel = []; kk = []; depth_max = []; pen_after = []; n_contact = []; ret = None
    G0_prev = None; step_raw = []; step_res = []; V_prev = None
    for ki, (f, d) in enumerate(zip(frames, D)):
        Mtib = Mt(f); bg, bs = d['bellies']['gastroc_med'], d['bellies']['soleus']
        G = skin(layer, 'gastroc_med', bg['points'], bg['radii'], Mtib); S = skin(layer, 'soleus', bs['points'], bs['radii'], Mtib)
        Vt = volume(G['V'], G['F'])
        n = G['count']; ring = np.full(len(G['V']), -1); ring[1:-1] = np.repeat(np.arange(1, n), SIDES)
        tested = (ring > 0) & (ring <= n - SUB)
        V, contact, depth0, npen, k = resolve(G, S, tested, Vt)
        if ki in (0, 77, 154, 231, 308):  # control: tube-local inside test vs winding number of the actual soleus mesh
            P = G['V'][tested]; rho, s, *_ = tube_coords(S, P); tube_in = (rho < 1) & (s > 1) & (s < S['count'] - SUB)
            core = (s > 1) & (s < S['count'] - SUB); wn = winding_inside(P, S['V'], S['F'])
            ctrl_checks.append(dict(key=ki, tested=int(core.sum()), tube_inside=int(tube_in.sum()), winding_inside=int((wn & core).sum()),
                                    disagree=int((tube_in != (wn & core)).sum())))
        Vrel.append(volume(V, G['F']) / Vt - 1); kk.append(k); depth_max.append(float(depth0.max()) * 1000); pen_after.append(npen)
        ids = np.where(contact)[0]; n_contact.append(len(ids))
        if len(ids):
            rho, s, ang, *_ = tube_coords(S, V[ids])
            for vid, si, ai in zip(ids, s, ang):
                if vid not in first: first[vid] = (si, ai)
            s0 = np.array([first[v][0] for v in ids]); a0 = np.array([first[v][1] for v in ids])
            sl = np.linalg.norm(surface_at(S, s, ang) - surface_at(S, s0, a0), axis=1) * 1000
            for vid, x in zip(ids, sl): slip_max[vid] = max(slip_max.get(vid, 0.0), float(x))
            mig.append(dict(key=ki, centroid_world=V[ids].mean(0), centroid_sol_s=float(s.mean())))
            if ki == len(D) - 1: ret = float(sl.max())
        if V_prev is not None:
            step_raw.append(float(np.linalg.norm(G['V'] - G0_prev, axis=1).max()) * 1000); step_res.append(float(np.linalg.norm(V - V_prev, axis=1).max()) * 1000)
        G0_prev, V_prev = G['V'], V
        rows.append(dict(t=d['t'], gastroc_med_vertices=V.tolist(), contact=ids.tolist(), k=k))
    sv = np.array(list(slip_max.values())) if slip_max else np.zeros(1)
    cw = [m['centroid_world'] for m in mig]
    summ = dict(keys=len(D), sides=SIDES, subdivision=SUB, inside_test_controls=ctrl_checks,
                penetration_before_mm=dict(max=max(depth_max), keys_with_penetration=int(sum(x > 0 for x in depth_max))),
                penetrating_after=max(pen_after), contact_vertices=[min(n_contact), max(n_contact)],
                volume_rel_after=[min(Vrel), max(Vrel)], free_radial_scale=[min(kk), max(kk)],
                material_slip_mm=dict(max=float(sv.max()), p95=float(np.percentile(sv, 95)), median=float(np.median(sv)), material_points=len(slip_max),
                                      at_return_key=ret),
                contact_centroid_migration_mm_NOT_slip=float(max(np.linalg.norm(c - cw[0]) for c in cw) * 1000) if cw else 0.0,
                max_vertex_step_mm=dict(uncontacted=max(step_raw), resolved=max(step_res)))
    if out:
        b = json.dumps(dict(schema='muscle-04/pair-contact-display-v1', pair=['soleus', 'gastroc_med'],
                            assumptions=__doc__.split('Rules (explicit assumptions):')[1].split('Usage:')[0].strip(), rows=rows),
                       separators=(',', ':')).encode()
        open(out, 'wb').write(b); summ['private_sha256'] = hashlib.sha256(b).hexdigest()
    return summ

if __name__ == '__main__':
    print(json.dumps(main(*sys.argv[1:]), indent=1))
