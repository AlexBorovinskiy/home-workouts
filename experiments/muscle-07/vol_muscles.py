"""MUSCLE-07: volumetric display muscles above the pelvis, layered deep -> superficial on the donor bones.

Each muscle is the union of balls of radius r(u, v) centred on a fibre sheet (rows from MUSCLE-06: origin -> insertion),
rasterised on a voxel grid, minus the bones and every muscle built before it, then meshed (marching cubes) and lightly
smoothed. Before rasterising, the sheet is moved along the gradient of the signed distance to everything already
occupied (bones + deeper muscles) until its distance equals r, so the inner face lies ON the bone or the deeper muscle
and the outer face is 2r away: the muscles hug the skeleton and each other instead of hanging as ropes or plates.

Thickness: full belly thickness T (mm) from published ultrasound where available (THICKNESS, with source);
provisional values are flagged 'provisional' and must be replaced by sourced ones. Shapes are display approximations;
attachments remain not_confirmed. Donor geometry is private: nothing here writes meshes into the repository."""
import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

# full belly thickness in mm; (value, source or 'provisional')
THICKNESS = {
    'pectoralis_major.sternocostal': (9.3, 'PMC7356170 US, pectoralis major 9.3 (SD 2.5) mm'),
    'pectoralis_major.clavicular': (9.3, 'PMC7356170 US, pectoralis major 9.3 (SD 2.5) mm'),
    'trapezius.descending': (12.5, 'PMC7937536 US, upper trapezius 12.5 (SD 2.6) mm'),
    'trapezius.transverse': (7.1, 'PMC7937536 US, middle trapezius 7.1 (SD 2.2) mm'),
    'trapezius.ascending': (5.7, 'PMC7937536 US, lower trapezius 5.7 (SD 1.7) mm'),
    'rhomboid_major': (7.9, 'PMC7937536 US, rhomboid major 7.9 (SD 2.0) mm'),
    'rhomboid_minor': (7.9, 'proxy: rhomboid major value PMC7937536'),
    'serratus_anterior': (8.1, 'PMC7937536 US, serratus anterior mid level 8.1 (SD 3.0) mm'),
    'supraspinatus': (16.1, 'PMC8983312 US, supraspinatus 16.1 (SD 2.8) mm'),
    'infraspinatus': (21.6, 'PMC8983312 US, infraspinatus 21.6 (SD 3.2) mm'),
    'teres_minor': (13.6, 'PMC8983312 US, teres minor 13.6 (SD 3.1) mm'),
    'deltoid': (11.9, 'Kim 2016 JKMS (PMC4974191) US, local anterolateral acromial site, male dominant 11.9 (SD 2.0), male non-dominant 10.0 (1.7) mm; local value, not a whole-muscle maximum'),
    'subscapularis': (15.0, 'provisional'),
    'teres_major': (15.0, 'provisional'),
    'latissimus_dorsi': (8.0, 'provisional'),
    'pectoralis_minor': (8.0, 'provisional'),
    'levator_scapulae': (10.0, 'provisional'),
    'sternocleidomastoid.sternal': (10.0, 'provisional'),
    'sternocleidomastoid.clavicular': (8.0, 'provisional'),
    'scalenus_anterior': (8.0, 'provisional'), 'scalenus_medius': (8.0, 'provisional'), 'scalenus_posterior': (7.0, 'provisional'),
    'splenius_capitis': (5.3, 'QIMS 2025 US, splenius capitis 0.53 (SD 0.10) cm'),
    'splenius_cervicis': (5.0, 'provisional'),
}
TENDON_R = 0.002            # end radius (m): rotator-cuff tendons are 4-5 mm thick (PMC4974191) -> r ~ 2 mm


class Grid:
    def __init__(self, lo, hi, h):
        self.h = float(h); self.lo = np.asarray(lo, float); self.shape = tuple(np.ceil((np.asarray(hi) - self.lo) / h).astype(int) + 1)
    def idx(self, X): return np.round((np.asarray(X) - self.lo) / self.h).astype(int)
    def world(self, I): return self.lo + np.asarray(I, float) * self.h
    def clip(self, I): return np.clip(I, 0, np.array(self.shape) - 1)


