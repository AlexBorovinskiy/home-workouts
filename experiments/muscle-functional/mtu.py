"""MUSCLE-02-FUNCTIONAL (#3 7679366599): functional muscle-tendon path mechanics, independent of the source of attachments.

Contract (inputs):
  registry  JSON, units 'm'. points{id: {body, xyz (bone-local metres, same local buffers as the pose matrices)}},
            wraps{id: {type 'cylinder'|'sphere', body, center[3], axis[3] (cylinder), radius, side (+1/-1, cylinder only)}},
            muscles{id: {path: [pointId | {"wrap": wrapId}, ...], shared_edges: [edgeId,...] (optional)}},
            shared{edgeId: {path: [pointId, pointId], members: [muscleId,...]}} (optional; MUSCLE-01A 'achilles' is accepted).
            Physiological fields (Fmax, optimal_fiber_length, tendon_slack_length, pennation, activation_dynamics) may be null.
  pose      {body: 4x4 local->world} (column-vector convention; the frames JSON stores them column-major).
Outputs:
  path_length(reg, muscle, pose) -> L (m) and the polyline (with wrap tangent points / arcs sampled) and wrap engagement flags;
  moment_arm(reg, muscle, pose, coordinate, h) -> r = -dL/dq (m per rad), central differences, step study, and a flag when a wrap
     engages/disengages inside [q-h, q+h] (non-differentiable transition);
  MTUState: path length always; fiber/tendon lengths, activation and force are None unless the required parameters are given.
     No parameter is invented; force/activation are never derived from length.
Geometry: straight segments between consecutive points; a wrap item between two points is a one-sided obstacle that is used
only when needed: cylinder = one-sided obstacle (wrap whenever the straight line does not clear it by R on the allowed side,
so a line passing on the forbidden side is wrapped around the allowed side); sphere = wrap when the segment crosses it. Cylinder: exact geodesic (tangent lines + helical arc,
unrolled). Sphere: great-circle geodesic in the plane of (P, Q, centre). Both are C1 at engagement.
Polyline (for display / crossing scans): arc vertices on the circumscribed radius so chords never enter the obstacle; vertex offset
<= SAGITTA_TOL (1e-5 m). The returned length is the analytic geodesic, not the polyline length.
This module makes no anatomical claim; attachments must come from the verified registration (ANATOMY / CODEX), not from here."""
import json
import numpy as np

class RegistryError(ValueError): pass
class CoordinateError(ValueError): pass   # invalid generalized-coordinate description (refused before any perturbation)

def load_registry(path_or_dict):
    R = json.load(open(path_or_dict)) if isinstance(path_or_dict, str) else dict(path_or_dict)
    R.setdefault('wraps', {}); R.setdefault('shared', {})
    if 'achilles' in R and not R['shared']:          # MUSCLE-01A format: one shared edge, members keep their identity
        a = R['achilles']; R['shared'] = {'achilles': dict(path=list(a['path']), members=list(a['members']))}
    return R

def validate(R, bodies, max_local_m=1.0):
    """Negative-control friendly checks: units, known bodies, plausible local coordinates, path references, shared-edge membership."""
    if R.get('units') != 'm': raise RegistryError('units must be metres, got %r' % R.get('units'))
    for pid, p in R['points'].items():
        if p['body'] not in bodies: raise RegistryError('point %s: unknown body %r' % (pid, p['body']))
        if not np.all(np.isfinite(p['xyz'])) or np.linalg.norm(p['xyz']) > max_local_m: raise RegistryError('point %s: implausible local coordinates (units?)' % pid)
    for wid, w in R['wraps'].items():
        if w['body'] not in bodies: raise RegistryError('wrap %s: unknown body %r' % (wid, w['body']))
        if not (0 < w['radius'] < 0.2): raise RegistryError('wrap %s: implausible radius' % wid)
    for mid, m in R['muscles'].items():
        items = m['path']
        if not isinstance(items[0], str) or not isinstance(items[-1], str): raise RegistryError('muscle %s: path must start and end at points' % mid)
        for a, b in zip(items, items[1:]):
            if isinstance(a, dict) and isinstance(b, dict): raise RegistryError('muscle %s: two consecutive wraps are not supported' % mid)
        for it in items:
            if isinstance(it, str) and it not in R['points']: raise RegistryError('muscle %s: unknown point %s' % (mid, it))
            if isinstance(it, dict) and it['wrap'] not in R['wraps']: raise RegistryError('muscle %s: unknown wrap %s' % (mid, it['wrap']))
    for eid, e in R['shared'].items():
        for mid in e['members']:
            p = [x for x in R['muscles'][mid]['path'] if isinstance(x, str)]
            if not any(p[i:i + len(e['path'])] == e['path'] for i in range(len(p))): raise RegistryError('shared %s not contained in %s' % (eid, mid))
    return True

