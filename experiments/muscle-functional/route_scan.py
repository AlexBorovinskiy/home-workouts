"""Route scan of registered MTU paths over a whole exported cycle (and optional intermediate poses), ready for the ANATOMY
registration (#7705396473 / #7715489576 ask Claude to "test route outside tibia/talus and continuous sampled/intermediate
poses, allowing only declared terminal surface contact").

For every unique descent pose (ascent = exact mirror) and every muscle in the registry: path length, wrap engagement, and
segment-triangle crossings with the bone meshes. Contact that is DECLARED is not counted: crossings with the origin/insertion body
near the attachment point (terminal surface contact, within TERMINAL_MM = 5 mm of the attachment point). Any other crossing is reported
with its frame, body and segment index. Interior length measures strict penetration. A surface-coincident sample
has unresolved parity (UNKNOWN). Neither zero known length nor the absence of crossings permits surface contact.

Usage (from experiments/muscle-functional):
  REGISTRY=registry.json FRAMES=squat_frames_glideBs3.json [MID=squat_frames_glideBs3_mid.json] [MUSCLES=ta,tp] \
  OUT=route_scan_<tag>.json python3 route_scan.py
With the MUSCLE-01A synthetic fixture the output is a harness test only (fixture points are a grid, not anatomy)."""
import os, sys, json
if __name__ == '__main__':   # FIRST statement after os: remove a stale OUT before ANY import, data load or hash can fail (QA #7832206155)
    OUTP = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.environ.get('OUT', 'route_scan.json'))
    for _p in (OUTP, OUTP + '.tmp'):
        if os.path.lexists(_p): os.remove(_p)
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', 'ankle-recalibration'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'analysis')); os.environ.setdefault('ANKLE_DATA', os.path.join(ROOT, 'data_sym'))
import mtu
from geom import surf
mat = lambda v: np.array(v, float).reshape(4, 4).T
FOOT = ('navicular', 'cuboid', 'medial_cuneiform', 'intermediate_cuneiform', 'lateral_cuneiform', 'metatarsal_1', 'metatarsal_2', 'metatarsal_3',
        'metatarsal_4', 'metatarsal_5', 'phalange_foot_1', 'phalange_foot_2', 'phalange_foot_3', 'phalange_foot_4', 'phalange_foot_5')
MESHES = {'tibia': 'tibia', 'fibula': 'fibula', 'talus': 'talus', 'calcaneus': 'calcaneus', **{m: 'forefoot' for m in FOOT}}   # mesh -> frames body
NOT_SCANNED = ['femur', 'patella', 'pelvis']
CLOSED = {}
import hashlib
from squat_sym import mesh as _mesh
HASH = {m: hashlib.sha256(np.asarray(_mesh(m, 'r'), '<f4').tobytes()).hexdigest() for m in MESHES}   # positions float32 LE, as ANATOMY bindings   # separate buffers; reported as not checked, never as 0 crossings
NFACE = {m: len(np.asarray(_mesh(m, 'r')).reshape(-1, 9)) for m in MESHES}   # original triangle count per mesh (ids 0 .. NFACE-1)
TERM = float(os.environ.get('TERMINAL_MM', '5')) / 1000   # declared terminal contact: crossings within this distance of the attachment point


def hits_on_segment(P0, P1, tris):
    """Moller-Trumbore (same arithmetic as mtu.segment_mesh_crossings); returns the intersection points."""
    d = P1 - P0; e1 = tris[:, 1] - tris[:, 0]; e2 = tris[:, 2] - tris[:, 0]; h = np.cross(d, e2); a = (e1 * h).sum(1)
    ok = np.abs(a) > 1e-24; f = np.where(ok, 1 / np.where(ok, a, 1), 0); s = P0 - tris[:, 0]; u = f * (s * h).sum(1); q = np.cross(s, e1)
    v = f * (d * q).sum(1); t = f * (e2 * q).sum(1); m = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t >= 0) & (t <= 1)
    return P0 + t[m][:, None] * d, np.nonzero(m)[0]


