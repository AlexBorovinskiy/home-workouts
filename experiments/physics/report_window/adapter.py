"""Synthetic ROADMAP-02 runs. Report until the first q < -5 deg sample.
This one-sided reporting boundary applies only to this regression fixture.
"""

import argparse
import hashlib
import json
from pathlib import Path
import types

import numpy as np


REVISION = "9ce82ed721fb529277b62e4a3eed65fe7a61b064"
BLOB = "c5ff3ab7e7c71cffaa72f3fb2516aa4978655baa"
SOURCE = Path(__file__).resolve().parents[1] / "ankle_sandbox.py"
STEPS_MS = (2, 1, 0.5)
SPEEDS_DPS = (-5, -10)
MARKER_SPEEDS_DPS = (-7, -7.5, -8, -10)
FIXTURE_DOMAIN = {"lower_deg": -5.0, "upper_deg": None}
HORIZON_S, WINDOW_S = 10, 2
REF_DEG, KP, KD = 3.0, 4, 1
ANGLE_TOL_DEG, SPEED_TOL_DPS = 0.01, 0.01
COLUMNS = ["t_s", "q_rad", "qdot_rad_s", "activation"]


def load_model():
    # Execute exactly the checked bytes. Never use a cached module or its main().
    source = SOURCE.read_bytes()
    blob = hashlib.sha1(b"blob %d\0" % len(source) + source).hexdigest()
    if blob != BLOB:
        raise ValueError(f"ankle_sandbox.py blob {blob}, expected {BLOB}")
    model = types.ModuleType("ankle_sandbox")
    model.__file__ = str(SOURCE)
    exec(compile(source, str(SOURCE), "exec"), model.__dict__)
    return model


def reconstruct_excitation(rows, a_ref):
    """Reproduce simulate_fb's control at t[i], before the four RK stages."""
    if not np.isfinite(a_ref):
        raise ValueError("expected finite a_ref from simulate_fb")
    q, speed = rows[:, 1], rows[:, 2]
    return np.clip(a_ref + KP * (q - np.radians(REF_DEG)) + KD * speed, 0, 1)


def sample_markers(rows, a_ref):
    """Observe the included rows only. No interpolation or cutoff decisions."""
    t, q, speed, activation = rows.T
    u = reconstruct_excitation(rows, a_ref)

    def first(mask, *, after=-1, control=False):
        positions = np.flatnonzero(mask[after + 1:])
        if not positions.size:
            return None
        i = after + 1 + int(positions[0])
        marker = dict(index=i, previous_s=float(t[i - 1]) if i else None, observed_s=float(t[i]))
        if control:
            marker.update(u_reconstructed=float(u[i]), qdot_rad_s=float(speed[i]),
                          activation=float(activation[i]))
        return marker

    zero = first((u == 0) & (speed < 0), control=True)
    resumed = first(u > 0, after=zero["index"], control=True) if zero else None
    return dict(EXCITATION_SATURATED_ZERO=zero, EXCITATION_RESUMED_POSITIVE=resumed,
                CROSSED_VERTICAL=first(q < 0))