def _w(M, v, point=True):
    v = np.asarray(v, float); return M[:3, :3] @ v + (M[:3, 3] if point else 0)

def _circle_wrap(p, q, R, s):
    """2D: p, q outside circle radius R at origin, travel direction s (+1 ccw). Returns planar length, tangent angles, arc angle,
    or None if the straight segment does not cross the circle."""
    rp, rq = np.linalg.norm(p), np.linalg.norm(q)
    if rp <= R or rq <= R: raise ValueError('path point inside the wrap obstacle')   # checked first (QA 7680515146)
    d = q - p; dd = d @ d
    if dd < 1e-24: return None                         # no transverse displacement: projection is one point outside the circle -> straight
    t = -(p @ d) / dd
    if s == 0:                                         # two-sided (sphere plane): wrap only if the segment crosses the circle
        if np.linalg.norm(p + np.clip(t, 0, 1) * d) >= R: return None
    else:                                              # one-sided (cylinder): the allowed side is the one travelled with direction s;
        delta = s * (p[0] * d[1] - p[1] * d[0]) / np.linalg.norm(d)   # signed clearance of the line on the allowed side
        if not (0 < t < 1) or delta >= R: return None  # path already clears the obstacle on the allowed side -> straight
        s = int(s)
    ap, aq = np.arccos(R / rp), np.arccos(R / rq)
    tp = np.arctan2(p[1], p[0]) + s * ap; tq = np.arctan2(q[1], q[0]) - s * aq
    th = (s * (tq - tp)) % (2 * np.pi)
    return np.sqrt(rp * rp - R * R) + R * th + np.sqrt(rq * rq - R * R), tp, th

SAGITTA_TOL = 1e-5   # m; arc polyline tolerance (QA 7682399506)
def _arc_samples(R, th, tol=SAGITTA_TOL):
    """Number of arc vertices and the vertex radius: chords of the returned polyline stay OUTSIDE the obstacle (vertices on the
    circumscribed radius R/cos(dphi/2)); max vertex offset = R(1/cos(dphi/2)-1) <= tol. Length is always the analytic geodesic."""
    n = max(2, int(np.ceil(th / (2 * np.arccos(1 / (1 + tol / R))))) + 1); dphi = th / (n - 1)
    return n, R / np.cos(dphi / 2)
def _wrap_segment(P, Q, w, M):
    """Exact geodesic P->Q over a one-sided obstacle; returns (length, polyline points, engaged)."""
    c = _w(M, w['center']); R = float(w['radius'])
    if w['type'] == 'cylinder':
        a = _w(M, w['axis'], point=False); a /= np.linalg.norm(a)
        e1 = np.cross(a, [1.0, 0, 0]); e1 = e1 if np.linalg.norm(e1) > 1e-6 else np.cross(a, [0, 1.0, 0]); e1 /= np.linalg.norm(e1); e2 = np.cross(a, e1)
        loc = lambda X: np.array([(X - c) @ e1, (X - c) @ e2, (X - c) @ a]); p3, q3 = loc(P), loc(Q)
        res = _circle_wrap(p3[:2], q3[:2], R, int(w.get('side', 1)))
        if res is None: return float(np.linalg.norm(Q - P)), [P, Q], False
        Lxy, tp, th = res; L = float(np.hypot(Lxy, q3[2] - p3[2]))
        lp = np.sqrt(p3[:2] @ p3[:2] - R * R); s = int(w.get('side', 1)); pts = [P]; n_arc, Rv = _arc_samples(R, th)
        for u in np.linspace(0, 1, n_arc):
            ang = tp + s * th * u; z = p3[2] + (q3[2] - p3[2]) * (lp + R * th * u) / Lxy
            pts.append(c + Rv * np.cos(ang) * e1 + Rv * np.sin(ang) * e2 + z * a)
        return L, pts + [Q], True
    if w['type'] == 'sphere':
        u = P - c; v = Q - c
        if np.linalg.norm(u) <= R or np.linalg.norm(v) <= R: raise ValueError('path point inside the wrap obstacle')
        n = np.cross(u, v)
        if np.linalg.norm(n) < 1e-12:                  # collinear with the centre (QA 7682399506)
            if u @ v > 0: return float(np.linalg.norm(Q - P)), [P, Q], False      # same side: segment clears the sphere
            raise ValueError('sphere wrap undefined: P and Q on opposite sides through the centre (geodesic not unique)')
        e1 = u / np.linalg.norm(u); e2 = np.cross(n / np.linalg.norm(n), e1)
        p2, q2 = np.array([u @ e1, u @ e2]), np.array([v @ e1, v @ e2])
        if np.linalg.norm(p2 + np.clip(-(p2 @ (q2 - p2)) / ((q2 - p2) @ (q2 - p2)), 0, 1) * (q2 - p2)) >= R: return float(np.linalg.norm(Q - P)), [P, Q], False
        res = _circle_wrap(p2, q2, R, +1)            # in this basis q lies at positive angle (< pi): ccw is the shorter way
        if res is None: return float(np.linalg.norm(Q - P)), [P, Q], False
        L, tp, th = res; n_arc, Rv = _arc_samples(R, th); pts = [P] + [c + Rv * (np.cos(tp + th * x) * e1 + np.sin(tp + th * x) * e2) for x in np.linspace(0, 1, n_arc)] + [Q]
        return float(L), pts, True
    raise RegistryError('unknown wrap type %r' % w['type'])

