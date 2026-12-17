"""Local synthetic landing experiment, independent of heel_raise.simulate integration.

python3 -B experiments/physics/heel_landing.py [--verify-trace] [--dt-us 1000]
See HEEL_LANDING.md. Only the pinned synthetic inputs are supported.
"""

import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
from types import ModuleType

import numpy as np


REVISION = "170bf732f4367d66661c0ef0973df2aa28f32cf2"
BLOBS = {"heel_raise.py": "2007f5b9e28ca13ee9d8e528aa51515afb60712f",
         "ankle_sandbox.py": "c5ff3ab7e7c71cffaa72f3fb2516aa4978655baa"}
SEED_SHA256 = "55f516927420861b163a3c937fb22fc167a460fe342ab34c0bc1a6a0de723028"
ROOT_WIDTH_S = 1e-14  # Interval of the numerical root only.
PARTS = 8
OK = "LOCAL_DIAGNOSTIC_ONLY"


def load_pinned():
    """Verify both sources before execution, including the imported Hill curves."""
    root = Path(__file__).resolve().parent
    sources = {}
    for name, expected in BLOBS.items():
        data = (root / name).read_bytes()
        actual = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
        if actual != expected:
            raise ValueError(f"{name} blob {actual}, expected {expected}")
        sources[name] = data

    def execute(name):
        module = ModuleType(Path(name).stem)
        module.__file__ = str(root / name)
        exec(compile(sources[name], module.__file__, "exec"), module.__dict__)
        return module

    # heel_raise prepends HERE and imports ankle_sandbox by bare name. Never use
    # an unrelated cached module or stale .pyc. Restore the caller's import state.
    missing = object()
    previous = sys.modules.get("ankle_sandbox", missing)
    search_path = sys.path[:]
    try:
        sys.modules["ankle_sandbox"] = execute("ankle_sandbox.py")
        return execute("heel_raise.py")
    finally:
        sys.path[:] = search_path
        if previous is missing:
            sys.modules.pop("ankle_sandbox", None)
        else:
            sys.modules["ankle_sandbox"] = previous


def seeds():
    data = Path(__file__).with_name("heel_landing_seeds.json").read_bytes()
    if hashlib.sha256(data).hexdigest() != SEED_SHA256:
        raise ValueError("heel_landing_seeds.json SHA-256 mismatch")
    return json.loads(data)["cases"]


def rk4(f, state, h):
    d1 = f(state)
    d2 = f(state + h / 2 * d1)
    d3 = f(state + h / 2 * d2)
    d4 = f(state + h * d3)
    return state + h / 6 * (d1 + 2*d2 + 2*d3 + d4)


def state(s):
    return dict(q_rad=float(s[0]), v_rad_s=float(s[1]), activation=float(s[2]))


def amounts(pair):
    return dict(momentum_Nms=float(pair[0]), energy_J=float(pair[1]))


