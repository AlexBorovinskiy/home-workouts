"""P1, offline. One spatial spline and one clock for three public right-leg commands."""

import hashlib
import json
from math import comb
import sys

import numpy as np
from scipy.interpolate import BPoly, CubicSpline


SOURCE = "52660aa992b9c9d488b968d9b26e6b4e219cdadf"
SHA256 = "faeaa581dd84ad8caebdfa7d514c1320e2cf4888076027dd8aaae10220191443"
SIZE = 2_943_105
FIELDS = ("knee_flex_deg", "talocrural_rot_deg", "tibial_rotation_deg")
BOTTOM = 285
H = 1 / (960. * 2**np.arange(6))


def read_commands(stream):
    data = stream.read(SIZE + 1)
    if len(data) != SIZE or hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError("expected the original squat_frames_glideBs3par.json at " + SOURCE)
    rows = json.loads(data)["frames"]
    t = np.array([row["t"] for row in rows])
    q = np.deg2rad([[row["joints"][name] for name in FIELDS] for row in rows])
    holds = [(i, row["hold_until"]) for i, row in enumerate(rows) if "hold_until" in row]
    if (len(t) != 571 or holds != [(BOTTOM, 2.5)] or t[BOTTOM] != 2. or t[0] != 0.
            or t[-1] != 4.5 or t[BOTTOM + 1] <= 2.5 or not np.all(np.diff(t) > 0)
            or not np.all(t[:BOTTOM] + t[:BOTTOM:-1] == 4.5)):
        raise ValueError("unexpected producer clock")
    return t, q


def ease(u):
    return u**3 * (10 - 15*u + 6*u**2)


def clock(t):
    """Global phase 0 → 1 → 2, with exact rest outside and on [2, 2.5]."""
    t = np.asarray(t)
    u = np.clip(np.stack((t, t - 2.5)) / 2, 0, 1)
    s = np.where(u <= .5, ease(u), 1 - ease(1-u))
    return (s.sum(axis=0), (15*u**2*(1-u)**2).sum(axis=0),
            (15*u*(1-u)*(1-2*u)).sum(axis=0))


def descent_times(s):
    """Invert ease on [0, 1/2], using symmetry for the other half."""
    target = np.minimum(s, 1 - s)
    lo, hi = np.zeros_like(s), np.full_like(s, .5)
    for _ in range(56):
        mid = (lo + hi) / 2
        below = ease(mid) < target
        lo, hi = np.where(below, mid, lo), np.where(below, hi, mid)
    result = np.where(s <= .5, lo + hi, 2 - (lo + hi))
    result[0], result[-1] = 0., 2.
    return result


def hermite(delta, v0, v1, a0, a1):
    """Bernstein coefficients of displacement, derivatives in unit-span coordinates."""
    return np.array([np.zeros_like(delta), v0/5, 2*v0/5 + a0/20,
                     delta - 2*v1/5 + a1/20, delta - v1/5, delta])


def spatial_controls(s, q):
    """Project natural cubic derivatives onto sufficient monotonicity bounds."""
    cubic = CubicSpline(s, q, bc_type="natural")
    h, delta = np.diff(s)[:, None], np.diff(q, axis=0)

    def project(values, bounds):
        # Intersect the constraints of both neighboring spans before changing
        # a shared knot derivative. An isolated turn forces zero first derivative.
        lo, hi = np.full_like(values, -np.inf), np.full_like(values, np.inf)
        for side, a, b in bounds:
            lo[side] = np.maximum(lo[side], np.minimum(a, b))
            hi[side] = np.minimum(hi[side], np.maximum(a, b))
        if np.any(lo > hi + 1e-12):
            raise ValueError("incompatible derivative bounds")
        return np.clip(values, lo, hi)

    left, right = slice(None, -1), slice(1, None)
    v = project(cubic(s, 1), [(side, 0., 1.25*delta/h) for side in (left, right)])
    # In directed unit displacement the six controls obey
    # 0 <= B1 <= B2 <= 1/2 <= B3 <= B4 <= 1. Flat spans force v = a = 0.
    p, r = h*v[:-1]/5, h*v[1:]/5
    a = project(cubic(s, 2), [(left, -20*p/h**2, 20*(delta/2 - 2*p)/h**2),
                              (right, 20*r/h**2, 20*(2*r - delta/2)/h**2)])
    return hermite(delta, h*v[:-1], h*v[1:], h**2*a[:-1], h**2*a[1:])


