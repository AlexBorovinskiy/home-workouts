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
        return p if region == 'crest' else [q for q in pts if q is not None][-1]
    if region == 'dorsal':         # sacrum: dorsal surface, upper half, beside the median crest
        return _cent(cen, ar, post & (lat > 0.005) & (lat < 0.025) & (yr > 0.5), region)
    raise KeyError(f'no rule for region {region!r}')

def snap_out(B, bone, p, lift=0.001):
    """Region centroids of curved facet sets lie inside the bone; an attachment sits ON the surface. Snap to the
    nearest facet centroid and lift `lift` along its outward normal (raphe display anchors are not snapped)."""
    from scipy.spatial import cKDTree
    cen, nrm, ar = B.get(bone)
    if not hasattr(B, '_kd'): B._kd = {}
    if bone not in B._kd: B._kd[bone] = cKDTree(cen)
    d, i = B._kd[bone].query(p); return cen[i] + lift * nrm[i]

def patch(B, bone, region, side, half=0.0025, k=3):
    """k-point rung, medial -> lateral (ORDER_AXES convention), centred on the region point snapped to the surface."""
    e = np.array([0, 0, 1.0 if side == 'R' else -1.0]); p = region_point(B, bone, region, side)
    if region != 'raphe': p = snap_out(B, bone, p)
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

def scoring_nodes(P, path, side, step=0.002):
    """THE sample nodes used by both the route search and its scoring (QA #8195388522, Lead #8194524910): per segment
    j, n_j = ceil(len/step) equal parts, nodes s = k/n_j (k = 1..n_j), plus the start point. Returns (pts, seg, W)."""
    import spine_param as S
    W = np.array([np.asarray(P[S.key(b_, r, side)], float).mean(0) for b_, r in path]); pts, seg = [W[0]], [0]
    for j, (a_, b_) in enumerate(zip(W[:-1], W[1:])):
        n = max(1, int(np.ceil(np.linalg.norm(b_ - a_) / step))); s_ = np.linspace(0, 1, n + 1)[1:, None]
        pts.extend(list((1 - s_) * a_ + s_ * b_)); seg.extend([j] * n)
    return np.array(pts), np.array(seg), W

def centerline(P, path, side, step=0.002):
    pts, seg, W = scoring_nodes(P, path, side, step); return pts, W

def anchor_mask_points(P, path, side):
    """Exclusion centres: ORIGINAL anchors only (never 'via:' points), grouped by their own bone slot."""
    import spine_param as S
    own = {}
    for b_, r in path:
        if not r.startswith('via:'): own.setdefault(S.slot_of(b_, side), []).append(np.asarray(P[S.key(b_, r, side)], float).mean(0))
    return own

def deep_hits(B, pts, bones, own, depth=0.002, anchor_r=0.006):
    """Per node: the first listed bone in which it lies deeper than `depth` (own-anchor neighbourhoods excluded),
    else None. Shared by search and scoring."""
    who = np.full(len(pts), None, object)
    for bone in bones:
        m = inside(B, pts, bone, depth) & np.array([w is None for w in who])
        if bone in own:
            m &= np.min(np.linalg.norm(pts[:, None] - np.array(own[bone])[None], axis=-1), axis=1) > anchor_r
        who[m] = bone
    return who

def path_penetration(B, P, path, side, bones, depth=0.002, anchor_r=0.006, step=0.002):
    """Nodes from scoring_nodes deeper than `depth` inside a bone, own-anchor neighbourhoods excluded (no exclusion at
    'via:'). Finite samples: a zero count is not a proof of continuous clearance. Returns ({bone: nodes}, n)."""
    pts, seg, W = scoring_nodes(P, path, side, step); who = deep_hits(B, pts, bones, anchor_mask_points(P, path, side), depth, anchor_r)
    hits = {}
    for w in who:
        if w is not None: hits[w] = hits.get(w, 0) + 1
    return hits, len(pts)

def inside(B, pts, bone, depth=0.0):
    from scipy.spatial import cKDTree
    cen, nrm, ar = B.get(bone)
    if not hasattr(B, '_kd'): B._kd = {}
    if bone not in B._kd: B._kd[bone] = cKDTree(cen)
    d, i = B._kd[bone].query(np.atleast_2d(pts)); return np.einsum('ij,ij->i', np.atleast_2d(pts) - cen[i], nrm[i]) < -depth

def depth_of(B, p, bone):
    """Signed depth inside `bone` (positive inside) from the nearest facet centroid and its outward normal."""
    from scipy.spatial import cKDTree
    cen, nrm, ar = B.get(bone)
    if not hasattr(B, '_kd'): B._kd = {}
    if bone not in B._kd: B._kd[bone] = cKDTree(cen)
    d, i = B._kd[bone].query(np.asarray(p, float)); return float(-(np.asarray(p, float) - cen[i]) @ nrm[i])

