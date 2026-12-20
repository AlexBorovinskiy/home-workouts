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


def moment_arms(cyl, pose_of_q, qs, theta0, steps=STEPS):
    """pose_of_q(q) -> (P, Q) world; qs: ordered coordinate values (rad) of the stages. Returns per stage dict(L, r, engaged, theta)
    with r = -dL/dq (m/rad), or raises Undefined atomically. Each bracket continues the stage state (no re-inference)."""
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
        res.append(dict(L=L, r=vals[-1], spread=float(np.ptp(vals)), engaged=eng, theta=th))
    return res