def _sphere_branch(P, Q, w, M):
    """Unit normal of the great-circle plane of an ENGAGED sphere geodesic (None if not a sphere or not engaged). Near antipodal
    alignment the shortest route jumps to the other side of the sphere while the length stays continuous; that shows up as a
    reversal of this normal (QA #7808897870)."""
    if w['type'] != 'sphere': return None
    L, _, eng = _wrap_segment(P, Q, w, M)
    if not eng: return None
    c = _w(M, w['center']); n = np.cross(P - c, Q - c); return n / np.linalg.norm(n)

def path_length(R, mid, pose):
    items = R['muscles'][mid]['path']; L = 0.0; poly = []; engaged = {}
    X = lambda pid: _w(pose[R['points'][pid]['body']], R['points'][pid]['xyz'])
    # engagement is kept PER OCCURRENCE (QA #7807259814): a wrap id used once keeps its plain key; a repeated id gets one key per
    # occurrence 'wid#k' (k = item index), so a later occurrence can never overwrite the transition of an earlier one.
    nocc = {}
    for it in items:
        if isinstance(it, dict): nocc[it['wrap']] = nocc.get(it['wrap'], 0) + 1
    i = 0
    while i < len(items) - 1:
        a = items[i]
        if isinstance(items[i + 1], dict):
            wid = items[i + 1]['wrap']; w = R['wraps'][wid]; b = items[i + 2]
            l, pts, eng = _wrap_segment(X(a), X(b), w, pose[w['body']]); engaged[wid if nocc[wid] == 1 else '%s#%d' % (wid, i + 1)] = eng; i += 2
        else:
            b = items[i + 1]; pts = [X(a), X(b)]; l = float(np.linalg.norm(pts[1] - pts[0])); i += 1
        L += l; poly += pts if not poly else pts[1:]
    return L, np.array(poly), engaged

def shared_edge_lengths(R, pose):
    """Each shared edge is computed once; members keep their own identity and include it in their own path length."""
    out = {}
    for eid, e in R['shared'].items():
        P = [_w(pose[R['points'][p]['body']], R['points'][p]['xyz']) for p in e['path']]
        out[eid] = dict(length=float(sum(np.linalg.norm(b - a) for a, b in zip(P, P[1:]))), members=list(e['members']))
    return out

# ---------------- coordinates ----------------
def unit_axis(axis_dir):
    """Finite nonzero 3-vector -> unit vector without overflow/underflow (scaled by its max abs first); otherwise CoordinateError."""
    a = np.asarray(axis_dir, dtype=float)
    if a.shape != (3,) or not np.all(np.isfinite(a)): raise CoordinateError('axis direction must be a finite 3-vector, got %r' % (axis_dir,))
    m = float(np.max(np.abs(a)))
    if not (m > 0) or not np.isfinite(m): raise CoordinateError('axis direction has zero length')
    a = a / m; n = float(np.linalg.norm(a))
    if not (np.isfinite(n) and n > 0): raise CoordinateError('axis direction cannot be normalised')
    return a / n

