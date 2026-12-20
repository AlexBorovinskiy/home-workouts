"""Fingerprint the public par input columns. No archive, replay, geometry or FK input."""

import hashlib
import json
import math
from pathlib import Path
import struct
import sys


GENERATOR = "52660aa992b9c9d488b968d9b26e6b4e219cdadf"
DELIVERY = "6cce7c4bc7c740054083758b78b2b685918fd142"
B_REPLAY = "69deacda28a168d7d07e015e8d9882bb394ceaee33ac492a90e56aadc2840cae"
CLOCK = "3bcaf59fc7f451f3f619cc6b0ae63206cbe5a7e70a118cc2fa94815bbc6b6fa9"
SOURCES = "6f190670abebb3924b45c50bcdf80c65ddd3209066cdfa3336ca18351cf028aa"
BINDING = "897820ba198dac3e96e984b623cc9ff719bbdbe1b5c2e9329745bb4f10acc4e9"
PRODUCER = "experiments/ankle-recalibration/analysis/shoulder_coupled.py"
PRODUCER_BLOB = "e8690a9a837400cd2a8ccc78034844ccbd6e1e18"
# The binding and source rows alone are also present on older packaging branches.
# Pin the reviewed route as bytes. Never import or execute the supplied code.
ROUTE = {
    "bs3soft/par_base.py": "a028a237c642a19f777e7a51729c940e5618dee4",
    "bs3soft/build.py": "57a7fc1d1da3f1d39c068ff41d776dc4264cee30",
    "c07s/build.py": "57a85e6f76ebe2c05604f8e9fc08a3c0182d13a8",
    "c07/build.py": "9a1cdedae75e81605f4aa693a321f2a4ea0748ad",
    "shoulder/par_preflight.py": "7689dc52ce9347356d2d7cc1a512c6acf6ca7f15",
    "shoulder/phase_inputs.py": "d530032726951d29bc669e0f68328a1faab5acea",
    "shoulder/integrate.py": "fc15fcccc63257aaf2b82cb14f935a4ac4388fcd",
    "shoulder/par_coupled.py": "bd8a9e831eb1d6906f2c3d99bc3f09b270290fd5",
    "shoulder/par_seek_camera.py": "5e78c0a396a70d41048c2b9dd8911dad2bdcd867",
    "shoulder/par_seek_batch.py": "f6ed429afda0350969e56f7e3bbe11e730251965",
}
MAX_BYTES = 2_943_105  # exact size of the largest allowed input, the lower table


class Blocked(Exception):
    """Only fixed, non-sensitive reasons may be emitted."""


def need(condition, reason):
    if not condition:
        raise Blocked(reason)


def pinned(path, digest, role):
    need(path.is_file() and not path.is_symlink(), role + "-file")
    with path.open("rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    need(len(data) <= MAX_BYTES, role + "-size")
    if len(digest) == 40:
        actual = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
    else:
        actual = hashlib.sha256(data).hexdigest()
    need(actual == digest, role + "-identity")
    return data


def check_clock(legs, arms, rows):
    need(len(legs) == len(arms) == len(rows) == 571, "track-count")
    clock = []
    for i, (leg, arm, lp) in enumerate(zip(legs, arms, rows, strict=True)):
        t, phase, depth = leg["t"], leg["direction"], leg["pelvis_drop_mm"]
        end = leg.get("hold_until")
        for row in (arm, lp):
            need((t, phase, depth, end) ==
                 (row["t"], row["direction"], row["drop_mm"], row.get("hold_until")),
                 "track-clock")
        need(phase == ("descent" if i <= 285 else "ascent"), "phase")
        if i:
            need(t > clock[-1]["t"], "time-order")
            previous = clock[-1]["pelvisDropMm"]
            need(depth > previous if i <= 285 else depth < previous, "depth-order")
        else:
            need(t == depth == 0, "start")
        need(end == (2.5 if i == 285 else None), "hold")
        key = dict(t=t, phase=phase, pelvisDropMm=depth)
        if end is not None:
            key["holdUntil"] = end
        clock.append(key)
    need(clock[285]["t"] == 2 and clock[286]["t"] > 2.5 and clock[-1]["t"] == 4.5,
         "hold-or-return")
    for i in range(285):
        need(clock[i]["t"] + clock[-1-i]["t"] == 4.5, "return-time")
        for track in (legs, arms, rows):
            a, b = track[i], track[-1-i]
            need(dict(a, t=b["t"], direction=b["direction"]) == b, "return-row")
    # The producer's integrate.encode order is significant. No sorting or resampling.
    raw = json.dumps(clock, separators=(",", ":"), allow_nan=False).encode()
    digest = hashlib.sha256(raw).hexdigest()
    need(digest == CLOCK, "clock-identity")
    return dict(sha256=digest, keys=len(clock), holdKey=285, holdStartS=clock[285]["t"],
                holdUntilS=clock[285]["holdUntil"], firstAscentS=clock[286]["t"],
                returnS=clock[-1]["t"])


def world_digest(legs, name):
    h = hashlib.sha256()
    for leg in legs:
        values = leg["bones_right"][name]
        need(len(values) == 16 and all(type(x) in (float, int) and math.isfinite(x)
                                      for x in values), "matrix-shape")
        need(values[3::4] == [0, 0, 0, 1], "matrix-convention")
        h.update(struct.pack("<16d", *values))
    return h.hexdigest()


def inspect(producer, delivery):
    manifest = json.loads(pinned(delivery / "shoulder/par_sources.json", SOURCES, "manifest"))
    binding = json.loads(pinned(delivery / "shoulder/par_binding.json", BINDING, "binding"))
    need(binding["sourcesSha256"] == SOURCES and binding["generator"] == GENERATOR,
         "generator-binding")
    pinned(producer / PRODUCER, PRODUCER_BLOB, "generator")
    for path, oid in ROUTE.items():
        pinned(delivery / path, oid, path)
    inputs = {}
    for role in ("lower", "ramp", "lp"):
        spec = manifest[role]
        raw = pinned(producer / spec["path"], spec["blob"], role)
        inputs[role] = json.loads(raw)
    lower, ramp, lp = (inputs[k] for k in ("lower", "ramp", "lp"))
    need(lower["schema"]["name"] == "claude-squat-frames/1"
         and lower["schema"]["timing_mode"] == "path", "lower-format")
    legs = lower["frames"]
    arms = [r for r in ramp["rows"] if r["schedule"] == "arms_forward_ramp"]
    clock = check_clock(legs, arms, lp["rows"]["candidate"])
    return dict(scope="PUBLIC_PRODUCER_ONLY", generator=GENERATOR, delivery=DELIVERY,
                sourceSnapshot=manifest["sourceCommit"], clock=clock,
                bonesRightF64LESha256={k: world_digest(legs, k) for k in ("femur", "tibia")},
                replay=dict(status="NOT_RUN", requiredSha256=B_REPLAY, residuals=None,
                            reason="exact B and confirmed parent/neutral binding required"))


def main(argv):
    if len(argv) != 2:
        print("usage: check.py PRODUCER_SOURCE_ROOT DELIVERY_SOURCE_ROOT", file=sys.stderr)
        return 2
    try:
        report = inspect(*map(Path, argv))
    except (Blocked, OSError, ValueError, TypeError, KeyError, IndexError, OverflowError) as exc:
        reason = str(exc) if isinstance(exc, Blocked) else "missing-or-invalid-source"
        print(json.dumps(dict(status="BLOCKED", reason=reason)))
        return 2
    print(json.dumps(report, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
