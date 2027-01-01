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

def depth_arr(B, pts, bone):
    """Vectorised depth_of for (N, 3) points."""
    from scipy.spatial import cKDTree
    cen, nrm, ar = B.get(bone)
    if not hasattr(B, '_kd'): B._kd = {}
    if bone not in B._kd: B._kd[bone] = cKDTree(cen)
    pts = np.asarray(pts, float); d, i = B._kd[bone].query(pts); return -np.einsum('ij,ij->i', pts - cen[i], nrm[i])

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
    """Triangle cache of a bone. Input-domain contract (QA #8230390781): faces with zero area or repeated vertices are
    REJECTED with an error (original face IDs are kept as file order); the donor audit found none (mesh_quality)."""
    if not hasattr(B, '_tris'): B._tris = {}
    if bone not in B._tris:
        from scipy.spatial import cKDTree
        t, _ = BL.load_tris(f'{B.dir}/{_stl_any(bone)}', B.T); c = t.mean(1)
        ar_ = 0.5 * np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1)
        L2_ = np.maximum.reduce([np.einsum('ij,ij->i', t[:, 1] - t[:, 0], t[:, 1] - t[:, 0]), np.einsum('ij,ij->i', t[:, 2] - t[:, 1], t[:, 2] - t[:, 1]), np.einsum('ij,ij->i', t[:, 0] - t[:, 2], t[:, 0] - t[:, 2])])
        bad = np.nonzero(ar_ <= 1e-12 * L2_)[0]
        if len(bad): raise ValueError(f'{bone}: {len(bad)} zero-area/repeated-vertex faces (first IDs {bad[:5].tolist()}); input rejected')
        r = np.linalg.norm(t - c[:, None], axis=-1).max(1); B._tris[bone] = (t, cKDTree(c), float(r.max()))
    return B._tris[bone]

def _seg_tri_t(o, d, tri, eps=1e-12, rel=1e-9):
    """Moller-Trumbore, segments o + s d (s in [0,1]) against triangles: (nS, nT) hit mask and segment parameter."""
    v0, v1, v2 = tri[:, 0], tri[:, 1], tri[:, 2]; e1, e2 = v1 - v0, v2 - v0
    # RELATIVE determinant test (QA #8234987398): |det| = |d||e1||e2| x (angle factors), so an absolute epsilon made
    # small facets or short segments look parallel; near-parallel = |det| <= rel x |d||e1||e2|
    p = np.cross(d[:, None], e2[None]); det = np.einsum('stc,tc->st', p, e1)
    sc = np.linalg.norm(d, axis=1)[:, None] * np.linalg.norm(np.cross(e1, e2), axis=1)[None]; ok = np.abs(det) > rel * sc   # |det|/(|d||n|) = sine of the segment-plane angle (QA #8244019423: not |e1||e2|)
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
            ds = depth_arr(B, a[None] + tt[:, None] * (b - a)[None], bone); k = int(np.argmax(ds))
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

def route_exact_multi(B, P, path, side, bones, push_dirs, depart_m=0.004, **kw):
    """route_exact for several candidate push directions; keeps the result with the fewest remaining deep intervals
    (ties: fewer via points). The candidates are display choices (e.g. posterior, lateral gutter), not mechanics."""
    best = None
    for u in push_dirs:
        r = route_exact(B, P, path, side, bones, u, **kw)
        if best is None or (r[3], r[2]) < (best[3], best[2]): best = r
        if best[3] == 0 and best[2] <= 1: break
    if best[3] and depart_m:
        # fibres leave an attachment away from its bone: departure via points at both ends, lifted along the surface
        # normal (bound to the anchor's own bone), then the same search. Kept only if it leaves fewer deep intervals.
        import spine_param as S
        from scipy.spatial import cKDTree
        if not hasattr(B, '_kd'): B._kd = {}
        e = np.array([0, 0, 1.0 if side == 'R' else -1.0]); Q = dict(P); npth = list(path)
        for end in (0, -1):
            b_, r_ = path[end]; slot = S.slot_of(b_, side); p0 = np.asarray(P[S.key(b_, r_, side)], float).mean(0)
            cen, nrm, ar = B.get(slot)
            if slot not in B._kd: B._kd[slot] = cKDTree(cen)
            q = p0 + depart_m * nrm[B._kd[slot].query(p0)[1]]
            kk = S.key(b_, f'via:depart:{path[0][0]}-{path[-1][0]}:{"a" if end == 0 else "b"}', side); Q[kk] = q + np.linspace(-0.0025, 0.0025, 3)[:, None] * e
            if end == 0: npth.insert(1, (b_, kk[1]))
            else: npth.insert(len(npth) - 1, (b_, kk[1]))
        if not check_route(Q, npth, side):
            for u in push_dirs:
                r = route_exact(B, Q, npth, side, bones, u, **kw)
                add = dict(r[1]); add.update({k: v for k, v in Q.items() if k not in P})
                r = (r[0], add, r[2], r[3])
                if (r[3], r[2]) < (best[3], best[2]): best = r
                if best[3] == 0: break
    return best

def route_exact(B, P, path, side, bones, push_dir, passes=6, depth=0.002, excl_r=0.006, margin=0.003, max_push=0.04):
    """Like route(), but search and score both use exact surface crossings (deep_interval_list): one via per deep
    interval, at its deepest point, pushed until `margin` outside all listed bones (exact check of the point only).
    push_dir: a vector, or 'normal' = the outward normal of the nearest facet of the bone the point is in.
    A pass is kept only if the number of deep intervals drops and the route stays sane.
    Returns (path, added patches, n_via, remaining deep intervals)."""
    import spine_param as S
    from scipy.spatial import cKDTree
    e = np.array([0, 0, 1.0 if side == 'R' else -1.0])
    def udir(q, bone):
        if isinstance(push_dir, str):
            cen, nrm, ar = B.get(bone)
            if bone not in B._kd: B._kd[bone] = cKDTree(cen)
            return nrm[B._kd[bone].query(q)[1]]
        v = np.asarray(push_dir, float); return v / np.linalg.norm(v)
    if not hasattr(B, '_kd'): B._kd = {}
    cur, Q, added = list(path), dict(P), {}
    def score(Qx, px):
        W = np.array([np.asarray(Qx[S.key(b_, r, side)], float).mean(0) for b_, r in px])
        return deep_interval_list(B, W, bones, anchor_mask_points(Qx, px, side), depth, excl_r)
    def robust(Qx, px):
        W = np.array([np.asarray(Qx[S.key(b_, r, side)], float).mean(0) for b_, r in px])
        return polyline_deep(B, W, bones, anchor_mask_points(Qx, px, side), depth, excl_r, per_bone=True)
    def load(r): return r.get('load_raw_mm', r['deep_len_mm'] + r['unknown_len_mm'])     # unrounded
    def clear_(r): return r.get('deep_cells', 0) == 0 and r.get('unknown_cells', 0) == 0
    def no_bone_worse(r2, r1):
        for bn, v in r2['per_bone'].items():
            o = r1['per_bone'].get(bn, dict(deep_len_mm=0.0, unknown_len_mm=0.0))
            if v['deep_len_mm'] + v['unknown_len_mm'] > o['deep_len_mm'] + o['unknown_len_mm'] + 1e-9: return False
        return True
    hits = score(Q, cur); rb = robust(Q, cur)
    if not hits and not clear_(rb):
        # UNKNOWN-only residual: use the deepest sampled inside point of each inside span as a candidate via
        W0 = np.array([np.asarray(Q[S.key(b_, r, side)], float).mean(0) for b_, r in cur])
        hits = deep_interval_list(B, W0, bones, anchor_mask_points(Q, cur, side), depth=depth - 0.0005, excl_r=excl_r)
    for _ in range(passes):
        if clear_(rb): break                                   # proven clear only (no deep or UNKNOWN cell)
        newP, inserts = {}, {}
        for j, bone, q, d in hits:
            t = 0.0; u = udir(q, bone)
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
        h2 = score(Q2, npth); rb2 = robust(Q2, npth)
        # accept only if the deep length drops and the peak does not grow (Nord #8202194151: fewer intervals can be worse)
        # accept only if deep+UNKNOWN drops, the peak does not grow and no single bone gets worse (Nord #8207816940)
        if not (load(rb2) < load(rb) and rb2['peak_mm'] <= rb['peak_mm'] + 1e-6 and no_bone_worse(rb2, rb)): break
        cur, Q, hits, rb = npth, Q2, h2, rb2; added.update(newP)
    rem = load(rb)
    if rem == 0 and not clear_(rb): rem = 1e-9                  # never report a false zero
    return cur, added, sum(1 for b_, r in cur if r.startswith('via:')), rem

def mesh_edges(F):
    return np.unique(np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), axis=1), axis=0)

def slab_deep_edges_v30(B, V, F, bones, own, depth=0.002, excl_r=0.006):
    """Built slab (V (Nv,3), F): its edges with an exact inside-interval deeper than `depth` in any bone (own-anchor
    intervals skipped). Edges whose midpoint is farther from a bone's facet centroids than half their length plus the
    bone's largest facet radius plus 1 mm cannot cross that bone and are skipped (pure pruning, same result).
    Returns (edges hit, edges, max depth mm)."""
    E = mesh_edges(F); A, Bp = V[E[:, 0]], V[E[:, 1]]; M = 0.5 * (A + Bp); hl = 0.5 * np.linalg.norm(Bp - A, axis=1)
    hitmask = np.zeros(len(E), bool); dmax = 0.0
    for bone in bones:
        tris, kd, rmax = _bone_tris(B, bone); d, _ = kd.query(M); cand = np.nonzero(d <= hl + rmax + 0.001)[0]
        ex = np.array(own.get(bone, []), float).reshape(-1, 3)
        for i in cand:
            a, b = A[i], Bp[i]
            for t0, t1, dd, L, tm in inside_intervals(B, a, b, bone):
                if dd <= depth: continue
                q0, q1 = a + t0 * (b - a), a + t1 * (b - a)
                if len(ex) and np.linalg.norm(ex - q0, axis=1).min() <= excl_r and np.linalg.norm(ex - q1, axis=1).min() <= excl_r: continue
                hitmask[i] = True; dmax = max(dmax, dd)
    return int(hitmask.sum()), len(E), dmax * 1e3

def bone_edges_through_slab(B, V, F, bones, own, excl_r=0.006, chunk=4000):
    """Reverse direction: bone triangle edges that cross slab triangles (a bone poking through a face without any slab
    edge crossing). Crossing points within excl_r of own anchors are ignored. Returns {bone: crossings}."""
    lo, hi = V.min(0) - 0.002, V.max(0) + 0.002; tri = V[F]; res = {}
    for bone in bones:
        t, kd, rmax = _bone_tris(B, bone); c = t.mean(1); m = np.all((c >= lo - rmax) & (c <= hi + rmax), axis=1)
        if not m.any(): continue
        tt = t[m]; Eb = np.concatenate([tt[:, [0, 1]], tt[:, [1, 2]], tt[:, [2, 0]]]); Eb = Eb.reshape(-1, 2, 3)
        ex = np.array(own.get(bone, []), float).reshape(-1, 3); n = 0
        for k in range(0, len(Eb), chunk):
            o = Eb[k:k + chunk, 0]; d = Eb[k:k + chunk, 1] - o
            hitm, tp = _seg_tri_t(o, d, tri)
            si, ti = np.nonzero(hitm)
            if not len(si): continue
            X = o[si] + tp[si, ti][:, None] * d[si]
            if len(ex): X = X[np.min(np.linalg.norm(X[:, None] - ex[None], axis=-1), axis=1) > excl_r]
            n += len(X)
        if n: res[bone] = n // 2 if n > 1 else n          # each bone edge is shared by two triangles
    return res

# ---- one-sided display volumes on real bones ----------------------------------------------------------------------
def band_midsurface(P, wps, side, ns_per_seg=6, row_step=None):
    """Static (donor pose) mid-surface of path_band: (R, K, 3); ns_per_seg rows per segment as in spine_param.path_band,
    or, with row_step, one row every row_step metres (denser display surface on real bones)."""
    import spine_param as S
    W = [np.asarray(P[S.key(b, r, side)], float) for b, r in wps]; segs = []
    for a, b in zip(W[:-1], W[1:]):
        n = ns_per_seg if row_step is None else max(2, int(np.ceil(np.linalg.norm(b.mean(0) - a.mean(0)) / row_step)) + 1)
        s = np.linspace(0, 1, n)[:, None, None]; seg = (1 - s) * a[None] + s * b[None]
        segs.append(seg if not segs else seg[1:])
    return np.concatenate(segs, 0)

def nearest_bone_normal(B, pts, bones):
    """Outward normal of the nearest facet over all listed bones, per point."""
    from scipy.spatial import cKDTree
    if not hasattr(B, '_kd'): B._kd = {}
    best_d = np.full(len(pts), np.inf); best_n = np.zeros((len(pts), 3))
    for bone in bones:
        cen, nrm, ar = B.get(bone)
        if bone not in B._kd: B._kd[bone] = cKDTree(cen)
        d, i = B._kd[bone].query(pts); m = d < best_d; best_d[m] = d[m]; best_n[m] = nrm[i[m]]
    return best_n, best_d

def _slab_mesh(S2, n, h):
    from spine_param import _closed_slab
    import ql_param as Q
    R = S2.shape[0]; outer = (S2 + h[..., None] * n).reshape(-1, 3)
    _, F = _closed_slab(S2[None], np.full(R, 1e-3), n.reshape(-1, 3).mean(0))
    V = np.concatenate([outer, S2.reshape(-1, 3)])
    if not Q.mesh_checks(V[None], F)['outward']: F = F[:, ::-1].copy()
    return V, F

class _RadKD:
    """Ball candidates for objects with individual radii: objects bucketed by radius (powers of two), one KD tree
    per bucket queried with that bucket's largest radius - exact superset of {j : |x - c_j| <= r_j + extra}."""
    def __init__(self, C, r):
        from scipy.spatial import cKDTree
        C = np.asarray(C, float); r = np.asarray(r, float); b = np.floor(np.log2(np.maximum(r, 1e-12))).astype(int); self.parts = []
        for k in np.unique(b):
            ix = np.nonzero(b == k)[0]; self.parts.append((cKDTree(C[ix]), ix, float(r[ix].max())))
    def pairs(self, X, extra):
        import itertools
        X = np.asarray(X, float); extra = np.broadcast_to(np.asarray(extra, float), (len(X),)); S_, T_ = [], []
        for kd, ix, rm in self.parts:
            cl = kd.query_ball_point(X, extra + rm); ln = np.fromiter(map(len, cl), int, len(cl))
            if ln.sum() == 0: continue
            S_.append(np.repeat(np.arange(len(X)), ln)); T_.append(ix[np.array(list(itertools.chain.from_iterable(cl)), int)])
        if not S_: return np.zeros(0, int), np.zeros(0, int)
        return np.concatenate(S_), np.concatenate(T_)