def bone_occupancy(B, bones, G, tris_of):
    """Solid bone voxels: rasterise each bone's triangle vertices, centroids, edge midpoints (and extra barycentric
    samples on triangles longer than the voxel), close one voxel, fill holes PER BONE (so the space between bones,
    e.g. the thoracic cavity, is never filled)."""
    occ = np.zeros(G.shape, bool); lab = np.zeros(G.shape, np.int16)
    for k, bone in enumerate(bones, 1):
        t = tris_of(B, bone); e = np.linalg.norm(t - np.roll(t, 1, axis=1), axis=-1).max(1)
        pts = [t.reshape(-1, 3), t.mean(1), 0.5 * (t + np.roll(t, 1, axis=1)).reshape(-1, 3)]
        big = t[e > G.h * 0.7]
        if len(big):
            n = int(np.ceil(e.max() / (G.h * 0.5))) + 1; w = np.array([(i / n, j / n) for i in range(n + 1) for j in range(n + 1 - i)])
            pts.append((big[:, None, 0] * (1 - w[:, 0] - w[:, 1])[None, :, None] + big[:, None, 1] * w[None, :, 0, None] + big[:, None, 2] * w[None, :, 1, None]).reshape(-1, 3))
        I = G.clip(G.idx(np.concatenate(pts))); lo = I.min(0) - 2; hi = I.max(0) + 3; lo = np.maximum(lo, 0); hi = np.minimum(hi, G.shape)
        sub = np.zeros(tuple(hi - lo), bool); J = I - lo; sub[J[:, 0], J[:, 1], J[:, 2]] = True
        sub = ndi.binary_closing(sub, iterations=1); sub = ndi.binary_fill_holes(sub)
        sl = tuple(slice(a, b) for a, b in zip(lo, hi)); occ[sl] |= sub; lab[sl][sub & (lab[sl] == 0)] = k
    return occ, lab


def sdf_local(occ, G, lo, hi):
    """Signed distance (m, + outside) to the occupied set and its gradient, in the box [lo, hi) of voxel indices."""
    sl = tuple(slice(a, b) for a, b in zip(lo, hi)); o = occ[sl]
    d = (ndi.distance_transform_edt(~o) - ndi.distance_transform_edt(o)).astype(np.float32) * G.h
    g = np.stack(np.gradient(d, G.h), 0).astype(np.float32)
    return d, g


def sample(field, G, lo, X):
    c = ((np.asarray(X) - G.lo) / G.h - np.asarray(lo)).T
    if field.ndim == 3: return ndi.map_coordinates(field, c, order=1, mode='nearest')
    return np.stack([ndi.map_coordinates(f, c, order=1, mode='nearest') for f in field], -1)


def densify(rows, h):
    """Resample a sheet (R, K, 3) so that neighbours are <= h apart in both directions; returns (S, U, V)."""
    R, K, _ = rows.shape
    L_across = np.linalg.norm(np.diff(rows, axis=0), axis=-1).max() if R > 1 else 0.0
    L_along = np.linalg.norm(np.diff(rows, axis=1), axis=-1).max()
    fr = max(1, int(np.ceil(L_across / h))); fk = max(1, int(np.ceil(L_along / h)))
    v = np.linspace(0, R - 1, (R - 1) * fr + 1) if R > 1 else np.zeros(1); u = np.linspace(0, K - 1, (K - 1) * fk + 1)
    i0 = np.clip(np.floor(v).astype(int), 0, max(R - 2, 0)); wv = (v - i0)[:, None, None] if R > 1 else 0
    A = rows[i0] * (1 - wv) + (rows[np.minimum(i0 + 1, R - 1)] * wv if R > 1 else 0)
    j0 = np.clip(np.floor(u).astype(int), 0, K - 2); wu = (u - j0)[None, :, None]
    S = A[:, j0] * (1 - wu) + A[:, j0 + 1] * wu
    U, Vv = np.meshgrid(u / (K - 1), v / max(R - 1, 1))
    return S, U, Vv