class SharedPhase:
    """Time is assigned only to this calculation. The producer times stay external."""

    def __init__(self, q, weights):
        if len(q) % 2 != 1 or not np.array_equal(q, q[::-1]):
            raise ValueError("a verified return along the same ordered commands is required")
        self.q, self.mid = q, len(q) // 2
        self.weights = np.asarray(weights, dtype=float)
        if (self.weights.shape != (q.shape[1],) or not np.all(np.isfinite(self.weights))
                or not np.all(self.weights > 0)):
            raise ValueError("expected one positive distance scale per command")
        lengths = np.linalg.norm(np.diff(q[:self.mid + 1], axis=0) * self.weights, axis=1)
        if not np.all(np.isfinite(lengths) & (lengths > 0)):
            raise ValueError("each key must advance the shared phase")
        down = np.r_[0., np.cumsum(lengths)]
        down /= down[-1]
        self.s = np.r_[down, 2 - down[-2::-1]]
        self.offsets = BPoly(spatial_controls(self.s, q), self.s, extrapolate=False)
        times = descent_times(down)
        self.times = np.r_[times, 4.5 - times[-2::-1]]
        self.start, self.end = self.times[:-1].copy(), self.times[1:]
        self.start[self.mid] = 2.5  # never interpolate across the pause

    def spatial(self, s):
        """Absolute commands and both phase derivatives for s in [0, 2]."""
        i = np.searchsorted(self.s[1:-1], s, side="right")
        return self.q[i] + self.offsets(s), self.offsets(s, 1), self.offsets(s, 2)

    def state(self, t):
        """Absolute commands and both time derivatives, including stationary rest."""
        s, ds, dds = clock(t)
        q, qs, qss = self.spatial(s)
        return q, qs*ds[..., None], qss*ds[..., None]**2 + qs*dds[..., None]

    def time_controls(self):
        """Degree-25 Bernstein expansion of displacement from each span's start."""
        dt, dx = self.end - self.start, np.diff(self.s)
        _, v0, a0 = clock(self.start)
        _, v1, a1 = clock(self.end)
        z = hermite(np.ones_like(dt), dt*v0/dx, dt*v1/dx, dt**2*a0/dx, dt**2*a1/dx)
        # de Casteljau applied to a degree-5 polynomial argument. Products use
        # B_i^n B_j^5 = C(n,i) C(5,j) / C(n+5,i+j) B_(i+j)^(n+5).
        b = self.offsets.c[:, None]
        for n in range(0, 25, 5):
            out = np.zeros((len(b) - 1, n + 6, *b.shape[2:]))
            change = np.diff(b, axis=0)
            for j in range(6):
                factor = [comb(n, k)*comb(5, j)/comb(n+5, k+j) for k in range(n+1)]
                out[:, j:j+n+1] += np.array(factor)[None, :, None, None] * (
                    b[:-1] + change*z[j, :, None])
            b = out
        return b[0]


def split(b, u=.5):
    """Subdivide one or more Bernstein spans at the same fraction."""
    left, right = [b[0]], [b[-1]]
    for _ in range(len(b) - 1):
        b = (1-u)*b[:-1] + u*b[1:]
        left.append(b[0])
        right.append(b[-1])
    return np.array(left), np.array(right[::-1])


def peak(b, start, end, tol):
    """Signed scalar or vector norm at max magnitude and its abscissa."""
    best, when = 0., start[0]
    for _ in range(40):
        values = np.linalg.norm(b, axis=2) if b.ndim == 3 else b
        for row, t in ((values[0], start), (values[-1], end)):
            j = np.argmax(np.abs(row))
            if abs(row[j]) > abs(best):
                best, when = row[j], t[j]
        upper = np.max(np.abs(values), axis=0)  # convex hull of all controls per span
        if upper.max() <= abs(best) + tol:
            return [best, when]
        use = upper > abs(best)
        a, z = start[use], end[use]
        mid = (a + z) / 2
        b = np.concatenate(split(b[:, use]), axis=1)
        start, end = np.r_[a, mid], np.r_[mid, z]
    raise ArithmeticError("peak enclosure did not converge")