def check_route(P, path, side, min_seg=1e-4):
    """Route sanity: no repeated waypoint key, no (near) zero-length segment. Returns list of problems."""
    import spine_param as S
    ks = [S.key(b, r, side) for b, r in path]; probs = []
    if len(set(ks)) != len(ks): probs.append('repeated waypoint key')
    W = np.array([np.asarray(P[k], float).mean(0) for k in ks])
    if (np.linalg.norm(np.diff(W, axis=0), axis=1) < min_seg).any(): probs.append('zero-length segment')
    return probs

def clear_route(B, P, path, side, bones, push_dir, margin=0.003, max_push=0.04, anchor_r=0.006, depth=0.002, step=0.002):
    """Display routing on real bones. Uses exactly the scoring nodes and masks of path_penetration: per segment, each
    contiguous run of deep nodes gets ONE via point = the run's deepest node pushed along push_dir until `margin`
    outside every listed bone, bound to the bone it was pushed out of (region 'via:<i>', key unique). Anchors never
    move. Via points are display routing aids, NOT attachments. Returns (new_path, new_patches, n_via, unresolved)."""
    import spine_param as S
    e = np.array([0, 0, 1.0 if side == 'R' else -1.0]); u = np.asarray(push_dir, float); u = u / np.linalg.norm(u)
    pts, seg, W = scoring_nodes(P, path, side, step); who = deep_hits(B, pts, bones, anchor_mask_points(P, path, side), depth, anchor_r)
    new_path, newP, nvia, unresolved = [path[0]], {}, 0, 0
    for j in range(len(path) - 1):
        idx = np.where(seg == j)[0]; flag = np.array([who[i] is not None for i in idx])
        runs, k = [], 0
        while k < len(idx):
            if flag[k]:
                k1 = k
                while k1 < len(idx) and flag[k1]: k1 += 1
                runs.append(idx[k:k1]); k = k1
            else: k += 1
        for run in runs:
            dep = np.array([depth_of(B, pts[i], who[i]) for i in run]); mid = run[int(np.argmax(dep))]
            q = pts[mid].copy(); bone = who[mid]; t = 0.0
            while t < max_push and any(inside(B, q, bb, -margin)[0] for bb in bones):
                q = q + 0.001 * u; t += 0.001
            if t >= max_push: unresolved += 1; continue
            nvia += 1; n_ = nvia
            while True:
                kk = S.key(bone, f'via:{path[0][0]}-{path[-1][0]}:{n_}', side)
                if kk not in P and kk not in newP: break
                n_ += 1
            newP[kk] = q + np.linspace(-0.0025, 0.0025, 3)[:, None] * e
            new_path.append((bone if len(kk) == 3 else bone.rsplit('_', 1)[0], kk[1]))
        new_path.append(path[j + 1])
    return new_path, newP, nvia, unresolved

def route(B, P, path, side, bones, push_dir, passes=4, **kw):
    """Repeat clear_route until the centerline is clear or `passes` are used; a pass is kept only if it reduces the
    number of deep centerline points. Returns (path, added patches, n_via, remaining deep points)."""
    sc_kw = {k: kw[k] for k in ('depth', 'anchor_r', 'step') if k in kw}      # one scoring contract for search and score
    cur, Q, added = list(path), dict(P), {}
    best = sum(path_penetration(B, Q, cur, side, bones, **sc_kw)[0].values())
    for _ in range(passes):
        if best == 0: break
        np_, add, n, u = clear_route(B, Q, cur, side, bones, push_dir, **kw)
        Q2 = dict(Q); Q2.update(add)
        if check_route(Q2, np_, side): break
        sc = sum(path_penetration(B, Q2, np_, side, bones, **sc_kw)[0].values())
        if sc >= best: break
        cur, Q, best = np_, Q2, sc; added.update(add)
    return cur, added, sum(1 for b, r in cur if r.startswith('via:')), best

# ---- shoulder girdle / thorax regions (group 2) ------------------------------------------------------------------
def _bins_extreme(cen, ar, axis_vals, key_vals, nb, lo, hi, pick='min', band=0.004):
    """Polyline: split facets by axis_vals into nb bins over [lo, hi] fraction of the range; in each bin take the
    facets within `band` of the extreme key value, area-weighted centroid. Ordered by increasing axis_vals."""
    a0, a1 = axis_vals.min(), axis_vals.max(); f = (axis_vals - a0) / max(a1 - a0, 1e-9); pts = []
    for i in range(nb):
        m = (f >= lo + (hi - lo) * i / nb) & (f < lo + (hi - lo) * (i + 1) / nb)
        if not m.any(): continue
        kv = key_vals[m]; ext = kv.min() if pick == 'min' else kv.max()
        mm = m & ((key_vals <= ext + band) if pick == 'min' else (key_vals >= ext - band))
        pts.append(np.average(cen[mm], axis=0, weights=ar[mm]))
    return np.array(pts)

