"""Offline P1 experiment on one published command. Reads the pinned JSON on stdin."""

import hashlib
import json
import sys

import numpy as np
from scipy.interpolate import BPoly, PPoly, make_interp_spline


SOURCE = "52660aa992b9c9d488b968d9b26e6b4e219cdadf"
SHA256 = "faeaa581dd84ad8caebdfa7d514c1320e2cf4888076027dd8aaae10220191443"
SIZE = 2_943_105
HOLD = 285
FINE_H = 1 / np.array([960., 1920., 3840.])
EDGE_H = 1 / np.array([30., 60., 120., 240.])


def read_command(stream):
    """Keep the original 571 rows. The only angle is the signed producer input."""
    data = stream.read(SIZE + 1)
    if len(data) != SIZE or hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError("expected the unmodified squat_frames_glideBs3par.json at " + SOURCE)
    rows = json.loads(data)["frames"]
    t = np.array([r["t"] for r in rows])
    q = np.deg2rad([r["joints"]["knee_flex_deg"] for r in rows])
    return t, q, rows[HOLD]["hold_until"]


class Law:
    """Bernstein polynomials of q - q_left on each span, in radians and seconds."""

    def __init__(self, t, q, offsets):
        self.t, self.q = t, q
        self.offset = BPoly(offsets, t, extrapolate=False)

    def __call__(self, time, order=0):
        # Right limit at internal knots. Continue as stationary for endpoint probes.
        t = np.clip(time, self.t[0], self.t[-1])
        value = self.offset(t, order)
        if order:
            return np.where(t == time, value, 0.)
        span = np.searchsorted(self.t[1:-1], t, side="right")
        return self.q[span] + value

    def sides(self, order):
        """One-sided limits from the actual pieces, including exterior rest."""
        controls = self.offset.derivative(order).c
        if order == 0:
            controls = controls + self.q[:-1]
        left = np.r_[0. if order else self.q[0], controls[-1]]
        right = np.r_[controls[0], 0. if order else self.q[-1]]
        return np.column_stack((left, right))


def build(t, q, hold_until, hold_index=HOLD):
    """Return linear reference and clamped quintic. No source knots are retimed."""
    # A virtual right edge of the constant span, not an extra source observation.
    i = hold_index
    t = np.insert(np.asarray(t, dtype=float), i + 1, hold_until)
    q = np.insert(q, i + 1, q[i])
    dt, change = np.diff(t), np.diff(q)
    if not np.all(dt > 0):
        raise ValueError("expected increasing keys with a distinct hold interval")
    zero = np.zeros_like(change)
    linear = Law(t, q, [zero, change])

    speed, accel = np.zeros((2, len(t)))
    rest = [(1, 0.), (2, 0.)]
    for start, stop in ((0, i + 1), (i + 1, len(t))):
        # A simple internal knot gives C4 within a moving phase. Only sample
        # interior derivatives. Use exact prescribed zeros at both ends.
        spline = make_interp_spline(t[start:stop], q[start:stop], k=5, bc_type=(rest, rest))
        interior = slice(start + 1, stop - 1)
        speed[interior] = spline(t[interior], 1)
        accel[interior] = spline(t[interior], 2)

    # Quintic Hermite in Bernstein form. Local displacements avoid subtracting
    # large, nearly equal angles when taking derivatives on the shortest spans.
    v0, v1 = dt * speed[:-1] / 5, dt * speed[1:] / 5
    a0, a1 = dt**2 * accel[:-1] / 20, dt**2 * accel[1:] / 20
    curve = Law(t, q, [zero, v0, 2*v0 + a0, change - 2*v1 + a1, change - v1, change])
    return linear, curve


def extrema(poly):
    """Min/max [value, time] over every span, including both endpoint limits."""
    stationary = PPoly.from_bernstein_basis(poly).derivative().roots(
        discontinuity=False, extrapolate=False)
    # An identically zero derivative on a flat span may return NaN.
    roots = stationary[np.isfinite(stationary)]
    times = np.r_[poly.x[:-1], poly.x[1:], roots]
    values = np.r_[poly.c[0], poly.c[-1], poly(roots)]
    return [[values[j], times[j]] for j in (np.argmin(values), np.argmax(values))]


