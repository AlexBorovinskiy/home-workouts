"""Assemble readonly rows. Keep geometric equality independent of row/time identity."""
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from cycle_io import (Batch, HEADS, MATCH, SOL, ci, confirm_reference, displacement,
                      m, read_row, require, same_input, sha)
from audit_cycle import merged
from assess import stages
from capture_cycle import Capture
from motion_cycle import matches, select, step_report
from timeline import BISECTIONS, Sample, base, extras, refine, transitions


def reproduce_schedule(clock, poses, heads, source, trace):
    """Recompute selection decisions from frozen outputs, without re-solving."""
    grid = base(clock)
    switches = transitions(grid, lambda sid: tuple(bool(heads[sid][k].contact.any()) for k in HEADS))
    require(switches == trace["switches"], "switch-selection")
    grid.extend(extras(clock, grid, switches))
    offset = {s: {k: (a[k].V64 - source[s][k].V)*1000 for k in HEADS} for s, a in heads.items()}

    def delta(a, b, k):
        return float(np.linalg.norm(offset[a][k]-offset[b][k], axis=1).max())
    require(len(trace["refinements"]) == BISECTIONS, "refinements")
    for i in range(BISECTIONS):
        new, rule = refine(clock, grid, delta, HEADS, i)
        require(rule == trace["refinements"][i], "refinement-selection")
        grid.extend(new)
    ordered = sorted(grid, key=lambda p: p.time)
    require(len(ordered) == len({s.time for s in ordered}), "unique-times")
    require(ordered == [Sample(**{k: p[k] for k in Sample.__annotations__}) for p in poses], "sequence")


def frozen(root, reference, scene, audited=True):
    old, rows, prior = confirm_reference(reference)
    capture = Capture(scene, old)
    trace = json.loads((root/"plan.json").read_bytes())
    batch = merged(root, old, [(g, trace["groups"][g]) for g in trace["order"]])
    batch.manifest["poses"].sort(key=lambda p: p["time"])
    poses = {p["id"]: p for p in batch.manifest["poses"]}
    require(poses.keys() == trace["receipts"].keys(), "pose-list")
    started = {p.stem: p.read_text() for p in (root/"solve").glob("*.begun")}
    called = {s: r["input_sha256"] for s, r in trace["receipts"].items() if r["origin"] == "method"}
    control_hashes = {poses[s]["input_sha256"] for s in MATCH}
    require(started == called and len(called) == len(set(called.values()))
            and set(called.values()).isdisjoint(control_hashes), "exclusive-call-receipts")
    principal, heads, history, states, audit = {}, {}, {}, {}, {}
    hashes = json.loads((root/"audited.json").read_bytes()) if audited else {}
    for sid, p in poses.items():
        rec = trace["receipts"][sid]
        require(rec["input_sha256"] == p["input_sha256"] and rec["sid"] == sid, "receipt-source")
        origin = rec["origin"]
        principal[sid] = sid if origin == "method" or sid in MATCH else origin
        raw = (root/"solve"/(sid+".zip")).read_bytes()
        row = read_row(batch, p, raw, rec["sha256"])
        heads[sid] = row[1]
        states[sid] = dict(C=batch.surfaces[sid], **stages(row))
        if sid in MATCH:
            require(origin == MATCH[sid], "control-origin")
            m.validate_hold({"key154": row, "hold154": rows[origin]})
        if sid == principal[sid]:
            history[sid] = row[2:]
            if audited:
                data = (root/"audit"/(sid+".json")).read_bytes()
                require(sha(data) == hashes[sid], "audit-hash")
                item = audit[sid] = json.loads(data)
                require(item["input_sha256"] == p["input_sha256"], "audit-input")
    require(set(principal.values()) == set(history), "representatives")
    for sid, rep in principal.items():
        if rep != sid:
            same_input(poses[sid], batch.surfaces[sid], poses[rep], batch.surfaces[rep])
            for k in HEADS:
                for field in ("V64", "contact"):
                    require(ci.identical(getattr(heads[sid][k], field), getattr(heads[rep][k], field)),
                            "output-alias")
            events, stats = history[rep]
            m.replay(batch.surfaces[sid], heads[sid], events)
            require(sha(m.encode_row(poses[sid], heads[sid], stats, events))
                    == trace["receipts"][sid]["sha256"], "trace-alias")
            if audited:
                audit[sid] = audit[rep]
    reproduce_schedule(capture.clock, list(poses.values()), heads, batch.surfaces, trace)
    temporal = step_report(batch, heads)
    frozen_match = matches(batch, heads)
    selected = select(poses.values(), temporal, audit) if audited else {}
    return SimpleNamespace(batch=batch, heads=heads, states=states, history=history,
                           poses=poses, trace=trace, principal=principal, capture=capture,
                           prior=prior, audit=audit, temporal=temporal, matches=frozen_match,
                           selected=selected)