class Heel:
    """Fixed input u. Positive q raises the heel. The last two flow channels
    integrate non-contact dp/dt and non-conservative power, respectively.
    """
    def __init__(self, module, u):
        self.m, self.p, self.u = module, module.SYN_HR, u

    def invariants(self, s):
        q, v, _ = s[:3]
        y, yp, _ = self.m.geom(self.p, q)
        I = self.p["m"] * yp**2
        return np.array([I * v, self.p["m"] * self.p["g"] * y + I * v*v / 2])

    def descending(self, s):
        # Until first contact, at any putative v=0 the active force is at most
        # Fmax*max(a0,u), passive force is zero, and y'(q) >= y'(q0).
        q, v, a = s[:3]
        p = self.p
        return (q > 0 and v < 0 and 0 <= a <= 1 and 0 <= self.u <= 1
                and 0 <= p["beta"] < p["beta"] + q < math.pi/2
                and p["r"] * p["Fmax"] * max(a, self.u)
                < p["m"] * p["g"] * self.m.geom(p, q)[1])

    def derivative(self, z, original=False):
        q, v, a = z[:3]
        p = self.p
        _, yp, ypp = self.m.geom(p, q)
        F = self.m.force(p, q, v, a)[0]
        drive = p["r"] * F - p["c"] * v
        net = drive - p["m"] * p["g"] * yp
        curvature = p["m"] * yp * ypp * v**2
        if original:  # Isolated one-step projection contrast only.
            ds = self.m.rhs(p, z[:3], self.u)
        else:  # No contact branch, including trial evaluations bracketing q=0.
            ds = (v, (net - curvature) / (p["m"] * yp**2), (self.u - a) / p["tau"])
        return np.array([*ds, net + curvature, drive * v])

    def free(self, s, duration, parts=PARTS):
        z = np.array([*s[:3], 0., 0.])
        for _ in range(parts):
            z = rk4(self.derivative, z, duration / parts)
        return z

    def reaction(self, activation):
        p = self.p
        return float(p["m"] * p["g"] * self.m.geom(p, 0.)[1]
                     - p["r"] * self.m.force(p, 0., 0., activation)[0])

    def remainder(self, a, duration):
        # At rest the required reaction is affine in activation. Under the same
        # ZOH activation is monotone, so the endpoint minimum covers this interval.
        u, tau = self.u, self.p["tau"]
        decay = -math.expm1(-duration / tau)
        end_a = a + (u - a) * decay
        left, right = self.reaction(a), self.reaction(end_a)
        check = dict(duration_s=duration, required_start_Nm=left, required_end_Nm=right,
                     required_min_Nm=min(left, right))
        if not all(math.isfinite(x) and x >= 0 for x in (left, right)):
            return dict(**check, end=None, reaction_integral_Nms=None)
        limit = self.reaction(u)
        integral = limit * duration + (left - limit) * tau * decay
        area_a = u * duration + (a - u) * tau * decay
        ext = self.p["r"] * self.p["Fmax"] * area_a - self.reaction(0.) * duration
        return dict(**check, end=state((0., 0., end_a)), reaction_integral_Nms=integral,
                    external_integral_Nms=ext,
                    reaction_work_J=0.)

    def projection(self, s, dt):
        """One original RK4 step and projection. No instrumentation of past stages."""
        z = rk4(lambda row: self.derivative(row, original=True), np.r_[s, 0., 0.], dt)
        post = z[:3].copy()
        if post[0] < 0:
            post[0], post[1] = 0., max(post[1], 0.)
        projected = self.invariants(post) - self.invariants(z)
        effective = self.invariants(post) - self.invariants(s) - z[3:]
        return dict(before=state(z), after=state(post), projection_only=amounts(projected),
                    effective_contact_including_discretization=amounts(effective))


def localize(system, start, t0, dt, parts=PARTS):
    """Bisect duration from a fixed positive anchor. Do not advance through impact."""
    if not system.descending(start):
        return dict(status="UNKNOWN", reason="no certified descending start")
    lo, hi = 0., dt
    left, right = start, system.free(start, dt, parts)
    if not (right[0] <= 0 and right[1] < 0 and np.isfinite(right).all()):
        return dict(status="UNKNOWN", reason="no descending crossing bracket")
    while hi - lo > ROOT_WIDTH_S:
        mid = (lo + hi) / 2
        probe = system.free(start, mid, parts)
        if not (probe[1] < 0 and np.isfinite(probe).all()):
            return dict(status="UNKNOWN", reason="invalid free-flight trial")
        if probe[0] > 0:
            lo, left = mid, probe
        else:
            hi, right = mid, probe
    t = (lo + hi) / 2
    hit = system.free(start, t, parts)
    if not (hit[1] < 0 and np.isfinite(hit).all()):
        return dict(status="UNKNOWN", reason="invalid root velocity")
    root = dict(time_s=t0 + t, offset_s=t, bracket_s=[t0 + lo, t0 + hi],
                offset_bracket_s=[lo, hi], width_s=hi - lo,
                bracket_q_rad=[float(left[0]), float(right[0])], residual_rad=float(hit[0]),
                linear_time_residual_s=float(abs(hit[0] / hit[1])))

    # Same configuration, instantaneous inelastic jump, no change in activation.
    pre = np.array([0., hit[1], hit[2]])
    post = np.array([0., 0., hit[2]])
    jump = system.invariants(post) - system.invariants(pre)
    rest = system.remainder(post[2], dt - t)
    result = dict(root=root, pre=state(pre), post=state(post),
                  jump_J_Nms=float(jump[0]), jump_delta_E_J=float(jump[1]), remainder=rest)
    if rest["end"] is None:
        return dict(status="INADEQUATE", reason="inadmissible required reaction", **result)

    # Endpoint change minus independently integrated non-contact terms.
    end = np.array([0., 0., rest["end"]["activation"]])
    outside = hit[3:] + [rest["external_integral_Nms"], 0.]
    support = np.array([rest["reaction_integral_Nms"], 0.])
    delta = system.invariants(end) - system.invariants(start)
    no_jump = delta - outside - support
    return dict(status=OK, **result, total_contact=amounts(jump + support),
                balance_residual=amounts(no_jump - jump), omit_jump_residual=amounts(no_jump))


