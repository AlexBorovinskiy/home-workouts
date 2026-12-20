"""MUSCLE-02 (#3, QA #7877353311, Nord #7878247776): SYNTHETIC opt-in prototype of a cylinder wrap with an explicit route-class
STATE. It does not change mtu.py (blob f85b2343 stays as pinned by the stage harness and cylinder_guard c2f1f1e) and is not wired
into any registry, player, solver or force model.

Why a state: a path from P to Q past a cylinder can go round it in different homotopy classes. The class cannot be a function of
the two endpoints alone (moving Q without touching the cylinder keeps the class), so every stateless one-sided rule has a cut
somewhere; mtu._circle_wrap cuts at the line-projection boundary t = 0 / 1 (190.474 mm -> 50.000 mm in QA's fixture).

Model (planar cross-section in the cylinder frame, axial offset added by unrolling as in mtu):
  theta = total signed angle swept about the axis by the taut path from P to Q (radians, unwrapped). theta = phi + 2*pi*k, where
  phi = atan2(p x q, p . q) is the swept angle of the straight chord. With beta = acos(R/|p|) + acos(R/|q|):
    |theta| <  beta : straight chord (then necessarily k = 0, theta = phi, the chord clears the circle),
    |theta| >= beta : tangent - arc - tangent round the side sign(theta), arc angle |theta| - beta,
  planar length  Lxy = sqrt(|p|^2-R^2) + sqrt(|q|^2-R^2) + R(|theta| - beta) when wrapped, |q - p| otherwise.
  This is continuous in (P, Q, theta); the only engagement change is the true tangency |theta| = beta (C1 there).
State update between consecutive stages: theta follows the unwrapped azimuth change of each endpoint,
  theta_new = theta_old + d(az Q) - d(az P),   each d(az) taken as the principal value and refused if |d(az)| > MAX_STEP_RAD.
One-sided contract: the cylinder may only be contacted on side `side` (+1 ccw / -1 cw about its axis): a wrapped state with
sign(theta) != side is UNDEFINED ('FORBIDDEN_SIDE_CONTACT'), never a substitute route.
Refusals are atomic: any undefined stage or derivative bracket in a sequence returns no samples at all.
Moment arm: r = -dL/dq by central differences continued from the stage state; a bracket that contains the tangency, a forbidden
contact or an unresolved step is refused ('TANGENCY_BRACKET' etc.).
SAMPLED vs CERTIFIED (QA #7880374576, Nord #7880463587): track / moment_arms check ONLY the evaluated samples. Motion between
samples is unknown to them, so a contact (incl. a forbidden-side one) can hide between two valid samples or inside a derivative
bracket. Their results carry support='sampled', certified=False and must not be used for forces; moment_arms(...,
require_certified=True) refuses ('UNCERTIFIED_SUPPORT'). The certified functions track_certified / moment_arms_certified accept
ONLY an explicitly declared motion: AffineMotion = endpoints P, Q linear in the coordinate q between declared knots (no other
interpolation is assumed). Over every interval they prove, by exact azimuth monotonicity on a straight segment, closed-form endpoint
clearance and conservative Bernstein bounds of the chord distance, that (track) no forbidden-side engagement occurs and (arms) the
engagement does not change and no forbidden contact occurs inside each bracket, and (arms, separately) that L is C1 on each bracket
(free chord length bounded away from 0); otherwise they refuse. Any other motion object -> 'UNSUPPORTED_MOTION'. 'UNCERTIFIED_INTERVAL' =
proof not reached within the subdivision limit (e.g. a contact exactly grazing) - never a fallback to sampled results.
Initial class: must be given explicitly (theta0, radians) and must satisfy theta0 = phi0 (mod 2*pi) within CLASS_TOL; otherwise
'INCONSISTENT_INITIAL_CLASS'. No class is ever inferred from coordinates.
Usage:  python3 -m unittest test_cylinder_branch   (synthetic fixtures only)"""
import math
from dataclasses import dataclass
import numpy as np

