"""Report sampled heel events from Claude's pinned synthetic 1-DOF sandbox.

Run python3 -B experiments/physics/heel_events.py --case nominal
Test with python3 -B experiments/physics/test_heel_events.py -v
Requires Python 3.10+, NumPy and both pinned sibling files. Writes one strict JSON object.
Only simulate() is run. No author test suite or result files are generated.

reference_phases describes the target, even when the controller is disabled.
hold_observation reports elevation during HOLD. No steadiness criterion is assumed.
contact_events describes changes of the sampled unilateral boundary phi == 0.
sample_count covers the full array. samples contains only indexed phase and event
boundaries. Indices are zero-based. Events are bracketed by adjacent rows of simulate()
after any preceding step's projection. A floor sample does not prove loading,
a specific projection, an instantaneous impact speed, or lasting contact.
The separate analyse markers mirror heel_raise.py lines 90-94 (#7809560556).
"""

import argparse
import hashlib
import json
from pathlib import Path
import sys
from types import ModuleType

import numpy as np


REVISION = "12ec27b7360b40dcdafe122ac1cc4c8a41cab1a6"
BLOBS = {"heel_raise.py": "4aa1c7d8092ff57130bf862c9bf6041b25bea3c1",
         "ankle_sandbox.py": "c5ff3ab7e7c71cffaa72f3fb2516aa4978655baa"}
CASES = ("nominal", "zero", "weak")
UNITS = {"t": "s", "phi": "rad", "phid": "rad/s", "a": "1", "u": "1",
         "F": "N", "x": "1", "v": "1", "phi_ref": "rad"}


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


def observe(p, rows):
    """Extract evidence from the original nine columns, without interpolation."""
    if rows.ndim != 2 or rows.shape[1] != len(UNITS) or len(rows) < 2 or not np.isfinite(rows).all():
        raise ValueError("expected finite simulate() rows with nine columns")
    t, phi = rows[:, :2].T
    if t[1] <= 0 or not np.array_equal(t, np.arange(len(t)) * t[1]) or np.any(phi < 0):
        raise ValueError("invalid sample times or negative projected heel angle")
    t1 = p["t_rise"]
    t2 = t1 + p["t_hold"]
    t3 = t2 + p["t_lower"]
    if t[-1] < t3:
        raise ValueError("incomplete reference schedule")
    phases = []
    selected = {0, len(rows) - 1}
    for kind, start, stop in (("RISE", 0., t1), ("HOLD", t1, t2),
                              ("LOWER", t2, t3), ("ZERO_TARGET", t3, None)):
        i = int(np.searchsorted(t, start))
        j = len(t) if stop is None else int(np.searchsorted(t, stop))
        if i >= j:
            raise ValueError(f"no samples for {kind}")
        phases.append(dict(kind=kind, start_s=start, stop_s_exclusive=stop,
                           first_index=i, stop_index_exclusive=j))
        selected.update((i, j - 1))

    # The floor constraint and analyse()'s numerical "up" mask are distinct.
    up = phi > 0.
    changes = np.flatnonzero(up[1:] != up[:-1]) + 1
    events = []
    returns = []
    for k in changes.tolist():
        selected.update((k - 1, k))
        event = dict(kind="LIFTOFF" if up[k] else "RETURN_CONTACT",
                     indices=[k - 1, k], bracket_s=t[k-1:k+1].tolist(), exact_time_s=None)
        if not up[k]:
            returns.append(k)
            event.update(pre_impact_phid_rad_s=None, contact_impulse_Ns=None)
        events.append(event)

    hold = (t >= t1) & (t < t2)
    drift = np.flatnonzero((t > t1 + 0.2) & (t < t2))
    drift_bounds = drift[[0, -1]].tolist() if drift.size else None
    if drift_bounds:
        selected.update(drift_bounds)
    author_up = np.flatnonzero(phi > 1e-6)
    author_lift = None
    if author_up.size:
        k = int(author_up[0])
        selected.update((max(k - 1, 0), k))
        author_lift = dict(index=k, sample_time_s=float(t[k]),
                           bracket_s=t[k-1:k+1].tolist() if k else None)
    return dict(
        sample_count=len(t), dt_s=float(t[1] - t[0]), end_s=float(t[-1]),
        reference_phases=phases,
        hold_observation=dict(reference_phi_rad=p["phi_top"], sample_count=int(hold.sum()),
                              above_floor_count=int(up[hold].sum()),
                              above_floor_all_samples=bool(up[hold].all()),
                              phi_range_rad=[float(phi[hold].min()), float(phi[hold].max())],
                              steady_hold_confirmed=None),
        analyse=dict(liftoff_rule="first phi > 1e-6 rad", liftoff=author_lift,
                     hold_drift_window="t_rise + 0.2 s < t < t_rise + t_hold",
                     hold_drift_indices_inclusive=drift_bounds,
                     hold_drift_deg=float(np.degrees(np.ptp(phi[drift]))) if drift.size else None),
        contact_events=events,
        contact=dict(rule="sampled phi == 0", observation="geometric boundary only, loading unknown",
                     liftoff_observed=any(e["kind"] == "LIFTOFF" for e in events),
                     return_observed=bool(returns), final_sample_on_floor=not up[-1],
                     all_samples_on_floor_since_first_return=not up[returns[0]:].any() if returns else None),
        samples=[dict(index=i, **dict(zip(UNITS, rows[i].tolist(), strict=True))) for i in sorted(selected)])


def report(case):
    if case not in CASES:
        raise ValueError("unknown sandbox case")
    model = load_pinned()
    p = dict(model.SYN_HR)
    # Exactly the author's two negative controls, heel_raise.py lines 118-119.
    if case == "weak":
        p["Fmax"] = 1200.0
    options = dict(feedforward=False, fb=False) if case == "zero" else {}
    rows = model.simulate(p, **options)
    u = rows[:, 4]
    return dict(
        schema="heel_raise.events/1", synthetic_only=True, case=case,
        source=dict(repository="AlexBorovinskiy/home-workouts", revision=REVISION, directory="experiments/physics",
                    git_blobs=BLOBS, entry="heel_raise.simulate"),
        model=dict(profile="SYN_HR", Fmax_N=p["Fmax"], r_m=p["r"]),
        controller=dict(reference_used=case != "zero", options=options,
                        excitation_range=[float(u.min()), float(u.max())],
                        input="u[i] held across RK4 step i to i+1"),
        assumptions=["lumped legs", "massless foot", "vertical body and forefoot balance assumed",
                     "constant arm and rigid tendon", "inelastic unilateral heel constraint"],
        sample_units=UNITS, sample_selection="phase and drift edges, event brackets, zero-based indices",
        convention=dict(phi="positive heel rise about MTP", phid="positive rising",
                        motor="F is muscle tension, +r*F drives positive phi (N m)",
                        x="fibre length / l_opt0", v="clipped -r*phid/v_max, positive lengthening",
                        a="activation", u="excitation", phi_ref="reference angle"),
        **observe(p, rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--case", choices=CASES, required=True,
                        help="nominal uses SYN_HR, zero disables both controller terms, weak uses Fmax=1200 N")
    args = parser.parse_args()
    try:
        print(json.dumps(report(args.case), allow_nan=False, separators=(",", ":")))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