def radius(U, V, T, tendon=TENDON_R, p_along=0.6, edge=0.5, tend_o=0.08, tend_i=0.12, fleshy_o=False, u_peak=0.45):
    """Radius field (m). Tendinous/aponeurotic origin (default): tendon radius at both ends rising to T/2 over the belly
    (sin^p). fleshy_o=True (fleshy origin from a fossa or a broad bony area: cuff, deltoid, pectoralis, serratus): full
    belly radius from the origin to u_peak, then tapering to the insertion tendon. Thinner toward the sheet borders."""
    rb = max(T / 2.0, tendon)
    if fleshy_o:
        a = np.clip((1 - tend_i - U) / max(1 - tend_i - u_peak, 1e-6), 0, 1); s = np.where(U <= u_peak, 1.0, np.sin(0.5 * np.pi * a) ** p_along)
    else:
        a = np.clip((U - tend_o) / max(1 - tend_o - tend_i, 1e-6), 0, 1); s = np.sin(np.pi * a) ** p_along
    e = edge + (1 - edge) * np.sin(np.pi * np.clip(V, 0, 1)) ** 0.5 if V.max() > 0 else 1.0
    return tendon + (rb - tendon) * s * e


def laplace(S, it=2, keep_ends=True):
    S = S.copy()
    for _ in range(it):
        T_ = S.copy()
        T_[:, 1:-1] = 0.5 * S[:, 1:-1] + 0.25 * (S[:, :-2] + S[:, 2:])
        if S.shape[0] > 2: T_[1:-1] = 0.5 * T_[1:-1] + 0.25 * (T_[:-2] + T_[2:])
        if keep_ends: T_[:, 0] = S[:, 0]; T_[:, -1] = S[:, -1]
        S = T_
    return S