MAX_STEP_RAD = math.pi / 4      # largest admissible azimuth change of one endpoint between consecutive evaluations
CLASS_TOL = 1e-9                # rad; consistency of the explicit initial class with the chord angle
TANGENCY_PAD = 1e-9             # rad; numerical band around |theta| = beta treated as 'at tangency' for derivative brackets
STEPS = (1e-3, 3e-4, 1e-4)      # rad; central-difference steps for the arm (no larger than MAX_STEP_RAD by far)


class Undefined(Exception):
    def __init__(self, reason, index=None):
        super().__init__(reason); self.reason = reason; self.index = index


@dataclass(frozen=True)
class Cylinder:
    center: tuple
    axis: tuple
    radius: float
    side: int

    def frame(self):
        a = np.asarray(self.axis, float)
        if a.shape != (3,) or not np.all(np.isfinite(a)) or np.linalg.norm(a) == 0: raise Undefined('INVALID_AXIS')
        a = a / np.linalg.norm(a)
        e1 = np.cross(a, [1.0, 0, 0]); e1 = e1 if np.linalg.norm(e1) > 1e-6 else np.cross(a, [0, 1.0, 0]); e1 /= np.linalg.norm(e1)
        if not (0 < self.radius < 0.2) or self.side not in (-1, 1): raise Undefined('INVALID_CYLINDER')
        return np.asarray(self.center, float), e1, np.cross(a, e1), a


def _local(cyl, X):
    c, e1, e2, a = cyl.frame(); d = np.asarray(X, float) - c
    if d.shape != (3,) or not np.all(np.isfinite(d)): raise Undefined('INVALID_POINT')
    return np.array([d @ e1, d @ e2]), float(d @ a)


def _chord_angle(p, q):
    return math.atan2(p[0] * q[1] - p[1] * q[0], p @ q)


def _beta(p, q, R):
    rp, rq = float(np.linalg.norm(p)), float(np.linalg.norm(q))
    if rp <= R or rq <= R: raise Undefined('ENDPOINT_ON_OR_INSIDE')
    return math.acos(R / rp) + math.acos(R / rq), rp, rq


def length(cyl, P, Q, theta):
    """Length (m) of the taut path in class theta, its engagement flag; raises Undefined on a forbidden contact."""
    p, zp = _local(cyl, P); q, zq = _local(cyl, Q); R = float(cyl.radius); beta, rp, rq = _beta(p, q, R)
    if abs(theta) < beta:
        if abs(theta - _chord_angle(p, q)) > 1e-7: raise Undefined('CLASS_STATE_INCONSISTENT')   # cannot happen for a tracked state
        return float(np.linalg.norm(np.asarray(Q, float) - np.asarray(P, float))), False
    if int(np.sign(theta)) != cyl.side: raise Undefined('FORBIDDEN_SIDE_CONTACT')
    lxy = math.sqrt(rp * rp - R * R) + math.sqrt(rq * rq - R * R) + R * (abs(theta) - beta)
    return math.hypot(lxy, zq - zp), True


def _advance(cyl, P0, Q0, P1, Q1, theta):
    p0, _ = _local(cyl, P0); q0, _ = _local(cyl, Q0); p1, _ = _local(cyl, P1); q1, _ = _local(cyl, Q1)
    dap = math.atan2(p0[0] * p1[1] - p0[1] * p1[0], p0 @ p1); daq = math.atan2(q0[0] * q1[1] - q0[1] * q1[0], q0 @ q1)
    if max(abs(dap), abs(daq)) > MAX_STEP_RAD: raise Undefined('UNRESOLVED_STEP')
    return theta + daq - dap


def initial_state(cyl, P, Q, theta0):
    p, _ = _local(cyl, P); q, _ = _local(cyl, Q); _beta(p, q, float(cyl.radius))
    if not math.isfinite(theta0): raise Undefined('INVALID_INITIAL_CLASS')
    k = (theta0 - _chord_angle(p, q)) / (2 * math.pi)
    if abs(k - round(k)) * 2 * math.pi > CLASS_TOL: raise Undefined('INCONSISTENT_INITIAL_CLASS')
    length(cyl, P, Q, theta0)   # also refuses an initial forbidden contact
    return float(theta0)