def compare(linear, curve, source_t, source_q):
    x, y = curve.t, curve.q
    # Degree-elevate the line. The error polynomial is zero on the hold.
    line = np.linspace(0., 1., 6)[:, None] * linear.offset.c[-1]
    delta = BPoly(curve.offset.c - line, x)
    # Six Gauss points integrate the square (degree <= 10) exactly in real arithmetic.
    z, w = np.polynomial.legendre.leggauss(6)
    dt = np.diff(x)
    points = x[:-1] + np.outer((1 + z) / 2, dt)
    rms = np.sqrt((w @ (delta(points)**2)) @ dt / (2 * dt.sum()))

    # Ordered control points certify the entire span, including between samples.
    steps = np.diff(curve.offset.c, axis=0)
    direction = np.sign(np.diff(y))
    ordered = np.all(np.where(direction == 0, steps == 0, steps * direction >= 0), axis=0)
    jumps = np.diff(linear.sides(1), axis=1)
    return dict(
        originalKeyMaxAbsRad=np.max(np.abs(curve(source_t) - source_q)),
        bothSidesMaxAbsRad=np.max(np.abs(curve.sides(0) - y[:, None])),
        monotoneSpans=int(ordered.sum()), spanCount=len(dt),
        overshootRad=0. if ordered.all() else None,
        deltaRadMinMaxAtS=extrema(delta), deltaRadRmsTimeWeighted=rms,
        speedMinMaxAtS=extrema(curve.offset.derivative(1)),
        accelerationMinMaxAtS=extrema(curve.offset.derivative(2)),
        jerkMinMaxAtS=extrema(curve.offset.derivative(3)),
        maxAbsJumpQVA=[np.max(np.abs(np.diff(curve.sides(k), axis=1))) for k in range(3)],
        linearSpeedJumps=int(np.count_nonzero(jumps)), linearMaxAbsSpeedJump=np.max(np.abs(jumps)),
    )


def centered(law, t, h):
    """Centered estimates [dq, ddq] from q alone, even at nonsmooth points."""
    center = law(t)
    plus, minus = law(t + h) - center, center - law(t - h)
    return np.stack(((plus + minus) / (2*h), (plus - minus) / h**2), axis=-1)


def measure_at(linear, curve, t, steps):
    result = dict(t=t, h=steps.tolist())
    for name, law in (("linear", linear), ("candidate", curve)):
        i = np.searchsorted(law.t, t)
        if law.t[i] == t:
            limits = np.array([law.sides(k)[i] for k in range(3)]).T
        else:
            limits = np.tile([law(t, k) for k in range(3)], (2, 1))
        result[name] = dict(leftRightQVA=limits.tolist(), centeredVA=centered(law, t, steps).tolist())
    return result


def convergence(curve, times):
    actual = np.column_stack((curve(times, 1), curve(times, 2)))
    return [dict(h=h, maxAbsErrorVA=np.max(np.abs(centered(curve, times, h) - actual), axis=0).tolist())
            for h in FINE_H]


def report(t, q, end):
    linear, curve = build(t, q, end)
    edges = [t[0], t[HOLD], end, t[-1]]
    interior = np.delete(t, [0, HOLD, len(t) - 1])
    mid = (curve.t[:-1] + curve.t[1:]) / 2
    # 116 starts the producer's blend, followed by its shortest descent span.
    probes = [t[1], t[116], mid[116], t[284], mid[HOLD], t[286], t[454], t[569]]
    return dict(
        scope="EXPERIMENT_ONLY", verdict=None, source=SOURCE, sourceSha256=SHA256,
        field="frames[*].joints.knee_flex_deg", units="s, rad, rad/s, rad/s^2, rad/s^3",
        sourceKeys=len(t), holdKey=HOLD, holdS=[t[HOLD], end], endS=t[-1],
        method="quintic interpolant on each moving phase, clamped dq = ddq = 0 at rest",
        linearLimits="one-sided ddq = 0 does not define acceleration at a speed jump",
        outsideCycle="stationary assumption for endpoint diagnostics",
        sourceTimeMaxAbsS=np.max(np.abs(np.delete(curve.t, HOLD + 1) - t)),
        comparison=compare(linear, curve, t, q),
        # A continuous acceleration must cover the first displacement from rest.
        firstSpanAccelerationLowerBound=2 * abs(q[1] - q[0]) / (t[1] - t[0])**2,
        boundaries=[measure_at(linear, curve, x, np.r_[EDGE_H, FINE_H]) for x in edges],
        candidateBoundaryLeftRightJerk=curve.sides(3)[[0, HOLD, HOLD + 1, -1]].tolist(),
        interior=[measure_at(linear, curve, x, FINE_H) for x in probes],
        maxCenteredErrors={name: convergence(curve, times) for name, times in
                           (("restEdges", edges), ("movingKeys", interior), ("spanMidpoints", mid))},
    )


if __name__ == "__main__":
    try:
        print(json.dumps(report(*read_command(sys.stdin.buffer)), indent=2, allow_nan=False))
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
