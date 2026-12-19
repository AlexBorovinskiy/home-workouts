"""One deterministic, losslessly packed, private result; no method invocation."""
import json
import os

from inputs52 import CONTRACT, HOME, HEADS, ci, location, m, require, sha
from cycle_io import CONTRACT as INPUT_CONTRACT
from archive_cycle import put_sequence, compress
from audit52 import canonical
from motion52 import touch, history
from study52 import open_study
from read_windows import Windows

NAME = "MUSCLE-04-C-v5.2-four-windows-QA.zip"


def pose(q, sid):
    versions = [v for v in q.states[sid] if v != "C"]
    outputs = {k: {v: sha(q.states[sid][v][k].V.tobytes()) for v in versions} for k in HEADS}
    masks = {k: {v: sha(touch(q, sid, k, v.startswith("v51")).tobytes()) for v in versions} for k in HEADS}
    return dict(q.poses[sid], final_sha256=outputs, mask_sha256=masks)


def layout(q, doc, files, ids):
    for k in ci.NAMES:
        for field in ci.STATIC:
            a = getattr(q.source["k000"][k], field)
            require(all(ci.identical(a, getattr(q.source[s][k], field)) for s in ids), "constant-topology")
            files[f"topology/{k}/{field}.npy"] = m.npy(a)
        for field in ci.DYNAMIC:
            put_sequence(files, doc, f"original/{k}/{field}", {s: getattr(q.source[s][k], field) for s in ids})
    for k in HEADS:
        for prefix, mode in (("corrected", "F64"), ("v51", "v51_64")):
            seq = [s for s in ids if mode in q.states[s]]
            put_sequence(files, doc, f"{prefix}/{k}/V64", {s: q.states[s][mode][k].V for s in seq})
            put_sequence(files, doc, f"{prefix}/{k}/touched", {s: touch(q, s, k, prefix == "v51") for s in seq})
    for k, (body, obj) in q.bones.items():
        doc["neighbours"][k] = dict(body=body, F_sha256=sha(obj.F.tobytes()))
        for field in ("F", "V"):
            files[f"neighbours/{k}/{field}.npy"] = m.npy(getattr(obj, field))
    for k, obj in q.neighbours["k000"].items():
        require(all(ci.identical(q.neighbours[s][k].F, obj.F) for s in ids), "skin-layout")
        doc["neighbours"][k] = dict(body=None, F_sha256=sha(obj.F.tobytes()))
        files[f"neighbours/{k}/F.npy"] = m.npy(obj.F)
        put_sequence(files, doc, f"neighbours/{k}/V", {s: q.neighbours[s][k].V for s in ids})


def traces(q, doc, files, ids):
    for version, active in (("v51", q.grid.original), ("v52", q.data)):
        fields = {}
        jobs = doc["history"][version] = {}
        for k in HEADS:
            for sid in ids:
                if sid not in active:
                    continue
                rec = jobs.setdefault(sid, {})[k] = []
                for step, data in history(q, sid, k, version == "v51"):
                    name = f"{k}/{step['iteration']}/{sid}"
                    fields[name] = data
                    rec.append(dict(meta=step, index=name, digest=sha(data.tobytes())))
        put_sequence(files, doc, version+"/fields", dict(sorted(fields.items())))
    # Keep full per-probe decisions only at the ends and controls of the finest brackets.
    include = set()
    for event in q.small.events.values():
        for key in ("event", "control"):
            include.update(event["levels"][-1][key])
    for path in q.grid.paths.values():
        for key in ("pair", "sibling"):
            include.update(path[-1][key])
    slots = sorted({q.reps[s] for s in include})
    files["probes.json"] = canonical({s: q.data[s][2]["passes"] for s in slots})


def make(root, q):
    ids = [p.id for p in q.grid.ordered()]
    relevant = {q.poses[s]["index"]+j for s in ids for j in range(2)}
    clock = [entry if i in relevant else None for i, entry in enumerate(q.cap.clock)]
    doc = dict(contract=CONTRACT, input_contract=INPUT_CONTRACT, series={}, neighbours={}, history={},
               topology=q.topo, rim_radii_m=q.cap.rim, clock=clock, poses=[pose(q, s) for s in ids],
               events=q.small.events, fields=["request", "spread", "area", "final", "W", "wg"])
    files = {name: (root/name).read_bytes() for name in ("run.json", "report.json", "views.json", "steps.csv")}
    files.update({"CREDITS.txt": q.cap.credits, "GUIDE.md": (HOME/"GUIDE.md").read_bytes(),
                  "read_cycle.py": (HOME.parent/"muscle-04-c-cycle-v51"/"read_cycle.py").read_bytes(),
                  "read_windows.py": (HOME/"read_windows.py").read_bytes(),
                  "review_windows.py": (HOME/"review_windows.py").read_bytes()})
    for name, rec in json.loads(files["views.json"]).items():
        data = (root/"plates"/(name+".png")).read_bytes()
        require(sha(data) == rec["sha256"], "plate")
        files["plates/"+name+".png"] = data
    layout(q, doc, files, ids)
    traces(q, doc, files, ids)
    print("members", len(files)+1, "uncompressed", sum(map(len, files.values())), flush=True)
    return compress(files, doc)


def verify(q, data):
    w = Windows(data, sha(data))
    require(w.verify() == len(q.poses), "package")
    for sid in w.ids:
        for name in ci.NAMES:
            for mode in q.states[sid]:
                item = w.surface(sid, name, mode)
                for f in (*ci.STATIC, *ci.DYNAMIC):
                    require(ci.identical(item[f], getattr(q.states[sid][mode][name], f)), "original-roundtrip")
        for k in HEADS:
            for v in (["v52", "v51"] if sid in q.grid.original else ["v52"]):
                src = history(q, sid, k, v == "v51")
                for (a, x), (b, y) in zip(src, w.stages(sid, k, v), strict=True):
                    require(canonical(a) == canonical(b) and ci.identical(x, y), "trace-roundtrip")
    print("verified", len(w.ids), "poses", len(w.targets), "neighbours", flush=True)


if __name__ == "__main__":
    os.umask(0o077)
    base = location()
    study = open_study(base)
    payload = make(base, study)
    verify(study, payload)
    out = base/NAME
    if out.is_file():
        require(out.read_bytes() == payload, "different-delivery")
        print("identical", len(payload), sha(payload))
    else:
        m.publish(payload, out)