def _pair_hits(o, d, tri, eps=1e-12, tol=1e-9, rel=1e-9):
    """Segment o[i] + s d[i] (s in [0,1]) against triangle tri[i], decided by SIGNED PLANE DISTANCES (QA #8244019423:
    a determinant threshold scaled by edge lengths rejected real crossings of thin triangles):
      s0, s1 = signed distances of the two ends to the triangle plane, tau = rel x (|d| + perimeter) (permutation-invariant; >= the old rel x (|d|+|e1|+|e2|));
      both |s| <= tau            -> coplanar: exact in-plane clipping, overlap [t0, t1] -> boundary, disjoint -> none;
      same sign, both |s| > tau  -> no contact;
      otherwise the plane is crossed at t = s0 / (s0 - s1); barycentric membership of that point (dimensionless tol):
        interior and both |s| > tau -> STRICT hit;  on an edge/vertex, or an end on the plane -> boundary (UNKNOWN).
    Degenerate (zero-area) triangles cannot be decided: every candidate pair with one is boundary (UNKNOWN).
    Sets last_boundary, last_parallel (ill-conditioned: |s0 - s1| <= tau, not coplanar), last_coplanar, last_copl_t0/1."""
    o = np.asarray(o, float); d = np.asarray(d, float); v0, e1, e2 = tri[:, 0], tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    nrm = np.cross(e1, e2); nn = np.linalg.norm(nrm, axis=1); deg = nn <= 1e-300; nh = nrm / np.where(deg, 1.0, nn)[:, None]
    # permutation-invariant length scale (QA #8290034016): full perimeter, never smaller than the previous two-edge sum
    tau = rel * (np.linalg.norm(d, axis=1) + np.linalg.norm(e1, axis=1) + np.linalg.norm(e2, axis=1) + np.linalg.norm(e2 - e1, axis=1))
    tv = o - v0; s0 = np.einsum('ic,ic->i', tv, nh); s1 = np.einsum('ic,ic->i', tv + d, nh)
    on0, on1 = np.abs(s0) <= tau, np.abs(s1) <= tau; copl = ~deg & on0 & on1
    cross = ~deg & ~copl & ~((s0 > tau) & (s1 > tau)) & ~((s0 < -tau) & (s1 < -tau))
    den = s0 - s1; t = np.where(cross & (den != 0), s0 / np.where(den != 0, den, 1), np.nan); t = np.clip(t, 0.0, 1.0)
    X = o + np.nan_to_num(t)[:, None] * d; w = X - v0
    # barycentrics from cross products (Anatomy #8244990189: the Gram form d00*d11 - d01^2 cancels to 0 for very
    # skinny facets): w = u e1 + v e2  ->  u = (w x e2).n / |n|^2,  v = (e1 x w).n / |n|^2
    n2 = np.where(deg, 1.0, nn * nn)
    u = np.einsum('ic,ic->i', np.cross(w, e2), nrm) / n2; v = np.einsum('ic,ic->i', np.cross(e1, w), nrm) / n2
    # ill-conditioned membership (non-finite, or area below 1e-12 of |e1||e2|): UNKNOWN, never clear
    # permutation-invariant conditioning (QA #8285421490): the largest of the three corner edge-length products, so a
    # cyclic reindexing of the same face cannot change the verdict
    e3 = tri[:, 2] - tri[:, 1]; l1, l2, l3 = np.linalg.norm(e1, axis=1), np.linalg.norm(e2, axis=1), np.linalg.norm(e3, axis=1)
    ill = cross & (~np.isfinite(u) | ~np.isfinite(v) | (nn < 1e-12 * np.maximum.reduce([l1 * l2, l1 * l3, l2 * l3])))
    u = np.nan_to_num(u); v = np.nan_to_num(v)
    inn = cross & ~ill & (u >= -tol) & (v >= -tol) & (u + v <= 1 + tol)
    edge = (u <= tol) | (v <= tol) | (u + v >= 1 - tol)
    strict = inn & ~edge & ~on0 & ~on1
    c0 = np.full(len(t), np.nan); c1 = np.full(len(t), np.nan); ic = np.nonzero(copl)[0]
    if len(ic):      # in-plane clipping by the three edge half-planes
        lo_ = np.zeros(len(ic)); hi_ = np.ones(len(ic)); T_ = tri[ic]; o_ = o[ic]; d_ = d[ic]; n_ = nh[ic]; tl = tol * (tau[ic] / rel)
        for a, b, c in ((0, 1, 2), (1, 2, 0), (2, 0, 1)):
            ed = T_[:, b] - T_[:, a]; m = np.cross(n_, ed); sg = np.sign(np.einsum('ic,ic->i', T_[:, c] - T_[:, a], m)); m = m * sg[:, None]
            m = m / np.maximum(np.linalg.norm(m, axis=1), 1e-300)[:, None]
            f0 = np.einsum('ic,ic->i', o_ - T_[:, a], m) + tl; f1 = np.einsum('ic,ic->i', d_, m)
            pos = f1 > 0; neg = f1 < 0; zer = ~pos & ~neg; r = np.where(f1 != 0, -f0 / np.where(f1 != 0, f1, 1), 0)
            lo_ = np.where(pos, np.maximum(lo_, r), lo_); hi_ = np.where(neg, np.minimum(hi_, r), hi_); hi_ = np.where(zer & (f0 < 0), -1.0, hi_)
        keep = hi_ >= lo_; c0[ic[keep]] = lo_[keep]; c1[ic[keep]] = hi_[keep]; copl = copl.copy(); copl[ic[~keep]] = False
    _pair_hits.last_coplanar = copl; _pair_hits.last_copl_t0 = c0; _pair_hits.last_copl_t1 = c1
    _pair_hits.last_parallel = cross & (np.abs(den) <= tau)
    _pair_hits.last_ill = ill
    _pair_hits.last_boundary = (inn & ~strict) | copl | deg | ill
    return strict, np.where(np.isnan(t), np.inf, t)

def _segs_cross(A0, A1, tris, kd=None, rmax=None, chunk=4000, split=False):
    """Exact: does segment A0[i] -> A1[i] cross any of `tris`? Candidates: triangles whose centroid lies within
    (half segment length + the triangle's own centroid radius) of the segment midpoint (_RadKD, exact superset);
    all (segment, triangle) pairs then tested at once. kd/rmax are accepted for compatibility and not needed.
    With split=True returns (strict, boundary_only) (Anatomy #8240261304): strict = the segment meets the INTERIOR
    of some triangle (a proven surface crossing); boundary_only = every contact is at a triangle edge or vertex
    (tangency OR vertex entry - not decidable here, reported as UNKNOWN contact). Otherwise returns any-contact."""
    A0 = np.asarray(A0, float); A1 = np.asarray(A1, float); st = np.zeros(len(A0), bool); bd = np.zeros(len(A0), bool)
    if len(A0) and len(tris):
        c = tris.mean(1); rk = _RadKD(c, np.linalg.norm(tris - c[:, None], axis=-1).max(1))
        mid = 0.5 * (A0 + A1); hl = 0.5 * np.linalg.norm(A1 - A0, axis=1)
        for k0 in range(0, len(A0), chunk):
            si, ti = rk.pairs(mid[k0:k0 + chunk], hl[k0:k0 + chunk])
            if not len(si): continue
            g = si + k0; hit, _ = _pair_hits(A0[g], A1[g] - A0[g], tris[ti]); bnd = _pair_hits.last_boundary
            st[np.unique(g[hit & ~bnd])] = True; bd[np.unique(g[bnd])] = True
    bd &= ~st
    return (st, bd) if split else (st | bd)

def _excused_pairs(X0, X1, ex, r):
    """A segment is excused from an own-bone contact only if it lies wholly inside ONE own-anchor ball: both ends
    within r of the same anchor (a ball is convex). Ends in two different balls do not excuse the uncovered middle
    (Anatomy #8240261304, the #8200191838 class)."""
    if not len(ex): return np.zeros(len(X0), bool)
    d0 = np.linalg.norm(X0[:, None] - ex[None], axis=-1) <= r; d1 = np.linalg.norm(X1[:, None] - ex[None], axis=-1) <= r
    return (d0 & d1).any(1)

MESH_PARITY_DIRS = ((1.0, 0.37, 0.11), (-0.21, 1.0, 0.43), (0.3, -0.5, 1.0), (-0.77, -0.29, 0.53), (0.41, 0.83, -0.62))

def _mesh_parity(tri, pts, dirs=MESH_PARITY_DIRS, cache=None, key=None, need=2):
    """Exact point-in-closed-mesh by ray parity. Ray candidates found exactly by projecting the mesh along the ray
    (_RadKD on projected centroids with each triangle's own projected radius); (point, triangle) pairs tested at once
    with a RELATIVE determinant test. A ray is UNDECIDED for a point if any candidate is near-parallel to it
    (QA #8234987398) or if the ray touches a triangle EDGE or VERTEX or starts on a face (QA #8236407481: tangencies
    are not crossings, so they never decide). A decided ray counts genuine interior crossings, which for a closed mesh
    give exact parity. Decision: at least `need` decided rays and ALL decided rays agree; otherwise UNKNOWN
    (_mesh_parity.last_unknown) - returned as not-inside, callers report it. Returns inside mask."""
    pts = np.atleast_2d(np.asarray(pts, float))
    if not len(pts): _mesh_parity.last_unknown = np.zeros(0, bool); return np.zeros(0, bool)
    L = float(np.linalg.norm(np.ptp(np.concatenate([tri.reshape(-1, 3), pts]), axis=0))) + 0.01
    vin = np.zeros(len(pts), int); vout = np.zeros(len(pts), int)
    for d in dirs:
        d = np.asarray(d, float); d = d / np.linalg.norm(d); ck = None if cache is None else (key, tuple(np.round(d, 9)))
        if ck is not None and ck in cache: u, v, rk = cache[ck]
        else:
            u = np.cross(d, [0.0, 0.0, 1.0] if abs(d[2]) < 0.9 else [1.0, 0.0, 0.0]); u /= np.linalg.norm(u); v = np.cross(d, u)
            T2 = np.stack([tri @ u, tri @ v], -1); c2 = T2.mean(1); rk = _RadKD(c2, np.linalg.norm(T2 - c2[:, None], axis=-1).max(1) + 1e-12 * L)
            if ck is not None: cache[ck] = (u, v, rk)
        for k0 in range(0, len(pts), 4000):
            Pc = pts[k0:k0 + 4000]; si, ti = rk.pairs(np.stack([Pc @ u, Pc @ v], -1), 0.0); par = np.zeros(len(Pc), bool); und = np.zeros(len(Pc), bool)
            if len(si):
                hit, _ = _pair_hits(Pc[si], np.repeat((d * L)[None], len(si), 0), tri[ti])
                und[np.unique(si[_pair_hits.last_parallel | _pair_hits.last_boundary])] = True
                par = np.bincount(si[hit], minlength=len(Pc)) % 2 == 1
            vin[k0:k0 + len(Pc)] += par & ~und; vout[k0:k0 + len(Pc)] += ~par & ~und
    inside = (vin >= need) & (vout == 0); outside = (vout >= need) & (vin == 0)
    _mesh_parity.last_unknown = ~inside & ~outside
    return inside

def _parity_inside(B, bone, pts):
    """Exact membership of points in a bone solid (_mesh_parity on its triangles, projection KD cached on B)."""
    tris, _, _ = _bone_tris(B, bone)
    if not hasattr(B, '_proj'): B._proj = {}
    return _mesh_parity(tris, pts, cache=B._proj, key=bone)

def _orient_probe(B, S2, n, h, near, own, excl_r=0.006):
    """Exact admissibility of one extrusion sign against the bone SOLIDS (QA #8232005248, Nord #8232369129,
    #8233015998, QA #8233475489, Anatomy #8240261304). Separate fields:
    *_strict   - PROVEN crossings: extrusion rods / slab edges (with an outer vertex) meeting a bone triangle interior,
                 and bone edges meeting a slab triangle interior;
    *_boundary - contacts only at triangle edges/vertices (tangency or vertex entry): UNKNOWN, not proven;
    contained  - bone vertices strictly inside the closed slab; outer_in_bone - outer vertices inside a bone solid;
    parity_unknown - membership tests left undecided; clearance - smallest exact outer-vertex distance to the bones.
    Own-bone contact is excused only for segments wholly inside one own-anchor ball (_excused_pairs) and for points
    within excl_r of an own anchor (as in bone_vertices_in_slab)."""
    from scipy.spatial import cKDTree
    R, K, _ = S2.shape; P_ = S2.reshape(-1, 3); nf = n.reshape(-1, 3); hv = np.broadcast_to(h, (R, K)).reshape(-1)
    outer = P_ + hv[:, None] * nf; V, F = _slab_mesh(S2, n, np.broadcast_to(h, (R, K)))
    E = np.unique(np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), axis=1), axis=0); E = E[(E < R * K).any(1)]
    rs, rb = np.zeros(len(P_), bool), np.zeros(len(P_), bool); es, eb = np.zeros(len(E), bool), np.zeros(len(E), bool); clr = np.inf
    for bone in near:
        tris, kd, rmax = _bone_tris(B, bone); ex = np.array(own.get(bone, []), float).reshape(-1, 3)
        for S_, B_, A0, A1 in ((rs, rb, P_, outer), (es, eb, V[E[:, 0]], V[E[:, 1]])):
            ok = np.nonzero(~_excused_pairs(A0, A1, ex, excl_r))[0]
            st, bd = _segs_cross(A0[ok], A1[ok], tris, split=True); S_[ok] |= st; B_[ok] |= bd
        clr = min(clr, float(surface_dist(B, bone, outer).min()))
    rb &= ~rs; eb &= ~es
    cont = bone_vertices_in_slab(B, V, F, near, own, depth=0.0, excl_r=excl_r); unk_c = int(getattr(bone_vertices_in_slab, 'last_unknown', 0))
    stri = V[F]; srad = float(np.linalg.norm(stri - stri.mean(1)[:, None], axis=-1).max()); skd = cKDTree(stri.mean(1))
    lo, hi = V.min(0), V.max(0); bes = beb = 0; inbone = np.zeros(len(outer), bool); unk_o = np.zeros(len(outer), bool)
    for bone in near:
        tris, kd, rmax = _bone_tris(B, bone); ex = np.array(own.get(bone, []), float).reshape(-1, 3)
        c = tris.mean(1); sel = np.all((c >= lo - rmax) & (c <= hi + rmax), axis=1)
        if sel.any():   # only triangles that can reach a slab triangle (centroid distance bound srad + rmax)
            ix = np.nonzero(sel)[0]; dd, _ = skd.query(c[ix]); sel = np.zeros(len(c), bool); sel[ix[dd <= srad + rmax]] = True
        if sel.any():
            Eb = np.concatenate([tris[sel][:, [0, 1]], tris[sel][:, [1, 2]], tris[sel][:, [2, 0]]])
            flip = (Eb[:, 0, 0] > Eb[:, 1, 0]) | ((Eb[:, 0, 0] == Eb[:, 1, 0]) & ((Eb[:, 0, 1] > Eb[:, 1, 1]) | ((Eb[:, 0, 1] == Eb[:, 1, 1]) & (Eb[:, 0, 2] > Eb[:, 1, 2]))))
            Eb[flip] = Eb[flip][:, ::-1]; Eb = np.unique(Eb.reshape(-1, 6), axis=0).reshape(-1, 2, 3)
            Eb = Eb[~_excused_pairs(Eb[:, 0], Eb[:, 1], ex, excl_r)]
            st, bd = _segs_cross(Eb[:, 0], Eb[:, 1], stri, split=True); bes += int(st.sum()); beb += int(bd.sum())
        blo, bhi = tris.reshape(-1, 3).min(0), tris.reshape(-1, 3).max(0); m = np.nonzero(np.all((outer >= blo) & (outer <= bhi), axis=1))[0]
        if len(ex) and len(m): m = m[np.min(np.linalg.norm(outer[m][:, None] - ex[None], axis=-1), axis=1) > excl_r]
        if len(m):
            votes = _parity_inside(B, bone, outer[m]); inbone[m] |= votes; unk_o[m] |= _mesh_parity.last_unknown
    return dict(rods_strict=int(rs.sum()), rods_boundary=int(rb.sum()), edges_strict=int(es.sum()), edges_boundary=int(eb.sum()),
                bone_edges_strict=bes, bone_edges_boundary=beb, contained=int(sum(cont.values())),
                outer_in_bone=int(inbone.sum()), parity_unknown=int(unk_o.sum()) + unk_c, clearance=clr)