def girdle_polyline(B, bone, region, side):
    """Polylines (>= 2 points) for fan insertions and origins on scapula, humerus, clavicle, sternum, ribs, skull.
    Every polyline is returned top -> bottom or medial -> lateral; fans re-orient insertions to their origin order."""
    e = np.array([0, 0, 1.0 if side == 'R' else -1.0]); cen, nrm, ar = B.get(bone)
    lat = cen @ e; y = cen[:, 1]; x = cen[:, 0]; yf = (y - y.min()) / max(np.ptp(y), 1e-9)
    b = bone.rsplit('_', 1)[0] if bone not in ('sternum', 'skull') else bone
    if b == 'scapula':
        # spine of the scapula = posterior-most ridge; its medial root height splits the medial border
        ridge = _bins_extreme(cen, ar, lat, x, 8, 0.0, 1.0, 'min')
        root_y = ridge[0][1]
        if region == 'medial_border':       # below the root of the spine to the inferior angle (top -> bottom)
            m = y < root_y; P = _bins_extreme(cen[m], ar[m], -y[m], lat[m], 5, 0.05, 0.95, 'min'); return P
        if region == 'medial_border_upper':
            m = (y >= root_y - 0.01) & (y <= root_y + 0.02); return _bins_extreme(cen[m], ar[m], -y[m], lat[m], 3, 0, 1, 'min')
        if region == 'medial_border_costal':
            m = nrm @ EX > 0.2; return _bins_extreme(cen[m], ar[m], -y[m], lat[m], 6, 0.05, 0.95, 'min')
        if region == 'superior_angle':
            m = lat < np.percentile(lat, 30); top = m & (y >= y[m].max() - 0.008); p = np.average(cen[top], axis=0, weights=ar[top]); return p + np.array([[0, 0.0025, 0], [0, -0.0025, 0]])
        if region == 'spine_medial': return ridge[:3]
        if region == 'spine_acromion': return ridge[3:]
        if region == 'coracoid':
            m = x >= x.max() - 0.006; p = np.average(cen[m], axis=0, weights=ar[m]); return p + np.array([[0, 0.003, 0], [0, -0.003, 0]])
    if b == 'humerus':
        prox = (yf > 0.72) & (yf < 0.88); ant = nrm @ EX > 0.4
        if region == 'intertubercular_floor':
            m = prox & ant; c = np.average(lat[m], weights=ar[m]); mm = m & (np.abs(lat - c) < 0.004)
            return _bins_extreme(cen[mm], ar[mm], -y[mm], -x[mm], 4, 0, 1, 'min')
        if region in ('lateral_lip', 'lateral_lip_upper'):
            m = prox & (nrm @ unit_(EX + e) > 0.5)
            if region == 'lateral_lip_upper': m &= yf > 0.80
            return _bins_extreme(cen[m], ar[m], -y[m], -x[m], 4, 0, 1, 'min')
    if b == 'clavicle':
        if region == 'lateral_third':
            m = (lat >= np.percentile(lat, 66)) & (nrm @ (EY - EX) > 0.2); return _bins_extreme(cen[m], ar[m], lat[m], -y[m], 4, 0, 1, 'min')
        if region.startswith('medial_half_'):
            i = 'abc'.index(region[-1]); m = (lat <= np.percentile(lat, 50)) & (nrm @ EX > 0.4)
            P = _bins_extreme(cen[m], ar[m], lat[m], -x[m], 3, 0, 1, 'min'); p = P[i]; return p + np.array([[0, 0.0025, 0], [0, -0.0025, 0]])
    if b == 'sternum' and region.startswith('border_'):
        i = int(region.split('_')[1]) - 1; P = _bins_extreme(cen, ar, -y, -lat, 6, 0.0, 0.85, 'min')
        p = P[min(i, len(P) - 1)]; return p + np.array([[0, 0.003, 0], [0, -0.003, 0]])
    if b.startswith('rib'):
        if region == 'outer':
            m = lat >= lat.max() - 0.006; p = np.average(cen[m], axis=0, weights=ar[m]); return p + np.array([[0, 0.003, 0], [0, -0.003, 0]])
        if region == 'outer_anterior':
            m = x >= x.max() - 0.006; p = np.average(cen[m], axis=0, weights=ar[m]); return p + np.array([[0, 0.003, 0], [0, -0.003, 0]])
    if b == 'skull' and region == 'superior_nuchal_line':
        post = (x <= x.min() + 0.015) & ((cen - np.average(cen, axis=0, weights=ar)) @ e > 0.005)
        m = post & (nrm @ (-EX) > 0.5); return _bins_extreme(cen[m], ar[m], lat[m], -y[m], 3, 0, 1, 'min')
    raise KeyError(f'no girdle rule for {bone}/{region}')