def track(cyl, stages, theta0):
    """stages: ordered list of (P, Q) world points (every evaluation, incl. solver sub-stages). Returns [(L, engaged, theta)] or
    raises Undefined(reason, index) - atomically, nothing is returned for a partially valid sequence."""
    out = []; th = initial_state(cyl, *stages[0], theta0)
    for i, (P, Q) in enumerate(stages):
        try:
            if i: th = _advance(cyl, *stages[i - 1], P, Q, th)
            L, eng = length(cyl, P, Q, th)
        except Undefined as e: raise Undefined(e.reason, i)
        out.append((L, eng, th))
    return out


def moment_arms(cyl, pose_of_q, qs, theta0, steps=STEPS, require_certified=False):
    """SAMPLED ONLY. pose_of_q(q) -> (P, Q) world; qs: ordered coordinate values (rad) of the stages. Returns per stage
    dict(L, r, engaged, theta, support='sampled', certified=False) with r = -dL/dq (m/rad), or raises Undefined atomically.
    Only the evaluated bracket points are checked (an arbitrary callback has no provable interpolation); a consumer that needs
    certified arms (forces) passes require_certified=True and gets 'UNCERTIFIED_SUPPORT' - use moment_arms_certified instead."""
    if require_certified: raise Undefined('UNCERTIFIED_SUPPORT')
    st = track(cyl, [pose_of_q(q) for q in qs], theta0); res = []
    for i, (q, (L, eng, th)) in enumerate(zip(qs, st)):
        P0, Q0 = pose_of_q(q); p0, _ = _local(cyl, P0); q0, _ = _local(cyl, Q0); beta = _beta(p0, q0, float(cyl.radius))[0]
        vals = []
        for h in steps:
            side_vals = []
            for sgn in (+1, -1):
                Ph, Qh = pose_of_q(q + sgn * h)
                try:
                    thh = _advance(cyl, P0, Q0, Ph, Qh, th); ph, _ = _local(cyl, Ph); qh, _ = _local(cyl, Qh)
                    bh = _beta(ph, qh, float(cyl.radius))[0]
                    if (abs(thh) - bh) * (abs(th) - beta) <= 0 or min(abs(abs(thh) - bh), abs(abs(th) - beta)) < TANGENCY_PAD:
                        raise Undefined('TANGENCY_BRACKET')
                    side_vals.append(length(cyl, Ph, Qh, thh)[0])
                except Undefined as e: raise Undefined(e.reason, i)
            vals.append(-(side_vals[0] - side_vals[1]) / (2 * h))
        if not all(map(math.isfinite, vals)): raise Undefined('NONFINITE', i)
        res.append(dict(L=L, r=vals[-1], spread=float(np.ptp(vals)), engaged=eng, theta=th, support='sampled', certified=False))
    return res



# ---------------------------------------------------------------- certified mode: explicitly declared piecewise-affine motion
MARGIN_REL = 1e-9        # relative safety margin on squared distances / angles against floating-point rounding of the bounds
MAX_DEPTH = 40           # bisection depth limit per interval (s) and per chord box (u); exceeding it -> 'UNCERTIFIED_INTERVAL'
MAX_BOXES = 50000        # total work limit per certificate call (exceeded -> 'UNCERTIFIED_INTERVAL')


