"""MUSCLE-06 on real bones: rule-based region candidates on the public BoneHub Visible Human Male meshes (CC BY 4.0,
same donor and reference frame as data/vhm, verified by STL SHA-256 and vertex match), and a static build in the
donor pose (identity track: local = reference world). Purpose: replace synthetic bones by the donor's real bones to
check routing (bone penetration, shape), not to confirm attachments. Input meshes and all coordinates stay private;
only hashes and aggregates are reported. Frame: +x anterior, +y superior, +z right, metres.
Regions follow slots_group1.LANDMARKS / spine_param specs; rules are simple directional queries chosen in advance."""
import json, numpy as np
import bonehub_landmarks as BL

CERV = [f'C{i}' for i in range(1, 8)]; THOR = [f'T{i}' for i in range(1, 13)]; LUMB = [f'L{i}' for i in range(1, 6)]
EX, EY = np.array([1.0, 0, 0]), np.array([0, 1.0, 0])

def stl_name(bone):
    if bone in CERV + THOR + LUMB: return f'VERTEBRA_{bone}.stl'
    if bone == 'sacrum': return 'SACRUM.stl'
    if bone == 'sternum': return 'STERNUM.stl'
    if bone == 'skull': return 'SKULL_CRANIAL_MAXILLA.stl'
    b, s = bone.rsplit('_', 1); S = {'L': 'LEFT', 'R': 'RIGHT'}[s]
    if b.startswith('rib'): return f'RIB_{b[3:]}_{S}.stl'
    return f'{dict(hip="HIP", clavicle="CLAVICLE", scapula="SCAPULA", humerus="HUMERUS", radius="RADIUS", ulna="ULNA")[b]}_{S}.stl'

class Bones:
    def __init__(self, stl_dir, manifest):
        self.dir = stl_dir; self.T = np.array(json.load(open(manifest))['donorToReference']); self.c, self.sha = {}, {}
    def get(self, bone):
        if bone not in self.c:
            t, self.sha[bone] = BL.load_tris(f'{self.dir}/{stl_name(bone)}', self.T); self.c[bone] = BL.facets(t)
        return self.c[bone]

def _cent(cen, ar, sel, what):
    p = BL.wcentroid(cen, ar, sel)
    if p is None: raise LookupError(f'no facets for {what}')
    return p

def region_point(B, bone, region, side):
    """One candidate point per (bone, region, side). Lateral e = +z (R) / -z (L)."""
    e = np.array([0, 0, 1.0 if side == 'R' else -1.0]); cen, nrm, ar = B.get(bone)
    c = np.average(cen, axis=0, weights=ar); lat = (cen - c) @ e; post = nrm @ (-EX) > 0.5
    y0, y1 = cen[:, 1].min(), cen[:, 1].max(); yr = (cen[:, 1] - y0) / max(y1 - y0, 1e-9)
    if region == 'spinous':
        mid = np.abs(cen[:, 2] - c[2]) < 0.008; xm = cen[mid, 0].min()
        return _cent(cen, ar, mid & (cen[:, 0] <= xm + 0.005), region)
    if region == 'lamina':
        return _cent(cen, ar, post & (lat > 0.006) & (lat < 0.014) & (yr > 0.3) & (yr < 0.7), region)
    if region == 'mamillary':
        return _cent(cen, ar, post & (lat > 0.015) & (lat < 0.025) & (yr > 0.6), region)
    if region == 'accessory':
        tip = lat.max(); return _cent(cen, ar, post & (lat > 0.45 * tip) & (lat < 0.65 * tip) & (yr < 0.6), region)
    if region in ('tp', 'MLF'):
        z = lat >= lat.max() - 0.005
        return _cent(cen, ar, z & (nrm @ (-EX) > 0.3) if region == 'MLF' else z, region)
    if region == 'raphe':          # DISPLAY anchor only (lateral raphe is soft tissue), 25 mm lateral / 10 mm behind the TP tip
        p = _cent(cen, ar, lat >= lat.max() - 0.005, 'tp'); return p + 0.025 * e - 0.010 * EX
    if region == 'angle':          # posterior-most zone of the rib
        return _cent(cen, ar, cen[:, 0] <= cen[:, 0].min() + 0.005, region)
    if region == 'lateral':        # lateral-most zone (rib XII tip)
        return _cent(cen, ar, lat >= lat.max() - 0.005, region)
    if region == 'psis':
        return _cent(cen, ar, (cen[:, 0] <= cen[:, 0].min() + 0.006) & (yr > 0.5), region)
    if region in ('crest', 'crest_lateral'):
        p, pts = BL.crest_inner_lip(cen, nrm, ar, e, 0.003, 0.002)
        return p if region == 'crest' else pts[-1]
    if region == 'dorsal':         # sacrum: dorsal surface, upper half, beside the median crest
        return _cent(cen, ar, post & (lat > 0.005) & (lat < 0.025) & (yr > 0.5), region)
    raise KeyError(f'no rule for region {region!r}')

