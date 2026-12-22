"""Private, local two-line profile for the offline viewer. No seek2 or replay input."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent
BASE = "bc1de484daf7e1b9b53d05a3b77394178df01e7d"
PINS = {
    "sacrum_input.py": "17b8ee31b68439a25f654280579a99e056d70f711b8f01ceeeaba742adfd2f52",
    "../engine-01-a-c05-witness/donor.py": "bb6d8d741a0194527d4bf2360a8891fd4deb8e2cedb72b62738b33a7d642fff2",
    "../engine-01-a-c05-witness/witness.py": "5919d3f6c8d4e13b12f08f89bbf780e0b15ef0b285a0043d078aa852cbb0ae1d",
    "../engine-01-a-buffer-binding/binding.py": "e616fd382aba9006b6c28f8449faa26b0bfa9fd25dc6019f03cdef016adddc85",
}
INPUT = "0add097311d036e8d9aec86ab71b3751bf322d04b35146beb6d51bae1a41abef"
PROFILE = {
    "seek2": "ae36661f5f94fc11c7a230f39c9a29539089a5323a8b2a5ce77fdb81ac551326",
    "c05": "4aad2087e53aa67a40ce1ab7941650fd534f5587397b7de21219bf94b66a4dd6",
}


def public_r5(m):
    """Public c05 check only. donor.check_transport uses the right hip at r5 times."""
    w = m["w"]
    e = w.evidence()
    fields = m["source_fields"]()  # c05 report only, never replay-data.js
    w.need(w.sha(fields) == INPUT, "source")
    f = json.loads(fields)
    lower = json.loads(w.source(e, None, "r5LowerBlob"))["frames"]
    profile = json.loads(w.source(e, None, "r5PitchBlob"))["rows"]["candidate"]
    w.need(len(lower) == len(profile) == 337, "r5-length")
    # c5c5f33:119 and d26eef6:97-110. The timing/hold belongs to lower.
    # The same rigid transform driver uses the r5 right centre as its pivot
    # (no bilateral par midpoint), and zero pitch correction at zero drop.
    f.update(r5MidM=f["r5RightM"], r5PitchDeg=0, clock=[], drive=[])
    for row, angle in zip(lower, profile, strict=True):
        t, phase, drop = row["t"], row["direction"], row["pelvis_drop_mm"]
        w.need((t, phase, drop) == (angle["t"], angle["direction"], angle["drop_mm"]) and
               phase in ("descent", "ascent"), "r5-sync")
        key = dict(t=t, phase="descent" if phase == "descent" else "return", pelvisDropMm=drop)
        if "hold_until" in row:
            key["holdUntil"] = row["hold_until"]
        f["clock"].append(key)
        f["drive"].append(dict(midM=row["pelvis"]["hip_centre_right"],
                               pitchDeg=angle["pelvis_pitch_deg"] if drop else 0))
    return w.canonical(f), dict(r5=e["r5LowerBlob"], candidate=e["r5PitchBlob"], c05=e["c05ShellBlob"])


def prepare(subset=None, folder=None, driver=HERE):
    driver = driver.resolve(strict=True)
    for path, expected in PINS.items():
        if hashlib.sha256((driver / path).read_bytes()).hexdigest() != expected:
            raise ValueError("version")
    m = runpy.run_path(str(driver / "sacrum_input.py"))
    w = m["w"]
    if subset is not None:
        w.need(folder is not None, "source-dir")
        fields, meta = m["subset_fields"](subset, folder)
        w.need(w.sha(fields) == INPUT, "source")
        kind, scope, provenance = "seek2", "verified-subset", json.loads(meta)
    else:
        w.need(folder is None, "mode")
        fields, provenance = public_r5(m)
        kind, scope = "c05", "public-c05"
    header = dict(schema="engine-01/sacrum-profile/1", kind=kind, scope=scope,
                  driver=BASE, inputSha=w.sha(fields), provenance=provenance)
    data = w.canonical(header, True) + b"\n" + fields
    w.need(w.sha(data) == PROFILE[kind], "profile-identity")
    return data, header


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--sacrum-subset", type=Path)
    mode.add_argument("--public-c05", action="store_true")
    parser.add_argument("--source-dir", type=Path)
    parser.add_argument("--driver-dir", type=Path, default=HERE,
                        help="trusted local bc1de484 directory containing sacrum_input.py")
    parser.add_argument("--out", type=Path, required=True, help="new private .profile file")
    opts = parser.parse_args()
    try:
        data, info = prepare(opts.sacrum_subset, opts.source_dir, opts.driver_dir)
        if opts.out.suffix != ".profile":
            raise ValueError("extension")
        flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0)
        with os.fdopen(os.open(opts.out, flags, 0o600), "wb") as f:
            f.write(data)
        print(json.dumps(dict(scope=info["scope"], inputSha=info["inputSha"],
                              profileSha=hashlib.sha256(data).hexdigest(), bytes=len(data))))
    except Exception:
        sys.exit("Profile not created. Check source versions, mode and a fresh .profile output path.")