class AffineMotion:
    """Declared supported motion: knots [(q_i, P_i, Q_i)], q strictly increasing; between knots P and Q move linearly in q
    (world coordinates, hence also in the cylinder frame). Outside [q_0, q_N] the motion is undefined. The knot data are copied
    into read-only arrays at construction and the object is frozen; the certified functions accept ONLY this exact class and do
    all interpolation internally (QA #7881069332 B: a duck-typed pose/pieces object is not a declared motion)."""
    __slots__ = ('q', 'P', 'Q', '_frozen')

    def __setattr__(self, k, v):
        if getattr(self, '_frozen', False): raise AttributeError('AffineMotion is immutable')
        object.__setattr__(self, k, v)

    def __init__(self, knots):
        qs = [float(k[0]) for k in knots]
        if len(knots) < 2 or not all(map(math.isfinite, qs)) or any(b <= a for a, b in zip(qs, qs[1:])):
            raise Undefined('INVALID_MOTION')
        self.q = np.array(qs)
        self.P = np.array([np.asarray(k[1], float) for k in knots]); self.Q = np.array([np.asarray(k[2], float) for k in knots])
        if self.P.shape != (len(qs), 3) or self.Q.shape != self.P.shape or not (np.all(np.isfinite(self.P)) and np.all(np.isfinite(self.Q))):
            raise Undefined('INVALID_MOTION')
        for a in (self.q, self.P, self.Q): a.setflags(write=False)
        self._frozen = True

    def _seg(self, q):
        if not (self.q[0] <= q <= self.q[-1]): raise Undefined('OUTSIDE_SUPPORTED_MOTION')
        return min(int(np.searchsorted(self.q, q, side='right')) - 1, len(self.q) - 2)

    def pose(self, q):
        i = self._seg(q); w = (q - self.q[i]) / (self.q[i + 1] - self.q[i])
        return self.P[i] + w * (self.P[i + 1] - self.P[i]), self.Q[i] + w * (self.Q[i + 1] - self.Q[i])

    def pieces(self, qa, qb):
        """Split [qa, qb] (qa < qb) at interior knots -> list of (qa_k, qb_k), each inside one affine segment."""
        self._seg(qa); self._seg(qb)
        cuts = [qa] + [float(k) for k in self.q if qa < k < qb] + [qb]
        return list(zip(cuts, cuts[1:]))

    def crosses_knot(self, qa, qb):
        return any(qa < k < qb for k in self.q)


def _az_delta(a, b):
    return math.atan2(a[0] * b[1] - a[1] * b[0], a @ b)


def _min_norm2(a, b):
    """min over s in [0,1] of |a + s (b - a)|^2 (exact closed form)."""
    d = b - a; dd = d @ d
    s = 0.0 if dd == 0 else min(1.0, max(0.0, -(a @ d) / dd))
    v = a + s * d; return float(v @ v)


def _bern_sq(X):
    """Bernstein coefficients (3x3) of |x(s,u)|^2 for the bilinear x with corner control points X[i][j] (s-index i, u-index j)."""
    w = {(0, 0): 1.0, (0, 1): 0.5, (1, 0): 0.5, (1, 1): 1.0}
    c = np.zeros((3, 3))
    for i in (0, 1):
        for i2 in (0, 1):
            for j in (0, 1):
                for j2 in (0, 1):
                    c[i + i2, j + j2] += (0.5 if i != i2 else 1.0) * (0.5 if j != j2 else 1.0) * (X[i][j] @ X[i2][j2])
    return c


class _Budget:
    def __init__(self): self.n = 0

    def tick(self):
        self.n += 1
        if self.n > MAX_BOXES: raise Undefined('UNCERTIFIED_INTERVAL')


def _chord_clears(pa, pb, qa, qb, R2, bud, depth=0, ua=0.0, ub=1.0):
    """True if min over the s-box (p from pa to pb, q from qa to qb) and u in [ua,ub] of |(1-u)p + u q|^2 > R^2 (certified),
    False if a sample point has |x|^2 <= R^2 (contact witness), None if undecided within the depth limit. Splits s and u
    alternately, so the Bernstein gap shrinks in both directions."""
    bud.tick()
    x = lambda p, q, u: (1 - u) * p + u * q
    X = [[x(pa, qa, ua), x(pa, qa, ub)], [x(pb, qb, ua), x(pb, qb, ub)]]
    if _bern_sq(X).min() > R2 * (1 + MARGIN_REL): return True
    pm, qm, um = 0.5 * (pa + pb), 0.5 * (qa + qb), 0.5 * (ua + ub); xm = x(pm, qm, um)
    if xm @ xm <= R2: return False
    if depth >= MAX_DEPTH: return None
    if depth % 2: halves = ((pa, pm, qa, qm, ua, ub), (pm, pb, qm, qb, ua, ub))
    else: halves = ((pa, pb, qa, qb, ua, um), (pa, pb, qa, qb, um, ub))
    out = True
    for h in halves:
        r = _chord_clears(h[0], h[1], h[2], h[3], R2, bud, depth + 1, h[4], h[5])
        if r is False: return False
        if r is None: out = None
    return out