def unit_(v): v = np.asarray(v, float); return v / np.linalg.norm(v)

def make_patches_any(B, keys):
    P, fail = {}, {}
    for k in keys:
        bone, region, side = key_parts(k)
        if bone in ('occiput',): bone = 'skull'
        try:
            if bone.startswith(('scapula', 'humerus', 'clavicle', 'sternum', 'skull')) or (bone.startswith('rib') and region.startswith('outer')):
                P[k] = girdle_polyline(B, bone, region, side)
            else: P[k] = patch(B, bone, region, side)
        except (LookupError, KeyError, FileNotFoundError, IndexError, ValueError, ZeroDivisionError) as ex: fail[k] = f'{type(ex).__name__}: {ex}'
    return P, fail

def orient_insertions(P, specs, side):
    """Fans map origin i to insertion fraction i/(n-1): re-orient each insertion polyline so that its direction agrees
    with the origin order (first->last origin), measured by projection. Shared insertion keys are not reoriented twice."""
    import spine_param as S
    done = set()
    for sp in specs:
        k = S.key(*sp['insertion'], side)
        if k in done or k not in P: continue
        O = [np.asarray(P[S.key(b, r, side)], float).mean(0) for b, r in sp['origins'] if S.key(b, r, side) in P]
        if len(O) < 2: continue
        d = O[-1] - O[0]; I = np.asarray(P[k], float)
        if (I[-1] - I[0]) @ d < 0: P[k] = I[::-1].copy()
        done.add(k)
    return P

def fan_penetration(B, P, sp, side, bones, depth=0.002, anchor_r=0.006, n=25):
    """Straight fan rows (origin centroid -> insertion fraction) deeper than `depth` inside a bone, own-end
    neighbourhoods excluded. Returns (rows hit, rows total, {bone: points})."""
    import spine_param as S
    ib, ir = sp['insertion']; I = np.asarray(P[S.key(ib, ir, side)], float); m = len(sp['origins'])
    seg = np.r_[0, np.cumsum(np.linalg.norm(np.diff(I, axis=0), axis=1))]; seg = seg / seg[-1] if seg[-1] > 0 else seg
    hit_rows, hits = 0, {}
    for i, (ob, orr) in enumerate(sp['origins']):
        o = np.asarray(P[S.key(ob, orr, side)], float).mean(0); f = i / (m - 1) if m > 1 else 0.5
        from fan_param import _interp_polyline; q = _interp_polyline(I[None], f)[0]
        s = np.linspace(0, 1, n + 1)[:, None]; pts = (1 - s) * o + s * q; row_hit = False
        for bone in bones:
            mask = np.ones(len(pts), bool)
            if bone == S.slot_of(ob, side): mask &= np.linalg.norm(pts - o, axis=1) > anchor_r
            if bone == S.slot_of(ib, side): mask &= np.linalg.norm(pts - q, axis=1) > anchor_r
            k = int(inside(B, pts[mask], bone, depth).sum()) if mask.any() else 0
            if k: hits[bone] = hits.get(bone, 0) + k; row_hit = True
        hit_rows += row_hit
    return hit_rows, m, hits

