"""Executed checks for mtu.py (MUSCLE-02-FUNCTIONAL). Synthetic and c06-transform tests only; no anatomical validation.
Run: python3 test_mtu.py [--c06]   (--c06 needs experiments/ankle-recalibration/results/squat_frames_tripod_sup.json and data_sym)
Writes results.json next to this file."""
import os, sys, json, copy
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import mtu
OUT = {}; FAIL = []
def check(name, cond, **info):
    OUT[name] = dict(passed=bool(cond), **{k: (float(v) if isinstance(v, (np.floating, float)) else v) for k, v in info.items()})
    print(('PASS ' if cond else 'FAIL ') + name, {k: (round(v, 9) if isinstance(v, float) else v) for k, v in info.items()})
    if not cond: FAIL.append(name)
I = np.eye(4)
def reg(points, muscles, wraps=None, shared=None):
    return mtu.load_registry(dict(units='m', points=points, muscles=muscles, wraps=wraps or {}, shared=shared or {}))

# 1. straight + via: analytic sums
R = reg({'a': dict(body='A', xyz=[0, 0, 0]), 'v': dict(body='A', xyz=[0.03, 0.04, 0]), 'b': dict(body='B', xyz=[0.03, 0.04, 0.12])}, {'m': dict(path=['a', 'v', 'b'])})
L = mtu.path_length(R, 'm', {'A': I, 'B': I})[0]; check('straight_via_analytic', abs(L - 0.17) < 1e-12, L=L, expected=0.17)

# 2. cylinder wrap, symmetric points at distance d, planar: L = 2 sqrt(d^2-R^2) + R (pi - 2 acos(R/d)); with axial offset dz: hypot(Lxy, dz)
Rc, d, dz = 0.02, 0.05, 0.03
W = {'cyl': dict(type='cylinder', body='A', center=[0, 0, 0], axis=[0, 0, 1], radius=Rc, side=1)}
for name, zq in (('cylinder_planar_analytic', 0.0), ('cylinder_helical_analytic', dz)):
    R = reg({'p': dict(body='A', xyz=[d, 0, 0]), 'q': dict(body='A', xyz=[-d, 0, zq])}, {'m': dict(path=['p', {'wrap': 'cyl'}, 'q'])}, W)
    Lxy = 2 * np.sqrt(d * d - Rc * Rc) + Rc * (np.pi - 2 * np.arccos(Rc / d)); L, poly, eng = mtu.path_length(R, 'm', {'A': I})
    check(name, eng['cyl'] and abs(L - np.hypot(Lxy, zq)) < 1e-12, L=L, expected=float(np.hypot(Lxy, zq)))
    # every sampled arc point lies on the cylinder surface (no penetration of the obstacle)
    rr = np.hypot(poly[1:-1, 0], poly[1:-1, 1]); mids = (poly[1:-2] + poly[2:-1]) / 2; rm = np.hypot(mids[:, 0], mids[:, 1])
    check(name + '_polyline_outside_within_tol', rr.min() >= Rc - 1e-15 and (rr - Rc).max() <= mtu.SAGITTA_TOL + 1e-15 and rm.min() >= Rc - 1e-12, vertex_max_offset=float((rr - Rc).max()), chord_mid_min_radius=float(rm.min()))