def patch(B, bone, region, side, half=0.0025, k=3):
    """k-point rung, medial -> lateral (ORDER_AXES convention), centred on the region point."""
    e = np.array([0, 0, 1.0 if side == 'R' else -1.0]); p = region_point(B, bone, region, side)
    return p + np.linspace(-half, half, k)[:, None] * e

def identity_binding():
    """Donor pose at frame 0 (M = I, local = reference world). The adapter rejects frozen motion, so all bones share
    one rigid 1 mm descent over the track; relative geometry is identical in every frame. Penetration is read at 0."""
    import synth_helpers as H
    return H.named_binding(H.articulated_track(lambda n: np.zeros(3), rel_deg=0.0, flex_deg=0.0, drop_m=0.001))

def penetration(B, points, bones, depth=0.002):
    """Mid-surface sample points lying more than `depth` inside any listed bone: nearest facet (KD-tree on facet
    centroids) and the sign of the offset along its outward normal. Approximate for points near the surface,
    hence the depth margin. Returns {bone: count}."""
    from scipy.spatial import cKDTree
    out = {}
    for b in bones:
        cen, nrm, ar = B.get(b)
        if not hasattr(B, '_kd'): B._kd = {}
        if b not in B._kd: B._kd[b] = cKDTree(cen)
        lo, hi = cen.min(0) - depth, cen.max(0) + depth
        P = points[np.all((points >= lo) & (points <= hi), axis=1)]
        if not len(P): continue
        d, i = B._kd[b].query(P)
        s = np.einsum('ij,ij->i', P - cen[i], nrm[i])
        n = int(((s < -depth)).sum())
        if n: out[b] = n
    return out

def key_parts(k):
    """spine_param.key -> (bone with side suffix or vertebra name, region, side)."""
    if len(k) == 3: return k[0], k[1], k[2]
    return k[0], k[1], k[0].rsplit('_', 1)[1]

def make_patches(B, keys):
    P, fail = {}, {}
    for k in keys:
        bone, region, side = key_parts(k)
        try: P[k] = patch(B, bone, region, side)
        except (LookupError, KeyError, FileNotFoundError) as e: fail[k] = str(e)
    return P, fail

def centerline(P, path, side, n_per_seg=25):
    """Static centerline through waypoint centroids (donor pose) and the indices of the anchors along it."""
    import spine_param as S
    W = [np.asarray(P[S.key(b, r, side)], float).mean(0) for b, r in path]
    pts = [W[0]]
    for a, b in zip(W[:-1], W[1:]):
        s = np.linspace(0, 1, n_per_seg + 1)[1:, None]; pts.extend(list((1 - s) * a + s * b))
    return np.array(pts), np.array(W)

def path_penetration(B, P, path, side, bones, depth=0.002, anchor_r=0.006):
    """Centerline points deeper than `depth` inside any bone, ignoring points within anchor_r of an anchor on that
    anchor's own bone (the end sits on its bone). Returns ({bone: points}, total points)."""
    import spine_param as S
    pts, W = centerline(P, path, side); own = {}
    for (b, r), w in zip(path, W): own.setdefault(S.slot_of(b, side), []).append(w)
    hits = {}
    for bone in bones:
        q = pts
        if bone in own:
            d = np.min(np.linalg.norm(pts[:, None] - np.array(own[bone])[None], axis=-1), axis=1); q = pts[d > anchor_r]
        if len(q):
            h = penetration(B, q, [bone], depth)
            if h: hits[bone] = h[bone]
    return hits, len(pts)