def routed_fan_rows(B, P, sp, side, bones, push, nu=31, margin=0.003, depth=0.002, anchor_r=0.006, max_push=0.05, rounds=4):
    """Static (donor pose) fan rows that avoid bone. Each straight row is sampled densely; points deeper than `depth`
    inside a bone (own-end neighbourhoods excluded) are pushed by push(point) until `margin` outside all listed bones.
    Rounds of light smoothing (fixed ends) and re-pushing follow; the last round only pushes, so smoothing cannot pull
    points back into bone. Resampled to nu points. Display routing only: ends never move; no sliding/contact model.
    Returns (S (R, nu, 3), rows_moved, unresolved_points)."""
    import spine_param as S
    ib, ir = sp['insertion']; I = np.asarray(P[S.key(ib, ir, side)], float); m = len(sp['origins'])
    seg = np.r_[0, np.cumsum(np.linalg.norm(np.diff(I, axis=0), axis=1))]; seg = seg / seg[-1] if seg[-1] > 0 else seg
    rows, moved, unresolved = [], 0, 0
    for i, (ob, orr) in enumerate(sp['origins']):
        o = np.asarray(P[S.key(ob, orr, side)], float).mean(0); f = i / (m - 1) if m > 1 else 0.5
        from fan_param import _interp_polyline; q = _interp_polyline(I[None], f)[0]
        s = np.linspace(0, 1, 121)[:, None]; pts = (1 - s) * o + s * q; changed = False
        def bad(pp, d):
            for bone in bones:
                if bone == S.slot_of(ob, side) and np.linalg.norm(pp - o) <= anchor_r: continue
                if bone == S.slot_of(ib, side) and np.linalg.norm(pp - q) <= anchor_r: continue
                if inside(B, pp, bone, d)[0]: return True
            return False
        for rnd in range(rounds + 1):
            any_push = False
            for j in range(1, len(pts) - 1):
                p = pts[j]
                if not bad(p, depth if rnd == 0 else -0.0005): continue
                t = 0.0
                while t < max_push and bad(p, -margin): p = p + 0.001 * push(p); t += 0.001
                if t >= max_push and rnd == rounds: unresolved += 1
                pts[j] = p; any_push = changed = True
            if not any_push or rnd == rounds: break
            pts[1:-1] = 0.5 * pts[1:-1] + 0.25 * (pts[:-2] + pts[2:])
        moved += changed
        L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]; u = np.linspace(0, L[-1], nu)
        rows.append(np.stack([np.interp(u, L, pts[:, c]) for c in range(3)], 1))
    return np.array(rows), moved, unresolved

def rows_penetration(B, Srows, sp, side, bones, P, depth=0.002, anchor_r=0.006):
    import spine_param as S
    ib, ir = sp['insertion']; hit = 0
    for i, row in enumerate(Srows):
        ob, orr = sp['origins'][i]; o, q = row[0], row[-1]; dense = []
        for a, b in zip(row[:-1], row[1:]): dense.extend(list(a + np.linspace(0, 1, 6)[:-1, None] * (b - a)))
        pts = np.array(dense + [q]); h = False
        for bone in bones:
            mask = np.ones(len(pts), bool)
            if bone == S.slot_of(ob, side): mask &= np.linalg.norm(pts - o, axis=1) > anchor_r
            if bone == S.slot_of(ib, side): mask &= np.linalg.norm(pts - q, axis=1) > anchor_r
            if mask.any() and inside(B, pts[mask], bone, depth).any(): h = True
        hit += h
    return hit

def thorax_axis(B, side):
    C = np.concatenate([B.get(f'rib{i}_{s}')[0] for i in range(1, 13) for s in 'LR']); return C.mean(0)

def radial_push(c):
    def f(p):
        d = p - c; d[1] = 0.0; n = np.linalg.norm(d); return d / n if n > 0 else np.array([-1.0, 0, 0])
    return f

def thorax_ellipsoid(B, q=0.995, margin=0.004):
    """Axis-aligned ellipsoid around ribs I-XII (both sides): centre = rib facet centroid mean; semi-axes scaled so a
    fraction q of rib facets lie inside, then inflated by `margin`. A smooth wrap surface for chest-wall fans."""
    C = np.concatenate([B.get(f'rib{i}_{s}')[0] for i in range(1, 13) for s in 'LR']); c = C.mean(0)
    ax = np.ptp(C, 0) / 2; lev = np.sqrt((((C - c) / ax) ** 2).sum(1)); k = np.quantile(lev, q)
    return c, ax * k + margin

def ellipsoid_rows(S0, c, ax, keep_ends=True):
    """Central projection of row points lying inside the ellipsoid onto its surface (smooth for smooth rows)."""
    S = S0.copy(); n = (S - c) / ax; lev = np.sqrt((n ** 2).sum(-1)); m = lev < 1
    if keep_ends: m[..., 0] = m[..., -1] = False
    S[m] = c + (S[m] - c) / lev[m][:, None]; return S

def straight_rows(P, sp, side, nu=31):
    import spine_param as S
    from fan_param import _interp_polyline                 # same INDEX parametrisation as the built fan (Lead #8194162042)
    ib, ir = sp['insertion']; I = np.asarray(P[S.key(ib, ir, side)], float); m = len(sp['origins'])
    R = []
    for i, (ob, orr) in enumerate(sp['origins']):
        o = np.asarray(P[S.key(ob, orr, side)], float).mean(0); f = i / (m - 1) if m > 1 else 0.5
        q = _interp_polyline(I[None], f)[0]; u = np.linspace(0, 1, nu)[:, None]; R.append((1 - u) * o + u * q)
    return np.array(R)