PROVEN = ('rods_strict', 'edges_strict', 'bone_edges_strict', 'contained', 'outer_in_bone')
UNPROVEN = ('rods_boundary', 'edges_boundary', 'bone_edges_boundary', 'parity_unknown')

def sheet_normal(S2, smooth=2):
    """Unit normal field of the sheet S2 (R, K, 3) (cross of the column and row gradients), lightly smoothed; the
    global sign is NOT chosen here (outward_slab tests both)."""
    R, K, _ = S2.shape
    du = np.gradient(S2, axis=1) if K > 1 else np.zeros_like(S2); dr = np.gradient(S2, axis=0) if R > 1 else np.zeros_like(S2)
    n = np.cross(du, dr); n = n / np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-15)
    for _ in range(smooth):                      # smoothing commutes with the global sign
        n[1:-1] = 0.5 * n[1:-1] + 0.25 * (n[:-2] + n[2:])
        if K > 2: n[:, 1:-1] = 0.5 * n[:, 1:-1] + 0.25 * (n[:, :-2] + n[:, 2:])
        n /= np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-12)
    return n

def orient_events(B, S2, n, h, near, own, excl_r=0.006):
    """PRIVATE event export for one extrusion sign (Anatomy #8240261304): every contact behind _orient_probe, per
    bone, with category and IDs. Returns a list of dicts:
      kind      rod | slab_edge | bone_edge | contained | outer_in_bone
      category  strict (triangle interior) | boundary (edge/vertex only: UNKNOWN) | inside (solid membership)
      bone, own_bone (the muscle's own bone), excused (inside one own-anchor ball - listed, not counted)
      seg       sheet vertex (rod); slab edge (vertex pair); bone_edge: [triangle, local edge, key_a, key_b] - the last two
                are a CANONICAL edge key shared by both incident faces (count unique edges by it, not rows); contained:
                vertex key, with 'native' = [triangle, corner] of its first occurrence in the file
      face      bone triangle id (file order) for rod/slab_edge; SLAB triangle id for bone_edge; t; point (3,) world metres
      depth     exact distance for inside events with depth_type: contained -> to the slab surface, outer_in_bone ->
                to the bone surface (different quantities, do not mix). One segment may give several rows (one per
                triangle met): aggregate by unique segment.
    Diagnostic only: no footprint is known, so 'own_bone' is not an attachment footprint."""
    R, K, _ = S2.shape; P_ = S2.reshape(-1, 3); hv = np.broadcast_to(h, (R, K)); outer = (S2 + hv[..., None] * n).reshape(-1, 3)
    V, F = _slab_mesh(S2, n, hv); stri = V[F]
    E = np.unique(np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), axis=1), axis=0); E = E[(E < R * K).any(1)]
    ev = []
    def pair_events(A0, A1, tris, kind, bone, own_b, exc, segid):
        c = tris.mean(1); rk = _RadKD(c, np.linalg.norm(tris - c[:, None], axis=-1).max(1))
        for k0 in range(0, len(A0), 200):            # chunked: bounded memory
          si, ti = rk.pairs(0.5 * (A0[k0:k0 + 200] + A1[k0:k0 + 200]), 0.5 * np.linalg.norm(A1[k0:k0 + 200] - A0[k0:k0 + 200], axis=1))
          if not len(si): continue
          si = si + k0; hit, t = _pair_hits(A0[si], A1[si] - A0[si], tris[ti]); bnd = _pair_hits.last_boundary
          cp, ct0, ct1 = _pair_hits.last_coplanar, _pair_hits.last_copl_t0, _pair_hits.last_copl_t1
          for j in np.nonzero(hit | bnd)[0]:
            i = si[j]
            if cp[j]:   # coplanar overlap: an interval, no single contact point (Anatomy #8242829873)
                ev.append(dict(kind=kind, category='boundary', contact='coplanar_interval', bone=bone, own_bone=own_b, excused=bool(exc[i]),
                               seg=segid(i), face=int(ti[j]), t=None, point=None, interval=[float(ct0[j]), float(ct1[j])]))
            else:
                ev.append(dict(kind=kind, category='boundary' if bnd[j] else 'strict', contact='point', bone=bone, own_bone=own_b, excused=bool(exc[i]),
                               seg=segid(i), face=int(ti[j]), t=float(t[j]), point=(A0[i] + t[j] * (A1[i] - A0[i])).tolist()))
    for bone in near:
        tris, kd, rmax = _bone_tris(B, bone); ex = np.array(own.get(bone, []), float).reshape(-1, 3); own_b = bool(len(ex))
        pair_events(P_, outer, tris, 'rod', bone, own_b, _excused_pairs(P_, outer, ex, excl_r), lambda i: int(i))
        A0, A1 = V[E[:, 0]], V[E[:, 1]]
        pair_events(A0, A1, tris, 'slab_edge', bone, own_b, _excused_pairs(A0, A1, ex, excl_r), lambda i: [int(E[i, 0]), int(E[i, 1])])
        U, inv = np.unique(tris.reshape(-1, 3), axis=0, return_inverse=True); inv = inv.reshape(-1, 3)   # vertex key = index in sorted unique coordinates
        Eb = np.concatenate([np.stack([tris[:, a], tris[:, b]], 1) for a, b in ((0, 1), (1, 2), (2, 0))]); eid = np.concatenate([np.stack([np.arange(len(tris)), np.full(len(tris), k)], 1) for k in range(3)])
        lo, hi = V.min(0), V.max(0); m = np.all((Eb.min(1) <= hi) & (Eb.max(1) >= lo), axis=1); Eb, eid = Eb[m], eid[m]
        if len(Eb):   # only bone edges that can reach a slab triangle (memory bound; same superset rule as _segs_cross)
            from scipy.spatial import cKDTree
            sc = stri.mean(1); srad = float(np.linalg.norm(stri - sc[:, None], axis=-1).max())
            dd, _ = cKDTree(sc).query(0.5 * (Eb[:, 0] + Eb[:, 1])); m = dd <= srad + 0.5 * np.linalg.norm(Eb[:, 1] - Eb[:, 0], axis=1); Eb, eid = Eb[m], eid[m]
        LOC = ((0, 1), (1, 2), (2, 0))
        def ekey(i):   # native (triangle, local edge) + canonical edge key (sorted vertex keys) shared by incident faces
            tr, k = int(eid[i, 0]), int(eid[i, 1]); a, b = sorted((int(inv[tr, LOC[k][0]]), int(inv[tr, LOC[k][1]]))); return [tr, k, a, b]
        if len(Eb): pair_events(Eb[:, 0], Eb[:, 1], stri, 'bone_edge', bone, own_b, _excused_pairs(Eb[:, 0], Eb[:, 1], ex, excl_r), ekey)
        first = np.full(len(U), -1); fl = inv.reshape(-1); order = np.argsort(fl, kind='stable'); fu, fi = np.unique(fl[order], return_index=True); first[fu] = order[fi]
        mm = np.nonzero(np.all((U >= lo) & (U <= hi), axis=1))[0]
        if len(mm):
            ins = _mesh_parity(stri, U[mm]); unk = _mesh_parity.last_unknown
            for k in np.nonzero(ins | unk)[0]:
                p = U[mm[k]]; exc = bool(len(ex)) and bool(np.min(np.linalg.norm(ex - p, axis=1)) <= excl_r)
                ev.append(dict(kind='contained', category='inside' if ins[k] else 'unknown', bone=bone, own_bone=own_b, excused=exc,
                               seg=int(mm[k]), native=[int(first[mm[k]] // 3), int(first[mm[k]] % 3)], face=None, t=None, point=p.tolist(),
                               depth=float(pt_tris_dist(p, stri).min()), depth_type='to_slab_surface'))
        blo, bhi = tris.reshape(-1, 3).min(0), tris.reshape(-1, 3).max(0); mo = np.nonzero(np.all((outer >= blo) & (outer <= bhi), axis=1))[0]
        if len(mo):
            ins = _parity_inside(B, bone, outer[mo]); unk = _mesh_parity.last_unknown
            for k in np.nonzero(ins | unk)[0]:
                p = outer[mo[k]]; exc = bool(len(ex)) and bool(np.min(np.linalg.norm(ex - p, axis=1)) <= excl_r)
                ev.append(dict(kind='outer_in_bone', category='inside' if ins[k] else 'unknown', bone=bone, own_bone=own_b, excused=exc,
                               seg=int(mo[k]), face=None, t=None, point=p.tolist(), depth=float(surface_dist(B, bone, p[None])[0]), depth_type='to_bone_surface'))
    return ev

def outward_slab(B, S2, h, bones, smooth=2, own=None):
    """Closed display volume whose INNER face is exactly the mid-surface S2 (R, K, 3) - no re-offset, so vertices
    held during lifting are not moved by extrusion (Nord #8223251813) - and whose outer face lies h away (per row (R,)
    or per vertex (R, K)) along the sheet's OWN unit normal (a proper offset surface; the nearest-bone normal used
    before switched between bones and made the outer face cross itself).
    Orientation (QA #8232005248, Nord #8232369129): BOTH signs of the sheet normal are built and tested exactly against
    the bone solids (_orient_probe: crossing rods, crossing slab edges, bone vertices contained in the slab); the sign
    with fewer violations wins, then the larger clearance; both violated -> status 'blocked'; equal -> 'ambiguous'. No
    physiological direction is inferred from proximity (the nearest-centroid vote of v4.2 depended on tessellation).
    The decision is in outward_slab.last_orient. Faces oriented outward."""
    own = {} if own is None else own
    R, K, _ = S2.shape; P_ = S2.reshape(-1, 3); n = sheet_normal(S2, smooth)
    h = np.asarray(h, float); h = h[:, None] if h.ndim == 1 else h          # per row (R,) or per vertex (R, K)
    hv = np.broadcast_to(h, (R, K)).reshape(-1); nf = n.reshape(-1, 3)
    near = bones_near(B, np.concatenate([P_ - hv[:, None] * nf, P_ + hv[:, None] * nf]), bones)
    pr = {sg: _orient_probe(B, S2, sg * n, h, near, own) for sg in (1.0, -1.0)}
    bad = {sg: sum(pr[sg][k] for k in PROVEN) for sg in pr}; unk = {sg: sum(pr[sg][k] for k in UNPROVEN) for sg in pr}
    cp, cm = pr[1.0]['clearance'], pr[-1.0]['clearance']; known = np.isfinite(cp) and np.isfinite(cm)
    # missing clearance (no bone near either side, QA #8233475489) is NOT a geometric decision: tie -> ambiguous
    if bad[1.0] != bad[-1.0]: sgn = 1.0 if bad[1.0] < bad[-1.0] else -1.0
    elif bad[1.0] == 0 and known and abs(cp - cm) > 1e-9: sgn = 1.0 if cp > cm else -1.0
    else: sgn = 1.0
    tied = bad[1.0] == bad[-1.0] and (bad[1.0] > 0 or not known or abs(cp - cm) <= 1e-9)
    status = 'blocked' if min(bad.values()) > 0 else ('ambiguous' if tied else 'clear')
    if status == 'clear' and unk[sgn] > 0: status = 'unknown'      # unproven contact / undecided membership on the chosen side
    rd = lambda c: round(c * 1e3, 3) if np.isfinite(c) else None
    outward_slab.last_orient = dict(status=status, sign=int(sgn), blocked_pos=bad[1.0], blocked_neg=bad[-1.0], unknown_pos=unk[1.0], unknown_neg=unk[-1.0],
                                    pos={k: (rd(v) if k == 'clearance' else v) for k, v in pr[1.0].items()},
                                    neg={k: (rd(v) if k == 'clearance' else v) for k, v in pr[-1.0].items()})
    return _slab_mesh(S2, sgn * n, np.broadcast_to(h, (R, K)))

def _pt_tri_dist(p, t):
    """Exact distance from point p to triangle t (3, 3) (Ericson, closest point on triangle)."""
    a, b, c = t; ab, ac, ap = b - a, c - a, p - a; d1, d2 = ab @ ap, ac @ ap
    if d1 <= 0 and d2 <= 0: return float(np.linalg.norm(ap))
    bp = p - b; d3, d4 = ab @ bp, ac @ bp
    if d3 >= 0 and d4 <= d3: return float(np.linalg.norm(bp))
    vc = d1 * d4 - d3 * d2
    if vc <= 0 and d1 >= 0 and d3 <= 0: return float(np.linalg.norm(p - (a + d1 / (d1 - d3) * ab)))
    cp = p - c; d5, d6 = ab @ cp, ac @ cp
    if d6 >= 0 and d5 <= d6: return float(np.linalg.norm(cp))
    vb = d5 * d2 - d1 * d6
    if vb <= 0 and d2 >= 0 and d6 <= 0: return float(np.linalg.norm(p - (a + d2 / (d2 - d6) * ac)))
    va = d3 * d6 - d5 * d4
    if va <= 0 and (d4 - d3) >= 0 and (d5 - d6) >= 0:
        w = (d4 - d3) / ((d4 - d3) + (d5 - d6)); return float(np.linalg.norm(p - (b + w * (c - b))))
    den = 1.0 / (va + vb + vc); v = vb * den; w = vc * den; return float(np.linalg.norm(p - (a + ab * v + ac * w)))

def bone_vertices_in_slab(B, V, F, bones, own, depth=0.002, excl_r=0.006):
    """Reverse check: bone surface vertices that lie inside the closed slab volume (exact ray parity against slab
    triangles) and deeper than `depth` from the slab's surface; vertices within excl_r of own anchors skipped."""
    tri = V[F]; lo, hi = V.min(0), V.max(0); res = {}; bone_vertices_in_slab.last_unknown = 0
    from scipy.spatial import cKDTree
    kd = cKDTree(tri.mean(1))
    for bone in bones:
        t, _, _ = _bone_tris(B, bone); P_ = np.unique(t.reshape(-1, 3), axis=0)
        P_ = P_[np.all((P_ >= lo) & (P_ <= hi), axis=1)]
        if not len(P_): continue
        ex = np.array(own.get(bone, []), float).reshape(-1, 3)
        if len(ex): P_ = P_[np.min(np.linalg.norm(P_[:, None] - ex[None], axis=-1), axis=1) > excl_r]
        if not len(P_): continue
        inside_ = _mesh_parity(tri, P_)            # exact parity, majority of decided rays; UNKNOWN counted
        bone_vertices_in_slab.last_unknown += int(_mesh_parity.last_unknown.sum())
        if not inside_.any(): continue
        if depth <= 0: res[bone] = int(inside_.sum()); continue      # containment only: no depth needed
        # globally exact distance to the slab surface (QA #8222200705): shortlist, then every slab triangle whose
        # centroid lies within (best + largest slab-triangle radius) is refined exactly
        Pi = P_[inside_]; tc = tri.mean(1); trad = float(np.linalg.norm(tri - tc[:, None], axis=-1).max()); dd = np.empty(len(Pi))
        for q_i, p in enumerate(Pi):
            _, idx = kd.query(p, k=min(8, len(tri))); best = pt_tris_dist(p, tri[np.atleast_1d(idx)]).min()
            cand = kd.query_ball_point(p, best + trad); dd[q_i] = pt_tris_dist(p, tri[cand]).min() if cand else best
        n = int((dd > depth).sum())
        if n: res[bone] = n
    return res

def lift_surface(B, S2, bones, own, clear=0.0005, keep_r=0.006, rounds=5, no_regress=False):
    """Display surface (R, K, 3): vertices inside or closer than `clear` to any listed bone are moved along the
    nearest bone's outward normal to `clear` outside; rounds of light row smoothing and re-lifting, the last round only
    lifts. Contract (QA #8220664370, Nord #8220829680, Anatomy #8222277780): vertices initially within keep_r of an
    original anchor - identified ONCE by their indices in S2, not re-evaluated by distance - stay FIXED through every
    lift and smoothing pass, for controlled regression. This keep_r zone is a DIAGNOSTIC exclusion (role C), not an
    anatomical attachment footprint and not a physiological constraint; frozen vertices are still checked against
    every other bone, and an exclusion excuses contact only with the anchor's own bone. With no_regress, a row whose
    deep/UNKNOWN cell count got worse than before lifting is restored to its pre-lift position (the whole slab is then
    rebuilt and checked by the caller). Display only."""
    S = S2.copy(); R, K, _ = S.shape
    exall = np.concatenate([np.array(v, float).reshape(-1, 3) for v in own.values()]) if own else np.zeros((0, 3))
    flat0 = S2.reshape(-1, 3)
    frozen = np.zeros(len(flat0), bool) if not len(exall) else (np.min(np.linalg.norm(flat0[:, None] - exall[None], axis=-1), axis=1) <= keep_r)
    frozen = frozen.reshape(R, K)
    def lift_once():  # noqa
        flat = S.reshape(-1, 3); moved = 0; fz = frozen.reshape(-1)
        for _ in range(6):
            n, _ = nearest_bone_normal(B, flat, bones)
            dep = np.max(np.stack([depth_arr(B, flat, b) for b in bones]), axis=0)
            m = (dep > -clear) & ~fz
            if not m.any(): break
            flat[m] += (dep[m] + clear + 1e-4)[:, None] * n[m]; moved += int(m.sum())
        return moved
    for r in range(rounds + 1):
        mv = lift_once()
        if r == rounds or mv == 0: break
        sm = 0.5 * S[1:-1] + 0.25 * (S[:-2] + S[2:]); keep = frozen[1:-1]
        S[1:-1] = np.where(keep[..., None], S[1:-1], sm)
    if no_regress:
        def cells(row):
            q = polyline_deep(B, row, bones, own); return q.get('deep_cells', 0) + q.get('unknown_cells', 0)
        for i in range(R):
            if cells(S[i]) > cells(S2[i]): S[i] = S2[i]
    return S

def bones_near(B, V, bones, pad=0.003):
    lo, hi = V.min(0) - pad, V.max(0) + pad; out = []
    for b in bones:
        t, kd, rmax = _bone_tris(B, b); bl, bh = t.reshape(-1, 3).min(0), t.reshape(-1, 3).max(0)
        if np.all(bh >= lo) and np.all(bl <= hi): out.append(b)
    return out

def display_volume(B, S2raw, h, bones, own, clears=(0.0005, 0.001, 0.002, 0.003), lift_rounds=(5, 10), no_regress=False):
    """Display volume on real bones: lift the mid-surface off bone (lift_surface), grow the thickness outward
    (outward_slab), then check folds (fan_validity), slab edges with exact inside-intervals > 2 mm, and bone vertices
    inside the volume. Tries increasing clearances; returns the first clean result, else the one with fewest problems.
    Returns (V, F, report)."""
    import geom_checks as GC
    best = None
    for c, lr in [(c, lr) for lr in lift_rounds for c in clears]:
        S2 = lift_surface(B, S2raw, bones, own, clear=c, rounds=lr, no_regress=no_regress); V, F = outward_slab(B, S2, h, bones, own=own); nb = bones_near(B, V, bones)
        fold = len(GC.fan_validity(S2[None], [0])); de = slab_deep_edges(B, V, F, nb, own); ue = getattr(slab_deep_edges, 'last_unknown', 0)
        bv = bone_vertices_in_slab(B, V, F, nb, own); sd = shell_diagnostics(V, F)
        orient = dict(outward_slab.last_orient)
        rep = dict(clear_mm=c * 1e3, lift_rounds=lr, folds=fold, deep_edges=de[0], unknown_edges=int(ue), **sd, orient=orient,
                   unknown_any_edges=int(getattr(slab_deep_edges, 'last_unknown_any', 0)), edges=de[1], max_depth_mm=round(float(de[2]), 2), bone_verts_inside=int(sum(bv.values())))
        score = candidate_score(rep)
        if best is None or score < best[0]: best = (score, V, F, rep)
        if score[0] == 0: break
    return best[1], best[2], best[3]

def band_midsurface_adaptive(B, P, wps, side, bones, row_step=0.002, half=0.0025, k=3, smooth=8):
    """Display mid-surface on real bones with the rung re-oriented per row: across the local path tangent and the
    nearest bone normal (r = t x n), sign-continuous along the band and starting medial->lateral. Avoids degenerate
    bands where a display via turns the path parallel to the fixed lateral rung. Returns (R, k, 3)."""
    import spine_param as S
    e = np.array([0, 0, 1.0 if side == 'R' else -1.0])
    C = [np.asarray(P[S.key(b, r, side)], float).mean(0) for b, r in wps]; pts = [C[0]]
    for a, b in zip(C[:-1], C[1:]):
        n_ = max(2, int(np.ceil(np.linalg.norm(b - a) / row_step)) + 1); s = np.linspace(0, 1, n_)[1:, None]; pts.extend(list((1 - s) * a + s * b))
    pts = np.array(pts)
    for _ in range(smooth):                       # round corners (fixed ends) so rungs of half-width `half` cannot cross
        pts[1:-1] = 0.5 * pts[1:-1] + 0.25 * (pts[:-2] + pts[2:])
    T = np.gradient(pts, axis=0); T /= np.maximum(np.linalg.norm(T, axis=1, keepdims=True), 1e-12)
    N, _ = nearest_bone_normal(B, pts, bones); R_ = np.cross(T, N); nr = np.linalg.norm(R_, axis=1)
    bad = nr < 1e-6; R_[bad] = np.cross(T[bad], e); R_ /= np.maximum(np.linalg.norm(R_, axis=1, keepdims=True), 1e-12)
    if R_[0] @ e < 0: R_[0] = -R_[0]
    for i in range(1, len(R_)):
        if R_[i] @ R_[i - 1] < 0: R_[i] = -R_[i]
    for _ in range(3): R_[1:-1] = 0.5 * R_[1:-1] + 0.25 * (R_[:-2] + R_[2:]); R_ /= np.linalg.norm(R_, axis=1, keepdims=True)
    return pts[:, None] + np.linspace(-half, half, k)[None, :, None] * R_[:, None]

# ---- long bones, hand and neck: table-driven regions (group 3-6) ------------------------------------------------
HAND_STL = {**{c: c.upper() for c in ('capitate', 'hamate', 'lunate', 'trapezoid', 'pisiform', 'triquetrum', 'scaphoid', 'trapezium')},
            **{f'mc{i}': f'METACARPAL_{i}' for i in range(1, 6)}}
PROX_REF = {'humerus': 'scapula', 'radius': 'humerus', 'ulna': 'humerus', 'clavicle': 'sternum'}

def _stl_any(bone):
    if bone.rsplit('_', 1)[-1] not in ('L', 'R'): return stl_name(bone)     # unsided (vertebrae, sternum, sacrum, skull)
    b, s = bone.rsplit('_', 1); S = {'L': 'LEFT', 'R': 'RIGHT'}[s]
    if b in HAND_STL: return f'{HAND_STL[b]}_{S}.stl'
    if b.startswith(('pp', 'mp', 'dp')): return f'PHALANGE_HAND_{b[2:]}_{S}.stl'
    return stl_name(bone)

class Bones2(Bones):
    """Bones plus hand bones. BoneHub labels all phalanges of one finger as ONE connected mesh, and in the donor the
    fingers are flexed; two geometric splits (joint narrowing, joint widening along the principal axis) gave
    implausible phalanx lengths, so pp/mp/dp are NOT separated: keys on them are reported as unavailable."""
    def get(self, bone):
        if bone in self.c: return self.c[bone]
        b, s = bone.rsplit('_', 1) if '_' in bone else (bone, None)
        if s and b[:2] in ('pp', 'mp', 'dp') and b[2:].isdigit():
            raise LookupError(f'{bone}: phalanges are fused per finger in BoneHub; not separable')
        if s and b in HAND_STL:
            t, self.sha[bone] = BL.load_tris(f'{self.dir}/{_stl_any(bone)}', self.T); self.c[bone] = BL.facets(t); return self.c[bone]
        return super().get(bone)

def long_frame(B, bone, side):
    """Bone-local frame from the mesh: axis = principal direction, oriented proximal -> distal (proximal end = the
    end nearer the reference bone); anterior/lateral = global +x / side-lateral projected off the axis."""
    cen, nrm, ar = B.get(bone); c = np.average(cen, axis=0, weights=ar); X = cen - c
    w, U = np.linalg.eigh((X * ar[:, None]).T @ X); ax = U[:, -1]
    b = bone.rsplit('_', 1)[0]; ref = PROX_REF.get(b)
    if ref: rc = np.average(B.get(f'{ref}_{side}' if ref != 'sternum' else 'sternum')[0], axis=0)
    elif b.startswith('mc'): rc = np.average(B.get(f'capitate_{side}')[0], axis=0)
    elif b.startswith(('pp', 'mp', 'dp')): rc = np.average(B.get(f'mc{b[2:]}_{side}')[0], axis=0)
    else: rc = c + EY
    t = X @ ax; p_end = c + ax * t.min(); d_end = c + ax * t.max()
    if np.linalg.norm(d_end - rc) < np.linalg.norm(p_end - rc): ax = -ax
    t = (cen - c) @ ax; f = (t - t.min()) / max(np.ptp(t), 1e-9)
    e = np.array([0, 0, 1.0 if side == 'R' else -1.0])
    ant = EX - (EX @ ax) * ax; ant /= np.linalg.norm(ant); lat = np.cross(ax, ant); lat = lat if lat @ e > 0 else -lat
    return dict(c=c, ax=ax, ant=ant, lat=lat, f=f)

SECTORS = {'anterior': (1, 0), 'posterior': (-1, 0), 'lateral': (0, 1), 'medial': (0, -1),
           'anterolateral': (1, 1), 'anteromedial': (1, -1), 'posterolateral': (-1, 1), 'posteromedial': (-1, -1)}

def band_sector(B, bone, side, f0, f1, sector, width_deg=45.0, n=None):
    """Surface facets with f in [f0, f1] whose outward normal points into the angular sector around the axis
    (half-width width_deg); centroid (n=None) or n points split along f, proximal -> distal."""
    fr = long_frame(B, bone, side); cen, nrm, ar = B.get(bone); a, l = SECTORS[sector]
    d = a * fr['ant'] + l * fr['lat']; d /= np.linalg.norm(d)
    nn = nrm - (nrm @ fr['ax'])[:, None] * fr['ax']; nn /= np.maximum(np.linalg.norm(nn, axis=1, keepdims=True), 1e-12)
    m = (fr['f'] >= f0) & (fr['f'] <= f1) & (nn @ d >= np.cos(np.radians(width_deg)))
    if m.sum() == 0: raise LookupError(f'{bone}: no facets in f[{f0},{f1}] {sector}')
    if n is None: return _cent(cen, ar, m, f'{bone}/{sector}')
    edges = np.linspace(f0, f1, n + 1); pts = []
    for i in range(n):
        mm = m & (fr['f'] >= edges[i]) & (fr['f'] <= edges[i + 1])
        if mm.any(): pts.append(np.average(cen[mm], axis=0, weights=ar[mm]))
    if len(pts) < n: raise LookupError(f'{bone}: only {len(pts)}/{n} bins in {sector}')
    return np.array(pts)

def end_extreme(B, bone, side, which, direction, band=0.004):
    """Facets within `band` of the extreme along `direction` (frame name or 'distal'/'proximal') at one end."""
    fr = long_frame(B, bone, side); cen, nrm, ar = B.get(bone)
    v = {'distal': fr['ax'], 'proximal': -fr['ax'], 'anterior': fr['ant'], 'posterior': -fr['ant'], 'lateral': fr['lat'], 'medial': -fr['lat']}[direction]
    m = (fr['f'] > 0.8) if which == 'distal' else (fr['f'] < 0.2) if which == 'proximal' else np.ones(len(cen), bool)
    s = cen @ v; mm = m & (s >= s[m].max() - band); return _cent(cen, ar, mm, f'{bone}/{which}/{direction}')

def forearm_frame(B, bone, side):
    """Forearm bones: lateral = from the ulna toward the radius at the elbow (true in any pronation), anterior =
    side-signed lat x axis; f along the bone, proximal -> distal."""
    fr = long_frame(B, bone, side); ax = fr['ax']
    ru = np.average(B.get(f'radius_{side}')[0][long_frame(B, f'radius_{side}', side)['f'] < 0.15], axis=0) - \
         np.average(B.get(f'ulna_{side}')[0][long_frame(B, f'ulna_{side}', side)['f'] < 0.15], axis=0)
    lat = ru - (ru @ ax) * ax; lat /= np.linalg.norm(lat); ant = np.cross(lat, ax) * (1.0 if side == 'R' else -1.0)
    if ant @ EX < 0 and False: ant = -ant
    fr.update(lat=lat, ant=ant); return fr

def _sector_pts(B, bone, fr, f0, f1, sector, n=None, width_deg=45.0):
    cen, nrm, ar = B.get(bone); a, l = SECTORS[sector]; d = a * fr['ant'] + l * fr['lat']; d /= np.linalg.norm(d)
    nn = nrm - (nrm @ fr['ax'])[:, None] * fr['ax']; nn /= np.maximum(np.linalg.norm(nn, axis=1, keepdims=True), 1e-12)
    m = (fr['f'] >= f0) & (fr['f'] <= f1) & (nn @ d >= np.cos(np.radians(width_deg)))
    if m.sum() == 0: raise LookupError(f'{bone}: no facets f[{f0},{f1}] {sector}')
    if n is None: return _cent(cen, ar, m, bone)
    edges = np.linspace(f0, f1, n + 1); pts = []
    for i in range(n):
        mm = m & (fr['f'] >= edges[i]) & (fr['f'] <= edges[i + 1])
        if mm.any(): pts.append(np.average(cen[mm], axis=0, weights=ar[mm]))
    if len(pts) < n: raise LookupError(f'{bone}: {len(pts)}/{n} bins {sector}')
    return np.array(pts)

def _extreme(B, bone, fr, fsel, v, band=0.004):
    cen, nrm, ar = B.get(bone); m = fsel(fr['f']); s = cen @ v; mm = m & (s >= s[m].max() - band); return _cent(cen, ar, mm, bone)

# (bone kind, region) -> rule; series regions end with _a.._e and take the letter index
LONG_RULES = {
  'humerus': {
    'deltoid_tuberosity': ('sec', 0.30, 0.42, 'anterolateral'), 'greater_tubercle_superior': ('sec', 0.00, 0.06, 'lateral'),
    'greater_tubercle_middle': ('sec', 0.04, 0.10, 'posterolateral'), 'greater_tubercle_inferior': ('sec', 0.08, 0.14, 'posterolateral'),
    'lesser_tubercle': ('sec', 0.05, 0.11, 'anteromedial'), 'medial_lip_intertubercular': ('sec', 0.12, 0.22, 'anteromedial'),
    'groove_top': ('sec', 0.06, 0.12, 'anterior'), 'groove_bottom': ('sec', 0.18, 0.26, 'anterior'),
    'anterior_mid': ('sec', 0.45, 0.55, 'anterior'), 'medial_mid': ('sec', 0.42, 0.55, 'medial'),
    'anterior_distal': ('ser', 0.55, 0.88, 'anterior', 4), 'posterior_upper': ('ser', 0.12, 0.35, 'posterolateral', 3),
    'posterior_lower': ('ser', 0.40, 0.82, 'posterior', 4), 'lateral_epicondyle': ('ext', 'distal', 'lateral'),
    'medial_epicondyle': ('ext', 'distal', 'medial'), 'lateral_epicondyle_ceo': ('ext', 'distal', 'lateral'),
    'medial_epicondyle_cfo': ('ext', 'distal', 'medial'), 'lateral_epicondyle_sup': ('sec', 0.84, 0.92, 'lateral'),
    'lateral_supracondylar': ('sec', 0.70, 0.86, 'lateral'), 'lateral_supracondylar_lower': ('sec', 0.80, 0.90, 'lateral')},
  'radius': {
    'tuberosity': ('sec', 0.10, 0.20, 'medial'), 'proximal_shaft': ('sec', 0.15, 0.28, 'anterior'), 'proximal_lateral': ('sec', 0.15, 0.32, 'lateral'),
    'mid_lateral': ('sec', 0.42, 0.58, 'lateral'), 'lateral_mid': ('sec', 0.42, 0.58, 'lateral'), 'distal_anterior': ('sec', 0.80, 0.92, 'anterior'),
    'styloid': ('ext', 'distal', 'distal_lat'), 'anterior_mid': ('sec', 0.35, 0.60, 'anterior'), 'posterior_mid': ('sec', 0.35, 0.60, 'posterior'),
    'distal_anterior_flexor': ('sec', 0.88, 0.96, 'anterior'), 'distal_dorsal_extensor': ('sec', 0.88, 0.96, 'posterior'),
    'distal_lateral': ('sec', 0.86, 0.96, 'lateral'), 'dorsal_tubercle': ('sec', 0.90, 0.97, 'posterolateral')},
  'ulna': {
    'olecranon': ('ext', 'proximal', 'proximal'), 'olecranon_lateral': ('sec', 0.02, 0.09, 'lateral'), 'tuberosity_coronoid': ('sec', 0.06, 0.14, 'anterior'),
    'supinator_crest': ('ser', 0.10, 0.25, 'lateral', 3), 'distal_anterior': ('ser', 0.74, 0.92, 'anterior', 3),
    'anterior_mid': ('sec', 0.35, 0.60, 'anterior'), 'posterior_mid': ('sec', 0.35, 0.60, 'posterior'), 'posterior_distal': ('sec', 0.60, 0.80, 'posterior'),
    'distal_dorsal': ('sec', 0.86, 0.96, 'posterior')},
}

def epicondyles(B, side):
    """Distal humerus (f > 0.85): the widest direction perpendicular to the shaft axis (PCA of projected facets) is the
    epicondylar axis; its two extreme facet groups are the epicondyles; lateral = the one nearer the radial head."""
    h = f'humerus_{side}'; fr = long_frame(B, h, side); cen, nrm, ar = B.get(h); m = fr['f'] > 0.85
    X = cen[m] - cen[m].mean(0); X = X - (X @ fr['ax'])[:, None] * fr['ax']; w, U = np.linalg.eigh(X.T @ X); u = U[:, -1]
    s_ = cen[m] @ u; hi = cen[m][s_ >= s_.max() - 0.004].mean(0); lo = cen[m][s_ <= s_.min() + 0.004].mean(0)
    rh = np.average(B.get(f'radius_{side}')[0], axis=0, weights=B.get(f'radius_{side}')[2])
    rf = long_frame(B, f'radius_{side}', side); rh = np.average(B.get(f'radius_{side}')[0][rf['f'] < 0.1], axis=0)
    return (hi, lo) if np.linalg.norm(hi - rh) < np.linalg.norm(lo - rh) else (lo, hi)

def long_region(B, bone, region, side):
    """Region point(s) on humerus / radius / ulna from LONG_RULES. Series regions (name_a..name_e) give the n-th
    point of an n-point series split along the bone; others give one point."""
    kind = bone.rsplit('_', 1)[0]; rules = LONG_RULES[kind]
    base, idx = region, None
    if region not in rules and region[-2] == '_' and region[-1] in 'abcde': base, idx = region[:-2], 'abcde'.index(region[-1])
    if base not in rules: raise KeyError(f'no long-bone rule for {kind}/{region}')
    r = rules[base]; fr = forearm_frame(B, bone, side) if kind in ('radius', 'ulna') else long_frame(B, bone, side)
    if kind == 'humerus' and base == 'deltoid_tuberosity':
        # V-shaped lateral tuberosity: three points across it, anterolateral -> lateral -> posterolateral, so the
        # clavicular (anterior) to spinal (posterior) fibres keep their order on the insertion
        return np.array([_sector_pts(B, bone, fr, 0.30, 0.40, sc, width_deg=25.0) for sc in ('anterolateral', 'lateral', 'posterolateral')])
    if kind == 'humerus' and base in ('lateral_epicondyle', 'lateral_epicondyle_ceo', 'medial_epicondyle', 'medial_epicondyle_cfo'):
        le, me = epicondyles(B, side); return le if base.startswith('lateral') else me
    if r[0] == 'sec': return _sector_pts(B, bone, fr, r[1], r[2], r[3])
    if r[0] == 'ser':
        P = _sector_pts(B, bone, fr, r[1], r[2], r[3], n=r[4]); return P[idx] if idx is not None else P
    sel = (lambda f: f > 0.8) if r[1] == 'distal' else (lambda f: f < 0.2)
    v = {'lateral': fr['lat'], 'medial': -fr['lat'], 'proximal': -fr['ax'], 'distal_lat': unit_(fr['ax'] + fr['lat'])}[r[2]]
    return _extreme(B, bone, fr, sel, v)

def fit_sphere(P):
    A = np.c_[2 * P, np.ones(len(P))]; b = (P ** 2).sum(1); x, *_ = np.linalg.lstsq(A, b, rcond=None)
    c = x[:3]; return c, float(np.sqrt(x[3] + c @ c))

def humeral_head_sphere(B, side):
    """Least-squares sphere through the articular head: proximal facets (f < 0.12) facing medially/proximally."""
    fr = long_frame(B, f'humerus_{side}', side); cen, nrm, ar = B.get(f'humerus_{side}')
    m = (fr['f'] < 0.12) & (nrm @ unit_(-fr['lat'] - 0.5 * fr['ax']) > 0.3); return fit_sphere(cen[m])

def elbow_cylinder(B, side):
    """Cylinder for elbow wrapping: axis through both epicondyles, centre mid-way, radius = mean distance of distal
    articular facets (f > 0.9, anterior/distal-facing) from the axis. Wrap sides: humerus anterior / posterior."""
    fr = long_frame(B, f'humerus_{side}', side); h = f'humerus_{side}'
    le, me = epicondyles(B, side)
    a = unit_(le - me); cen, nrm, ar = B.get(h)
    # articular part (trochlea + capitulum) = distal facets between the epicondyles, facing distally/anteriorly;
    # the cylinder is fitted to them (centre on the epicondylar line through their mean, radius = median distance)
    m = (fr['f'] > 0.9) & (nrm @ unit_(fr['ant'] + fr['ax']) > 0.3)
    s_ = (cen - me) @ a; m &= (s_ > 0.2 * np.linalg.norm(le - me)) & (s_ < 0.8 * np.linalg.norm(le - me))
    X0 = cen[m]; c0 = X0.mean(0)
    def resid(c):
        X = X0 - c; d = np.linalg.norm(X - (X @ a)[:, None] * a, axis=1); return d - d.mean()
    from scipy.optimize import least_squares
    q = np.linalg.svd(np.eye(3) - np.outer(a, a))[0][:, :2]
    sol = least_squares(lambda z: resid(c0 + q @ z), np.zeros(2)); c = c0 + q @ sol.x
    X = X0 - c; r = float(np.mean(np.linalg.norm(X - (X @ a)[:, None] * a, axis=1)))
    return dict(centre=c, axis=a, radius=r, anterior=fr['ant'], posterior=-fr['ant'])

def radius_cylinder(B, side):
    fr = forearm_frame(B, f'radius_{side}', side); cen, nrm, ar = B.get(f'radius_{side}'); m = (fr['f'] > 0.15) & (fr['f'] < 0.45)
    c = np.average(cen[m], axis=0, weights=ar[m]); X = cen[m] - c; r = float(np.percentile(np.linalg.norm(X - (X @ fr['ax'])[:, None] * fr['ax'], axis=1), 90))
    return dict(centre=c, axis=fr['ax'], radius=r * 1.05, anterior=fr['ant'], posterior_lateral=unit_(-fr['ant'] + fr['lat']))

def scapula_region(B, bone, region, side):
    """Scapula / clavicle regions for the cuff, deltoid, arm and neck groups (series end in _a.._e)."""
    e = np.array([0, 0, 1.0 if side == 'R' else -1.0]); cen, nrm, ar = B.get(bone); lat = cen @ e; y = cen[:, 1]; x = cen[:, 0]
    base, idx = region, None
    if region[-2] == '_' and region[-1] in 'abcde': base, idx = region[:-2], 'abcde'.index(region[-1])
    def series(P, n):
        if len(P) < n: raise LookupError(f'{bone}/{region}: {len(P)} < {n} bins')
        return P[idx] if idx is not None else P
    if bone.startswith('clavicle'):
        if base == 'lateral_third':
            m = (lat >= np.percentile(lat, 66)) & (nrm @ unit_(EY + EX) > 0.2); return series(_bins_extreme(cen[m], ar[m], lat[m], -y[m], 2, 0, 1, 'min'), 2)
        if base == 'medial_third':
            m = (lat <= np.percentile(lat, 33)) & (nrm @ EY > 0.4); return _cent(cen, ar, m, region)
        raise KeyError(region)
    ridge = _bins_extreme(cen, ar, lat, x, 8, 0.0, 1.0, 'min')                       # spine of the scapula, medial -> lateral
    glen = lat >= lat.max() - 0.008                                                    # glenoid / lateral angle zone
    def above_spine(m):
        yr = np.interp(lat, ridge[:, 2] * e[2], ridge[:, 1]); return m & (y > yr + 0.004)
    def below_spine(m):
        yr = np.interp(lat, ridge[:, 2] * e[2], ridge[:, 1]); return m & (y < yr - 0.004)
    post = nrm @ (-EX) > 0.4; ant = nrm @ EX > 0.4
    if base == 'supraglenoid': return _cent(cen, ar, glen & (y >= y[glen].max() - 0.004), region)
    if base == 'infraglenoid':
        g = glen & (y <= y[glen].min() + 0.004); p = _cent(cen, ar, g, region); return p
    if base == 'coracoid_tip': return _cent(cen, ar, x >= x.max() - 0.005, region)
    if base == 'acromion': return series(ridge[-2:], 2)
    if base == 'spine': return series(ridge[3:5], 2)
    if base == 'supraspinous_fossa':
        m = above_spine(post); return series(_bins_extreme(cen[m], ar[m], lat[m], x[m], 4, 0.0, 0.8, 'max', band=0.01), 4)
    if base == 'infraspinous_fossa':
        m = below_spine(post); return series(_bins_extreme(cen[m], ar[m], lat[m], x[m], 5, 0.0, 0.85, 'max', band=0.01), 5)
    if base == 'subscapular_fossa':
        m = ant & (lat < np.percentile(lat, 85)); return series(_bins_extreme(cen[m], ar[m], lat[m], -x[m], 5, 0.0, 1.0, 'max', band=0.01), 5)
    if base == 'lateral_border_upper':
        ig = scapula_region(B, bone, 'infraglenoid', side); ia = _cent(cen, ar, y <= y.min() + 0.005, 'inferior angle')
        P = np.array([ig + f * (ia - ig) for f in (0.15, 0.3, 0.45)]); return series(np.array([snap_out(B, bone, p, 0.0) for p in P]), 3)
    if base == 'inferior_angle':
        m = y <= y.min() + 0.012; return series(_bins_extreme(cen[m], ar[m], lat[m], y[m], 3, 0, 1, 'min'), 3)
    raise KeyError(f'no scapula rule for {region}')

def any_region(B, bone, region, side):
    """Dispatcher over all region rule families (spine, girdle, long bones, scapula/clavicle extras)."""
    b = bone.rsplit('_', 1)[0] if bone not in ('sternum', 'skull') and not bone[:1] in 'CTL' else bone
    if b in ('humerus', 'radius', 'ulna'): return long_region(B, bone, region, side)
    if b in ('scapula', 'clavicle'):
        try: return girdle_polyline(B, bone, region, side)
        except KeyError: return scapula_region(B, bone, region, side)
    if region in ('tp_anterior', 'tp_posterior', 'scalene_tubercle', 'upper_surface_posterior', 'outer_surface', 'mastoid',
                  'superior_nuchal_lateral', 'mastoid_superior_nuchal', 'manubrium_anterior', 'medial_third'):
        return neck_region(B, bone, region, side)
    if b in ('sternum', 'skull') or (b.startswith('rib') and region.startswith('outer')): return girdle_polyline(B, bone, region, side)
    return region_point(B, bone, region, side)

def make_patch_any(B, k, half=0.0025):
    """Patch for any key: a polyline as returned by the rule (>= 2 points) is used as is; a single point becomes a
    3-point rung along the bone's long axis (long bones) or the side-lateral axis, after snapping onto the surface."""
    bone, region, side = key_parts(k); bone = 'skull' if bone.startswith('occiput') else bone
    p = np.asarray(any_region(B, bone, region, side), float)
    if p.ndim == 2 and len(p) >= 2: return np.array([snap_out(B, bone, q) for q in p])
    p = snap_out(B, bone, p.reshape(3)); b = bone.rsplit('_', 1)[0]
    d = long_frame(B, bone, side)['ax'] if b in ('humerus', 'radius', 'ulna') else np.array([0, 0, 1.0 if side == 'R' else -1.0])
    return p + np.linspace(-half, half, 3)[:, None] * d

def chain_order(C):
    """Order of points C (R, 3) along the shortest open chain (exhaustive for R <= 8, else greedy), oriented so that
    it starts at the end nearer to the listed first point; ties keep the listed order. Pure sheet topology: rows of a
    ruled sheet must be ordered spatially, otherwise neighbouring rows zig-zag and the sheet folds onto itself."""
    import itertools
    C = np.asarray(C, float); R = len(C)
    if R <= 2: return list(range(R))
    L = lambda p: sum(float(np.linalg.norm(C[p[i + 1]] - C[p[i]])) for i in range(len(p) - 1))
    if R <= 8: best = min(itertools.permutations(range(R)), key=lambda p: (round(L(p), 12), p))
    else:
        best = [0]; rest = set(range(1, R))
        while rest: j = min(rest, key=lambda k: (np.linalg.norm(C[k] - C[best[-1]]), k)); best.append(j); rest.remove(j)
    best = list(best)
    if np.linalg.norm(C[best[-1]] - C[0]) < np.linalg.norm(C[best[0]] - C[0]): best = best[::-1]
    return best

def cuff_rows(B, P, sp, side, sphere, wrap_dir, n=31, order_rows=True):
    """Static rows of a cuff/deltoid fan wrapped on the humeral-head sphere (wrap_param.wrap_path), index
    parametrisation of the insertion as in wrapped_fan. With order_rows the origin rows are put in spatial chain
    order first (chain_order; the listed _a/_b order of the deltoid origins zig-zagged and folded the sheet); the
    order used is in cuff_rows.last_order. Returns (R, n, 3)."""
    import spine_param as S, wrap_param as W
    from fan_param import _interp_polyline
    I = np.asarray(P[S.key(*sp['insertion'], side)], float); origins = list(sp['origins']); R_ = len(origins)
    O = [np.asarray(P[S.key(ob, orr, side)], float).mean(0) for ob, orr in origins]
    order = chain_order(O) if order_rows else list(range(R_)); cuff_rows.last_order = order; rows = []
    for i, k in enumerate(order):
        q = _interp_polyline(I[None], i / (R_ - 1) if R_ > 1 else 0.5)[0]
        rows.append(W.wrap_path(O[k], q, sphere[0], sphere[1], n, wrap_dir))
    return np.array(rows)

def cuff_sphere(B, P, sp, side, margin=0.001):
    """Wrap sphere per fan (display): deltoid = sphere around the head centre enclosing the proximal humerus (f < 0.12,
    head + tubercles) plus `margin`; cuff muscles = the articular-head sphere, its radius reduced if needed so that the
    insertion (on the tubercles, adjacent to the head) lies `margin` outside it."""
    import spine_param as S
    c, r = humeral_head_sphere(B, side); fr = long_frame(B, f'humerus_{side}', side); cen = B.get(f'humerus_{side}')[0]
    if sp['name'] == 'deltoid':
        return c, float(np.linalg.norm(cen[fr['f'] < 0.12] - c, axis=1).max() + margin)
    ends = [np.asarray(P[S.key(*sp['insertion'], side)], float)] + [np.asarray(P[S.key(b, rg, side)], float) for b, rg in sp['origins']]
    dmin = min(np.linalg.norm(E - c, axis=1).min() for E in ends); return c, float(min(r, dmin - margin))

def face_toward(B, bone, p, target, radius=0.010, thr=0.5, lift=0.001):
    """Move an attachment point to the part of its neighbourhood (facets within `radius`) that faces the muscle:
    area-weighted centroid of the facets whose outward normal points toward `target` (cos > thr), snapped and lifted.
    Fibres leave a bone from the side facing the muscle belly; unchanged if no facet qualifies."""
    cen, nrm, ar = B.get(bone); d = unit_(np.asarray(target, float) - p)
    m = (np.linalg.norm(cen - p, axis=1) <= radius) & (nrm @ d > thr)
    if not m.any(): return p
    q = np.average(cen[m], axis=0, weights=ar[m]); return snap_out(B, bone, q, lift)

def orient_fan_ends(B, P, sp, side):
    """Fan origins face the insertion centroid; the insertion polyline faces the origins' centroid (face_toward)."""
    import spine_param as S
    ki = S.key(*sp['insertion'], side); I = np.asarray(P[ki], float); O = [S.key(b, r, side) for b, r in sp['origins']]
    oc = np.mean([np.asarray(P[k], float).mean(0) for k in O], axis=0); ic = I.mean(0)
    for (b, r), k in zip(sp['origins'], O):
        bone = S.slot_of(b, side); bone = 'skull' if bone.startswith('occiput') else bone
        Pk = np.asarray(P[k], float); sh = face_toward(B, bone, Pk.mean(0), ic) - Pk.mean(0); P[k] = Pk + sh
    ib = S.slot_of(sp['insertion'][0], side); sh = face_toward(B, ib, ic, oc) - ic; P[ki] = I + sh
    return P

def neck_region(B, bone, region, side):
    """Neck regions (neck_param FANS): cervical TP tubercles, rib I/II, mastoid and nuchal lines, manubrium."""
    e = np.array([0, 0, 1.0 if side == 'R' else -1.0]); bone = 'skull' if bone.startswith(('skull', 'occiput')) else bone
    cen, nrm, ar = B.get(bone); c = np.average(cen, axis=0, weights=ar); lat = (cen - c) @ e; x = cen[:, 0]; y = cen[:, 1]
    if region in ('tp_anterior', 'tp_posterior'):
        z = lat >= lat.max() - 0.006; xm = np.median(x[z])
        return _cent(cen, ar, z & ((x >= xm) if region == 'tp_anterior' else (x < xm)), region)
    if bone.startswith('rib1') and region in ('scalene_tubercle', 'upper_surface_posterior'):
        up = nrm @ EY > 0.5; q = np.percentile(x[up], 60 if region == 'scalene_tubercle' else 40)
        return _cent(cen, ar, up & ((x >= q) if region == 'scalene_tubercle' else (x <= q)), region)
    if bone.startswith('rib2') and region == 'outer_surface': return _cent(cen, ar, lat >= lat.max() - 0.006, region)
    if bone == 'skull':
        postm = x < c[0]
        if region == 'mastoid':
            m = postm & (lat > 0.040); return _cent(cen, ar, m & (y <= y[m].min() + 0.006), region)
        if region == 'superior_nuchal_lateral':
            m = (nrm @ (-EX) > 0.5) & (lat > 0.025) & (lat < 0.045) & postm; return _cent(cen, ar, m & (x <= x[m].min() + 0.008), region)
        if region == 'mastoid_superior_nuchal':
            a = neck_region(B, bone, 'mastoid', side); b = neck_region(B, bone, 'superior_nuchal_lateral', side); return snap_out(B, 'skull', 0.5 * (a + b), 0.0)
    if bone == 'sternum' and region == 'manubrium_anterior':
        m = (nrm @ EX > 0.5) & (y >= np.percentile(y, 78)); return _cent(cen, ar, m, region)
    if region in ('tp', 'spinous'): return region_point(B, bone, region, side)
    if bone.startswith('clavicle'): return scapula_region(B, bone, region, side)
    raise KeyError(f'no neck rule for {bone}/{region}')

# ---- v3.1 robust polyline metric (QA #8200191838 #8201708426, Nord #8200758287 #8202194151, Lead #8202493731) -----
def ray_inside(B, pts, bone, dirs=((1.0, 0.37, 0.11), (-0.21, 1.0, 0.43), (0.3, -0.5, 1.0)), step=0.003):
    """Point membership by majority of three ray-parity tests against the bone's triangles (candidates gathered along
    each ray with the KD tree of facet centroids; exact Moller-Trumbore, inclusive edges, hits deduplicated by t).
    Independent of any start-sign assumption and robust to single tangencies."""
    tris, kd, rmax = _bone_tris(B, bone); pts = np.atleast_2d(np.asarray(pts, float))
    lo, hi = tris.reshape(-1, 3).min(0), tris.reshape(-1, 3).max(0); out = np.zeros(len(pts), bool)
    for i, p in enumerate(pts):
        if np.any(p < lo) or np.any(p > hi): continue
        votes = 0
        for d in dirs:
            d = np.asarray(d, float); d = d / np.linalg.norm(d); L = float(np.linalg.norm(hi - lo)) + 0.01
            samples = p + np.arange(0, L, step)[:, None] * d; cand = set()
            for q in kd.query_ball_point(samples, rmax + step): cand.update(q)
            if not cand: continue
            cand = np.fromiter(cand, int); hit, t = _seg_tri_t(p[None], (d * L)[None], tris[cand])
            tt = np.sort(t[0][hit[0]]); n = 0 if len(tt) == 0 else 1 + int((np.diff(tt) > 1e-9).sum())
            votes += n % 2
        out[i] = votes >= 2
    return out

def polyline_deep(B, pts, bones, own, depth=0.002, excl_r=0.006, step=0.00025):
    """Polyline as ONE curve in arc length: all surface crossings (segment ends included, deduplicated) split it into
    spans; each span is classified by its midpoint (ray_inside), adjacent inside spans are merged across nodes.
    Inside spans are sampled at `step`: depth = exact distance to the bone surface (12 nearest triangles); samples
    deeper than `depth` and outside every own-anchor ball count. Returns dict(components, deep_len_mm, peak_mm,
    inside_len_mm): connected deep runs, their total length, peak depth, total inside length (all unmasked)."""
    pts = np.asarray(pts, float); seg = np.linalg.norm(np.diff(pts, axis=0), axis=1); s_cum = np.r_[0, np.cumsum(seg)]
    total = dict(components=0, deep_len_mm=0.0, peak_mm=0.0, inside_len_mm=0.0)
    for bone in bones:
        tris, kd, rmax = _bone_tris(B, bone); ex = np.array(own.get(bone, []), float).reshape(-1, 3)
        ev = []
        for j, (a, b) in enumerate(zip(pts[:-1], pts[1:])):
            L = seg[j]
            if L <= 0: continue
            cand = kd.query_ball_point(0.5 * (a + b), 0.5 * L + rmax)
            if not cand: continue
            v0, v1, v2 = (tris[cand][:, k] for k in range(3)); e1, e2 = v1 - v0, v2 - v0; d = b - a
            pv = np.cross(np.broadcast_to(d, e2.shape), e2); det = np.einsum('tc,tc->t', pv, e1); ok = np.abs(det) > 1e-15
            inv = np.where(ok, 1 / np.where(ok, det, 1), 0); tv = a - v0; u = np.einsum('tc,tc->t', tv, pv) * inv
            q = np.cross(tv, e1); v = np.einsum('c,tc->t', d, q) * inv; t = np.einsum('tc,tc->t', e2, q) * inv; tol = 1e-9
            h = ok & (u >= -tol) & (v >= -tol) & (u + v <= 1 + tol) & (t >= -1e-9) & (t <= 1 + 1e-9)
            ev.extend(list(s_cum[j] + np.clip(t[h], 0, 1) * L))
        ev = np.unique(np.round(np.array(ev), 9)) if ev else np.array([])
        cuts = np.r_[0.0, ev[(ev > 1e-9) & (ev < s_cum[-1] - 1e-9)], s_cum[-1]]
        def at(s):
            j = min(int(np.searchsorted(s_cum, s, 'right') - 1), len(seg) - 1); return pts[j] + (s - s_cum[j]) / max(seg[j], 1e-15) * (pts[j + 1] - pts[j])
        mids = np.array([at(0.5 * (x + y)) for x, y in zip(cuts[:-1], cuts[1:])])
        cand_box = (mids >= tris.reshape(-1, 3).min(0)).all(1) & (mids <= tris.reshape(-1, 3).max(0)).all(1)
        ins = np.zeros(len(mids), bool)
        if cand_box.any(): ins[cand_box] = ray_inside(B, mids[cand_box], bone)
        in_run = False
        for (x, y), inside_ in zip(zip(cuts[:-1], cuts[1:]), ins):
            if not inside_: in_run = False; continue
            total['inside_len_mm'] += (y - x) * 1e3
            n = max(2, int(np.ceil((y - x) / step)) + 1); ss = np.linspace(x, y, n); P_ = np.array([at(s) for s in ss])
            _, idx = kd.query(P_, k=12); dd = np.array([min(_pt_tri_dist(p, tris[k]) for k in row) for p, row in zip(P_, idx)])
            keep = np.ones(len(P_), bool) if not len(ex) else (np.min(np.linalg.norm(P_[:, None] - ex[None], axis=-1), axis=1) > excl_r)
            deep = (dd > depth) & keep; ds = (y - x) / (n - 1)
            total['deep_len_mm'] += float(deep[:-1].sum() * ds * 1e3)
            if deep.any(): total['peak_mm'] = max(total['peak_mm'], float(dd[deep].max() * 1e3))
            runs = int(deep[0]) + int(((~deep[:-1]) & deep[1:]).sum())
            if in_run and deep[0]: runs -= 1                     # continues a deep run across a node/merged span
            total['components'] += runs; in_run = bool(deep[-1])
    total['deep_len_mm'] = round(total['deep_len_mm'], 3); total['peak_mm'] = round(total['peak_mm'], 3); total['inside_len_mm'] = round(total['inside_len_mm'], 3)
    return total


def slab_deep_edges(B, V, F, bones, own, depth=0.002, excl_r=0.006):
    """v3.1: volume edges whose robust polyline_deep (merged spans, midpoint ray-majority membership, anchor balls
    subtracted point-wise) has a deep length > 0. Distance pruning as before. Returns (edges hit, edges, peak mm)."""
    E = mesh_edges(F); A, Bp = V[E[:, 0]], V[E[:, 1]]; M = 0.5 * (A + Bp); hl = 0.5 * np.linalg.norm(Bp - A, axis=1)
    near = np.zeros(len(E), bool)
    for bone in bones:
        tris, kd, rmax = _bone_tris(B, bone); d, _ = kd.query(M); near |= d <= hl + rmax + 0.001
    hit, peak = 0, 0.0
    for i in np.nonzero(near)[0]:
        r = polyline_deep(B, np.array([A[i], Bp[i]]), bones, own, depth, excl_r)
        if r['deep_len_mm'] > 0: hit += 1; peak = max(peak, r['peak_mm'])
    return hit, len(E), peak

# ---- v3.2: globally exact surface distance and orientation-independent integration (QA #8205982545) -------------
def pt_tris_dist(p, T):
    """Exact distances from point p to triangles T (n, 3, 3), vectorised closest-point (Ericson)."""
    a, b, c = T[:, 0], T[:, 1], T[:, 2]; ab, ac, ap = b - a, c - a, p - a
    d1, d2 = np.einsum('ij,ij->i', ab, ap), np.einsum('ij,ij->i', ac, ap); bp = p - b
    d3, d4 = np.einsum('ij,ij->i', ab, bp), np.einsum('ij,ij->i', ac, bp); cp = p - c
    d5, d6 = np.einsum('ij,ij->i', ab, cp), np.einsum('ij,ij->i', ac, cp)
    va, vb, vc = d3 * d6 - d5 * d4, d5 * d2 - d1 * d6, d1 * d4 - d3 * d2
    den = va + vb + vc; den = np.where(np.abs(den) > 1e-30, den, 1e-30)
    q = a + ab * (vb / den)[:, None] + ac * (vc / den)[:, None]                 # interior
    with np.errstate(divide='ignore', invalid='ignore'):
        e_ab = a + ab * np.nan_to_num(d1 / (d1 - d3))[:, None]; e_ac = a + ac * np.nan_to_num(d2 / (d2 - d6))[:, None]
        w = np.nan_to_num((d4 - d3) / ((d4 - d3) + (d5 - d6))); e_bc = b + (c - b) * w[:, None]
    m_ac = (vb <= 0) & (d2 >= 0) & (d6 <= 0); q = np.where(m_ac[:, None], e_ac, q)
    m_bc = (va <= 0) & ((d4 - d3) >= 0) & ((d5 - d6) >= 0); q = np.where(m_bc[:, None], e_bc, q)
    m_ab = (vc <= 0) & (d1 >= 0) & (d3 <= 0); q = np.where(m_ab[:, None], e_ab, q)
    q = np.where(((d6 >= 0) & (d5 <= d6))[:, None], c, q); q = np.where(((d3 >= 0) & (d4 <= d3))[:, None], b, q)
    q = np.where(((d1 <= 0) & (d2 <= 0))[:, None], a, q)
    return np.linalg.norm(p - q, axis=1)

def surface_dist(B, bone, P_):
    """Globally exact distance to the bone surface: shortlist by KD nearest centroids, then ALL triangles whose
    centroid lies within (best + largest centroid radius) are refined exactly - a bound, not a fixed k."""
    tris, kd, rmax = _bone_tris(B, bone); out = np.empty(len(P_))
    for i, p in enumerate(np.atleast_2d(P_)):
        _, idx = kd.query(p, k=min(8, len(tris))); best = pt_tris_dist(p, tris[np.atleast_1d(idx)]).min()
        cand = kd.query_ball_point(p, best + rmax); out[i] = pt_tris_dist(p, tris[cand]).min() if cand else best
    return out

def polyline_deep(B, pts, bones, own, depth=0.002, excl_r=0.006, step=0.00025):
    """v3.2. Polyline as one curve in arc length; spans between all surface crossings (nodes included, deduplicated),
    each classified by its midpoint (ray majority); inside spans merged across nodes. Each inside span is split into
    n EQUAL cells (the same cells in either direction); depth is the globally exact surface distance at each cell's
    midpoint (deep) and at the cell ends (to detect sub-cell straddling). Cells whose midpoint is > depth and outside
    every own-anchor ball count as deep; cells with an end > depth but midpoint <= depth count as UNKNOWN.
    Returns dict(components, deep_len_mm, unknown_len_mm, peak_mm, inside_len_mm)."""
    pts = np.asarray(pts, float); seg = np.linalg.norm(np.diff(pts, axis=0), axis=1); s_cum = np.r_[0, np.cumsum(seg)]
    tot = dict(components=0, deep_len_mm=0.0, unknown_len_mm=0.0, peak_mm=0.0, inside_len_mm=0.0)
    def at(s):
        j = min(int(np.searchsorted(s_cum, s, 'right') - 1), len(seg) - 1); return pts[j] + (s - s_cum[j]) / max(seg[j], 1e-15) * (pts[j + 1] - pts[j])
    for bone in bones:
        tris, kd, rmax = _bone_tris(B, bone); ex = np.array(own.get(bone, []), float).reshape(-1, 3); ev = []
        for j, (a, b) in enumerate(zip(pts[:-1], pts[1:])):
            L = seg[j]
            if L <= 0: continue
            cand = kd.query_ball_point(0.5 * (a + b), 0.5 * L + rmax)
            if not cand: continue
            T = tris[cand]; v0, e1, e2 = T[:, 0], T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]; d = b - a
            pv = np.cross(np.broadcast_to(d, e2.shape), e2); det = np.einsum('tc,tc->t', pv, e1); ok = np.abs(det) > 1e-15
            inv = np.where(ok, 1 / np.where(ok, det, 1), 0); tv = a - v0; u = np.einsum('tc,tc->t', tv, pv) * inv
            q = np.cross(tv, e1); v = np.einsum('c,tc->t', d, q) * inv; t = np.einsum('tc,tc->t', e2, q) * inv; tol = 1e-9
            h = ok & (u >= -tol) & (v >= -tol) & (u + v <= 1 + tol) & (t >= -1e-9) & (t <= 1 + 1e-9)
            ev.extend(list(s_cum[j] + np.clip(t[h], 0, 1) * L))
        ev = np.unique(np.round(np.array(ev), 9)) if ev else np.array([])
        cuts = np.r_[0.0, ev[(ev > 1e-9) & (ev < s_cum[-1] - 1e-9)], s_cum[-1]]
        mids = np.array([at(0.5 * (x + y)) for x, y in zip(cuts[:-1], cuts[1:])])
        lo, hi = tris.reshape(-1, 3).min(0), tris.reshape(-1, 3).max(0); box = (mids >= lo).all(1) & (mids <= hi).all(1)
        ins = np.zeros(len(mids), bool)
        if box.any(): ins[box] = ray_inside(B, mids[box], bone)
        prev_deep = False
        for (x, y), inside_ in zip(zip(cuts[:-1], cuts[1:]), ins):
            if not inside_: prev_deep = False; continue
            tot['inside_len_mm'] += (y - x) * 1e3
            n = max(1, int(np.ceil((y - x) / step))); edges = np.linspace(x, y, n + 1); cm = 0.5 * (edges[:-1] + edges[1:])
            Pm = np.array([at(s) for s in cm]); Pe = np.array([at(s) for s in edges])
            dm = surface_dist(B, bone, Pm); de = surface_dist(B, bone, Pe)
            keep = np.ones(n, bool) if not len(ex) else (np.min(np.linalg.norm(Pm[:, None] - ex[None], axis=-1), axis=1) > excl_r)
            deep = (dm > depth) & keep; unk = (~deep) & keep & (np.maximum(de[:-1], de[1:]) > depth); cl = (y - x) / n
            tot['deep_len_mm'] += float(deep.sum() * cl * 1e3); tot['unknown_len_mm'] += float(unk.sum() * cl * 1e3)
            if deep.any(): tot['peak_mm'] = max(tot['peak_mm'], float(dm[deep].max() * 1e3))
            runs = int(deep[0]) + int(((~deep[:-1]) & deep[1:]).sum())
            if prev_deep and deep[0]: runs -= 1
            tot['components'] += runs; prev_deep = bool(deep[-1])
    for k_ in ('deep_len_mm', 'unknown_len_mm', 'peak_mm', 'inside_len_mm'): tot[k_] = round(float(tot[k_]), 3)
    return tot

def slab_deep_edges(B, V, F, bones, own, depth=0.002, excl_r=0.006):
    """v3.2: volume edges with deep length > 0 (hit) or only UNKNOWN length (reported separately).
    Returns (edges hit, edges, peak mm) and stores the unknown count in slab_deep_edges.last_unknown."""
    E = mesh_edges(F); A, Bp = V[E[:, 0]], V[E[:, 1]]; M = 0.5 * (A + Bp); hl = 0.5 * np.linalg.norm(Bp - A, axis=1)
    near = np.zeros(len(E), bool)
    for bone in bones:
        tris, kd, rmax = _bone_tris(B, bone); d, _ = kd.query(M); near |= d <= hl + rmax + 0.001
        lo, hi = tris.reshape(-1, 3).min(0), tris.reshape(-1, 3).max(0)
        near |= np.all((M >= lo) & (M <= hi), axis=1)          # wholly interior edges far from the surface
    hit, unk, unk_any, peak = 0, 0, 0, 0.0
    for i in np.nonzero(near)[0]:
        r = polyline_deep(B, np.array([A[i], Bp[i]]), bones, own, depth, excl_r)
        if r.get('deep_cells', 0) > 0: hit += 1; peak = max(peak, r['peak_mm'])
        elif r.get('unknown_cells', 0) > 0: unk += 1
        if r.get('unknown_cells', 0) > 0: unk_any += 1
    slab_deep_edges.last_unknown = unk               # UNKNOWN-only edges
    slab_deep_edges.last_unknown_any = unk_any       # edges with any UNKNOWN length, deep or not (Nord #8215640006)
    return hit, len(E), peak

# ---- v3.3: robust primitive distance, proven inter-sample bound, UNKNOWN propagation (QA #8208493078, Nord #8207816940)
def _seg_dist(p, a, b):
    ab = b - a; L2 = np.einsum('ij,ij->i', ab, ab); t = np.where(L2 > 0, np.einsum('ij,ij->i', p - a, ab) / np.where(L2 > 0, L2, 1), 0.0)
    t = np.clip(t, 0, 1); return np.linalg.norm(p - (a + t[:, None] * ab), axis=1)

def pt_tris_dist(p, T, rel_eps=1e-12):
    """Distance from p to triangles T (n,3,3), robust for degenerate and badly conditioned faces: the minimum of the
    three clamped edge-segment distances, and the plane distance only where the face has non-negligible area and the
    projection lies inside by edge-cross-product signs (no barycentric division). Independent of vertex order."""
    a, b, c = T[:, 0], T[:, 1], T[:, 2]
    d = np.minimum(np.minimum(_seg_dist(p, a, b), _seg_dist(p, b, c)), _seg_dist(p, c, a))
    n = np.cross(b - a, c - a); nn = np.linalg.norm(n, axis=1)
    scale = np.maximum.reduce([np.einsum('ij,ij->i', b - a, b - a), np.einsum('ij,ij->i', c - b, c - b), np.einsum('ij,ij->i', a - c, a - c)])
    ok = nn > rel_eps * np.maximum(scale, 1e-300)
    if ok.any():
        nu = n[ok] / nn[ok, None]; aa, bb, cc = a[ok], b[ok], c[ok]
        s1 = np.einsum('ij,ij->i', np.cross(bb - aa, p - aa), nu); s2 = np.einsum('ij,ij->i', np.cross(cc - bb, p - bb), nu)
        s3 = np.einsum('ij,ij->i', np.cross(aa - cc, p - cc), nu); inside_ = ((s1 >= 0) & (s2 >= 0) & (s3 >= 0)) | ((s1 <= 0) & (s2 <= 0) & (s3 <= 0))
        pd = np.abs(np.einsum('ij,ij->i', p - aa, nu)); dd = d[ok]; dd[inside_] = np.minimum(dd[inside_], pd[inside_]); d[ok] = dd
    return d

def mesh_quality(B, bone, eps_area=1e-12, aspect=1e4):
    """Input face quality of one bone: zero-area faces, faces with coincident vertices, extreme aspect (longest edge^2
    / (2 area) > aspect), and edges not shared by exactly two faces (open / non-manifold)."""
    t, _, _ = _bone_tris(B, bone); a, b, c = t[:, 0], t[:, 1], t[:, 2]
    area = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1); L = np.maximum.reduce([np.linalg.norm(b - a, axis=1), np.linalg.norm(c - b, axis=1), np.linalg.norm(a - c, axis=1)])
    coinc = (np.linalg.norm(b - a, axis=1) == 0) | (np.linalg.norm(c - b, axis=1) == 0) | (np.linalg.norm(a - c, axis=1) == 0)
    asp = np.where(area > 0, L ** 2 / np.maximum(2 * area, 1e-300), np.inf)
    key_ = np.round(t.reshape(-1, 3) / 1e-9).astype(np.int64); _, vid = np.unique(key_, axis=0, return_inverse=True); vid = vid.reshape(-1, 3)
    E = np.sort(np.concatenate([vid[:, [0, 1]], vid[:, [1, 2]], vid[:, [2, 0]]]), axis=1); _, cnt = np.unique(E, axis=0, return_counts=True)
    return dict(faces=len(t), zero_area=int((area <= eps_area * L ** 2).sum()), coincident=int(coinc.sum()), aspect_gt=int((asp > aspect).sum()),
                edges_not_2=int((cnt != 2).sum()), min_area_mm2=float(area.min() * 1e6))