def build_muscle(rows, T_mm, occ, G, it=4, stats_nearest=False, keep_ends=True, env_close=0.0, end_ramp=0.12, occ_ends=None, close_vox=2, **prof):
    """Offset the sheet onto the occupied surface and rasterise. Returns (mask_box, lo, hi, sheet, r)."""
    S, U, V = densify(np.asarray(rows, float), G.h * 1.5); r = radius(U, V, T_mm * 1e-3, **prof)
    I = G.idx(S.reshape(-1, 3)); pad = int(np.ceil((T_mm * 1e-3 * 3 + 0.03) / G.h))
    lo = np.maximum(I.min(0) - pad, 0); hi = np.minimum(I.max(0) + pad + 1, G.shape)
    d, g = sdf_local(occ, G, lo, hi); dt, gt = (d, g) if occ_ends is None else sdf_local(occ_ends, G, lo, hi)   # ends: bone surface
    if env_close > 0:   # superficial sheets: place on the ball-closing (radius env_close) of the occupied set, an OUTER envelope that
        # bridges grooves between ribs/processes and never lies inside bone (closing only adds); carving stays exact.
        sl = tuple(slice(a, b) for a, b in zip(lo, hi)); R = env_close / G.h
        dil = ndi.distance_transform_edt(~occ[sl]) <= R; env = ndi.distance_transform_edt(dil) > R; env |= occ[sl]
        d = (ndi.distance_transform_edt(~env) - ndi.distance_transform_edt(env)).astype(np.float32) * G.h
        g = np.stack(np.gradient(d, G.h), 0).astype(np.float32)
    # attachment ends follow the TRUE surface, the belly the envelope; linear ramp over end_ramp of the fibre parameter
    blend = env_close > 0 or occ_ends is not None
    w = (np.clip(1 - np.minimum(U, 1 - U) / end_ramp, 0, 1) if blend else np.zeros_like(U)).reshape(-1)[:, None]
    for k in range(it):
        P = S.reshape(-1, 3); ph = sample(d, G, lo, P); gr = sample(g, G, lo, P)
        if blend: ph = (1 - w[:, 0]) * ph + w[:, 0] * sample(dt, G, lo, P); gr = (1 - w) * gr + w * sample(gt, G, lo, P)
        gn = gr / np.maximum(np.linalg.norm(gr, axis=1, keepdims=True), 1e-9)
        P = P + (r.reshape(-1) - ph)[:, None] * gn; S = P.reshape(S.shape)
        if k < it - 1: S = laplace(S, 6, keep_ends=keep_ends)
    # rasterise the EXACT union of balls (Anatomy #8288760417, Nord #8289034782): every ball is written into its own
    # clipped voxel box with the squared-distance predicate |x - c|^2 <= r^2 (boundary inclusive), OR-ed into the mask.
    # The nearest-centre criterion of v5.6 is kept only as a diagnostic count (it under-covers when radii vary).
    sl = tuple(slice(a, b) for a, b in zip(lo, hi)); shp = np.array(hi - lo)
    Pf = S.reshape(-1, 3); rf = r.reshape(-1)
    m = union_of_balls(Pf, rf, G, lo, shp)
    st = dict(union=int(m.sum()))
    if stats_nearest: st['nearest'] = int(nearest_criterion(Pf, rf, G, lo, shp).sum())
    m &= ~occ[sl]; st['after_carve'] = int(m.sum())
    if close_vox:       # close perforations left by the carve (through-holes in thin parts), then re-carve
        zz, yy, xx = np.mgrid[-close_vox:close_vox + 1, -close_vox:close_vox + 1, -close_vox:close_vox + 1]
        m = ndi.binary_closing(m, structure=(zz ** 2 + yy ** 2 + xx ** 2) <= close_vox ** 2) & ~occ[sl]; m = ndi.binary_fill_holes(m) & ~occ[sl]
        st['after_close'] = int(m.sum())
    lab, n = ndi.label(m)
    if n > 1:
        sz = ndi.sum(m, lab, range(1, n + 1)); m = lab == (1 + int(np.argmax(sz)))
    st['largest_component'] = int(m.sum()); build_muscle.last_stats = st
    return m, lo, hi, S, r


def union_of_balls(C, R, G, lo, shp):
    """Exact discrete union of balls on the grid nodes (node i at G.lo + (lo + i) h)."""
    m = np.zeros(tuple(shp), bool); o = G.lo + np.asarray(lo) * G.h
    a = np.clip(np.ceil((C - R[:, None] - o) / G.h).astype(int), 0, shp - 1); b = np.clip(np.floor((C + R[:, None] - o) / G.h).astype(int), 0, shp - 1)
    for c, rr, a_, b_ in zip(C, R, a, b):
        if np.any(b_ < a_): continue
        xs = o[0] + np.arange(a_[0], b_[0] + 1) * G.h - c[0]; ys = o[1] + np.arange(a_[1], b_[1] + 1) * G.h - c[1]; zs = o[2] + np.arange(a_[2], b_[2] + 1) * G.h - c[2]
        inside = (xs[:, None, None] ** 2 + ys[None, :, None] ** 2 + zs[None, None, :] ** 2) <= rr * rr
        m[a_[0]:b_[0] + 1, a_[1]:b_[1] + 1, a_[2]:b_[2] + 1] |= inside
    return m


def nearest_criterion(C, R, G, lo, shp):
    """v5.6 criterion (nearest centre, its own radius) - diagnostic only."""
    kd = cKDTree(C); Ilo = np.maximum(G.idx(C.min(0) - R.max()) - lo, 0); Ihi = np.minimum(G.idx(C.max(0) + R.max()) - lo + 1, shp)
    Gx = np.stack(np.meshgrid(*[np.arange(a, b) for a, b in zip(Ilo, Ihi)], indexing='ij'), -1).reshape(-1, 3); Xw = G.world(Gx + lo)
    dist, j = kd.query(Xw, distance_upper_bound=R.max() + G.h); ok = np.isfinite(dist); ins = np.zeros(len(Xw), bool); ins[ok] = dist[ok] <= R[j[ok]]
    m = np.zeros(tuple(shp), bool); Gi = Gx[ins]; m[Gi[:, 0], Gi[:, 1], Gi[:, 2]] = True; return m