def fan_rows_through_bone(B, P, sp, side, bones):
    """Single metric for fans (supersedes fan_penetration's coarser sampling): straight rows, nu=31, each chord
    sampled 5x, depth 2 mm, own-end neighbourhoods 6 mm excluded. Returns (rows hit, rows)."""
    S0 = straight_rows(P, sp, side); return rows_penetration(B, S0, sp, side, bones, P), len(S0)

def thorax_hull(B, margin=0.004, bones_=None):
    """Convex hull of ribs I-XII (both sides) and the sternum, offset outward by `margin`: a smooth-enough, star-shaped
    wrap surface. Returns (centre, normals (F,3), offsets (F,)) with inside = n.x + d <= 0."""
    from scipy.spatial import ConvexHull
    names = bones_ or [f'rib{i}_{s}' for i in range(1, 13) for s in 'LR'] + ['sternum']
    C = np.concatenate([B.get(n)[0] for n in names]); h = ConvexHull(C)
    N, D = h.equations[:, :3], h.equations[:, 3] - margin; return C.mean(0), N, D

def hull_rows(S0, c, N, D, keep_ends=True):
    """Radial (central) projection from c of row points that lie inside the offset hull onto its surface. The hull is
    convex, hence star-shaped from c: the projection is a homeomorphism of directions, so rows cannot cross each other."""
    from ql_param import BandInvalid
    S = S0.copy(); flat = S.reshape(-1, 3); v = flat - c
    if (np.linalg.norm(v, axis=1) < 1e-9).any(): raise BandInvalid('row node at the projection centre (undefined ray)')
    nv = v @ N.T; t = np.where(nv > 1e-12, -(c @ N.T + D)[None] / np.where(nv > 1e-12, nv, 1), np.inf).min(1)
    inside_ = t > 1.0
    if keep_ends:
        m = np.zeros(S.shape[:-1], bool); m[..., 0] = m[..., -1] = True; inside_ &= ~m.reshape(-1)
    flat[inside_] = c + v[inside_] * t[inside_, None]; S = flat.reshape(S.shape)
    if not np.all(np.isfinite(S)): raise BandInvalid('non-finite projected node')
    if (np.linalg.norm(np.diff(S, axis=-2), axis=-1) < 1e-7).any(): raise BandInvalid('distinct row nodes merged by projection (same ray)')
    return S

RIBCAGE = [f'rib{i}_{s}' for i in range(1, 13) for s in 'LR'] + ['sternum']
FAN_WRAP = {   # display wrap surface per fan (offset convex hull), chosen on the donor pose; None = straight rows
    'serratus_anterior': RIBCAGE,
    'pectoralis_major.sternocostal': RIBCAGE,
    'trapezius.transverse': RIBCAGE + ['scapula_L', 'scapula_R'] + [f'T{i}' for i in range(1, 13)] + [f'L{i}' for i in range(1, 6)],
}

def wrapped_fan_static(B, P, sp, side, nu=61, thickness=0.004):
    """Static donor-pose fan with rows radially projected onto the fan's offset hull (FAN_WRAP); returns
    (verts (1,V,3), faces, rows) or raises BandInvalid via geom_checks.fan_validity. Display only."""
    import geom_checks as GC
    from spine_param import _closed_slab
    from ql_param import BandInvalid
    S0 = straight_rows(P, sp, side, nu)
    hb = FAN_WRAP.get(sp['name'])
    S1 = S0 if hb is None else hull_rows(S0, *thorax_hull(B, bones_=hb))
    probs = GC.fan_validity(S1[None], [0])
    if probs: raise BandInvalid('; '.join(probs[:3]))
    v, f = _closed_slab(S1[None], np.full(S1.shape[0], thickness), np.array([-1.0, 0, 0])); return v, f, S1

# ---- continuous checks on actual segments / triangles (QA #8198650051, Nord #8198769973) -------------------------
def _bone_tris(B, bone):
    if not hasattr(B, '_tris'): B._tris = {}
    if bone not in B._tris:
        from scipy.spatial import cKDTree
        t, _ = BL.load_tris(f'{B.dir}/{stl_name(bone)}', B.T); c = t.mean(1)
        r = np.linalg.norm(t - c[:, None], axis=-1).max(1); B._tris[bone] = (t, cKDTree(c), float(r.max()))
    return B._tris[bone]