def polyline_deep(B, pts, bones, own, depth=0.002, excl_r=0.006, step=0.00025, per_bone=False):
    """v3.3. As v3.2 (arc-length spans across nodes, ray-majority membership, equal cells, exact global distance), plus
    a PROVEN bound between samples: distance to a surface is 1-Lipschitz along the curve, so within a cell of length h
    sampled at both ends and the midpoint the true maximum is <= max(samples) + h/4. A cell counts as deep if a sample
    exceeds `depth`; as UNKNOWN if no sample does but max(samples) + h/4 does; as proven clear otherwise. Cells that
    straddle an own-anchor ball boundary and meet the deep or unknown condition count as UNKNOWN. per_bone=True also
    returns a per-bone breakdown."""
    pts = np.asarray(pts, float); seg = np.linalg.norm(np.diff(pts, axis=0), axis=1); s_cum = np.r_[0, np.cumsum(seg)]
    tot = dict(components=0, deep_len_mm=0.0, unknown_len_mm=0.0, peak_mm=0.0, inside_len_mm=0.0, deep_cells=0, unknown_cells=0); per = {}
    def at(s):
        j = min(int(np.searchsorted(s_cum, s, 'right') - 1), len(seg) - 1); return pts[j] + (s - s_cum[j]) / max(seg[j], 1e-15) * (pts[j + 1] - pts[j])
    for bone in bones:
        tris, kd, rmax = _bone_tris(B, bone); ex = np.array(own.get(bone, []), float).reshape(-1, 3); ev = []
        pb = dict(deep_len_mm=0.0, unknown_len_mm=0.0, peak_mm=0.0)
        for j, (a, b) in enumerate(zip(pts[:-1], pts[1:])):
            L = seg[j]
            if L <= 0: continue
            cand = kd.query_ball_point(0.5 * (a + b), 0.5 * L + rmax)
            if not cand: continue
            T = tris[cand]; v0, e1, e2 = T[:, 0], T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]; d = b - a
            pv = np.cross(np.broadcast_to(d, e2.shape), e2); det = np.einsum('tc,tc->t', pv, e1); ok = np.abs(det) > 1e-15
            inv = np.where(ok, 1 / np.where(ok, det, 1), 0); tv = a - v0; u = np.einsum('tc,tc->t', tv, pv) * inv
            q = np.cross(tv, e1); v = np.einsum('c,tc->t', d, q) * inv; t = np.einsum('tc,tc->t', e2, q) * inv; tol = 1e-9
            h = ok & (u >= -tol) & (v >= -tol) & (u + v <= 1 + tol) & (t >= -1e-9) & (t <= 1 + 1e-9)
            ev.extend(list(s_cum[j] + np.clip(t[h], 0, 1) * L))
        ev = np.unique(np.round(np.array(ev), 9)) if ev else np.array([])
        cuts = np.r_[0.0, ev[(ev > 1e-9) & (ev < s_cum[-1] - 1e-9)], s_cum[-1]]
        mids = np.array([at(0.5 * (x + y)) for x, y in zip(cuts[:-1], cuts[1:])])
        lo, hi = tris.reshape(-1, 3).min(0), tris.reshape(-1, 3).max(0); box = (mids >= lo).all(1) & (mids <= hi).all(1)
        ins = np.zeros(len(mids), bool)
        if box.any(): ins[box] = ray_inside(B, mids[box], bone)
        prev_deep = False
        for (x, y), inside_ in zip(zip(cuts[:-1], cuts[1:]), ins):
            if not inside_: prev_deep = False; continue
            tot['inside_len_mm'] += (y - x) * 1e3
            n = max(1, int(np.ceil((y - x) / step))); edges = np.linspace(x, y, n + 1); cm = 0.5 * (edges[:-1] + edges[1:]); cl = (y - x) / n
            Pm = np.array([at(s) for s in cm]); Pe = np.array([at(s) for s in edges])
            dm = surface_dist(B, bone, Pm); de = surface_dist(B, bone, Pe); smax = np.maximum(dm, np.maximum(de[:-1], de[1:]))
            if len(ex):
                # f(s) = distance to the nearest anchor centre is 1-Lipschitz: with samples at both ends and the middle,
                # the cell is certified inside the union of balls if max(f)+h/4 <= r, certified outside if min(f)-h/4 > r,
                # otherwise partial (QA #8209747420: three masked probes do not prove continuous coverage)
                fm = np.min(np.linalg.norm(Pm[:, None] - ex[None], axis=-1), axis=1); fe = np.min(np.linalg.norm(Pe[:, None] - ex[None], axis=-1), axis=1)
                fmax = np.maximum(fm, np.maximum(fe[:-1], fe[1:])); fmin = np.minimum(fm, np.minimum(fe[:-1], fe[1:]))
                covered = fmax + cl / 4 <= excl_r; free = fmin - cl / 4 > excl_r; part = ~covered & ~free
            else: free = np.ones(n, bool); part = np.zeros(n, bool)
            deep_c = smax > depth; unk_c = (~deep_c) & (smax + cl / 4 > depth)
            deep = deep_c & free; unk = (unk_c & free) | ((deep_c | unk_c) & part)
            tot['deep_len_mm'] += float(deep.sum() * cl * 1e3); tot['unknown_len_mm'] += float(unk.sum() * cl * 1e3)
            tot['deep_cells'] += int(deep.sum()); tot['unknown_cells'] += int(unk.sum())      # unrounded classification
            pb['deep_len_mm'] += float(deep.sum() * cl * 1e3); pb['unknown_len_mm'] += float(unk.sum() * cl * 1e3)
            if deep.any():
                pk = float(smax[deep].max() * 1e3); tot['peak_mm'] = max(tot['peak_mm'], pk); pb['peak_mm'] = max(pb['peak_mm'], pk)
            runs = int(deep[0]) + int(((~deep[:-1]) & deep[1:]).sum())
            if prev_deep and deep[0]: runs -= 1
            tot['components'] += runs; prev_deep = bool(deep[-1])
        if pb['deep_len_mm'] or pb['unknown_len_mm']: per[bone] = dict(pb)          # unrounded (Nord #8221811032)
    tot['load_raw_mm'] = float(tot['deep_len_mm'] + tot['unknown_len_mm'])             # full precision for search/termination
    for k_ in ('deep_len_mm', 'unknown_len_mm', 'peak_mm', 'inside_len_mm'): tot[k_] = round(float(tot[k_]), 3)   # presentation only
    if per_bone: tot['per_bone'] = per
    return tot