def mesh_of(mask, lo, G, sigma=1.2, smooth=30, clear=None):
    """Marching cubes of the Gaussian-smoothed mask, Taubin smoothing; world coordinates (m).
    clear: full-grid bool occupancy (bone); the smoothed field is set to 0 on those voxels BEFORE marching cubes, so the
    iso-surface cannot bridge over a bone tip that passes through the muscle mask (reciprocal audit: bone edges
    through muscle faces / bone vertices inside muscle solids)."""
    from skimage.measure import marching_cubes
    f = ndi.gaussian_filter(np.pad(mask.astype(np.float32), 2), sigma)
    if clear is not None:
        lo_ = np.asarray(lo) - 2; hi_ = lo_ + np.array(f.shape); a = np.maximum(lo_, 0); b = np.minimum(hi_, G.shape)
        f[tuple(slice(x - y, z - y) for x, y, z in zip(a, lo_, b))][clear[tuple(slice(x, z) for x, z in zip(a, b))]] = 0.0
    if f.max() < 0.5: return np.zeros((0, 3)), np.zeros((0, 3), int), np.zeros((0, 3))
    v, fc, nrm, _ = marching_cubes(f, 0.5)
    v = G.world(v - 2 + lo)
    v = taubin(v, fc, smooth)
    return v, fc, nrm


def taubin(v, f, it=8, lam=0.5, mu=-0.53):
    import scipy.sparse as sp
    n = len(v); e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]); e = np.concatenate([e, e[:, ::-1]])
    A = sp.coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(n, n)).tocsr(); A.data[:] = 1
    deg = np.asarray(A.sum(1)).ravel(); deg[deg == 0] = 1
    for _ in range(it):
        for w in (lam, mu): v = v + w * (A @ v / deg[:, None] - v)
    return v


def vertex_normals(v, f):
    n = np.zeros_like(v); fn = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    for k in range(3): np.add.at(n, f[:, k], fn)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


def _face_normals(v, f):
    n = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]); return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-18)


def push_out(v, occ_bone, G, margin=0.0005, it=3, f=None, spread=12, untangle=6):
    """Move mesh vertices that lie inside bone (voxel SDF < margin) out along the SDF gradient to distance margin.
    Post-smoothing fix: Taubin/Gaussian mesh smoothing can pull a carved surface a few mm into bone. Voxel-level SDF,
    so the result is approximate (not an exact STL clearance).
    With faces f: the displacement is spread to neighbouring vertices (Laplace diffusion of the displacement field,
    pushed vertices pinned, `spread` iterations) so a pushed patch moves coherently instead of folding its rim
    (Lead #8290957536: 32 faces flipped with vertex-only pushing). Returns (v, n_moved, n_flipped_faces)."""
    if not len(v): return v, 0, 0
    I = G.idx(v); lo = np.maximum(I.min(0) - 4, 0); hi = np.minimum(I.max(0) + 5, G.shape)
    d, g = sdf_local(occ_bone, G, lo, hi); v0 = v.astype(float).copy(); v = v0.copy(); moved = np.zeros(len(v), bool)
    if f is not None:
        E = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]); E = np.concatenate([E, E[:, ::-1]])
        deg = np.bincount(E[:, 0], minlength=len(v)).astype(float)
    for _ in range(it):
        ph = sample(d, G, lo, v); bad = ph < margin
        if not bad.any(): break
        gr = sample(g, G, lo, v[bad]); gn = gr / np.maximum(np.linalg.norm(gr, axis=1, keepdims=True), 1e-9)
        v[bad] += (margin - ph[bad])[:, None] * gn; moved |= bad
        if f is not None and spread:
            D = v - v0; pin = moved.copy()
            for _k in range(spread):
                avg = np.zeros_like(D); np.add.at(avg, E[:, 0], D[E[:, 1]]); avg /= np.maximum(deg, 1)[:, None]
                D = np.where(pin[:, None], D, avg)
            v = v0 + D
    if f is not None:   # untangle: vertices of faces whose normal reversed -> neighbour average, then re-push (<= untangle rounds)
        n0 = _face_normals(v0, f)
        for _r in range(untangle):
            fl = np.einsum('ij,ij->i', n0, _face_normals(v, f)) <= 0
            if not fl.any(): break
            vs = np.unique(f[fl]); avg = np.zeros_like(v); np.add.at(avg, E[:, 0], v[E[:, 1]]); avg /= np.maximum(deg, 1)[:, None]
            v[vs] = avg[vs]; ph = sample(d, G, lo, v[vs]); b2 = ph < margin
            if b2.any():
                gr = sample(g, G, lo, v[vs[b2]]); gn = gr / np.maximum(np.linalg.norm(gr, axis=1, keepdims=True), 1e-9); v[vs[b2]] += (margin - ph[b2])[:, None] * gn
    nflip = 0 if f is None else int((np.einsum('ij,ij->i', _face_normals(v0, f), _face_normals(v, f)) <= 0).sum())
    return v, int(moved.sum()), nflip