def run_case(m, data, verify):
    dt = data["dt_us"] / 1e6
    i = data["return_index"] - 1
    rows = np.array(data["rows"])
    if verify:
        # Generate only a prefix to the cited return row. No analyse(), tests(),
        # terminal regression, or instrumentation of the producer.
        trace = m.simulate(dt=dt, T=(i + 1) * dt)
        if not np.array_equal(trace[i-1:i+2, :5], rows):
            raise ValueError(f"seed mismatch at dt={dt} s")
    t0, q, v, a, u = rows[1]
    if not (np.array_equal(rows[:, 0], np.arange(i-1, i+2) * dt)
            and rows[0, 1] > 0 and q > 0 and v < 0 and np.all(rows[2, 1:3] == 0)
            and np.all(rows[:, 4] == u)):
        raise ValueError("expected positive-to-floor bracket and identical adjacent ZOH commands")
    s = np.array([q, v, a])
    system = Heel(m, u)
    anchor = dict(dt_us=data["dt_us"], index=i, t_s=t0, u=u, state=state(s))
    windows = []
    # Shift the grid itself by half a period. Choose the adjacent translated
    # interval containing the event. Keep dt and the three verified u values.
    for fraction in (0., -.5 if system.free(s, dt/2)[0] <= 0 else .5):
        shift = fraction * dt
        left = system.free(s, shift)[:3] if shift else s
        back_error = system.free(left, -shift)[:3] - s
        start = float(t0 + shift)
        localized = localize(system, left, start, dt)
        baseline = system.projection(left, dt)
        if not shift and not np.array_equal(list(baseline["after"].values()), rows[2, 1:4]):
            raise ValueError("original single-step endpoint disagrees with trace")
        windows.append(dict(shift_dt=fraction, grid_s=[start, start + dt], start=state(left),
                            anchor_roundtrip_error=state(back_error),
                            projection_step=baseline, localized=localized))
    return dict(anchor=anchor, windows=windows)


def report(verify=False, dt_us=None):
    module = load_pinned()
    cases = [run_case(module, data, verify) for data in seeds()
             if dt_us is None or data["dt_us"] == dt_us]
    if not cases:
        raise ValueError("unsupported dt")
    return dict(synthetic_only=True, schema="heel_landing/1", producer=REVISION,
                directory="experiments/physics", git_blobs=BLOBS, seed_sha256=SEED_SHA256,
                free_RK4_substeps=PARTS, numerical_root_width_limit_s=ROOT_WIDTH_S,
                prefixes_replayed=verify, input="u held at source row i across each window",
                sign="positive q raises heel, positive generalized impulse increases p=I(q)*v",
                units="Nms denotes N m s about q, not a linear heel impulse",
                cases=cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--verify-trace", action="store_true", help="replay sampled prefixes to verify seeds")
    parser.add_argument("--dt-us", type=int, choices=(1000, 500, 250, 125), help="one step size (default all)")
    args = parser.parse_args()
    try:
        result = report(args.verify_trace, args.dt_us)
        print(json.dumps(result, allow_nan=False, indent=2))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    return 0 if all(w["localized"]["status"] == OK for c in result["cases"] for w in c["windows"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