def check_coordinate(pose, coord):
    """Fail closed (QA #7837518848): bodies = non-empty list of distinct body ids that ALL exist in the pose (a typo or a mixed
    valid/unknown list is refused, never silently ignored); point = finite 3-vector; dir = finite nonzero 3-vector."""
    if not isinstance(coord, dict) or not {'bodies', 'point', 'dir'} <= set(coord): raise CoordinateError('coordinate needs bodies, point and dir')
    b = coord['bodies']
    if isinstance(b, (str, bytes)) or not hasattr(b, '__iter__'): raise CoordinateError('bodies must be a collection of body ids, got %r' % (b,))
    b = list(b)
    if not b: raise CoordinateError('bodies is empty')
    unknown = [x for x in b if not isinstance(x, str) or x not in pose]
    if unknown: raise CoordinateError('unknown body id(s) %r (pose has %s)' % (unknown, sorted(pose)))
    if len(set(b)) != len(b): raise CoordinateError('duplicate body ids %r' % (b,))
    if set(b) == set(pose): raise CoordinateError('all bodies rotate: the coordinate moves nothing relative to anything')
    p = np.asarray(coord['point'], dtype=float)
    if p.shape != (3,) or not np.all(np.isfinite(p)): raise CoordinateError('axis point must be a finite 3-vector, got %r' % (coord['point'],))
    unit_axis(coord['dir'])

def rotate_bodies(pose, bodies, axis_point, axis_dir, q):
    """Generalized-coordinate perturbation: rotate the listed (distal) bodies by q (rad) about a world axis; others unchanged."""
    a = unit_axis(axis_dir); axis_point = np.asarray(axis_point, float); K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    Rm = np.eye(3) + np.sin(q) * K + (1 - np.cos(q)) * K @ K; T = np.eye(4); T[:3, :3] = Rm; T[:3, 3] = axis_point - Rm @ axis_point
    return {b: (T @ M if b in bodies else M) for b, M in pose.items()}

def moment_arm(R, mid, pose, coord, steps=(1e-2, 3e-3, 1e-3, 3e-4)):
    """r = -dL/dq (m/rad) by central differences for each step; coord = dict(bodies, point, dir). Returns per-step values, the
    chosen value (smallest step), the spread across steps, and whether a wrap changes engagement inside the largest bracket."""
    check_coordinate(pose, coord)   # invalid input is refused here, before any perturbation; unresolved GEOMETRY keeps its own statuses
    f = lambda q: path_length(R, mid, rotate_bodies(pose, coord['bodies'], coord['point'], coord['dir'], q))
    vals = []; eng_change = False; e0 = f(0.0)[2]
    for h in steps:
        (lp, _, ep), (lm, _, em) = f(h), f(-h); vals.append(-(lp - lm) / (2 * h)); eng_change |= (ep != e0) or (em != e0)
    # conditioning (QA #7799777823 / #7801224383, NORD preflight 64425ac): a (near-)collapsed segment or a sum in which per-segment
    # rates cancel makes the finite answer unreliable even when the wrap flag is false; report it instead of a silent number.
    poly = f(0.0)[1]; seg = np.linalg.norm(np.diff(poly, axis=0), axis=1); Ltot = float(seg.sum())
    # local conditioning of every path ELEMENT (QA #7802708173, #7804275587): a short unresolved element can be masked in the spread
    # of the sum by a long well-resolved one. Elements are straight point-to-point segments AND point-wrap-point primitives; a wrap
    # primitive is assessed by its own analytic length (exact geodesic, or the direct segment when disengaged), never by tessellated
    # pieces. Hence a verified-inactive wrap leaves admissibility and the signed result identical to the same direct geometry.
    items = R['muscles'][mid]['path']; local = []; local_unresolved = False; branch_flip = False
    X = lambda P, pid: _w(P[R['points'][pid]['body']], R['points'][pid]['xyz'])
    i = 0
    while i < len(items) - 1:
        a = items[i]
        if isinstance(items[i + 1], dict):
            wid = items[i + 1]['wrap']; b = items[i + 2]; i += 2
            def ellen(q, a=a, b=b, wid=wid):
                P = rotate_bodies(pose, coord['bodies'], coord['point'], coord['dir'], q)
                w = R['wraps'][wid]; l, _, e = _wrap_segment(X(P, a), X(P, b), w, P[w['body']]); return l, bool(e), _sphere_branch(X(P, a), X(P, b), w, P[w['body']])
        else:
            b = items[i + 1]; wid = None; i += 1
            def ellen(q, a=a, b=b):
                P = rotate_bodies(pose, coord['bodies'], coord['point'], coord['dir'], q)
                return float(np.linalg.norm(X(P, b) - X(P, a))), False, None
        rs = []; l0, e0_, b0 = ellen(0.0); eng = [e0_]; flip = False
        for h in steps:
            (lp, ep, bp), (lm, em, bm) = ellen(h), ellen(-h); rs.append(-(lp - lm) / (2 * h)); eng += [ep, em]
            flip |= any(b0 is not None and bb is not None and float(b0 @ bb) < 0 for bb in (bp, bm))
        branch_flip |= flip
        sp = float(np.ptp(rs)); bad = sp > 0.1 * abs(rs[-1]) + 1e-12
        local.append(dict(segment=[a, b], wrap=wid, engaged=(None if wid is None else ('always' if all(eng) else 'never' if not any(eng) else 'mixed')),
                          branch_flip=flip, r=rs[-1], spread=sp, length_m=l0, resolved=not bad)); local_unresolved |= bad
    status = 'OK'
    if Ltot <= 0 or seg.min() <= 1e-9 * max(Ltot, 1e-300): status = 'UNDEFINED_COLLAPSED_SEGMENT'
    eng_change = eng_change or any(e['engaged'] == 'mixed' for e in local)   # any element changing engagement vetoes, by construction
    if status == 'OK' and not (np.all(np.isfinite(vals)) and all(np.isfinite(e['r']) and np.isfinite(e['spread']) for e in local)): status = 'NONFINITE'   # never OK with a non-finite arm
    if status == 'OK':
        if eng_change: status = 'NONDIFFERENTIABLE_BRACKET'
        elif branch_flip: status = 'GEODESIC_BRANCH_CHANGE'   # sphere route switches side inside the bracket (near-antipodal)
        elif local_unresolved: status = 'UNRESOLVED_LOCAL_SEGMENT'
        elif abs(vals[-1]) < 10 * float(np.ptp(vals)): status = 'UNRESOLVED_STEP_SPREAD'
    return dict(r=(vals[-1] if status == 'OK' else None), r_raw=vals[-1], status=status, per_step=dict(zip(steps, vals)), spread=float(np.ptp(vals)),
                nondifferentiable_bracket=bool(eng_change), geodesic_branch_change=bool(branch_flip), min_segment_m=float(seg.min()), path_length_m=Ltot, local_segments=local)