def peaks(controls, start, end, tol):
    return np.array([peak(col, start, end, tol) for col in controls.transpose(2, 0, 1)])


def maxabs(values):
    return np.max(np.abs(values), axis=0)


def diagnostics(law, source_t):
    q, s, mid = law.q, law.s, law.mid
    dt = (law.end - law.start)[None, :, None]
    speed = 25 * np.diff(law.time_controls(), axis=0) / dt
    accel = 24 * np.diff(speed, axis=0) / dt
    peak_a = peaks(accel, law.start, law.end, 1e-8)
    # For these weights the first and last 100 ms each fit inside one span.
    if min(dt[0, 0, 0], dt[0, -1, 0]) < .1:
        raise ValueError("edge window crosses more than one moving span")
    first = split(accel[:, :1], .1 / dt[0, 0, 0])[0]
    last = split(accel[:, -1:], 1 - .1 / dt[0, -1, 0])[1]

    # Same phase compares the spatial curve with each chord. Same time compares
    # with original linear commands, including every break in the reference.
    dq = np.diff(q, axis=0)
    delta = law.offsets.c - np.linspace(0, 1, 6)[:, None, None] * dq
    direction = np.sign(dq)
    steps = np.diff(law.offsets.c, axis=0)
    ordered = np.all(np.where(direction == 0, steps == 0, steps * direction >= 0), axis=0)
    # Perpendicular change of the path itself in the unweighted angular space.
    # Within the endpoint box the projection lands on the finite chord.
    unit = dq / np.linalg.norm(dq, axis=1, keepdims=True)
    normal = delta - (delta * unit).sum(axis=2, keepdims=True) * unit
    orig_t = np.insert(source_t, mid + 1, 2.5)
    grid = np.unique(np.r_[np.linspace(0, 4.5, 45001), orig_t])
    linear = np.column_stack([np.interp(grid, orig_t, np.insert(y, mid + 1, y[mid]))
                              for y in q.T])
    same_time = maxabs(law.state(grid)[0] - linear)
    # Linear-interpolation error bound on each smooth subinterval of the difference.
    gap = (abs(peak_a[:, 0]) + 1e-8) * np.max(np.diff(grid))**2 / 8

    # One common clock applied to the raw polygon still leaves velocity jumps.
    chord = dq / np.diff(s)[:, None]
    _, rate, rate2 = clock(law.times[1:-1])
    jumps = np.diff(chord, axis=0) * rate[:, None]
    spatial = []
    for k in range(3):
        b = law.offsets.derivative(k).c
        if k == 0:
            b = b + q[:-1]
        spatial.append(b[0, 1:] - b[-1, :-1])
    temporal = [spatial[0], spatial[1]*rate[:, None],
                spatial[2]*rate[:, None]**2 + spatial[1]*rate2[:, None]]

    # A twice differentiable curve must realize each three-point divided
    # difference times two somewhere between the outer nodes (moving phase).
    mean_v = dq / dt[0]
    lower = 2 * np.diff(mean_v[:mid], axis=0) / (dt[0, 1:mid] + dt[0, :mid-1])
    # Axial rotation turns at 64. For monotone spans and |acceleration| <= A,
    # v(65)^2 <= 2 A d1. The next span covers at most |v(65)| h2 + A h2^2 / 2.
    d1, d2 = abs(dq[64:66, 2])
    turn_bound = 2 * (np.sqrt(d1 + d2) - np.sqrt(d1))**2 / dt[0, 65, 0]**2
    shift = law.times - source_t
    i = np.argmax(abs(shift[:mid]))
    return dict(
        scales=law.weights, minMovingDtS=dt.min(), key1S=law.times[1],
        lastDescentBeforeHoldS=law.times[mid-1], firstAscentS=law.times[mid+1],
        movedKeys=int(np.count_nonzero(shift)),
        maxShiftOnDescent=dict(key=int(i), sourceS=source_t[i], candidateS=law.times[i]),
        maxAbsShiftS=maxabs(shift), keyMaxAbsRad=maxabs(law.state(law.times)[0] - q),
        monotoneMovingSpans=ordered.sum(axis=0), overshootRad=0. if ordered.all() else None,
        peakDeltaFromChordAtPhase=peaks(delta, s[:-1], s[1:], 1e-12),
        peakDistanceToOwnChordAtPhase=peak(normal, s[:-1], s[1:], 1e-12) if ordered.all() else None,
        atOriginalKeysMaxAbsRad=maxabs(law.state(source_t)[0] - q),
        sameTimeMaxAbsRad=same_time, sameTimeUpperGapRad=gap,
        polygonMaxSpeedJump=maxabs(jumps), spatialMaxJumps=list(map(maxabs, spatial)),
        temporalMaxJumps=list(map(maxabs, temporal)),
        peakSpeedAtS=peaks(speed, law.start, law.end, 1e-9), peakAccelAtS=peak_a,
        first100msPeakAccelAtS=peaks(first, np.array([0.]), np.array([.1]), 1e-8),
        last100msPeakAccelAtS=peaks(last, np.array([4.4]), np.array([4.5]), 1e-8),
        threeKeyAccelLowerBound=maxabs(lower), lowerBoundMiddleKey=np.argmax(abs(lower), axis=0)+1,
        meanSpeedsAtKey65=mean_v[64:66], axialMonotoneLowerBound64to66=turn_bound,
    )