def fan_rows_through_bone(B, P, sp, side, bones):
    """v3.3 girdle reporter: straight rows (index parametrisation as the built fan) scored with polyline_deep.
    Returns (rows with deep length, rows with only UNKNOWN, rows)."""
    import spine_param as S
    S0 = straight_rows(P, sp, side); own = {}
    for b_, r in sp['origins'] + [sp['insertion']]: own.setdefault(S.slot_of(b_, side), []).append(np.asarray(P[S.key(b_, r, side)], float).mean(0))
    res = [polyline_deep(B, row, bones, own) for row in S0]
    return sum(r['deep_len_mm'] > 0 for r in res), sum(r['deep_len_mm'] == 0 and r['unknown_len_mm'] > 0 for r in res), len(S0)


def row_states(B, rows, bones, own):
    """Classification by integer deep/UNKNOWN cell counts (unrounded). Summed lengths are per bone and may overlap
    where bones are close (a sum over bones, not a union). Per row: deep-only / UNKNOWN-only / mixed / clear (polyline_deep), with the summed lengths, for reporting
    pre-lift and post-lift rows separately (Nord #8215640006)."""
    st = dict(deep_only=0, unknown_only=0, mixed=0, clear=0, deep_len_mm=0.0, unknown_len_mm=0.0)
    for row in rows:
        r = polyline_deep(B, row, bones, own); d, u = r.get('deep_cells', 0) > 0, r.get('unknown_cells', 0) > 0   # cell counts, not rounded mm
        st['mixed' if d and u else 'deep_only' if d else 'unknown_only' if u else 'clear'] += 1
        st['deep_len_mm'] += r['deep_len_mm']; st['unknown_len_mm'] += r['unknown_len_mm']
    st['deep_len_mm'] = round(st['deep_len_mm'], 3); st['unknown_len_mm'] = round(st['unknown_len_mm'], 3); return st