def _seg_tri_t(o, d, tri, eps=1e-12):
    """Moller-Trumbore, segments o + s d (s in [0,1]) against triangles: (nS, nT) hit mask and segment parameter."""
    v0, v1, v2 = tri[:, 0], tri[:, 1], tri[:, 2]; e1, e2 = v1 - v0, v2 - v0
    p = np.cross(d[:, None], e2[None]); det = np.einsum('stc,tc->st', p, e1); ok = np.abs(det) > eps
    inv = np.where(ok, 1.0 / np.where(ok, det, 1), 0); tv = o[:, None] - v0[None]
    u = np.einsum('stc,stc->st', tv, p) * inv; q = np.cross(tv, e1[None]); v = np.einsum('sc,stc->st', d, q) * inv
    t = np.einsum('tc,stc->st', e2, q) * inv
    tol = 1e-9                       # inclusive at triangle edges/vertices: a crossing through a shared edge must not vanish
    return ok & (u >= -tol) & (v >= -tol) & (u + v <= 1 + tol) & (t > eps) & (t < 1 - eps), t

def segments_cross_bone(B, A, Bp, bone, exclude=(), excl_r=0.006):
    """Exact test of segments A[i]->Bp[i] against the bone's triangle surface (no sampling). Surface crossings whose
    intersection point lies within excl_r of an `exclude` point (own original anchors: the end leaves its own bone
    there) are ignored. Returns the number of counted crossings per segment."""
    tris, kd, rmax = _bone_tris(B, bone); A = np.asarray(A, float); Bp = np.asarray(Bp, float); out = np.zeros(len(A), int)
    ex = np.array(exclude, float).reshape(-1, 3)
    for i, (a, b) in enumerate(zip(A, Bp)):
        m = 0.5 * (a + b); cand = kd.query_ball_point(m, 0.5 * np.linalg.norm(b - a) + rmax)
        if not cand: continue
        hit, t = _seg_tri_t(a[None], (b - a)[None], tris[cand])
        if not hit.any(): continue
        X = a + t[0][hit[0]][:, None] * (b - a)
        if len(ex): X = X[np.min(np.linalg.norm(X[:, None] - ex[None], axis=-1), axis=1) > excl_r]
        out[i] = len(X)
    return out

def polyline_crossings(B, pts, bones, own):
    """Consecutive-segment crossings of an actual polyline (route centerline or fan row) with bone surfaces.
    own: {bone: [anchor points]} (original anchors only). Returns {bone: crossing segments}."""
    pts = np.asarray(pts, float); res = {}
    for bone in bones:
        h = segments_cross_bone(B, pts[:-1], pts[1:], bone, exclude=own.get(bone, []))
        if h.any(): res[bone] = int(h.sum())
    return res

def slab_crossings(B, V, F, bones, own, excl_r=0.006):
    """Edges of the built slab (V (Nv,3), F) crossing bone surfaces, edges near own anchors skipped. One direction
    (slab edges vs bone triangles) - a bone poking through a slab face without any slab edge crossing is not caught."""
    E = np.unique(np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), axis=1), axis=0)
    return polyline_crossings_edges(B, V[E[:, 0]], V[E[:, 1]], bones, own, excl_r)

def polyline_crossings_edges(B, A, Bp, bones, own, excl_r=0.006):
    res = {}
    for bone in bones:
        h = segments_cross_bone(B, A, Bp, bone, exclude=own.get(bone, []), excl_r=excl_r)
        if h.any(): res[bone] = int(h.sum())
    return res

def inside_intervals(B, a, b, bone, step=0.00025):
    """Exact surface crossings of segment a->b split it into intervals; inside/outside alternates from the start
    point's status. For each inside interval: (t0, t1, max depth, length), depth by nearest facet at a 0.25 mm step
    WITHIN the exact interval (so an interval is never missed; its depth is approximate)."""
    tris, kd, rmax = _bone_tris(B, bone); a = np.asarray(a, float); b = np.asarray(b, float); L = np.linalg.norm(b - a)
    cand = kd.query_ball_point(0.5 * (a + b), 0.5 * L + rmax)
    ts = []
    if cand:
        hit, t = _seg_tri_t(a[None], (b - a)[None], tris[cand]); tt_ = np.sort(t[0][hit[0]])
        ts = [x for i_, x in enumerate(tt_) if i_ == 0 or x - tt_[i_ - 1] > 1e-7]     # one crossing per shared edge/vertex
    edges = [0.0] + list(ts) + [1.0]; ins = depth_of(B, a + 1e-6 * (b - a), bone) > 0; out = []
    for t0, t1 in zip(edges[:-1], edges[1:]):
        if ins and t1 > t0:
            n = max(2, int(np.ceil((t1 - t0) * L / step)) + 1); tt = np.linspace(t0, t1, n)
            ds = [depth_of(B, a + x * (b - a), bone) for x in tt]; k = int(np.argmax(ds))
            out.append((t0, t1, ds[k], (t1 - t0) * L, tt[k]))
        ins = not ins
    return out