def unique_descent(F):
    out, last = [], None
    for f in F:
        if f.get('direction') not in ('descent', None) and f.get('hold_until') is None: continue
        k = json.dumps(f['bones_right'], sort_keys=True)
        if k != last: out.append(f); last = k
    return out


def winding(P, tris):
    """Generalised winding number of point P w.r.t. a closed triangle mesh (Van Oosterom-Strackee solid angles / 4 pi)."""
    a, b, c = tris[:, 0] - P, tris[:, 1] - P, tris[:, 2] - P; la, lb, lc = (np.linalg.norm(x, axis=1) for x in (a, b, c))
    num = np.einsum('ij,ij->i', a, np.cross(b, c)); den = la * lb * lc + np.einsum('ij,ij->i', a, b) * lc + np.einsum('ij,ij->i', b, c) * la + np.einsum('ij,ij->i', c, a) * lb
    return float(2 * np.arctan2(num, den).sum() / (4 * np.pi))


RAYS = np.array([[1, 1, 1], [0.8, -0.35, 0.49], [-0.31, 0.77, 0.56], [0.13, 0.42, -0.9], [-0.66, -0.52, 0.54]], float)
RAYS /= np.linalg.norm(RAYS, axis=1)[:, None]     # first ray (1,1,1) is deliberately axis-diagonal: the cube control must force a retry


def ray_crossings(P, d, tris, eps=1e-9):
    """Ray P + s d (s in [0, 10 m]): returns hit count, or None if any hit is degenerate (on an edge/vertex: a barycentric
    coordinate within eps, or a near-parallel triangle within reach), in which case the caller retries another direction."""
    e1 = tris[:, 1] - tris[:, 0]; e2 = tris[:, 2] - tris[:, 0]; h = np.cross(d, e2); a = (e1 * h).sum(1)
    ok = np.abs(a) > 1e-24; f = np.where(ok, 1 / np.where(ok, a, 1), 0); sv = P - tris[:, 0]; u = f * (sv * h).sum(1); q = np.cross(sv, e1)
    v = f * (d * q).sum(1); t = f * (e2 * q).sum(1); w = 1 - u - v
    hit = ok & (u >= -eps) & (v >= -eps) & (w >= -eps) & (t >= 0) & (t <= 10.0)
    if (hit & ((np.abs(u) <= eps) | (np.abs(v) <= eps) | (np.abs(w) <= eps))).any(): return None
    return int(hit.sum())


def _nearby(P0, P1, tris):
    """Triangle boxes touching the segment box, padded only for coordinate arithmetic."""
    a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
    lo = np.minimum(np.minimum(a, b), c)
    hi = np.maximum(np.maximum(a, b), c)
    scale = np.maximum(np.abs(lo), np.abs(hi)).max(axis=1)
    pad = 16 * np.finfo(float).eps * np.maximum(scale, np.max(np.abs([P0, P1])))
    mask = ((lo - np.maximum(P0, P1) <= pad[:, None]) &
            (np.minimum(P0, P1) - hi <= pad[:, None])).all(axis=1)
    return tris[mask].astype(float, copy=False), pad[mask]


def _projection(v, axis):
    """Parameter of the orthogonal projection onto an axis, zero for a collapsed axis."""
    norm2 = (axis * axis).sum(axis=-1)
    return np.divide((v * axis).sum(axis=-1), norm2,
                     out=np.zeros_like(norm2), where=norm2 > 0)[..., None]


def _on_surface(P, tris):
    """An origin on a triangle makes ray parity ambiguous at t=0 (#7878898963).

    Viewed along each edge, the triangle projects to a line segment from that edge
    to the opposite vertex. Membership in all three projections tests both the
    plane and the three half-spaces, without dividing by a thin triangle's area.
    """
    local, pad = _nearby(P, P, tris)
    if not len(local):
        return False
    edge = np.roll(local, -1, axis=1) - local
    opposite = np.roll(local, 1, axis=1) - local
    height = opposite - _projection(opposite, edge) * edge
    point = P - local
    point -= _projection(point, edge) * edge
    nearest = _projection(point, height).clip(0, 1) * height
    distance = np.linalg.norm(point - nearest, axis=2)
    return bool((distance <= pad[:, None]).all(axis=1).any())