def candidate_score(vol, rows_post=None):
    """Score for choosing between display candidates (lower is better): count of failing criteria, then their sum.
    UNKNOWN edges and UNKNOWN rows count as failures, never as clear (QA #8214777217)."""
    bad_rows = 0 if rows_post is None else rows_post['deep_only'] + rows_post['mixed'] + rows_post['unknown_only']
    # unknown_edges (UNKNOWN-only) is a subset of unknown_any_edges: count UNKNOWN once (Nord #8216912505)
    shell = vol.get('degenerate_faces', 0) + vol.get('folded_edges', 0) + vol.get('self_hits', 0)
    o = vol.get('orient', {}); o_blk = min(o.get('blocked_pos', 0), o.get('blocked_neg', 0)); o_amb = int(o.get('status') in ('ambiguous', 'unknown'))
    # extrusion orientation (QA #8232005248): blocked vertices are KNOWN violations, an ambiguous sign is UNKNOWN
    flags = [vol['folds'], vol['deep_edges'], vol.get('unknown_any_edges', vol.get('unknown_edges', 0)), vol['bone_verts_inside'], bad_rows, shell, o_blk, o_amb]
    known = vol['deep_edges'] + vol['bone_verts_inside'] + vol['folds'] + shell + o_blk + (0 if rows_post is None else rows_post['deep_only'] + rows_post['mixed'])
    # tie policy: fewer failing criteria; then fewer KNOWN violations (deep, folds, bone inside) - a confirmed deep
    # problem ranks worse than an unresolved one; then the total; then input order (Nord #8221811032)
    return (sum(f > 0 for f in flags), known, sum(flags))