def _chord_hits(pa, pb, qa, qb, R2, us=(0.0, 0.125, 0.25, 0.375, 0.5, 0.625, 0.75, 0.875, 1.0)):
    """Certified: for EVERY s in the box some chord point lies strictly inside the circle (minimax: max_s min_u <= min_u max_s;
    for fixed u, |x(s,u)|^2 is quadratic in s and bounded above by its largest Bernstein coefficient)."""
    for u in us:
        a = (1 - u) * pa + u * qa; b = (1 - u) * pb + u * qb
        if max(a @ a, a @ b, b @ b) < R2 * (1 - MARGIN_REL): return True
    return False


def _interval_certificate(cyl, motion, qa, qb, theta_a, mode):
    """Certify one interval inside ONE affine segment. mode 'track': no forbidden-side engagement anywhere in [qa,qb];
    mode 'bracket': additionally the engagement state at qa holds throughout (no tangency inside). Returns theta at qb."""
    R = float(cyl.radius); R2 = R * R; bud = _Budget()
    Pa, Qa = motion.pose(qa); Pb, Qb = motion.pose(qb)
    pa, _ = _local(cyl, Pa); qa_, _ = _local(cyl, Qa); pb, _ = _local(cyl, Pb); qb_, _ = _local(cyl, Qb)
    if min(_min_norm2(pa, pb), _min_norm2(qa_, qb_)) <= R2 * (1 + MARGIN_REL): raise Undefined('ENDPOINT_ON_OR_INSIDE')
    # straight segment outside the circle (hence not through the axis): azimuth is strictly monotone along it and the total
    # change is the principal angle (< pi) -> theta(s) is exact and its range over a sub-box is bounded by the box ends.
    beta_a = _beta(pa, qa_, R)[0]; eng_a = abs(theta_a) >= beta_a
    if mode == 'bracket' and abs(abs(theta_a) - beta_a) < TANGENCY_PAD: raise Undefined('TANGENCY_BRACKET')

    def theta_at(p, q): return theta_a + _az_delta(qa_, q) - _az_delta(pa, p)

    def box(p0, p1, q0, q1, th0, depth):
        bud.tick()
        dq = _az_delta(q0, q1); dp = _az_delta(p0, p1)
        lo = th0 + min(0.0, dq) - max(0.0, dp); hi = th0 + max(0.0, dq) - min(0.0, dp); pad = MARGIN_REL * (1 + abs(th0))
        lo -= pad; hi += pad
        beta_hi = math.acos(R / math.sqrt(max(p0 @ p0, p1 @ p1))) + math.acos(R / math.sqrt(max(q0 @ q0, q1 @ q1)))
        inside_pi = -math.pi < lo and hi < math.pi          # then theta = phi (principal chord angle) on the whole box
        same_side = (lo > 0 and cyl.side > 0) or (hi < 0 and cyl.side < 0)
        if mode == 'track':
            if same_side: return                              # any engagement on this box is on the permitted side
            if inside_pi and _chord_clears(p0, p1, q0, q1, R2, bud) is True: return   # free throughout
        else:
            if not eng_a:
                if inside_pi and _chord_clears(p0, p1, q0, q1, R2, bud) is True: return
            else:
                mag_lo = lo if lo > 0 else (-hi if hi < 0 else 0.0)
                if same_side and mag_lo > beta_hi * (1 + MARGIN_REL): return        # |theta| > beta everywhere: stays wrapped
                if same_side and inside_pi and _chord_hits(p0, p1, q0, q1, R2): return  # chord cuts the circle everywhere
        # witness at the box midpoint (an actual configuration of the declared motion)
        pm, qm = 0.5 * (p0 + p1), 0.5 * (q0 + q1); thm = theta_at(pm, qm); bm = _beta(pm, qm, R)[0]
        if abs(thm) >= bm and int(np.sign(thm)) != cyl.side: raise Undefined('FORBIDDEN_SIDE_CONTACT')
        if mode == 'bracket' and (abs(thm) >= bm) != eng_a: raise Undefined('TANGENCY_BRACKET')
        if depth >= MAX_DEPTH: raise Undefined('UNCERTIFIED_INTERVAL')
        box(p0, pm, q0, qm, th0, depth + 1); box(pm, p1, qm, q1, thm, depth + 1)

    box(pa, pb, qa_, qb_, theta_a, 0)
    return theta_at(pb, qb_)