def _edge_knots(P0, P1, tris, length):
    """Recover occupancy cuts at shared edges, including ends of coplanar runs.

    After rotation, strict triangle hits can miss both neighbours. Project each
    candidate edge perpendicular to the line and find its closest point to the
    projected origin. These are sampling cuts only, never terminal events.
    """
    local, pad = _nearby(P0, P1, tris)
    direction = (P1 - P0) / length
    rel = local - P0
    perp = rel - (rel @ direction)[:, :, None] * direction
    edge = np.roll(perp, -1, axis=1) - perp
    u = _projection(-perp, edge).clip(0, 1)
    distance = np.linalg.norm(perp + u * edge, axis=2)
    i, j = np.nonzero(distance <= pad[:, None])
    closest = rel[i, j] + u[i, j] * (rel[i, (j + 1) % 3] - rel[i, j])
    t = (closest @ direction) / length
    return t[(t > 0) & (t < 1)]


def inside_robust(P, tris):
    """Strict parity. A surface origin or exhaustion of the oblique rays returns None (UNKNOWN)."""
    if _on_surface(P, tris):
        return None
    for d in RAYS:
        n = ray_crossings(P, d, tris)
        if n is not None: return n % 2 == 1
    return None


def inside_parity(P, tris):
    r = inside_robust(P, tris); return bool(r) if r is not None else False


def closed_mesh(F):
    """Every undirected edge shared by exactly two faces (watertight) -> interior classification is meaningful."""
    E = np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), axis=1); _, cnt = np.unique(E, axis=0, return_counts=True)
    return bool((cnt == 2).all())


def interior_length(P0, P1, X, tris, tol=1e-9):
    """Strict interior length in metres, or None if any subinterval is unresolved."""
    known, unknown = _interior_parts(P0, P1, X, tris, tol)
    return None if unknown else known


def _interior_parts(P0, P1, X, tris, tol=1e-9):
    """Length (m) of the segment inside the solid. Crossing parameters are clustered (a segment through a shared edge or
    vertex hits several triangles at the same t, NORD #7736555738), then EACH sub-interval between distinct crossings is
    classified by a robust inside test at its midpoint (no toggling, so tangencies and duplicate hits cannot flip the state).
    Retain the known subtotal and flag any unresolved remainder, even within one segment/mesh pair."""
    d = P1 - P0; Lg = float(np.linalg.norm(d))
    if Lg == 0: return 0.0, False
    hits = np.linalg.norm(X - P0, axis=1) / Lg if len(X) else np.zeros(0)
    # Keep the original intersection parameter whenever a cut is already present.
    extra = [t for t in _edge_knots(P0, P1, tris, Lg) if not (np.abs(hits - t) <= tol).any()]
    ts = np.sort(np.concatenate([hits, extra]))
    u = []
    for t in ts:
        if not u or t - u[-1] > tol: u.append(float(t))
    knots = [0.0] + [t for t in u if tol < t < 1 - tol] + [1.0]; L = 0.0
    unknown = False
    for t0, t1 in zip(knots[:-1], knots[1:]):
        ins = inside_robust(P0 + 0.5 * (t0 + t1) * d, tris)
        if ins is None: unknown = True
        elif ins: L += (t1 - t0) * Lg
    return L, unknown


def occupancy(inner, classified_zero=0):
    """Aggregate interior intervals without hiding UNKNOWN (ANATOMY #7737676358): complete = every scanned segment/mesh classified;
    unknown = only UNKNOWN entries; partial = numeric plus UNKNOWN (known subtotal is then a LOWER bound).
    A mixed pair contributes one classified subtotal and one UNKNOWN entry for the unresolved remainder."""
    num = [x['interior_mm'] for x in inner if not isinstance(x['interior_mm'], str)]; unk = sum(isinstance(x['interior_mm'], str) for x in inner)
    status = 'complete' if unk == 0 else ('unknown' if not num and classified_zero == 0 else 'partial')   # classified zeros count as known evidence (ANATOMY #7739477113)
    return dict(occupancy_status=status, interior_known_mm=float(sum(num)), interior_unknown_entries=int(unk), classified_pairs=int(len(num) + classified_zero),
                interior_total_mm=(float(sum(num)) if status == 'complete' else None))