def rest_differences(law):
    """Stable centered differences of q at the four stationary joins."""
    # Near s=1 the change can be much smaller than one ulp of the absolute angle.
    # Use the polynomial displacement from the adjacent endpoint and the exact
    # phase increment F(h/2). The sample on the other side stays at rest.
    data = []
    for j, sign in ((0, 1), (law.mid-1, -1), (law.mid, 1), (-1, -1)):
        b = law.offsets.c[:, j]
        if sign < 0:
            b = b[::-1] - b[-1]
        delta = BPoly(b[:, None], [0., np.diff(law.s)[j]])(ease(H/2))
        t = law.start[j] if sign > 0 else law.end[j]
        q, v, a = law.state(t)
        data.append(dict(t=t, q=q, v=v, a=a,
                         d1=sign * delta / (2*H[:, None]), d2=delta / H[:, None]**2))
    return data


def convergence(law):
    if 2*H[0] >= min(law.end - law.start):
        raise ValueError("stencil reaches neighboring spans")
    result = dict(h=H, rest=rest_differences(law))
    for name, times in (("movingKeys", np.delete(law.times, [0, law.mid, -1])),
                        ("movingMidpoints", (law.start + law.end) / 2)):
        center, v, a = law.state(times)
        estimates = []
        for h in H:
            plus = law.state(times + h)[0] - center
            minus = center - law.state(times - h)[0]
            estimates.append([(plus + minus)/(2*h), (plus - minus)/h**2])
        d1, d2 = np.array(estimates).transpose(1, 0, 2, 3)
        result[name] = dict(maxErrorD1=np.max(abs(d1 - v), axis=1),
                            maxErrorD2=np.max(abs(d2 - a), axis=1))
        if name == "movingKeys":
            result["key65"] = dict(t=times[64], q=center[64], v=v[64], a=a[64],
                                   d1=d1[:, 64], d2=d2[:, 64])
    return result


def report(t, q):
    primary = SharedPhase(q, [1, 1, 1])
    return dict(
        scope="three producer commands only", verdict=None, source=SOURCE, sha256=SHA256,
        fields=FIELDS, units="s, rad, rad/s, rad/s^2; shared phase 0..2 is dimensionless",
        keys=len(t), holdS=[2., 2.5], endS=4.5, exterior="stationary assumption",
        peakConvention="[signed value at largest absolute magnitude, time or phase]",
        primary=diagnostics(primary, t), convergence=convergence(primary),
        sensitivity=[diagnostics(SharedPhase(q, w), t) for w in ([1, 2, 1], [1, 1, 2])],
    )


if __name__ == "__main__":
    try:
        result = report(*read_commands(sys.stdin.buffer))
        print(json.dumps(result, indent=2, allow_nan=False, default=lambda a: a.tolist()))
    except (ArithmeticError, ValueError, OSError) as exc:
        sys.exit(str(exc))