def _advance_certified(cyl, motion, qa, qb, theta, mode):
    for a, b in motion.pieces(qa, qb):
        theta = _interval_certificate(cyl, motion, a, b, theta, mode)
    return theta


def track_certified(cyl, motion, qs, theta0):
    """CERTIFIED for the declared AffineMotion between consecutive stage coordinates qs (strictly increasing or decreasing).
    Returns [(L, engaged, theta)] or raises Undefined(reason, index) atomically; index = stage whose incoming interval failed."""
    _require_affine(motion)
    qs = [float(q) for q in qs]
    if len(qs) > 1 and not (all(b > a for a, b in zip(qs, qs[1:])) or all(b < a for a, b in zip(qs, qs[1:]))):
        raise Undefined('NON_MONOTONE_STAGES')
    out = []
    try: th = initial_state(cyl, *motion.pose(qs[0]), theta0)
    except Undefined as e: raise Undefined(e.reason, 0)
    for i, q in enumerate(qs):
        try:
            if i:
                a, b = qs[i - 1], q
                if a < b: th = _advance_certified(cyl, motion, a, b, th, 'track')
                else:  # decreasing coordinate: certify the interval walking backwards in q (mirror view of the motion)
                    th = _advance_certified(cyl, _ReversedMotion(motion), -a, -b, th, 'track')
            L, eng = length(cyl, *motion.pose(q), th)
        except Undefined as e: raise Undefined(e.reason, i)
        out.append((L, eng, th))
    return out


def _require_affine(motion):
    if type(motion) is not AffineMotion: raise Undefined('UNSUPPORTED_MOTION')


def _min_dist2_affine(motion, qa, qb):
    """Exact min over [qa,qb] (inside one affine segment) of |Q(q) - P(q)|^2 (3D) - closed form of a quadratic."""
    Pa, Qa = motion.pose(qa); Pb, Qb = motion.pose(qb)
    return _min_norm2(np.asarray(Qa) - np.asarray(Pa), np.asarray(Qb) - np.asarray(Pb)), max(float((Qa - Pa) @ (Qa - Pa)), float((Qb - Pb) @ (Qb - Pb)))


class _ReversedMotion:
    """Internal q -> -q view of an AffineMotion (lets decreasing stage sequences reuse the forward certificate)."""
    def __init__(self, m): self.m = m
    def pose(self, q): return self.m.pose(-q)
    def pieces(self, qa, qb): return [(-b, -a) for a, b in reversed(self.m.pieces(-qb, -qa))]
    def crosses_knot(self, qa, qb): return self.m.crosses_knot(-qb, -qa)



def _velocity(motion, q, h):
    """dP/dq, dQ/dq of the affine segment containing [q-h, q+h] (caller has verified it crosses no knot)."""
    i = motion._seg(q - h) if q - h > motion.q[0] else 0
    dq = motion.q[i + 1] - motion.q[i]
    return (motion.P[i + 1] - motion.P[i]) / dq, (motion.Q[i + 1] - motion.Q[i]) / dq