def declared(R, pid, synthetic, hashes):
    """Declared terminal contact of a path endpoint (ANATOMY #7728089430). Registered paths: the point must carry
    declared_contact = {meshes: {mesh: {faces: [triangle ids], mesh_sha256: positions-float32-LE hash}}, radius_mm: optional};
    absent -> NO contact authorised; explicit empty meshes -> none. Triangle ids index the mesh buffer (data_sym, 9 floats/triangle).
    Synthetic fixture only (registry status contains SYNTHETIC): fallback = every mesh of the point's body, any face, TERMINAL_MM.
    Returns {mesh: set(faces) | None(any)}, radius_m | None, source."""
    p = R['points'][pid]
    if 'declared_contact' not in p:
        return ({m: None for m, b in MESHES.items() if b == p['body']}, TERM, 'synthetic_fallback') if synthetic else ({}, None, 'none_declared')
    d = p['declared_contact']; ms = d.get('meshes')
    if ms is None: raise mtu.RegistryError('declared_contact of %s has no meshes field (use {} for none)' % pid)
    out = {}
    for m, spec in ms.items():
        if m not in MESHES: raise mtu.RegistryError('unknown mesh %s in %s' % (m, pid))
        if spec.get('mesh_sha256') != hashes[m]: raise mtu.RegistryError('mesh hash mismatch for %s in %s' % (m, pid))
        fl = spec.get('faces')
        # fail closed (QA #7830092345): canonical original face ids only - a JSON list of plain integers (bool excluded),
        # 0 <= id < number of triangles of THAT mesh; no coercion of floats/strings, no silent selection of another face
        if not isinstance(fl, list) or not fl: raise mtu.RegistryError('no approved faces (non-empty list required) for %s in %s' % (m, pid))
        bad = [i for i in fl if type(i) is not int or not (0 <= i < NFACE[m])]
        if bad: raise mtu.RegistryError('invalid face id(s) %r for %s in %s: integers 0..%d required' % (bad[:5], m, pid, NFACE[m] - 1))
        out[m] = set(fl)
    r = d.get('radius_mm')
    if r is not None and (type(r) not in (int, float) or not np.isfinite(r) or r <= 0): raise mtu.RegistryError('invalid radius_mm %r in %s' % (r, pid))
    return out, (None if r is None else float(r) / 1000), 'declared'


