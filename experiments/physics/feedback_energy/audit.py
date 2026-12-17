"""Mechanical work balance on the pinned synthetic feedback CLI prefixes (CSV)."""

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import runpy
import subprocess
import sys

import numpy as np


PHYSICS = Path(__file__).resolve().parents[1]
MODEL = PHYSICS / "ankle_sandbox.py"
ADAPTER = PHYSICS / "report_window" / "adapter.py"
MODEL_REV = "9ce82ed721fb529277b62e4a3eed65fe7a61b064"
MODEL_BLOB = "c5ff3ab7e7c71cffaa72f3fb2516aa4978655baa"
ADAPTER_BLOB = "8a8f30519f66ac8cd9624bd6e5ffbf8ad8ac9ce3"
SPEEDS = (-5, -7, -7.5, -8, -10)
# Each stride advances by 2 ms. Integration always uses the native step.
CLOCKS = ((2, 1), (1, 2), (0.5, 4))


def parameters():
    for path, expected in ((MODEL, MODEL_BLOB), (ADAPTER, ADAPTER_BLOB)):
        raw = path.read_bytes()
        blob = hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest()
        if blob != expected:
            raise ValueError(f"{path.name} blob {blob}, expected {expected}")
    return runpy.run_path(str(MODEL))["SYN"]


def cli_prefix(v, ms):
    command = "case" if v == -5 else "markers"
    args = [sys.executable, "-B", str(ADAPTER), command, "--prefix",
            "--v0-deg-s", f"{v:g}", "--dt-ms", str(ms)]
    doc = json.loads(subprocess.check_output(args))
    run, = doc["runs"]
    if (doc["source"]["blob"] != MODEL_BLOB or doc["source"]["revision"] != MODEL_REV
            or doc["prefix_columns"] != ["t_s", "q_rad", "qdot_rad_s", "activation"]
            or (run["v0_deg_s"], run["dt_ms"]) != (v, ms)):
        raise ValueError("unexpected source, units or case")
    rows = np.asarray(run["prefix"], dtype=np.float64)
    n = run["included_rows"]
    if (n < 2 or rows.shape != (n, 4) or not np.isfinite(rows).all()
            or not np.array_equal(rows[:, 0], np.arange(n) * (ms / 1000))):
        raise ValueError("incomplete, nonfinite or off-clock prefix")
    if run["event"] is None:
        if n != run["computed_rows"] or rows[-1, 0] != doc["settings"]["horizon_s"]:
            raise ValueError("incomplete full run")
    elif (run["status"] != "OUT_OF_REPORTING_DOMAIN" or run["event"]["index"] != n
          or run["event"]["last_in_domain_s"] != rows[-1, 0]):
        raise ValueError("unexpected stop or prefix endpoint")
    return run["status"], rows


def split_force(p, q, w, activation):
    """Independent algebra for the pinned curves, without RHS or RK stages."""
    strain = p["r"] * q / p["l_opt0"]
    z = np.clip(p["r"] * w / p["v_max"], -1., 1.)
    # Equivalent rational forms for shortening / lengthening in this blob.
    fv = np.where(z <= 0, 1 + z, 1 + 10.25*z) / np.where(z <= 0, 1 - 4*z, 1 + 5.25*z)
    active = activation * np.exp(-(strain / p["fl_width"])**2) * fv
    passive = np.expm1(p["pe_k"] * np.maximum(strain, 0.) / p["pe_strain0"]) / np.expm1(p["pe_k"])
    return p["Fmax"] * active, p["Fmax"] * passive


def ledger(t, q, w, active, passive, *, inertia, mgL, r, c):
    """Cumulative SI work on the body, positive loss D, gravity in U only."""
    def integral(power):
        increments = np.diff(t) * (power[:-1] + power[1:]) * 0.5
        return np.r_[0., np.cumsum(increments)]

    kinetic = 0.5 * inertia * w**2
    gravity = mgL * np.cos(q)
    # Stable difference of cosines when the hold returns near its starting angle.
    dU = -2 * mgL * np.sin((q + q[0]) * 0.5) * np.sin((q - q[0]) * 0.5)
    wa = integral(-r * active * w)
    wp = integral(-r * passive * w)
    loss = integral(c * w**2)
    residual = (kinetic - kinetic[0]) + dU - (wa + wp) + loss
    if not np.isfinite(residual).all():
        raise ValueError("nonfinite work balance")
    return kinetic, gravity, dU, wa, wp, loss, residual


def comparison(p, v):
    runs = [cli_prefix(v, ms) for ms, _ in CLOCKS]
    last_tick = min((len(rows) - 1) // stride for (_, rows), (_, stride) in zip(runs, CLOCKS))
    if not last_tick:
        raise ValueError("no common interval")
    previous = None
    for (status, rows), (ms, stride) in zip(runs, CLOCKS):
        t, q, w, a = rows.T
        k = last_tick * stride
        active, passive = split_force(p, q, w, a)
        K, U, dU, wa, wp, loss, R = ledger(
            t, q, w, active, passive, inertia=p["m"] * p["L"]**2 + p["I_c"],
            mgL=p["m"] * p["g"] * p["L"], r=p["r"], c=p["c"])
        # Compare at the same instants, including the shared endpoint.
        peak = float(np.abs(R[:k + 1:stride]).max())
        ratio = previous / peak if previous and peak else None
        previous = peak
        yield dict(v0_deg_s=v, dt_ms=ms, status=status,
                   prefix_rows=len(t), prefix_end_s=t[-1], prefix_R_J=R[-1],
                   prefix_peak_J=np.abs(R).max(), common_end_s=t[k],
                   K0_J=K[0], K_J=K[k], dK_J=K[k]-K[0], Ug0_J=U[0], Ug_J=U[k], dUg_J=dU[k],
                   W_active_J=wa[k], W_passive_J=wp[k], W_MTU_J=wa[k]+wp[k], D_J=loss[k],
                   R_J=R[k], common_peak_J=peak, peak_ratio=ratio,
                   p_observed=math.log2(ratio) if ratio else None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--v0-deg-s", type=float, choices=SPEEDS, help="one existing velocity, all clocks")
    args = parser.parse_args()
    try:
        p = parameters()
        speeds = SPEEDS if args.v0_deg_s is None else (args.v0_deg_s,)
        rows = [row for v in speeds for row in comparison(p, v)]
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(rows[0].keys())
    for row in rows:
        writer.writerow(format(x, ".15g") if isinstance(x, (float, np.floating)) else x
                        for x in row.values())


if __name__ == "__main__":
    main()