def outward_slab_clamped(B, S2, h, bones, margin=0.0005, h_min=0.0005, smooth=2):
    """Like outward_slab, but each vertex's thickness is limited by the free space along its outward normal: the
    segment p -> p + h n is tested exactly against the listed bones and the thickness is cut to (first hit - margin),
    never below h_min. For a sheet lying between two bones (serratus anterior between ribs and scapula) the volume
    then fills the gap instead of running into the second bone. Returns verts (Nv, 3), faces (closed, outward)."""
    from spine_param import _closed_slab
    import ql_param as Q
    R, K, _ = S2.shape; P_ = S2.reshape(-1, 3); n, _ = nearest_bone_normal(B, P_, bones); n = n.reshape(R, K, 3)
    for _ in range(smooth):
        n[1:-1] = 0.5 * n[1:-1] + 0.25 * (n[:-2] + n[2:]); n /= np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-12)
    hv = np.repeat(np.asarray(h, float)[:, None], K, 1).reshape(-1); nf = n.reshape(-1, 3)
    for bone in bones_near(B, np.concatenate([P_, P_ + hv[:, None] * nf]), bones):
        tris, kd, rmax = _bone_tris(B, bone)
        for i, (p, d, L) in enumerate(zip(P_, nf, hv)):
            cand = kd.query_ball_point(p + 0.5 * L * d, 0.5 * L + rmax)
            if not cand: continue
            hit, t = _seg_tri_t(p[None], (L * d)[None], tris[cand])
            if hit.any(): hv[i] = max(h_min, min(hv[i], t[0][hit[0]].min() * L - margin))
    outer = P_ + hv[:, None] * nf
    _, F = _closed_slab(S2[None], np.ones(R) * 1e-3, nf.mean(0))
    V = np.concatenate([outer, P_]); c = Q.mesh_checks(V[None], F)
    if not c['outward']:
        V = np.concatenate([P_, outer]); c = Q.mesh_checks(V[None], F)
    return V, F