def deep_intervals(B, pts, bones, own, depth=0.002, excl_r=0.006):
    """Polyline segments: inside-intervals deeper than `depth`, ignoring intervals that lie entirely within excl_r of
    an own original anchor on that bone. Returns (count, max depth mm, total deep length mm)."""
    pts = np.asarray(pts, float); n, dmax, Ltot = 0, 0.0, 0.0
    for bone in bones:
        ex = np.array(own.get(bone, []), float).reshape(-1, 3)
        for a, b in zip(pts[:-1], pts[1:]):
            for t0, t1, d, L, _ in inside_intervals(B, a, b, bone):
                if d <= depth: continue
                if len(ex):
                    q0, q1 = a + t0 * (b - a), a + t1 * (b - a)
                    if np.linalg.norm(ex - q0, axis=1).min() <= excl_r and np.linalg.norm(ex - q1, axis=1).min() <= excl_r: continue
                n += 1; dmax = max(dmax, d); Ltot += L
    return n, dmax * 1e3, Ltot * 1e3


def deep_interval_list(B, W, bones, own, depth=0.002, excl_r=0.006):
    """[(segment j, bone, deepest point, depth)] for exact inside-intervals deeper than `depth` (own-anchor intervals
    skipped). The single source for exact search and exact scoring."""
    W = np.asarray(W, float); res = []
    for j, (a, b) in enumerate(zip(W[:-1], W[1:])):
        for bone in bones:
            ex = np.array(own.get(bone, []), float).reshape(-1, 3)
            for t0, t1, d, L, tm in inside_intervals(B, a, b, bone):
                if d <= depth: continue
                q0, q1 = a + t0 * (b - a), a + t1 * (b - a)
                if len(ex) and np.linalg.norm(ex - q0, axis=1).min() <= excl_r and np.linalg.norm(ex - q1, axis=1).min() <= excl_r: continue
                res.append((j, bone, a + tm * (b - a), d))
    return res

def route_exact(B, P, path, side, bones, push_dir, passes=6, depth=0.002, excl_r=0.006, margin=0.003, max_push=0.04):
    """Like route(), but search and score both use exact surface crossings (deep_interval_list): one via per deep
    interval, at its deepest point, pushed along push_dir until `margin` outside all listed bones (exact check of the
    point only). A pass is kept only if the number of deep intervals drops and the route stays sane.
    Returns (path, added patches, n_via, remaining deep intervals)."""
    import spine_param as S
    e = np.array([0, 0, 1.0 if side == 'R' else -1.0]); u = np.asarray(push_dir, float); u = u / np.linalg.norm(u)
    cur, Q, added = list(path), dict(P), {}
    def score(Qx, px):
        W = np.array([np.asarray(Qx[S.key(b_, r, side)], float).mean(0) for b_, r in px])
        return deep_interval_list(B, W, bones, anchor_mask_points(Qx, px, side), depth, excl_r)
    hits = score(Q, cur)
    for _ in range(passes):
        if not hits: break
        newP, inserts = {}, {}
        for j, bone, q, d in hits:
            t = 0.0
            while t < max_push and any(inside(B, q, bb, -margin)[0] for bb in bones): q = q + 0.001 * u; t += 0.001
            if t >= max_push: continue
            n_ = 1
            while True:
                kk = S.key(bone, f'via:{path[0][0]}-{path[-1][0]}:{n_}', side)
                if kk not in Q and kk not in newP: break
                n_ += 1
            newP[kk] = q + np.linspace(-0.0025, 0.0025, 3)[:, None] * e
            inserts.setdefault(j, []).append((bone if len(kk) == 3 else bone.rsplit('_', 1)[0], kk[1], q))
        if not inserts: break
        W = [np.asarray(Q[S.key(b_, r, side)], float).mean(0) for b_, r in cur]; npth = [cur[0]]
        for j in range(len(cur) - 1):
            ins = sorted(inserts.get(j, []), key=lambda x: np.dot(x[2] - W[j], W[j + 1] - W[j]))
            npth.extend([(b_, r) for b_, r, _ in ins]); npth.append(cur[j + 1])
        Q2 = dict(Q); Q2.update(newP)
        if check_route(Q2, npth, side): break
        h2 = score(Q2, npth)
        if len(h2) >= len(hits): break
        cur, Q, hits = npth, Q2, h2; added.update(newP)
    return cur, added, sum(1 for b_, r in cur if r.startswith('via:')), len(hits)