def scan(R, frames, muscles, S, label):
    rows = []
    for f in frames:
        pose = {b: mat(v) for b, v in f['bones_right'].items()}
        T = {m: (S[m][0] @ pose[MESHES[m]][:3, :3].T + pose[MESHES[m]][:3, 3])[S[m][2]] for m in S}
        r = dict(t=f['t'], drop_mm=f.get('pelvis_drop_mm'), source=label, muscles={})
        for mu in muscles:
            L, poly, eng = mtu.path_length(R, mu, pose); items = R['muscles'][mu]['path']
            syn = 'SYNTHETIC' in str(R.get('status', '')).upper()
            ends = [(0, declared(R, items[0], syn, HASH), 0), (len(poly) - 2, declared(R, items[-1], syn, HASH), -1)]; hits, excl = [], []   # list, not dict: a one-segment path has both endpoints on segment 0 (ANATOMY #7731122382)
            for k in range(len(poly) - 1):
                for m in S:
                    X, tri = hits_on_segment(poly[k], poly[k + 1], T[m]); keep = np.ones(len(X), bool)
                    for kk, (dm, rad, src), e in ends:
                        if k != kk or m not in dm: continue
                        dist = np.linalg.norm(X - poly[e], axis=1); other = np.linalg.norm(X - poly[-1 - e], axis=1)   # e=0 -> other end -1; e=-1 -> other end 0
                        ok = np.array([(dm[m] is None or int(j) in dm[m]) for j in tri], bool) & ((dist <= rad) if rad is not None else True) & (dist <= other)   # attribution: an endpoint excuses only hits nearer to it than to the other path end
                        for j, dd in zip(tri[ok & keep], dist[ok & keep]): excl.append(dict(segment=k, mesh=m, face=int(j), endpoint='origin' if e == 0 else 'insertion', dist_mm=float(dd * 1000), reason=src))
                        keep &= ~ok
                    if keep.any():
                        Lk = np.linalg.norm(poly[k + 1] - poly[k]); tk = np.linalg.norm(X[keep] - poly[k], axis=1) / max(Lk, 1e-300); o = np.argsort(tk); ev = []
                        for tt, ff in zip(tk[o], tri[keep][o]):   # one event per distinct t: a crossing through a shared edge/vertex hits several faces (NORD #7736555738)
                            if ev and tt - ev[-1]['t'] <= 1e-9: ev[-1]['faces'].append(int(ff))
                            else: ev.append(dict(t=float(tt), faces=[int(ff)]))
                        hits.append(dict(segment=k, mesh=m, body=MESHES[m], crossings=len(ev), triangle_hits=int(keep.sum()), events=ev[:20], faces=[int(j) for j in tri[keep]][:20],
                                                    nearest_to_endpoint_mm=float(min(np.linalg.norm(X[keep] - poly[0], axis=1).min(), np.linalg.norm(X[keep] - poly[-1], axis=1).min()) * 1000)))
            inner = []; zero_pairs = 0
            for k in range(len(poly) - 1):
                for m in S:
                    if not (CLOSED[m] if m in CLOSED else closed_mesh(S[m][2])): inner.append(dict(segment=k, mesh=m, interior_mm='UNKNOWN (mesh not closed)')); continue
                    lo, hi = T[m].reshape(-1, 3).min(0), T[m].reshape(-1, 3).max(0)
                    if (np.minimum(poly[k], poly[k + 1]) > hi).any() or (np.maximum(poly[k], poly[k + 1]) < lo).any(): continue   # segment outside the mesh AABB: cannot be inside
                    X, _ = hits_on_segment(poly[k], poly[k + 1], T[m])
                    li, unknown = _interior_parts(poly[k], poly[k + 1], X, T[m])
                    if li > 0: inner.append(dict(segment=k, mesh=m, interior_mm=li * 1000))
                    if unknown: inner.append(dict(segment=k, mesh=m, interior_mm='UNKNOWN (boundary or degenerate inside test)'))
                    elif li == 0: zero_pairs += 1
            r['muscles'][mu] = dict(length_m=L, wraps_engaged=eng, undeclared_crossings=hits, excluded_declared_contact=excl, interior_intervals=inner, **occupancy(inner, zero_pairs))
        rows.append(r)
    return rows


def scan_events_cube(CT):
    """(triangle hits, distinct events) for the cube transverse segment through the face diagonals: expected (4, 2)."""
    A, B = np.array([-1, .5, .5]), np.array([2, .5, .5]); X, tri = hits_on_segment(A, B, CT); t = np.sort(np.linalg.norm(X - A, axis=1) / 3.0)
    return int(len(X)), int(1 + (np.diff(t) > 1e-9).sum()) if len(t) else 0