def inside(B, pts, bone, depth=0.0):
    from scipy.spatial import cKDTree
    cen, nrm, ar = B.get(bone)
    if not hasattr(B, '_kd'): B._kd = {}
    if bone not in B._kd: B._kd[bone] = cKDTree(cen)
    d, i = B._kd[bone].query(np.atleast_2d(pts)); return np.einsum('ij,ij->i', np.atleast_2d(pts) - cen[i], nrm[i]) < -depth

def clear_route(B, P, path, side, bones, push_dir, margin=0.003, max_push=0.04, anchor_r=0.006, depth=0.002):
    """Display routing on real bones: where the straight centerline between anchors runs deeper than `depth` inside a
    bone (anchor neighbourhoods on their own bone excluded), insert ONE via point per contiguous run: the deepest
    point of the run pushed along push_dir until it is `margin` outside every listed bone. The via point is bound to
    the bone it was pushed out of (so it follows that bone), key region 'via:<i>'. Anchors are never moved.
    Via points are routing aids for display, NOT attachments. Returns (new_path, new_patches, n_via, unresolved)."""
    import spine_param as S
    e = np.array([0, 0, 1.0 if side == 'R' else -1.0]); u = np.asarray(push_dir, float); u = u / np.linalg.norm(u)
    W = [np.asarray(P[S.key(b, r, side)], float).mean(0) for b, r in path]
    new_path, newP, nvia, unresolved = [path[0]], {}, 0, 0
    for j, (a, b) in enumerate(zip(W[:-1], W[1:])):
        s = np.linspace(0, 1, 41)[1:-1]; pts = (1 - s[:, None]) * a + s[:, None] * b
        own = {S.slot_of(path[j][0], side): a, S.slot_of(path[j + 1][0], side): b}
        flag = np.zeros(len(pts), bool); who = np.full(len(pts), None, object)
        for bone in bones:
            m = inside(B, pts, bone, depth)
            if bone in own: m &= np.linalg.norm(pts - own[bone], axis=1) > anchor_r
            who[m & ~flag] = bone; flag |= m
        runs, i = [], 0
        while i < len(pts):
            if flag[i]:
                k = i
                while k < len(pts) and flag[k]: k += 1
                runs.append((i, k)); i = k
            else: i += 1
        for (i0, i1) in runs:
            mid = (i0 + i1 - 1) // 2; q = pts[mid].copy(); bone = who[mid]; t = 0.0
            while t < max_push and any(inside(B, q, bb, -margin)[0] for bb in bones):
                q = q + 0.001 * u; t += 0.001
            if t >= max_push: unresolved += 1; continue
            nvia += 1; kk = (S.key(bone, f'via:{path[0][0]}-{path[-1][0]}:{nvia}', side))
            newP[kk] = q + np.linspace(-0.0025, 0.0025, 3)[:, None] * e
            new_path.append((bone if len(kk) == 3 else bone.rsplit('_', 1)[0], kk[1]))
        new_path.append(path[j + 1])
    return new_path, newP, nvia, unresolved

def route(B, P, path, side, bones, push_dir, passes=4, **kw):
    """Repeat clear_route until the centerline is clear or `passes` are used; a pass is kept only if it reduces the
    number of deep centerline points. Returns (path, added patches, n_via, remaining deep points)."""
    cur, Q, added = list(path), dict(P), {}
    best = sum(path_penetration(B, Q, cur, side, bones)[0].values())
    for _ in range(passes):
        if best == 0: break
        np_, add, n, u = clear_route(B, Q, cur, side, bones, push_dir, **kw)
        Q2 = dict(Q); Q2.update(add); sc = sum(path_penetration(B, Q2, np_, side, bones)[0].values())
        if sc >= best: break
        cur, Q, best = np_, Q2, sc; added.update(add)
    return cur, added, sum(1 for b, r in cur if r.startswith('via:')), best
