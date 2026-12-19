"""Lossless, deterministic, private transfer. Includes every source, result and matched control."""
import json
import os

import numpy as np

from base52 import CONTRACT, HEADS, HERE, WINDOW, ci, location, m, require, sha, world
from study import inspect_all, restored
from audit_full import get_evidence
from audit52 import canonical
from archive_cycle import compress, put_sequence
from cycle_io import CONTRACT as INPUT_CONTRACT
from motion52 import history
from package52 import pose, layout
from read_full import FullCycle

NAME = "MUSCLE-04-C-v5.2-exact-cycle-QA.zip"


def traces(q, doc, files):
    for version in ("v51", "v52"):
        active = set(q.old.ids if version == "v51" else q.unique.values())
        keys = {}
        items = doc["history"][version] = {}
        for k in HEADS:
            for s in q.ordered():
                if s not in active:
                    continue
                steps = items.setdefault(s, {})[k] = []
                for step, arr in history(q, s, k, version == "v51"):
                    label = f"{k}/{step['iteration']}/{s}"
                    keys[label] = arr
                    steps.append(dict(meta=step, index=label, digest=sha(arr.tobytes())))
        put_sequence(files, doc, version+"/fields", dict(sorted(keys.items())))
        print(version, "stages", len(keys), flush=True)


def probes(q, files):
    rows = []
    position = 0
    description = {}
    for s in q.unique.values():
        log = q.data[s][2]
        require(log["available"], "missing-probes")
        meta = description[s] = []
        for item in log["passes"]:
            step = dict(item)
            for kind in ("vertex", "facet", "reverse"):
                fields = dict(step[kind])
                arr = fields.pop("inside")
                rows.append(arr)
                end = position+len(arr)
                step[kind] = dict(fields, span=[position, end], sha256=sha(arr.tobytes()))
                position = end
            meta.append(step)
    files["inside.npy"] = m.npy(np.ascontiguousarray(np.vstack(rows).T))
    files["probes.json"] = canonical(description)
    print("logged hits", position, flush=True)


def assemble(q):
    root, ids = q.root, q.ordered()
    originals = list(q.old.ids)
    docs = {name: (root/name).read_bytes() for name in
            ("steps.csv", "screen.json", "selection.json", "cycle.json", "motion.json",
             "events.json", "summary.json", "centroids.npy", "views.json")}
    print("initial members", len(docs), flush=True)
    summary = json.loads(docs["summary.json"])
    require(all(sha(docs[k]) == digest for k, digest in summary["members"].items()), "summary-binding")
    views = json.loads(docs["views.json"])
    require(views["centroids"] == sha(docs["centroids.npy"]), "centroids")
    for tag, value in views["plates"].items():
        raw = (root/"plates"/(tag+".png")).read_bytes()
        require(sha(raw) == value["sha256"], "plate")
        docs[f"plates/{tag}.png"] = raw
    for folder, names in ((HERE, ("read_full.py", "review_full.py", "review_plates.py", "GUIDE.md")),
                          (WINDOW, ("read_windows.py", "review_windows.py")),
                          (WINDOW.parent/"muscle-04-c-cycle-v51", ("read_cycle.py",))):
        for name in names:
            docs[name] = (folder/name).read_bytes()
    docs["CREDITS.txt"] = q.cap.credits
    rows = get_evidence(q)
    for rep in q.unique.values():
        docs[f"geometry/{rep}.json"] = canonical(rows[rep])
    audit = {s: dict(input_sha256=rows[s]["input_sha256"],
                     other={k: dict(V_sha256=vals["V_sha256"]) for k, vals in rows[s]["other"].items()})
             for s in ids}
    run = dict(contract=CONTRACT, grid=dict(order=ids, original=originals, windows=list(q.w.ids),
                                            baseline=[p.id for p in q.initial]), new=q.jobs,
               representatives=q.reps, input_sha256={s: q.poses[s]["input_sha256"] for s in ids},
               receipts={s: json.loads((root/"rows"/(s+".json")).read_bytes()) for s in q.jobs},
               baseline_sha256=sha((root/"baseline.json").read_bytes()),
               previous=q.w.run["receipts"])
    docs["run.json"] = canonical(run)
    docs["report.json"] = canonical(dict(contract=CONTRACT, production=sha(docs["run.json"]), audit=audit))
    doc = dict(contract=CONTRACT, input_contract=INPUT_CONTRACT, series={}, neighbours={}, history={},
               source=q.cap.old.manifest["source"], topology=q.topo, rim_radii_m=q.cap.rim,
               clock=q.cap.clock, poses=[pose(q, s) for s in ids],
               fields=dict(v52=["request", "spread", "area", "final", "W", "wg"],
                           v51=["request", "spread", "area", "final"]))
    print("all poses", len(ids), "unique", len(q.unique), flush=True)
    layout(q, doc, docs, ids)
    traces(q, doc, docs)
    probes(q, docs)
    print("members", len(docs)+1, "uncompressed", sum(map(len, docs.values())), flush=True)
    return compress(docs, doc)


def roundtrip(q, raw):
    w = FullCycle(raw, sha(raw))
    require(w.verify() == len(q.poses), "frozen-archive")
    for s in w.ids:
        for k in ci.NAMES:
            for mode in q.states[s]:
                record = w.surface(s, k, mode)
                require(all(ci.identical(record[f], getattr(q.states[s][mode][k], f))
                            for f in (*ci.STATIC, *ci.DYNAMIC)), "surface-round-trip")
        for k, obj in world(q, s).items():
            saved = w.neighbour(s, k)
            require(ci.identical(obj.V, saved["V"]) and ci.identical(obj.F, saved["F"]), "other-round-trip")
        for k in HEADS:
            for version in (["v52", "v51"] if s in q.old.poses else ["v52"]):
                logged = history(q, s, k, version == "v51")
                for (u, x), (v, y) in zip(logged, w.stages(s, k, version), strict=True):
                    require(canonical(u) == canonical(v) and ci.identical(x, y), "trace-round-trip")
    print("private roundtrip", len(w.ids), "sha256", sha(raw), flush=True)


if __name__ == "__main__":
    os.umask(0o077)
    root = location()
    q = inspect_all(restored(root))
    data = assemble(q)
    roundtrip(q, data)
    dest = root/NAME
    if dest.is_file():
        require(dest.read_bytes() == data, "different-package")
    else:
        m.publish(data, dest)
    print(NAME, len(data), sha(data), flush=True)