def present(trace, *, dt_ms, lower_deg, upper_deg, prefix=False, a_ref=None):
    """Filter one full fixed-clock trace. Specify inclusive bounds in signed q.

    A stop excludes its own row and all later rows. Supplying simulate_fb's
    a_ref adds informational markers after the stop and status are determined.
    """
    if isinstance(dt_ms, bool) or dt_ms not in STEPS_MS:
        raise ValueError("unexpected fixture step")
    dt = dt_ms / 1000
    count = round(HORIZON_S / dt) + 1
    if trace.shape != (count, len(COLUMNS)) or trace.dtype != np.float64:
        raise ValueError("expected full float64 [t, q, qdot, a] trace")
    bounds = [x for x in (lower_deg, upper_deg) if x is not None]
    if not bounds or any(isinstance(x, bool) or not isinstance(x, (float, int))
                         or not np.isfinite(x) for x in bounds):
        raise ValueError("specify at least one finite synthetic reporting bound")
    if len(bounds) == 2 and lower_deg >= upper_deg:
        raise ValueError("require lower_deg < upper_deg")

    t, q, speed, _ = trace.T
    finite = np.isfinite(trace).all(axis=1)
    on_clock = t == np.arange(count) * dt
    outside = np.zeros(count, dtype=bool)
    if lower_deg is not None:
        outside |= q < np.radians(lower_deg)
    if upper_deg is not None:
        outside |= q > np.radians(upper_deg)

    stops = np.flatnonzero(~finite | ~on_clock | outside)
    stop = int(stops[0]) if stops.size else count
    event = terminal = None
    if stop < count:
        event = dict(index=stop, last_in_domain_s=float(t[stop - 1]) if stop else None,
                     observed_s=float(t[stop]) if on_clock[stop] else None)
        if not finite[stop]:
            status = "NONFINITE_SAMPLE"
            event["invalid_columns"] = [k for k, v in zip(COLUMNS, trace[stop]) if not np.isfinite(v)]
        elif not on_clock[stop]:
            status = "INVALID_CLOCK"
        else:
            status = "OUT_OF_REPORTING_DOMAIN"
            low = lower_deg is not None and q[stop] < np.radians(lower_deg)
            event.update(side="lower" if low else "upper",
                         bound_deg=lower_deg if low else upper_deg,
                         observed_q_sign=int(np.sign(q[stop])))
    else:
        # Same inclusive terminal window and strict checks as hold_test().
        last = t >= HORIZON_S - WINDOW_S
        err = float(np.degrees(np.abs(q[last] - np.radians(REF_DEG)).max()))
        rate = float(np.degrees(np.abs(speed[last]).max()))
        terminal = dict(max_error_deg=err, max_speed_deg_s=rate)
        recovered = err < ANGLE_TOL_DEG and rate < SPEED_TOL_DPS
        status = "RECOVERED" if recovered else "NOT_RECOVERED_BY_HORIZON"

    result = dict(status=status, computed_rows=count, included_rows=stop,
                  event=event, terminal=terminal)
    if a_ref is not None:
        result["markers"] = sample_markers(trace[:stop], a_ref)
    if prefix:
        result["prefix"] = trace[:stop].tolist()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    regression = commands.add_parser("regression", help="all six original cases, aggregates only")
    regression.set_defaults(dt_ms=None, v0_deg_s=None, prefix=False)
    case = commands.add_parser("case", help="one fixed synthetic case", description=__doc__)
    case.add_argument("--dt-ms", type=float, choices=STEPS_MS, required=True)
    case.add_argument("--v0-deg-s", type=int, choices=SPEEDS_DPS, required=True)
    markers = commands.add_parser("markers", help="12 annotated runs or one signed case",
                                  description="Informational markers only. Set both options for one case.")
    markers.add_argument("--dt-ms", type=float, choices=STEPS_MS)
    markers.add_argument("--v0-deg-s", type=float, choices=MARKER_SPEEDS_DPS)
    for command in (case, markers):
        command.add_argument("--prefix", action="store_true", help="include in-domain rows for one case")
    args = parser.parse_args()
    annotated = args.command == "markers"
    if (args.dt_ms is None) != (args.v0_deg_s is None):
        parser.error("supply --dt-ms and --v0-deg-s together")
    if args.dt_ms is None:
        if args.prefix:
            parser.error("--prefix requires one case")
        speeds = MARKER_SPEEDS_DPS if annotated else SPEEDS_DPS
        cases = [(dt, v) for dt in STEPS_MS for v in speeds]
    else:
        cases = [(args.dt_ms, args.v0_deg_s)]
    report = dict(
        fixture="ROADMAP-02 synthetic velocity regression only",
        source=dict(revision=REVISION, blob=BLOB, function="ankle_sandbox.simulate_fb(SYN, ...)"),
        integration="Full trace computed internally before reporting",
        q="signed from vertical, positive forward, unwrapped",
        inclusive_reporting_bounds=FIXTURE_DOMAIN,
        prefix_columns=COLUMNS,
        settings=dict(q0_deg=REF_DEG, qref_deg=REF_DEG, Kp=KP, Kd=KD, horizon_s=HORIZON_S,
                      terminal_window_s=WINDOW_S, max_error_deg_lt=ANGLE_TOL_DEG,
                      max_speed_deg_s_lt=SPEED_TOL_DPS),
        runs=[],
    )
    if annotated:
        report["marker_semantics"] = dict(
            informational_only=True, scope="included rows only", index_base=0,
            u="reconstructed from simulate_fb states: clip(a_ref + Kp*(q-qref) + Kd*qdot, 0, 1)",
            timing="ZOH: state at t[i] before update, u[i] held for all four RK stages starting at t[i]",
        )
    try:
        model = load_model()
        ref = np.radians(REF_DEG)
        for dt, v in cases:
            raw, a_ref = model.simulate_fb(model.SYN, ref, np.radians(v), ref, KP, KD, HORIZON_S, dt / 1000)
            result = present(raw, dt_ms=dt, **FIXTURE_DOMAIN, prefix=args.prefix,
                             a_ref=a_ref if annotated else None)
            report["runs"].append(dict(dt_ms=dt, v0_deg_s=v, a_ref=float(a_ref), **result))
        print(json.dumps(report, allow_nan=False, indent=None if args.prefix else 2))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