def _analytic_arm(cyl, P, Q, dP, dQ, theta, engaged):
    """Exact r = -dL/dq for the class theta at (P, Q) moving with velocities (dP, dQ)."""
    if not engaged:
        D = np.asarray(Q, float) - np.asarray(P, float); dD = dQ - dP
        return -float(D @ dD) / float(np.linalg.norm(D))
    c, e1, e2, a = cyl.frame(); R = float(cyl.radius)
    p, zp = _local(cyl, P); q, zq = _local(cyl, Q)
    dp = np.array([dP @ e1, dP @ e2]); dq_ = np.array([dQ @ e1, dQ @ e2]); dz = float(dQ @ a - dP @ a)
    rp, rq = float(np.linalg.norm(p)), float(np.linalg.norm(q)); beta = _beta(p, q, R)[0]
    drp, drq = float(p @ dp) / rp, float(q @ dq_) / rq
    dth = float(q[0] * dq_[1] - q[1] * dq_[0]) / rq ** 2 - float(p[0] * dp[1] - p[1] * dp[0]) / rp ** 2
    sp, sq = math.sqrt(rp * rp - R * R), math.sqrt(rq * rq - R * R)
    lxy = sp + sq + R * (abs(theta) - beta)
    # d/dq [sqrt(r^2-R^2) - R acos(R/r)] = (r/sqrt(r^2-R^2) - R^2/(r sqrt(r^2-R^2))) r' = sqrt(r^2-R^2)/r * r'
    dlxy = sp / rp * drp + sq / rq * drq + R * math.copysign(1.0, theta) * dth
    Lz = zq - zp
    return -(lxy * dlxy + Lz * dz) / math.hypot(lxy, Lz)


def _check_steps(steps):
    try: st = [float(h) for h in steps]
    except (TypeError, ValueError): raise Undefined('INVALID_STEPS')
    if not st or not all(math.isfinite(h) and h > 0 for h in st): raise Undefined('INVALID_STEPS')
    return st


def moment_arms_certified(cyl, motion, qs, theta0, steps=STEPS):
    """CERTIFIED arms for the declared AffineMotion. steps must be a non-empty sequence of finite POSITIVE half-widths
    ('INVALID_STEPS' otherwise); every bracket [q-h, q+h] must lie inside one affine segment ('BRACKET_CROSSES_KNOT': velocity
    jump) and is certified free of engagement change and forbidden contact (support). DERIVATIVE VALIDITY is a separate check:
    on a free bracket L = |Q - P| is C1 only if the chord never vanishes - exact affine minimum of |Q - P|^2 above its rounding
    margin, else 'NONDIFFERENTIABLE_BRACKET'; a wrapped path has Lxy > 0 and is C1 inside its class.
    ACCURACY (QA #7881781767 B): r is the EXACT analytic derivative of the class formula along the segment velocity, not a finite
    difference; the central differences over `steps` are returned only as diagnostics (r_fd, fd_spread). Returns dicts with
    support='affine', certified=True, derivative='C1_on_all_brackets', r_method='analytic'."""
    _require_affine(motion); steps = _check_steps(steps)
    st = track_certified(cyl, motion, qs, theta0); res = []
    for i, (q, (L, eng, th)) in enumerate(zip(qs, st)):
        vals = []
        try:
            for h in steps:
                if motion.crosses_knot(q - h, q + h): raise Undefined('BRACKET_CROSSES_KNOT')
                if not eng:
                    m2, M2 = _min_dist2_affine(motion, q - h, q + h)
                    if m2 <= MARGIN_REL * M2: raise Undefined('NONDIFFERENTIABLE_BRACKET')
                tp = _advance_certified(cyl, motion, q, q + h, th, 'bracket')
                tm = _advance_certified(cyl, _ReversedMotion(motion), -q, -(q - h), th, 'bracket')
                Lp = length(cyl, *motion.pose(q + h), tp)[0]; Lm = length(cyl, *motion.pose(q - h), tm)[0]
                vals.append(-(Lp - Lm) / (2 * h))
            dP, dQ = _velocity(motion, q, min(steps))
            r = _analytic_arm(cyl, *motion.pose(q), dP, dQ, th, eng)
        except Undefined as e: raise Undefined(e.reason, i)
        if not (math.isfinite(r) and all(map(math.isfinite, vals))): raise Undefined('NONFINITE', i)
        res.append(dict(L=L, r=r, r_method='analytic', r_fd=vals[-1], fd_spread=float(np.ptp(vals)), engaged=eng, theta=th,
                        support='affine', certified=True, derivative='C1_on_all_brackets'))
    return res
