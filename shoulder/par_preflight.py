"""Read-only MOTION-01 input gate. See PAR_PREFLIGHT.md for the two receipts."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import zipfile

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import integrate as ig
from integrate import need, phase, sha, src
from bs3soft import build as soft
from c07s import lp_input_guard as guard
from c07s import lp2_preflight as pf

PROFILE = "B-s3soft-par + LP2 diagnostic"
CONTROL_ZIP = "193f11c42f051b9ac4114ef0a7ebbb170b81f9ed72f41d4318090a1c33e4c29e"
CONTROL_JSON = "2c910acd014e50703594420f26a1af337ac88951ba150126e1ef57f42a02c89c"
CONTROL_GEN = "f0ae20c8ab99ae53149dda5c27a99c9d00652f10"
# Also catch unchanged selected rows inside a renamed or rewrapped export.
SOFT_ROWS = {
    "lower": "2ac71ffb2ea5269634651fc0cae9e9b3c013807ca29cacd846036ade717af925",
    "ramp": "4c42a2178e918e9ae1eb20458afcdf303e6d1440291682335206db8b950cc5f7",
    "lp": "53117f9999160976e29a3059e6e36932f803cd8ba2c49a194e80ac20544fc89c",
    "coupled": "ed20ba7c9d1971ce9755216a65ed71b10403fba73bc49836691120df2088db8a",
}


def profile(rows, role, control):
    data = json.dumps(rows, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    need((sha(data) == SOFT_ROWS[role]) == control, role + "-row-profile")


def pinned(path, digest, role):
    data = Path(path).read_bytes()
    need(sha(data) == digest, role + "-sha256")
    return data


def commit(oid):
    need(re.fullmatch("[0-9a-f]{40}", oid), "commit-pin")
    kind = subprocess.check_output(["git", "--no-replace-objects", "cat-file", "-t", oid],
                                   cwd=pf.ROOT, stderr=subprocess.DEVNULL)
    need(kind == b"commit\n", "not-a-commit")


def channels(a, b, c):
    bones = {"tibia", "fibula", "talus", "calcaneus", "forefoot", "femur", "patella"}
    for side in ("left", "right"):
        table = a["bones_"+side]
        need(table.keys() == bones and all(pf.vector(v, 16) for v in table.values())
             and pf.vector(a["pelvis"]["hip_centre_"+side], 3), "lower-shape")
    need(all(phase.number(a["joints"][k]) for k in ("knee_flex_deg", "patellar_flexion_deg"))
         and phase.number(b["shoulder_flexion_deg"]) and phase.number(b["trunk_pitch_deg"])
         and all(pf.vector(b[k], 3) for k in ("shoulder", "hand")), "joint-or-ramp-shape")
    levels = c["lumbar_levels_deg"]
    need(levels.keys() == set(pf.LEVELS) and pf.vector(list(levels.values()), 5)
         and all(pf.vector(c[k], 2) for k in pf.POINTS)
         and all(phase.number(c[k]) for k in (*pf.ANGLES[:3], "theta_target_deg")), "lp-shape")
    need(b["trunk_pitch_deg"] == c["theta_target_deg"], "ramp-lp-target")


def inputs(m, control):
    need(set(m) == {"schema", "sourceCommit", "keys", *soft.ROLES}
         and m["schema"] == "motion01.par-sources/1" and type(m["keys"]) is int
         and m["keys"] >= 3, "source-manifest")
    commit(m["sourceCommit"])
    meta = dict(schema="bs3soft.lp2-inputs/1", variant=soft.PROFILE if control else PROFILE,
                contract=pf.BASE, schedule="arms_forward_ramp", lp_rows="candidate")
    raw, names = [], []
    baseline = (pf.ROOT/"c07s/manifest.json").read_bytes()
    need(hashlib.sha1(b"blob %d\0" % len(baseline) + baseline).hexdigest() == guard.MANIFEST,
         "legacy-manifest")
    old = {*ig.INPUTS.values(), pf.LP2, *src.parse(baseline)["blobs"].values()}
    for role, prefix in zip(soft.ROLES, soft.NAMES, strict=True):
        spec = meta[role] = m[role]
        path, oid = spec["path"], spec["blob"]
        need(set(spec) == {"commit", "path", "blob"} and re.fullmatch("[0-9a-f]{40}", oid)
             and re.fullmatch(re.escape(pf.PREFIX + prefix) + r"_[A-Za-z0-9_.-]+\.json", path),
             role + "-pin")
        need(control or oid not in old, "legacy-" + role)
        commit(spec["commit"])
        try:
            data = pf.blob(spec["commit"], path, oid)
            if spec["commit"] != m["sourceCommit"]:
                pf.blob(m["sourceCommit"], path, oid)
        except (ValueError, subprocess.CalledProcessError):
            raise src.Unknown(role + "-blob-or-snapshot") from None
        raw.append(data)
        names.append("results/" + Path(path).name)

    # Reject duplicate JSON keys before passing the same immutable bytes to the guard.
    leg, arm, lp = map(src.parse, raw)
    need(leg["schema"]["name"] == "claude-squat-frames/1" and lp["schema"] == "claude-lumbopelvic/1"
         and arm["source"] == lp["source"]["frames"] == names[0]
         and lp["source"]["trunk"] == names[1], "source-links")
    c = lp["params"]["candidate"]
    need(phase.number(c["PEL_SHARE"]) and c["PEL_SHARE"] == 1 and c["R"] == .5, "lp2-profile")
    legs, arms, rows, geometry = guard.VerifiedInputs(json.dumps(meta), *raw).tables()
    need(pf.vector(geometry["lumbar_dir0"], 2) and phase.number(geometry["lumbar_len_m"]), "lp-geometry")
    tracks = (legs["frames"], arms, rows)
    need(all(isinstance(s, list) and len(s) == m["keys"] for s in tracks), "source-count")
    for role, track in zip(soft.ROLES, tracks, strict=True):
        profile(track, role, control)
    clock = []
    for a, b, c in zip(*tracks, strict=True):
        f = dict(t=a["t"], phase=a["direction"], pelvisDropMm=a["pelvis_drop_mm"])
        if a.get("hold_until") is not None:
            f["holdUntil"] = a["hold_until"]
        for x in (b, c):
            need(phase.number(x["t"]) and phase.number(x["drop_mm"]) and x["t"] == f["t"]
                 and x["direction"] == f["phase"] and x["drop_mm"] == f["pelvisDropMm"], "source-key")
            need(x.get("hold_until") == f.get("holdUntil"), "source-hold")
        channels(a, b, c)
        clock.append(f)
    sched = phase.schedule(clock)
    p = sched["bottom"]
    need(sched["hold2to2p5"] and sched["endS"] == 4.5 and 2*p+1 == len(clock), "hold-or-return")
    for i in range(p):
        need(clock[i]["t"] + clock[-1-i]["t"] == 4.5, "return-time")
        for track in tracks:
            a, b = track[i], track[-1-i]
            need(dict(a, t=b["t"], direction=b["direction"]) == b, "source-return")
    return meta, clock, tracks


def match_clock(frames, clock):
    need(isinstance(frames, list) and len(frames) == len(clock), "paired-count")
    for i, (f, key) in enumerate(zip(frames, clock, strict=True)):
        need(ig.timing(f) == key and all(phase.number(f[k]) for k in ("t", "pelvisDropMm", *ig.AXES)),
             "paired-key")
        if i < len(clock)//2:
            b = frames[-1-i]
            need(dict(f, t=b["t"], phase=b["phase"]) == b, "paired-return")


def check_coupled(m, clock, bind, doc):
    expected = {Path(m[k]["path"]).name: m[k]["blob"] for k in soft.ROLES}
    expected.update({"replay-data.js": bind["replaySha256"], "builder": bind["builder"]})
    need(set(doc) == {"schema", "kind", "sourceCommit", "inputs", "baseReplaySha256",
                      "assumptions", "balance", "frames"} and doc["schema"] == ig.SCHEMA
         and doc["kind"] == bind["kind"] and doc["kind"] in ("sensitivity", "coupled")
         and doc["sourceCommit"] == bind["generator"]
         and doc["baseReplaySha256"] == bind["replaySha256"] and doc["inputs"] == expected,
         "coupled-binding")
    need(isinstance(doc["assumptions"], list) and doc["assumptions"] and all(
        isinstance(v, str) and v.strip() for v in [*doc["assumptions"], doc["balance"]]), "assumptions")
    match_clock(doc["frames"], clock)
    for f in doc["frames"]:
        d = f["delta"]
        need(set(f) == {*ig.timing(f), *ig.AXES, "delta"} and set(d) == {*ig.ROOT, *ig.SIDES}
             and all(d[s].keys() == parts.keys() for s, parts in ig.SIDES.items())
             and all(pf.vector(d[path[0]] if len(path) == 1 else d[path[0]][path[1]], 16)
                     for path, _ in ig.GROUPS), "coupled-groups")


def check_replay(m, meta, clock, tracks, replay):
    need(replay["sourceCommit"] == m["sourceCommit"] and replay["inputProvenance"] == meta,
         "replay-source")
    match_clock(replay["frames"], clock)
    for leg, lp, f in zip(tracks[0], tracks[2], replay["frames"], strict=True):
        need(isinstance(f["matrices"], list) and len(f["matrices"]) == 160
             and all(pf.vector(v, 16) for v in f["matrices"]), "replay-matrices")
        for key, match in (("kneeFlexDeg", leg["joints"]["knee_flex_deg"]),
                           ("patellaFlexDeg", leg["joints"]["patellar_flexion_deg"]),
                           ("trunkDeg", lp["trunk_up_deg"]), ("lumbarFlexDeg", lp["lumbar_flex_deg"]),
                           ("pelvisPitchDeg", lp["pelvis_pitch_deg"])):
            need(phase.number(f[key]) and f[key] == match, "replay-channels")


def check(args):
    control = args.stage == "control"
    if control:
        with zipfile.ZipFile(io.BytesIO(pinned(args.archive, CONTROL_ZIP, "control"))) as z:
            raw = z.read("replay-data.js")
        need(sha(raw) == src.REPLAY, "control-replay")
        m = dict(schema="motion01.par-sources/1", sourceCommit=soft.UPPER, keys=ig.COUNT)
        for k, (rev, name, oid) in zip(soft.ROLES, soft.PINS, strict=True):
            m[k] = dict(commit=rev, path=pf.PREFIX+name, blob=oid)
        bind = dict(builder=src.BASE, generator=CONTROL_GEN, kind="sensitivity",
                    replaySha256=src.REPLAY, coupledSha256=CONTROL_JSON)
    else:
        m = src.parse(pinned(args.manifest, args.sha256, "manifest"))
    meta, clock, tracks = inputs(m, control)
    if args.stage == "bundle":
        bind = src.parse(pinned(args.binding, args.binding_sha256, "binding"))
        need(set(bind) == {"schema", "sourcesSha256", "builder", "generator", "kind",
                           "replaySha256", "coupledSha256"} and bind["schema"] == "motion01.par-bundle/1"
             and bind["sourcesSha256"] == args.sha256, "binding-source")
        need(bind["replaySha256"] != src.REPLAY and bind["coupledSha256"] != CONTROL_JSON
             and bind["builder"] != src.BASE and bind["generator"] != CONTROL_GEN, "legacy-bundle")
        raw = pinned(args.replay, bind["replaySha256"], "replay")
    if args.stage != "sources":
        commit(bind["builder"])
        commit(bind["generator"])
        coupled = src.parse(pinned(args.coupled, bind["coupledSha256"], "coupled"))
        profile(coupled["frames"], "coupled", control)
        check_coupled(m, clock, bind, coupled)
        check_replay(m, meta, clock, tracks, src.unpack(raw))
    status = {"sources": "SOURCES_ONLY", "bundle": "BUNDLE_INPUTS_VERIFIED", "control": "CONTROL_ONLY"}
    receipt = dict(status=status[args.stage], sourceCommit=m["sourceCommit"], keys=len(clock),
                   holdKey=len(clock)//2, firstAscentS=clock[len(clock)//2+1]["t"],
                   clockSha256=sha(ig.encode(clock)))
    if not control:
        receipt["sourcesSha256"] = args.sha256
    if args.stage == "bundle":
        receipt["bindingSha256"] = args.binding_sha256
    return receipt


def main():
    os.environ["GIT_NO_LAZY_FETCH"] = "1"
    cli = argparse.ArgumentParser(description=__doc__)
    cmd = cli.add_subparsers(dest="stage", required=True)
    for name, fields in (("sources", "manifest sha256"),
                         ("bundle", "manifest sha256 binding binding_sha256 replay coupled"),
                         ("control", "archive coupled")):
        parser = cmd.add_parser(name)
        for field in fields.split():
            parser.add_argument(field)
    try:
        print(json.dumps(check(cli.parse_args()), sort_keys=True))
    except (src.Unknown, OSError, ValueError, TypeError, KeyError, AttributeError, IndexError,
            OverflowError, RecursionError, subprocess.CalledProcessError, zipfile.BadZipFile) as exc:
        print(json.dumps(dict(status="BLOCKED", reason=str(exc) if isinstance(exc, src.Unknown)
                              else "missing-or-invalid-input")))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