# side: opposite side gives the same length for the symmetric case but the path goes the other way
W2 = {'cyl': dict(W['cyl'], side=-1)}; R2 = reg({'p': dict(body='A', xyz=[d, 0, 0]), 'q': dict(body='A', xyz=[-d, 0, 0])}, {'m': dict(path=['p', {'wrap': 'cyl'}, 'q'])}, W2)
poly2 = mtu.path_length(R2, 'm', {'A': I})[1]; check('cylinder_side_flips_route', np.sign(poly2[len(poly2) // 2, 1]) == -1 and np.sign(mtu.path_length(reg({'p': dict(body='A', xyz=[d, 0, 0]), 'q': dict(body='A', xyz=[-d, 0, 0])}, {'m': dict(path=['p', {'wrap': 'cyl'}, 'q'])}, W), 'm', {'A': I})[1][7, 1]) == 1)

# 3. sphere wrap analytic (same planar formula in the great-circle plane)
R = reg({'p': dict(body='A', xyz=[d, 0, 0]), 'q': dict(body='A', xyz=[-d, 0.001, 0])}, {'m': dict(path=['p', {'wrap': 's'}, 'q'])}, {'s': dict(type='sphere', body='A', center=[0, 0, 0], radius=Rc)})
L = mtu.path_length(R, 'm', {'A': I})[0]; dq = np.hypot(d, 0.001); ang = np.pi - np.arctan2(0.001, d)
exp = np.sqrt(d * d - Rc * Rc) + np.sqrt(dq * dq - Rc * Rc) + Rc * (ang - np.arccos(Rc / d) - np.arccos(Rc / dq)); check('sphere_analytic', abs(L - exp) < 1e-12, L=L, expected=float(exp))

# 3b. QA 7682399506: chord penetration case (theta = pi/3) and collinear same-side sphere endpoints
Rq = reg({'p': dict(body='A', xyz=[0.04, 0, 0]), 'q': dict(body='A', xyz=[-0.04, 0, 0])}, {'m': dict(path=['p', {'wrap': 'cyl'}, 'q'])}, W)
L, poly, _ = mtu.path_length(Rq, 'm', {'A': I}); arc = poly[1:-1]; mids = (arc[:-1] + arc[1:]) / 2
check('qa_chord_no_penetration', np.hypot(mids[:, 0], mids[:, 1]).min() >= Rc - 1e-12 and abs(L - (2 * np.sqrt(0.04**2 - Rc**2) + Rc * (np.pi - 2 * np.arccos(Rc / 0.04)))) < 1e-12, L=L, chord_mid_min=float(np.hypot(mids[:, 0], mids[:, 1]).min()))
Rs = reg({'p': dict(body='A', xyz=[0.03, 0, 0]), 'q': dict(body='A', xyz=[0.06, 0, 0])}, {'m': dict(path=['p', {'wrap': 's'}, 'q'])}, {'s': dict(type='sphere', body='A', center=[0, 0, 0], radius=Rc)})
check('sphere_collinear_same_side_straight', abs(mtu.path_length(Rs, 'm', {'A': I})[0] - 0.03) < 1e-15)
try:
    mtu.path_length(reg({'p': dict(body='A', xyz=[0.03, 0, 0]), 'q': dict(body='A', xyz=[-0.06, 0, 0])}, {'m': dict(path=['p', {'wrap': 's'}, 'q'])}, {'s': dict(type='sphere', body='A', center=[0, 0, 0], radius=Rc)}), 'm', {'A': I}); caught = False
except ValueError: caught = True
check('neg_sphere_collinear_through_centre', caught)

# 4. conditional wrap engagement is continuous (C0 and C1): sweep q's height across the tangent configuration
R = lambda y: reg({'p': dict(body='A', xyz=[d, Rc + y, 0]), 'q': dict(body='A', xyz=[-d, Rc + y, 0])}, {'m': dict(path=['p', {'wrap': 'cyl'}, 'q'])}, W)
ys = np.linspace(-0.002, 0.002, 401); Ls = np.array([mtu.path_length(R(y), 'm', {'A': I})[0] for y in ys]); g = np.diff(Ls) / np.diff(ys)
check('wrap_engagement_continuous', np.abs(np.diff(Ls)).max() < 1e-4 and np.abs(np.diff(g)).max() < 0.05, max_step_m=float(np.abs(np.diff(Ls)).max()), max_slope_jump=float(np.abs(np.diff(g)).max()))

# 4b. QA 7680515146: endpoints inside the obstacle must be rejected before any clearance shortcut; pure axial path handled
def cylL(pxy, qxy, dzz):
    r = reg({'p': dict(body='A', xyz=[pxy[0], pxy[1], 0]), 'q': dict(body='A', xyz=[qxy[0], qxy[1], dzz])}, {'m': dict(path=['p', {'wrap': 'cyl'}, 'q'])}, W)
    return mtu.path_length(r, 'm', {'A': I})[0]
for name, args in (('neg_inside_axial_zero_transverse', ((0.01, 0), (0.01, 0), 0.1)), ('neg_inside_endpoint_early_return', ((0.01, 0), (0.04, 0), 0.0))):
    try: cylL(*args); caught = False
    except ValueError: caught = True
    check(name, caught)
check('axial_outside_straight', abs(cylL((0.03, 0), (0.03, 0), 0.1) - 0.1) < 1e-15, L=cylL((0.03, 0), (0.03, 0), 0.1))
try:
    mtu.path_length(reg({'p': dict(body='A', xyz=[0.01, 0, 0]), 'q': dict(body='A', xyz=[-0.05, 0.001, 0])}, {'m': dict(path=['p', {'wrap': 's'}, 'q'])}, {'s': dict(type='sphere', body='A', center=[0, 0, 0], radius=Rc)}), 'm', {'A': I}); caught = False
except ValueError: caught = True
check('neg_sphere_inside_endpoint', caught)

# 5. moment arm, hinge without wrap: L(q) = sqrt(a^2 + b^2 - 2ab cos(q0+q)), r = -dL/dq = -ab sin(q0)/L
a_, b_, q0 = 0.3, 0.05, 0.7
R = reg({'o': dict(body='P', xyz=[0, a_, 0]), 'i': dict(body='D', xyz=[b_ * np.sin(q0), b_ * np.cos(q0), 0])}, {'m': dict(path=['o', 'i'])})
coord = dict(bodies={'D'}, point=np.zeros(3), dir=[0, 0, -1.0])        # positive q increases the angle between the arms
mr = mtu.moment_arm(R, 'm', {'P': I, 'D': I}, coord); Lq = np.sqrt(a_ * a_ + b_ * b_ - 2 * a_ * b_ * np.cos(q0)); rexp = -a_ * b_ * np.sin(q0) / Lq
check('moment_arm_hinge_analytic', abs(mr['r'] - rexp) < 1e-8 and mr['spread'] < 1e-5, r=mr['r'], expected=float(rexp), spread=mr['spread'])

# 6. pulley: path wrapped on a cylinder centred on the joint axis -> |r| = wrap radius exactly, independent of step
R = reg({'o': dict(body='P', xyz=[0.0, 0.3, 0]), 'i': dict(body='D', xyz=[0.0, -0.3, 0])}, {'m': dict(path=['o', {'wrap': 'pul'}, 'i'])}, {'pul': dict(type='cylinder', body='P', center=[0, 0, 0], axis=[0, 0, 1], radius=Rc, side=1)})
mr = mtu.moment_arm(R, 'm', {'P': I, 'D': I}, dict(bodies={'D'}, point=np.zeros(3), dir=[0, 0, 1.0]))
check('moment_arm_pulley_equals_radius', abs(abs(mr['r']) - Rc) < 1e-7 and mr['spread'] < 1e-7, r=mr['r'], expected_abs=Rc)

# 7. non-differentiable bracket is flagged when a wrap engages inside the step: find the engagement angle by bisection, test there
R = reg({'o': dict(body='P', xyz=[0.0, 0.3, 0]), 'i': dict(body='D', xyz=[0.0, -0.05, 0])}, {'m': dict(path=['o', {'wrap': 'pul'}, 'i'])}, {'pul': dict(type='cylinder', body='P', center=[0, 0, 0], axis=[0, 0, 1], radius=Rc, side=-1)})
co = dict(bodies={'D'}, point=np.zeros(3), dir=[0, 0, 1.0]); eng = lambda q: mtu.path_length(R, 'm', mtu.rotate_bodies({'P': I, 'D': I}, co['bodies'], co['point'], co['dir'], q))[2]['pul']
lo, hi = 0.0, np.pi / 2
assert eng(lo) != eng(hi)
for _ in range(60):
    mid = (lo + hi) / 2; (lo, hi) = (mid, hi) if eng(mid) == eng(lo) else (lo, mid)
pose_b = mtu.rotate_bodies({'P': I, 'D': I}, co['bodies'], co['point'], co['dir'], (lo + hi) / 2)
mr_b = mtu.moment_arm(R, 'm', pose_b, co); mr_far = mtu.moment_arm(R, 'm', mtu.rotate_bodies({'P': I, 'D': I}, co['bodies'], co['point'], co['dir'], (lo + hi) / 2 + 0.3), co)
check('nondifferentiable_flagged', mr_b['nondifferentiable_bracket'] and not mr_far['nondifferentiable_bracket'], engage_angle_rad=(lo + hi) / 2, spread_at_engagement=mr_b['spread'])

# 8. shared edge: computed once, identities preserved, length contribution identical for all members
pts = {'gm': dict(body='F', xyz=[0, 0.4, 0.01]), 'gl': dict(body='F', xyz=[0, 0.4, -0.01]), 'sol': dict(body='T', xyz=[0, 0.3, 0]), 'join': dict(body='T', xyz=[0, 0.1, 0]), 'heel': dict(body='C', xyz=[-0.02, 0, 0])}
mus = {m: dict(path=[o, 'join', 'heel']) for m, o in (('gastroc_med', 'gm'), ('gastroc_lat', 'gl'), ('soleus', 'sol'))}
R = mtu.load_registry(dict(units='m', points=pts, muscles=mus, achilles=dict(path=['join', 'heel'], members=list(mus))))
pose = {'F': I, 'T': I, 'C': I}; sh = mtu.shared_edge_lengths(R, pose)
own = {m: mtu.path_length(R, m, pose)[0] - np.linalg.norm(np.array(pts['join']['xyz']) - np.array(pts[mus[m]['path'][0]]['xyz'])) for m in mus}
check('shared_edge_once_identities_kept', len(sh) == 1 and all(abs(v - sh['achilles']['length']) < 1e-15 for v in own.values()) and len(R['muscles']) == 3, shared=sh['achilles']['length'], actuators=len(R['muscles']))

# 9. MTU interface: nothing invented
st = mtu.MTUState('soleus', 0.3, {})
try: st.rigid_tendon_split(); ok = False
except ValueError: ok = True
try: st.force_from(0.5); ok2 = False
except NotImplementedError: ok2 = True
check('mtu_no_invented_parameters', ok and ok2 and st.fiber_length is None and st.force is None)
st2 = mtu.MTUState('x', 0.30, dict(tendon_slack_length=0.20, pennation=0.0, optimal_fiber_length=0.08)).rigid_tendon_split()
check('rigid_tendon_split_arithmetic', abs(st2.fiber_length - 0.10) < 1e-12 and st2.tendon_length == 0.20, fiber=st2.fiber_length)

# 10. negative controls on validation and on the result
good = mtu.load_registry(dict(units='m', points=pts, muscles=mus, achilles=dict(path=['join', 'heel'], members=list(mus))))
for name, mut in (('neg_wrong_body', lambda r: r['points']['heel'].update(body='Xbone')), ('neg_units_mm', lambda r: r.update(units='mm')),
                  ('neg_mm_numbers', lambda r: r['points']['gm'].update(xyz=[0, 400.0, 10.0])), ('neg_shared_not_in_path', lambda r: r['muscles']['soleus'].update(path=['sol', 'heel']))):
    r = copy.deepcopy(good); mut(r)
    try: mtu.validate(r, {'F', 'T', 'C'}); caught = False
    except mtu.RegistryError: caught = True
    check(name, caught)
r = copy.deepcopy(good); r['points']['heel']['xyz'] = [-0.021, 0, 0]
check('neg_displaced_point_detected', abs(mtu.path_length(r, 'soleus', pose)[0] - mtu.path_length(good, 'soleus', pose)[0]) > 1e-4)   # 1 mm shift, ~0.2 mm along the path

# 10b. inactive wrap must not change admissibility or the signed result of identical direct geometry (QA #7804275587)
def _toy(eps, sign, wt):
    B = np.array([.125, 0, 0]); A = B + [0, sign * eps, 0]; C = B + [.03, -.04, 0]
    W = {'w': dict(type=wt, body='base', center=[-.3, 0, .3], radius=.01, axis=[0, 0, 1], side=1)} if wt else {}
    return reg({'A': dict(body='base', xyz=list(A)), 'B': dict(body='turn', xyz=list(B)), 'C': dict(body='base', xyz=list(C))},
               {'toy': dict(path=['A'] + ([{'wrap': 'w'}] if wt else []) + ['B', 'C'])}, W)
_cd = dict(bodies=['turn'], point=np.zeros(3), dir=[0, 0, 1]); _ps = {'base': I, 'turn': I}
_same = []; _st = []
for eps in (1e-8, 1e-6, 1e-2):
    for sign in (1, -1):
        d = mtu.moment_arm(_toy(eps, sign, None), 'toy', _ps, _cd)
        for wt in ('sphere', 'cylinder'):
            w = mtu.moment_arm(_toy(eps, sign, wt), 'toy', _ps, _cd); eng = w['local_segments'][0]['engaged']
            # verified inactive (never engaged at q=0 and all stencil points): identical status and signed r; otherwise must be refused
            _same.append((w['status'] == d['status'] and w['r'] == d['r']) if eng == 'never' else w['r'] is None); _st.append((eng, w['status']))
check('inactive_wrap_same_as_direct', all(_same) and sum(e == 'never' for e, _ in _st) >= 11 and sum(st == 'UNRESOLVED_LOCAL_SEGMENT' for _, st in _st) == 8,
      cases=len(_st), inactive=sum(e == 'never' for e, _ in _st), engaged_in_bracket_refused=sum(e != 'never' for e, _ in _st))

# 10c. a repeated wrap id must not mask an earlier occurrence's transition (QA #7807259814): same verdict as distinct ids
def _rep(y, wt, alias):
    W = {'w': dict(type=wt, body='base', center=[0, 0, 0], radius=.05, axis=[0, 0, 1], side=-1)}
    if alias: W['w2'] = dict(W['w'])
    return reg({'A': dict(body='base', xyz=[-.2, y, 0]), 'B': dict(body='turn', xyz=[.2, y, 0]), 'C': dict(body='base', xyz=[.4, .2, .1]), 'D': dict(body='base', xyz=[.5, .3, .1])},
               {'m': dict(path=['A', {'wrap': 'w'}, 'B', 'C', {'wrap': 'w2' if alias else 'w'}, 'D'])}, W)
_res = []
for y in (.03, .04995, .05, .05005, .07):
    for wt in ('sphere', 'cylinder'):
        a, b = (mtu.moment_arm(_rep(y, wt, al), 'm', _ps, _cd) for al in (False, True)); _res.append((y, a['status'], b['status'], a['r'] == b['r']))
check('repeated_wrap_id_same_as_alias', all(sa == sb and eq for _, sa, sb, eq in _res) and sum(sa == 'NONDIFFERENTIABLE_BRACKET' for _, sa, _, _ in _res) == 6
      and sum(sa == 'OK' for _, sa, _, _ in _res) == 4, verdicts=sorted({(y, sa) for y, sa, _, _ in _res}))

# 10d. sphere geodesic branch continuity near antipodal alignment (QA #7808897870): a route that flips sides inside the
# largest bracket is refused (GEODESIC_BRANCH_CHANGE); the same geometry with the antipode outside the bracket stays OK
_bf = []
for Rs in (.02, .04):
    for rp in (.06, .09):
        for rq in (.07, .11):
            for sg in (1, -1):
                for off in (.0091, .0095, .0099, .0101):
                    al = sg * (np.pi - off); W = {'s': dict(type='sphere', body='base', center=[0, 0, 0], radius=Rs)}
                    Rr = reg({'P': dict(body='base', xyz=[rp, 0, 0]), 'Q': dict(body='turn', xyz=[rq * np.cos(al), rq * np.sin(al), 0])}, {'m': dict(path=['P', {'wrap': 's'}, 'Q'])}, W)
                    o = mtu.moment_arm(Rr, 'm', _ps, _cd); _bf.append((off < .01, o['status'], o['r'], -sg * Rs))
inside = [x for x in _bf if x[0]]; outside = [x for x in _bf if not x[0]]
check('sphere_branch_change_refused', len(inside) == 48 and all(st == 'GEODESIC_BRANCH_CHANGE' and r is None for _, st, r, _ in inside)
      and len(outside) == 16 and all(st == 'OK' and abs(r - ex) < 1e-9 for _, st, r, ex in outside), inside=len(inside), outside=len(outside),
      outside_statuses=sorted({st for _, st, _, _ in outside}))

# 10e. coordinate description is validated before perturbation (QA #7837518848): 12 analytic fixtures r = s*R
_valid, _refused, _bad = 0, 0, []
for Rr in (.05, .12):
    for th in (0, .4, 1.1):
        for sg in (1, -1):
            Bp = [Rr * np.cos(th), Rr * np.sin(th), 0]; Ap = list(np.array(Bp) + sg * .2 * np.array([-np.sin(th), np.cos(th), 0]))
            RG = reg({'A': dict(body='base', xyz=Ap), 'B': dict(body='turn', xyz=Bp)}, {'m': dict(path=['A', 'B'])}); ex = sg * Rr
            for d, kexp in (([0, 0, 1], 1), ([0, 0, 17], 1), ([0, 0, -1], -1), ([0, 0, 1e200], 1), ([0, 0, 1e-200], 1)):
                o = mtu.moment_arm(RG, 'm', _ps, dict(bodies=['turn'], point=[0, 0, 0], dir=d))
                ok = o['status'] == 'OK' and abs(o['r'] - kexp * ex) < 1e-8; _valid += ok
                if not ok: _bad.append(('valid', d, o['status'], o['r']))
            for c in (dict(bodies=['typo'], point=[0, 0, 0], dir=[0, 0, 1]), dict(bodies=['turn', 'typo'], point=[0, 0, 0], dir=[0, 0, 1]),
                      dict(bodies=['turn'], point=[0, 0, 0], dir=[0, 0, 0]), dict(bodies=['turn'], point=[0, 0, 0], dir=[np.nan, 0, 1]),
                      dict(bodies=['turn'], point=[0, 0, 0], dir=[np.inf, 0, 1]), dict(bodies=['turn'], point=[np.nan, 0, 0], dir=[0, 0, 1]),
                      dict(bodies=['turn'], point=[np.inf, 0, 0], dir=[0, 0, 1]), dict(bodies='turn', point=[0, 0, 0], dir=[0, 0, 1]),
                      dict(bodies=[], point=[0, 0, 0], dir=[0, 0, 1]), dict(bodies=['turn', 'turn'], point=[0, 0, 0], dir=[0, 0, 1]),
                      dict(bodies=['turn', 'base'], point=[0, 0, 0], dir=[0, 0, 1]), dict(bodies=['turn'], point=[0, 0], dir=[0, 0, 1])):
                try: mtu.moment_arm(RG, 'm', _ps, c); _bad.append(('accepted', c))
                except mtu.CoordinateError: _refused += 1
check('coordinate_validation', _valid == 60 and _refused == 144 and not _bad, valid_ok=_valid, refused=_refused, problems=_bad[:3])

# 11. bone-crossing detector on a synthetic closed box
def box(c, h):
    v = np.array([[x, y, z] for x in (-h, h) for y in (-h, h) for z in (-h, h)]) + c
    F = [(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)]
    return v[np.array(F)]
B = box(np.zeros(3), 0.01)
check('crossing_detector', mtu.segment_mesh_crossings(np.array([[-0.05, 0.001, 0.002], [0.05, 0.001, 0.002]]), B) == 2 and mtu.segment_mesh_crossings(np.array([[-0.05, 0.03, 0], [0.05, 0.03, 0]]), B) == 0)

# 12. c06 transforms with the MUSCLE-01A synthetic registry: uni- vs bi-articular separation, signed moment arms, continuity
if '--c06' in sys.argv:
    ROOT = os.path.abspath(os.path.join(HERE, '..', 'ankle-recalibration')); os.chdir(ROOT); sys.path.insert(0, os.path.join(ROOT, 'analysis')); os.environ.setdefault('ANKLE_DATA', os.path.join(ROOT, 'data_sym'))
    for k in ('TC_SPACE_MM', 'TC_GLIDE_MM'): os.environ.setdefault(k, {'TC_SPACE_MM': '1', 'TC_GLIDE_MM': '2'}[k])
    os.environ.setdefault('TC_AXIS', 'fit'); os.environ.setdefault('TC_AXIS_R0', '20.924932399158468')
    import chain as _c; _c.STJ_CHOICE['r'] = [-0.862, -0.5, 0.088]
    from squat_sym import setup, kc, ka
    C, _, _ = setup(); A0 = C.A0; fit = C.tc_axis_fit(); Lc = C.L.c
    F = json.load(open(os.path.join(ROOT, 'results', os.environ.get('FRAMES', 'squat_frames_tripod_sup.json'))))['frames']
    R = mtu.load_registry(os.path.join(HERE, 'registry.muscle01a.synthetic.json')); bodies = set(F[0]['bones_right'])
    mtu.validate(R, bodies); mat = lambda v: np.array(v, float).reshape(4, 4).T
    rows = []; prevL = None; maxstep = 0
    for i, f in enumerate(F):
        pose = {b: mat(v) for b, v in f['bones_right'].items()}; Wt = pose['tibia'] @ np.linalg.inv(A0[0])
        knee = dict(bodies={'femur', 'patella'}, point=Wt[:3, :3] @ kc + Wt[:3, 3], dir=-(Wt[:3, :3] @ ka))            # + = knee flexion
        ankle = dict(bodies={'talus', 'calcaneus', 'forefoot'}, point=Wt[:3, :3] @ Lc + Wt[:3, 3], dir=Wt[:3, :3] @ fit)  # + = dorsiflexion (fit axis)
        row = dict(i=i, t=f['t'])
        for m in R['muscles']:
            L = mtu.path_length(R, m, pose)[0]; row[m] = dict(L=L, r_knee=mtu.moment_arm(R, m, pose, knee)['r'] if i % 8 == 0 else None, r_ankle=mtu.moment_arm(R, m, pose, ankle)['r'] if i % 8 == 0 else None)
        if prevL: maxstep = max(maxstep, max(abs(row[m]['L'] - prevL[m]) for m in R['muscles']))
        prevL = {m: row[m]['L'] for m in R['muscles']}; rows.append(row)
    s = [r for r in rows if r['soleus']['r_knee'] is not None]
    rk = {m: max(abs(r[m]['r_knee']) for r in s) for m in R['muscles']}; ra = {m: [min(r[m]['r_ankle'] for r in s), max(r[m]['r_ankle'] for r in s)] for m in R['muscles']}
    check('c06_uniarticular_knee_zero', all(rk[m] < 1e-12 for m in ('soleus', 'tibialis_ant', 'tibialis_post')) and min(rk['gastroc_med'], rk['gastroc_lat']) > 1e-3, r_knee_max_abs=rk)
    check('c06_ankle_signs_fixture', ra['soleus'][1] < 0 and ra['gastroc_med'][1] < 0 and ra['tibialis_ant'][0] > 0, r_ankle_range=ra, convention='+q = dorsiflexion about the fit axis; -dL/dq; plantarflexors negative')
    check('c06_length_continuity', maxstep < 5e-3, max_length_step_m=maxstep, frames=len(F))
    OUT['c06_rows'] = rows
json.dump(dict(status='synthetic + c06 transforms; no anatomical validation', checks=OUT, failed=FAIL), open(os.path.join(HERE, 'results.json'), 'w'), indent=1, default=float)
print('FAILED:', FAIL) if FAIL else print('ALL PASS', len([k for k in OUT if k != 'c06_rows']))
sys.exit(1 if FAIL else 0)