def shell_diagnostics(V, F, fold_cos=-0.9, chunk=400):
    """Whole-shell diagnostics of a built volume (Nord #8226633276): degenerate faces (area <= 1e-12 x longest
    edge^2); folded edges (the two faces on an edge have normals with cos < fold_cos: they lie (nearly) on top of each
    other - a positive-area overlap of incident faces that the row-normal fold test can miss); and self-intersections
    (edge of one face through the interior of a non-incident face, chunked Moller-Trumbore). Diagnostics, not a
    proof of embedding: coplanar overlaps of faces sharing only a vertex are not detected, the fold test is an angle
    heuristic, and the intersection test uses an absolute determinant epsilon (Nord #8229779652) - an exact
    area-overlap comparator is still missing. HEURISTIC warnings, not an exact clearance or embedding certificate."""
    import geom_checks as GC
    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]; n = np.cross(b - a, c - a); ar = np.linalg.norm(n, axis=1)
    L2 = np.maximum.reduce([np.einsum('ij,ij->i', b - a, b - a), np.einsum('ij,ij->i', c - b, c - b), np.einsum('ij,ij->i', a - c, a - c)])
    degenerate = ar <= 1e-12 * L2; nu = n / np.maximum(ar, 1e-300)[:, None]
    E = np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), axis=1); fid = np.tile(np.arange(len(F)), 3)
    order = np.lexsort((E[:, 1], E[:, 0])); Es, fs = E[order], fid[order]; folded = 0
    same = np.all(Es[1:] == Es[:-1], axis=1)
    for k in np.nonzero(same)[0]:
        f1, f2 = fs[k], fs[k + 1]
        if not (degenerate[f1] or degenerate[f2]) and nu[f1] @ nu[f2] < fold_cos: folded += 1
    Eu = np.unique(E, axis=0); hits = 0
    for k0 in range(0, len(Eu), chunk):
        Ec = Eu[k0:k0 + chunk]; h = GC._edge_tri_hits(V, Ec, V, F)
        shared = (Ec[:, None, 0:1] == F[None]).any(-1) | (Ec[:, None, 1:2] == F[None]).any(-1); hits += int((h & ~shared).sum())
    return dict(degenerate_faces=int(degenerate.sum()), folded_edges=int(folded), self_hits=int(hits))

def closest_face(B, bone, p, tie_tol=1e-12):
    """True closest triangle(s) of the bone surface to p (Anatomy #8228546614, Nord #8229779652): the same globally
    bounded shortlist as surface_dist, then argmin of the exact point-triangle distance. Returns dict(face (lowest ID
    among ties), ties (all IDs within tie_tol), distance_m to THAT face, closest point, barycentric (w0, w1, w2))."""
    tris, kd, rmax = _bone_tris(B, bone); p = np.asarray(p, float)
    _, idx = kd.query(p, k=min(8, len(tris))); best = pt_tris_dist(p, tris[np.atleast_1d(idx)]).min()
    cand = np.array(kd.query_ball_point(p, best + rmax + 2 * tie_tol)); d = pt_tris_dist(p, tris[cand]); dm = d.min()   # tie_tol in the radius (QA #8230390781)
    ties = np.sort(cand[d <= dm + tie_tol]); f = int(ties[0]); a, b, c = tris[f]
    # closest point on that triangle: minimise over the barycentric simplex via the same edge/plane cases
    n = np.cross(b - a, c - a); nn = np.linalg.norm(n); cands = []
    if nn > 0:
        q = p - ((p - a) @ (n / nn)) * (n / nn); T = np.array([b - a, c - a]).T
        w12, *_ = np.linalg.lstsq(T, q - a, rcond=None); w = np.array([1 - w12.sum(), w12[0], w12[1]])
        if np.all(w >= -1e-12): cands.append((np.linalg.norm(p - q), q, np.clip(w, 0, 1) / np.clip(w, 0, 1).sum()))
    for (u, v, iu, iv) in ((a, b, 0, 1), (b, c, 1, 2), (c, a, 2, 0)):
        e = v - u; t = float(np.clip((p - u) @ e / max(e @ e, 1e-300), 0, 1)); q = u + t * e; w = np.zeros(3); w[iu] = 1 - t; w[iv] = t
        cands.append((np.linalg.norm(p - q), q, w))
    dist, q, w = min(cands, key=lambda x: x[0])
    return dict(face=f, ties=[int(x) for x in ties], distance_m=float(dist), closest=q.tolist(), barycentric=[float(x) for x in w])


def fan_thickness(R, K, h_mid=0.004, h_end=0.0005):
    """Per-vertex thickness for a fan sheet (R rows x K points origin -> insertion): tapers from h_end at both ends
    of every row to h_mid in the middle, so converging rows near a common insertion do not overlap after extrusion."""
    u = np.linspace(0, 1, K); return np.repeat((h_end + (h_mid - h_end) * np.sin(np.pi * u))[None], R, 0)