def selftest(S, F):
    """Controls on the real tibia mesh at the first frame: (1) terminal-segment crossing within 1 mm of the origin -> not counted;
    (2) NON-terminal segment crossing ~1 mm from the origin (inside the 5 mm radius) -> must be counted; (3) straight chord through
    the tibia shaft from a tibia origin -> counted."""
    f = F[0]; M = mat(f['bones_right']['tibia']); V, N, _ = S['tibia']; i = int(np.argmax(V[:, 0])); v, n = V[i], N[i]
    t1 = np.cross(n, [0, 1, 0.]); t1 /= np.linalg.norm(t1); loc = lambda x: x                               # points are tibia-local already
    ins = v + 0.15 * np.array([0, -1, 0.]) + 0.03 * n
    def reg(path_pts, dc=None, status='REGISTERED TEST'):
        P = {('p%d' % k): dict(body='tibia', xyz=list(map(float, x))) for k, x in enumerate(path_pts)}
        if dc is not None: P['p0']['declared_contact'] = dc
        return dict(status=status, points=P, wraps={}, muscles={'c': dict(path=list(P))})
    term = [v - 0.0005 * n, v + 0.02 * n, ins]
    TT = (S['tibia'][0] @ M[:3, :3].T + M[:3, 3])[S['tibia'][2]]; P0w, P1w = (M[:3, :3] @ term[0] + M[:3, 3]), (M[:3, :3] @ term[1] + M[:3, 3])
    _, hit_faces = hits_on_segment(P0w, P1w, TT); hf = [int(j) for j in hit_faces]
    other = [j for j in range(len(TT)) if j not in hf][:5]
    a, b = v + 0.0005 * n, v - 0.2 * n; Xh, fh = hits_on_segment(M[:3, :3] @ a + M[:3, 3], M[:3, :3] @ b + M[:3, 3], TT)
    o = np.argsort(np.linalg.norm(Xh - (M[:3, :3] @ a + M[:3, 3]), axis=1)); f_in, f_out = int(fh[o[0]]), int(fh[o[-1]])
    Xl = (Xh[o[-1]] - M[:3, 3]) @ M[:3, :3]; ins2 = Xl + 0.0005 * (b - a) / np.linalg.norm(b - a)          # just beyond the exit (tibia local)
    def reg2(do, di):
        Rr = reg([a, ins2]); P = Rr['points']
        if do is not None: P['p0']['declared_contact'] = dict(meshes={'tibia': dict(faces=do, mesh_sha256=HASH['tibia'])})
        if di is not None: P['p1']['declared_contact'] = dict(meshes={'tibia': dict(faces=di, mesh_sha256=HASH['tibia'])})
        return Rr
    cases = {'registered_two_point_both_declared_not_counted': (reg2([f_in], [f_out]), False),
             'registered_two_point_origin_only_counted': (reg2([f_in], None), True),
             'registered_two_point_insertion_only_counted': (reg2(None, [f_out]), True),
             'registered_two_point_swapped_faces_counted': (reg2([f_out], [f_in]), True),
             'synthetic_fallback_terminal_not_counted': (reg(term, status='SYNTHETIC ONLY'), False),
             'registered_absent_declaration_counted': (reg(term), True),
             'registered_explicit_empty_counted': (reg(term, dict(meshes={})), True),
             'registered_declared_face_not_counted': (reg(term, dict(meshes={'tibia': dict(faces=hf, mesh_sha256=HASH['tibia'])})), False),
             'registered_same_mesh_outside_footprint_counted': (reg(term, dict(meshes={'tibia': dict(faces=other, mesh_sha256=HASH['tibia'])})), True),
             'nonterminal_near_origin_counted': (reg([v + 0.002 * n, v + 0.02 * n, v - 0.004 * n + 0.001 * t1, v + 0.03 * n + 0.001 * t1, ins], status='SYNTHETIC ONLY'), True),
             'shaft_chord_counted': (reg([v + 0.001 * n, v - 0.2 * n], status='SYNTHETIC ONLY'), True)}
    w_in = v - 0.004 * n
    icases = {'interior_double_declared_chord_reported': (reg2([f_in], [f_out]), True),
              'interior_wholly_internal_segment_reported': (reg([w_in, w_in + 0.003 * t1], status='SYNTHETIC ONLY'), True),
              'interior_external_touch_zero': (reg([v + 0.0000001 * n, v + 0.03 * n], status='SYNTHETIC ONLY'), False)}
    out = {}
    for q in (v - 0.004 * n, v + 0.004 * n, w_in + 0.002 * t1):
        qw = M[:3, :3] @ q + M[:3, 3]; out.setdefault('parity_matches_winding', dict(ok=True))
        out['parity_matches_winding']['ok'] &= (winding(qw, TT) > 0.5) == inside_parity(qw, TT)
    CV = np.array([[x, y, z] for x in (0, 1) for y in (0, 1) for z in (0, 1)], float)
    CF = np.array([[0, 2, 3], [0, 3, 1], [4, 5, 7], [4, 7, 6], [0, 1, 5], [0, 5, 4], [2, 6, 7], [2, 7, 3], [0, 4, 6], [0, 6, 2], [1, 3, 7], [1, 7, 5]])
    CT = CV[CF]; A, B = np.array([-1, .5, .5]), np.array([2, .5, .5]); XA, _ = hits_on_segment(A, B, CT)
    out['cube_shared_edge_transverse_interior_1'] = dict(hits=int(len(XA)), interior=interior_length(A, B, XA, CT), ok=interior_length(A, B, XA, CT) is not None and abs(interior_length(A, B, XA, CT) - 1) < 1e-9)
    out['cube_centre_inside_despite_diagonal_ray_through_vertex'] = dict(first_ray_degenerate=ray_crossings(np.array([.5, .5, .5]), RAYS[0], CT) is None, inside=inside_robust(np.array([.5, .5, .5]), CT),
                                                                         ok=ray_crossings(np.array([.5, .5, .5]), RAYS[0], CT) is None and inside_robust(np.array([.5, .5, .5]), CT) is True)
    A2, B2 = np.array([-1, 0, .5]), np.array([2, 0, .5]); XB, _ = hits_on_segment(A2, B2, CT); li = interior_length(A2, B2, XB, CT)
    U = 'UNKNOWN (test)'; a1, a2, a3 = occupancy([dict(interior_mm=U)]), occupancy([]), occupancy([dict(interior_mm=3.0), dict(interior_mm=U)])
    out['occupancy_unknown_only_not_zero'] = dict(r=a1, ok=a1['occupancy_status'] == 'unknown' and a1['interior_total_mm'] is None)
    out['occupancy_empty_is_known_zero'] = dict(r=a2, ok=a2['occupancy_status'] == 'complete' and a2['interior_total_mm'] == 0.0)
    a4 = occupancy([dict(interior_mm=U)], classified_zero=1)
    out['occupancy_known_zero_plus_unknown_is_partial'] = dict(r=a4, ok=a4['occupancy_status'] == 'partial' and a4['interior_known_mm'] == 0.0 and a4['interior_total_mm'] is None)
    out['occupancy_mixed_is_partial_lower_bound'] = dict(r=a3, ok=a3['occupancy_status'] == 'partial' and a3['interior_total_mm'] is None and a3['interior_known_mm'] == 3.0)
    ev = scan_events_cube(CT); out['cube_shared_edge_counted_as_two_events'] = dict(r=ev, ok=ev == (4, 2))
    out['cube_face_grazing_segment_not_full_interior'] = dict(hits=int(len(XB)), interior=li, ok=li is None or li < 1e-9)
    for k, (Rr, expect) in icases.items():
        q = scan(Rr, [f], ['c'], {'tibia': S['tibia']}, 'selftest')[0]['muscles']['c']
        ok = (q['occupancy_status'] == 'complete' and (q['interior_known_mm'] > 1e-6) == expect)   # a known zero is required for the negative
        out[k] = dict(expected_interior=expect, status=q['occupancy_status'], interior_mm=q['interior_known_mm'], ok=ok)
    for k, (Rr, expect) in cases.items():
        hit = bool(scan(Rr, [f], ['c'], {'tibia': S['tibia']}, 'selftest')[0]['muscles']['c']['undeclared_crossings'])
        out[k] = dict(expected=expect, flagged=hit, ok=hit == expect)
    # malformed declarations are refused before use; valid edge ids are accepted (QA #7830092345)
    def dc(faces, radius=None):
        spec = dict(meshes={'tibia': dict(faces=faces, mesh_sha256=HASH['tibia'])}); spec.update({} if radius is None else dict(radius_mm=radius))
        try: return declared(dict(points={'p': dict(body='tibia', declared_contact=spec)}), 'p', False, HASH)
        except mtu.RegistryError: return 'refused'
    i0 = hf[0]; N = NFACE['tibia']
    bad = {'fractional': [i0 + 0.75], 'string': [str(i0)], 'bool': [True], 'negative': [-1], 'neg_fraction': [-0.75], 'one_past_end': [N],
           'float_integral': [float(i0)], 'none': [None], 'nested': [[i0]], 'not_a_list': str(i0), 'empty': []}
    out['malformed_face_ids_refused'] = dict(r={k: dc(v) == 'refused' for k, v in bad.items()}, ok=all(dc(v) == 'refused' for v in bad.values()))
    good = dc([0, N - 1, i0])
    out['valid_edge_face_ids_accepted'] = dict(ok=good != 'refused' and good[0]['tibia'] == {0, N - 1, i0})
    out['invalid_radius_refused'] = dict(ok=all(dc([i0], r) == 'refused' for r in (0, -1, float('nan'), True, '5')) and dc([i0], 5) != 'refused')
    return out


