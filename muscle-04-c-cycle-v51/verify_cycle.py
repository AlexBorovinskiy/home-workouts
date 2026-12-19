"""Optional source-level verification of the delivery. Never invokes run_key."""
import argparse
from dataclasses import replace
from itertools import permutations
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from cycle_io import CONTRACT, HEADS, MATCH, Sample, ci, confirm_reference, m, require, same_input, sha
from archive_cycle import reconstruct
from assess import stages
from audit_cycle import measurements
from capture_cycle import Capture
from focus_cycle import diagnose, rounds
from geometry import distance_to_surface, mm
from geometry_cycle import point_sets
from local_cycle import local
from markers_cycle import labels_on_keys
from motion_cycle import boundaries, matches, select, step_report
from read_cycle import Cycle
from run51 import producer
from scene_cycle import bone_world, snapshot, verify_hold
from study_cycle import reproduce_schedule
from summary_cycle import overview
from stars_cycle import all_stars


def source_rows(data, cap, refrows):
    """Compare all arrays to a fresh display-only capture and replay committed stages."""
    origin = data.manifest
    report = data.report
    grid = [Sample(**{k: p[k] for k in Sample.__annotations__}) for p in data.poses.values()]
    batch, _ = cap.run(grid)
    for field in ("source", "topology", "rim_radii_m"):
        require(origin[field] == batch.manifest[field], "C-"+field)
    heads, rows, history, audit, states, principal = {}, {}, {}, {}, {}, {}
    poses = {p["id"]: p for p in batch.manifest["poses"]}
    trace = report["trace"]
    require(poses.keys() == trace["receipts"].keys(), "receipt-list")
    calls = [r["input_sha256"] for r in trace["receipts"].values() if r["origin"] == "method"]
    controls = {poses[s]["input_sha256"] for s in MATCH}
    require(len(calls) == len(set(calls)) and set(calls).isdisjoint(controls), "unique-calls")
    for sid, p in poses.items():
        q = data.poses[sid]
        require(ci.canonical(p) == ci.canonical({k: q[k] for k in p}), "export-pose")
        for k in ci.NAMES:
            source = data.surface(sid, k, "C")
            for name in (*ci.DYNAMIC, *ci.STATIC):
                require(ci.identical(source[name], getattr(batch.surfaces[sid][k], name)), "export-"+name)
        rec = trace["receipts"][sid]
        rep = principal[sid] = q["representative"]
        src = batch.surfaces[sid]
        same_input(p, src, poses[rep], batch.surfaces[rep])
        require(rec["sid"] == sid and rec["input_sha256"] == p["input_sha256"] and
                rec["origin"] == MATCH.get(sid, "method" if sid == rep else rep), "origin")
        results = heads[sid] = {}
        current = dict(src)
        for k in HEADS:
            single, double = data.surface(sid, k, "F32"), data.surface(sid, k, "F64")
            output = current[k] = replace(src[k], V=single["V"])
            results[k] = m.Result(output, double["V"], double["touched"])
            m.validate(src[k], results[k])
        ci.check_junction(origin["topology"], p, current)
        events, stats = reconstruct(data, sid)
        m.replay(src, results, events)
        require(sha(m.encode_row(p, results, stats, events)) == rec["sha256"], "output-receipt")
        rows[sid] = (current, results, events, stats)
        states[sid] = dict(C=src, **stages(rows[sid]))
        if sid == rep:
            history[sid] = events, stats
        if sid in MATCH:
            m.validate_hold({"key154": rows[sid], "hold154": refrows[MATCH[sid]]})
        audit[sid] = data.audit(sid)
    require(history.keys() == report["history"].keys() == report["audit"].keys(), "representatives")
    reproduce_schedule(cap.clock, list(poses.values()), heads, batch.surfaces, trace)
    temporal = step_report(batch, heads)
    paired = matches(batch, heads)
    selected = select(poses.values(), temporal, audit)
    require(temporal == report["temporal"] and paired == report["matches"] and
            selected == origin["selected"], "step-and-selection")
    require(boundaries(poses, temporal, audit) == report["boundaries"], "switches")
    study = SimpleNamespace(batch=batch, heads=heads, states=states, history=history,
                            poses=poses, trace=trace, principal=principal, capture=cap, audit=audit,
                            temporal=temporal, matches=paired, selected=selected)
    require(diagnose(study) == report["focus"] and rounds(study) == report["brackets"], "peak-trace")
    require(overview(study, report) == report["aggregate"], "aggregate")
    require(local(study) == report["tibia"], "tibia-steps")
    require(all_stars(study) == report["stars"], "vertex-stars")
    return study, rows


def matched(data, study, prior):
    bones = study.capture.bones()
    skins = snapshot(study.capture, study.batch, study.selected, prior, bones)
    verify_hold(study.batch.manifest["poses"], bones, skins)
    for sid in study.selected:
        for k in data.targets:
            mesh = skins[sid][k] if k in skins[sid] else bone_world(bones[k], study.poses[sid])
            item = data.neighbour(sid, k)
            require(ci.identical(mesh.V, item["V"]) and ci.identical(mesh.F, item["F"]), "extra-source")


def unbinned(study, sid, mode, tc):
    """One projection-control observation at the largest correction increment."""
    state = study.states[sid][mode]
    reference = study.audit[sid]["states"][mode]["directions"]
    count = 0
    for k, target in permutations(ci.BELLIES, 2):
        v, f = mm(state[target]), state[target].F
        for name, (p, ids) in point_sets(state[k]).items():
            w = tc.winding(p, v, f)
            require(np.isfinite(w).all(), "winding-control")
            inside = w > .5
            d = distance_to_surface(p[inside], v[f])
            result = reference[k+"_in_"+target][name]
            require(float(d.max(initial=0)) == result["max_mm"] and
                    int((d > tc.ON_SURFACE*1000).sum()) == result["above_band"], "unbinned-control")
            count += len(p)
    print("all-probe control", mode, sid, count, flush=True)


def verify(raw, digest, scene, reference, spot=False):
    data = Cycle(raw, digest)
    require(data.manifest["contract"] == CONTRACT, "pinned-method")
    print("read", data.verify(), "samples", flush=True)
    ref, refrows, prior = confirm_reference(reference)
    study, rows = source_rows(data, Capture(scene, ref), refrows)
    print("all raw and output receipts, five anchors, step brackets and closure verified", flush=True)
    matched(data, study, prior)
    print("matched scenes", len(study.selected), "targets", len(data.targets), flush=True)
    if spot:
        peaks = data.report["focus"]["samples"].values()
        selected = list(dict.fromkeys(v["step"][side] for v in peaks for side in ("left", "right")))
        with producer(study.batch) as tc:
            require(labels_on_keys(study.batch, study.heads, tc) == data.report["labels"], "label-replay")
            for sid in selected:
                measured = measurements(study.batch, study.poses[sid], rows[sid], tc)
                require(ci.canonical(measured) == ci.canonical(data.audit(sid)), "extremal-geometry")
                print("measured", sid, flush=True)
            sample = max((v["step"] for v in peaks), key=lambda x: x["peak_change_mm"])["left"]
            unbinned(study, sample, "F64", tc)
    print("verified without a new solve", digest, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("sha256")
    parser.add_argument("scene", type=Path)
    parser.add_argument("reference", type=Path)
    parser.add_argument("--spot", action="store_true")
    args = parser.parse_args()
    verify(args.file, args.sha256, args.scene, args.reference, args.spot)
