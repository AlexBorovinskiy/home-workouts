"""Bind every result to its source and keep prior v5.2 states read-only, with no solver import path."""
import json
from types import SimpleNamespace

import numpy as np

from grid53 import CONTRACT, HEADS, LEVELS, ci, require, sha
from source53 import Study
from rows53 import verify, saved, states
from produce import receipt
from study52 import check_repeat
from grid52 import local_delta


def compact(row):
    for record in row[2]["passes"]:
        for kind in ("vertex", "facet", "reverse"):
            fields = record[kind]
            fields["inside"] = np.asarray(fields["inside"], dtype="<f8").reshape(-1, 5)
        if "bary" in record:
            record["bary"] = np.asarray(record["bary"], dtype="<f8").reshape(-1, 5)
    row[2]["available"] = True
    return row


def attach(q, sid):
    r = q.reps[sid]
    if r not in q.data:
        receipt(q, r)
        row = saved(q.root/"rows", r, q.poses[r])
        q.data[r] = compact(verify(q.source[r], row))
    src = q.source[sid]
    values = q.data[r][0]
    q.states[sid] = states(src, values)
    q.local[sid] = {k: local_delta(q.poses[sid], values[k]["V64"], src[k].V) for k in HEADS}


def controls(q):
    """The same interface as the current observations, restricted to genuine prior times."""
    archive = q.old
    out = SimpleNamespace(poses={}, states={}, source={}, reps={}, data={}, local={})
    for s in q.grid.common:
        out.poses[s] = q.poses[s]
        out.source[s] = src = q.source[s]
        out.reps[s] = r = archive.run["representatives"][s]
        if r not in out.data:
            arrays, events = {}, []
            for k in HEADS:
                obj = archive.surface(s, k, "F64")
                for mode in ("F64", "F32"):
                    old = archive.surface(s, k, mode)
                    require(sha(old["V"].tobytes()) == archive.poses[s]["final_sha256"][k][mode]
                            and sha(old["touched"].tobytes()) == archive.poses[s]["mask_sha256"][k][mode],
                            "control-result")
                arrays[k] = dict(V64=obj["V"], touched=obj["touched"])
                events.extend(archive.stages(s, k))
            out.data[r] = compact((arrays, events, dict(passes=list(archive.probes(s)))))
        out.states[s] = states(src, out.data[r][0])
        for k in HEADS:
            for mode in ("F64", "F32"):
                require(sha(out.states[s][mode][k].V.tobytes()) == archive.poses[s]["final_sha256"][k][mode],
                        "prior-alias")
        out.local[s] = {k: local_delta(q.poses[s], out.states[s]["F64"][k].V, src[k].V) for k in HEADS}
    return out


def check_group(q, name, added):
    doc = json.loads((q.root/(name+".json")).read_bytes())
    require(doc["contract"] == CONTRACT and doc["inputs"] == sha(ci.canonical(q.binding())) and
            set(doc["receipts"]) == set(added), "row-list")
    for s in added:
        require(receipt(q, s) == doc["receipts"][s], "saved-input")


def binding_identical(document, original):
    # JSON maps numeric interval keys to strings. Normalize the original through the same
    # round trip before canonical sorting (e.g. 76 precedes 139, but "139" precedes "76").
    return ci.canonical(document) == ci.canonical(json.loads(ci.canonical(original)))


def read(root, final=False, attach_all=True):
    q = Study(root)
    q.baseline()
    check_group(q, "base", q.jobs)
    if final:
        run = json.loads((root/"run.json").read_bytes())
        require(len(run["groups"]) == LEVELS, "splits")
        for i, g in enumerate(run["groups"], 1):
            have = set(q.poses)
            for track in run["paths"].values():
                before, current = track[i-1:i+1]
                slot = q.grid.half(track[0]["index"], before["pair"])
                require(slot == current["triplet"][1], "replay-clock")
            samples = [p for p in q.grid.ordered() if p.id not in have]
            require([p.id for p in samples] == g["samples"], "group-samples")
            n = len(q.jobs)
            q.acquire(samples)
            check_group(q, f"level{i:02d}", q.jobs[n:])
        require(binding_identical(run["binding"], q.binding()), "run-integrity")
    if attach_all:
        for sid in q.ordered():
            attach(q, sid)
        require(check_repeat(q) == 7, "repeat-check")
    return q