def clean_mesh(v, f, min_vol=1e-9, min_faces=8, orient='component'):
    """Post-processing for the topology gate (QA #8297673003): drop degenerate faces (repeated index / zero area), drop
    connected components with |signed volume| < min_vol (1 mm^3) or fewer than min_faces faces (marching-cubes
    specks), and orient every remaining component OUTWARD (skimage marching cubes on a 0..1 mask returns faces wound
    toward increasing field, i.e. inward). Unreferenced vertices removed. Returns (v, f, report)."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    # weld positions that coincide EXACTLY after the float32 storage cast (two marching-cubes vertices can round to one
    # float32 point -> zero-area faces, v6.4 L intercostales externi): collapse them first (edge collapse of length 0)
    v = np.asarray(v, np.float32).astype(float); f = np.asarray(f, np.int64)
    u, inv = np.unique(v, axis=0, return_inverse=True); rep0 = len(v) - len(u); v = u; f = inv.reshape(-1)[f]; T = v[f]
    a2 = np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1)
    keep = (f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 0] != f[:, 2]) & (a2 > 0); rep = dict(degenerate=int((~keep).sum()), welded=int(rep0))
    f = f[keep]; T = T[keep]
    E = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]); n, lab = connected_components(coo_matrix((np.ones(len(E)), (E[:, 0], E[:, 1])), shape=(len(v), len(v))), directed=False)
    fl = lab[f[:, 0]]; vol = np.zeros(n); cnt = np.bincount(fl, minlength=n); np.add.at(vol, fl, np.einsum('ij,ij->i', T[:, 0], np.cross(T[:, 1], T[:, 2])) / 6.0)
    small = (np.abs(vol) < min_vol) | (cnt < min_faces); used = cnt > 0
    rep.update(components_dropped=int((small & used).sum()), faces_dropped=int(cnt[small].sum()), components_flipped=int(((vol < 0) & ~small & used).sum()))
    ok = ~small[fl]; f = f[ok]
    if orient == 'global':   # marching cubes of a voxel mask: one consistent winding for the whole mesh, so cavities keep the
        if vol[~small].sum() < 0: f = f[:, ::-1]   # opposite orientation of their host (T6 depth parity); flip all or nothing
        rep['components_flipped'] = 0
    else:
        flip = vol[fl[ok]] < 0; f[flip] = f[flip][:, ::-1]
    u, inv = np.unique(f.ravel(), return_inverse=True); return v[u], inv.reshape(-1, 3).astype(np.int32), rep