if __name__ == '__main__':   # OUTP removed at the top of the file; written atomically below
    reg = os.environ.get('REGISTRY', os.path.join(HERE, 'registry.muscle01a.synthetic.json')); R = mtu.load_registry(reg)
    F = json.load(open(os.path.join(ROOT, 'results', os.environ.get('FRAMES', 'squat_frames_glideBs3.json'))))['frames']
    muscles = [m for m in os.environ.get('MUSCLES', ','.join(R['muscles'])).split(',') if m]
    S = {m: surf(m, 'r') for m in MESHES}
    CLOSED.update({m: closed_mesh(S[m][2]) for m in S}); print('closed meshes', CLOSED)
    ST = selftest(S, F); print('selftest', ST); assert all(v['ok'] for v in ST.values())
    rows = scan(R, unique_descent(F), muscles, S, 'keys')
    if os.environ.get('MID'):
        rows += scan(R, json.load(open(os.path.join(ROOT, 'results', os.environ['MID'])))['frames'], muscles, S, 'mid')
    summ = {}
    for m in muscles:
        bad = [(r['source'], r['t'], h) for r in rows for h in r['muscles'][m]['undeclared_crossings']]
        Ls = [r['muscles'][m]['length_m'] for r in rows]
        summ[m] = dict(poses=len(rows), poses_with_undeclared_crossing=len({(s, t) for s, t, _ in bad}), first=bad[0] if bad else None,
                       length_range_m=[min(Ls), max(Ls)], meshes_hit=sorted({h['mesh'] for _, _, h in bad}),
                       poses_with_known_interior=sum(1 for r in rows if r['muscles'][m]['interior_known_mm'] > 0), max_known_interior_mm=max(r['muscles'][m]['interior_known_mm'] for r in rows),
                       poses_with_unknown=sum(1 for r in rows if r['muscles'][m]['occupancy_status'] != 'complete'), occupancy_complete_all=all(r['muscles'][m]['occupancy_status'] == 'complete' for r in rows))
        print(m, {k: v for k, v in summ[m].items() if k != 'first'})
    status = R.get('status', 'unknown')
    json.dump(dict(registry=os.path.basename(reg), registry_status=status, frames=os.environ.get('FRAMES', 'squat_frames_glideBs3.json'), mid=os.environ.get('MID'),
                   declared_contact_rule='only on the terminal segment of an endpoint: crossings with its declared meshes (default: meshes of its body) within its declared radius (default TERMINAL_MM) are not counted', terminal_mm=TERM * 1000, coverage=dict(closed_meshes=CLOSED, scanned_meshes=MESHES, not_scanned=NOT_SCANNED, mesh_positions_f32le_sha256=HASH), selftest=ST, summary=summ, rows=rows),
              open(OUTP + '.tmp', 'w'), indent=1)
    os.replace(OUTP + '.tmp', OUTP)   # appears only after a complete, successful run