# ---------------- Hill-type MTU interface (no invented parameters) ----------------
HILL_FIELDS = ('Fmax', 'optimal_fiber_length', 'tendon_slack_length', 'pennation', 'activation_dynamics')
class MTUState:
    """Separates path length (always known from geometry) from fiber/tendon lengths, activation and force (require parameters)."""
    def __init__(s, muscle, path_length, params):
        s.muscle, s.path_length = muscle, float(path_length); s.params = {k: params.get(k) for k in HILL_FIELDS}
        s.fiber_length = s.tendon_length = s.activation = s.force = None
    def rigid_tendon_split(s):
        """Kinematic split under the rigid-tendon assumption; only when tendon_slack_length and pennation (rad, at optimal length) exist."""
        Lts, a0, l0 = s.params['tendon_slack_length'], s.params['pennation'], s.params['optimal_fiber_length']
        if Lts is None or a0 is None or l0 is None: raise ValueError('%s: tendon_slack_length / pennation / optimal_fiber_length not available - not assumed' % s.muscle)
        h = l0 * np.sin(a0); x = s.path_length - Lts                      # constant-thickness pennation model
        if x <= 0: raise ValueError('%s: path shorter than tendon slack length' % s.muscle)
        s.tendon_length = Lts; s.fiber_length = float(np.hypot(x, h)); return s
    def force_from(s, *_):
        raise NotImplementedError('force requires activation dynamics and force-length-velocity parameters; not derived from length')

# ---------------- path-bone crossing (geometric check) ----------------
def segment_mesh_crossings(poly, tris):
    """Count polyline-segment / triangle intersections (Moller-Trumbore). tris: (n,3,3) world. Used to flag unintended bone crossing."""
    hits = 0
    for P0, P1 in zip(poly, poly[1:]):
        d = P1 - P0; e1 = tris[:, 1] - tris[:, 0]; e2 = tris[:, 2] - tris[:, 0]; h = np.cross(d, e2); a = (e1 * h).sum(1)
        ok = np.abs(a) > 1e-24; f = np.where(ok, 1 / np.where(ok, a, 1), 0); s = P0 - tris[:, 0]; u = f * (s * h).sum(1); q = np.cross(s, e1)
        v = f * (d * q).sum(1); t = f * (e2 * q).sum(1); hits += int((ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t >= 0) & (t <= 1)).sum())
    return hits
