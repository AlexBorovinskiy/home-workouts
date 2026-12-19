"""Compact private handoff. Byte-level packing only. Full scene and logs on explicit review subsets."""
import json
import os

from grid53 import CONTRACT, HERE, HEADS, ci, location, m, require, sha, world
from cycle_io import CONTRACT as INPUT_CONTRACT
from archive_cycle import compress, put_sequence
from audit52 import canonical
from saved53 import read, controls
from motion52 import history, touch
from time53 import BOTTOM, MODES, PRIMARY, triplet
from read53 import Windows53

NAME = "MUSCLE-04-C-v5.3-reverse-windows-QA.zip"


def poses(q, old):
    result = []
    for s in q.ordered():
        by_version = {}
        for version, model in (("v53", q), ("v52", old)):
            if s not in model.poses:
                continue
            by_version[version] = {k: dict(
                touched=sha(touch(model, s, k).tobytes()),
                **{v: sha(model.states[s][v][k].V.tobytes()) for v in MODES}) for k in HEADS}
        result.append(dict(q.poses[s], results=by_version))
    return result


def endpoints(q, run, motion, witnesses):
    """All terminal triples, the bottom and hold corridor, and relocated reverse assignments."""
    active = set(BOTTOM) | {"k000", "k308"} | set(witnesses)
    for t in q.grid.tracks.values():
        active.update(triplet(t["levels"][-1]))
    for path in run["paths"].values():
        active.update(triplet(path[-1]))
    for row in motion["migration"]["by_old_event"].values():
        for event in row:
            for item in event["current"]:
                active.update(item["pair"])
    require(active <= set(q.poses), "review-group")
    return [s for s in q.ordered() if s in active]


def layout(q, old, doc, files):
    ids = q.ordered()
    for k in ci.NAMES:
        for f in ci.STATIC:
            first = getattr(q.source["k000"][k], f)
            require(all(ci.identical(first, getattr(q.source[s][k], f)) for s in ids), "topology")
            files[f"topology/{k}/{f}.npy"] = m.npy(first)
        for f in ci.DYNAMIC:
            put_sequence(files, doc, f"original/{k}/{f}", {s: getattr(q.source[s][k], f) for s in ids})
    for k in HEADS:
        for tag, model in (("corrected", q), ("v52", old)):
            seq = [s for s in ids if s in model.poses]
            put_sequence(files, doc, f"{tag}/{k}/V64", {s: model.states[s]["F64"][k].V for s in seq})
            put_sequence(files, doc, f"{tag}/{k}/touched", {s: touch(model, s, k) for s in seq})
    for k, (body, obj) in q.bones.items():
        doc["neighbours"][k] = dict(body=body, F_sha256=sha(obj.F.tobytes()))
        for f in ("F", "V"):
            files[f"neighbours/{k}/{f}.npy"] = m.npy(getattr(obj, f))
    for k, obj in q.neighbours["k000"].items():
        doc["neighbours"][k] = dict(body=None, F_sha256=sha(obj.F.tobytes()))
        require(all(ci.identical(q.neighbours[s][k].F, obj.F) for s in ids), "skin-layout")
        files[f"neighbours/{k}/F.npy"] = m.npy(obj.F)
        put_sequence(files, doc, f"neighbours/{k}/V", {s: q.neighbours[s][k].V for s in doc["selected"]})
    doc["scene_hashes"] = {s: {k: sha(obj.V.tobytes()) for k, obj in world(q, s).items()}
                           for s in doc["selected"]}


def probe_rows(model, s):
    results = []
    for rec in model.data[model.reps[s]][2]["passes"]:
        p = dict(rec)
        for field in ("vertex", "facet", "reverse"):
            p[field] = dict(rec[field], inside=rec[field]["inside"].tolist())
        if "bary" in p:
            p["bary"] = p["bary"].tolist()
        results.append(p)
    return results


def logging(q, old, doc, files):
    for tag, model in (("v53", q), ("v52", old)):
        values, info = {}, {}
        for s in doc["selected"]:
            if s not in model.poses:
                continue
            item = info[s] = {}
            for k in HEADS:
                steps = item[k] = []
                for meta, array in history(model, s, k):
                    index = f"{k}/{meta['iteration']}/{s}"
                    values[index] = array
                    steps.append(dict(meta=meta, index=index, sha256=sha(array.tobytes())))
            files[f"probes/{tag}/{s}.json"] = canonical(probe_rows(model, s))
        doc["history"][tag] = info
        put_sequence(files, doc, tag+"/fields", dict(sorted(values.items())))
        print(tag, "pass records", len(info), "fields", len(values), flush=True)


def assemble(q, old):
    root = q.root
    summary = (root/"summary.json").read_bytes()
    files = {"summary.json": summary}
    for name, digest in json.loads(summary)["members"].items():
        require("/" not in name and name not in files, "files")
        files[name] = (root/name).read_bytes()
        require(sha(files[name]) == digest, "report")
    for name, meta in json.loads(files["views.json"]).items():
        require(name in PRIMARY, "view")
        for zoom, record in meta["fields"].items():
            key = f"plates/{name}_{zoom}.png"
            files[key] = (root/key).read_bytes()
            require(sha(files[key]) == record["sha256"], "raster")
    files["plates/bottom.png"] = (root/"plates"/"bottom.png").read_bytes()
    require(sha(files["plates/bottom.png"]) == json.loads(files["bottom.json"])["sha256"], "bottom")
    for name in ("read53.py", "review53.py", "GUIDE.md"):
        files[name] = (HERE/name).read_bytes()
    files["read_cycle.py"] = (HERE.parent/"muscle-04-c-cycle-v51"/"read_cycle.py").read_bytes()
    files["CREDITS.txt"] = q.cap.credits
    run = json.loads(files["run.json"])
    selected = endpoints(q, run, json.loads(files["motion.json"]), json.loads(files["geometry.json"])["witnesses"])
    doc = dict(contract=CONTRACT, input_contract=INPUT_CONTRACT,
               source=q.cap.old.manifest["source"], topology=q.topo, rim_radii_m=q.cap.rim,
               clock=q.cap.clock, poses=poses(q, old), selected=selected, series={}, neighbours={},
               history={}, field_order=["request", "spread", "area", "final", "W", "wg"])
    print("records", len(doc["poses"]), "archived", len(old.poses), "context", len(selected), flush=True)
    layout(q, old, doc, files)
    logging(q, old, doc, files)
    print("members", len(files)+1, "uncompressed", sum(map(len, files.values())), flush=True)
    return compress(files, doc)


def roundtrip(q, old, data):
    w = Windows53(data, sha(data))
    require(w.verify() == len(q.poses) and w.common == set(old.poses), "private-verification")
    for sid in w.ids:
        for version, model in (("v52", old), ("v53", q)):
            if sid not in model.poses:
                continue
            for mode in model.states[sid]:
                for k in ci.NAMES:
                    row = w.surface(sid, k, mode, version)
                    src = model.states[sid][mode][k]
                    require(all(ci.identical(row[f], getattr(src, f)) for f in (*ci.STATIC, *ci.DYNAMIC)),
                            "surface-byte-check")
            if sid in w.selected:
                require(canonical(probe_rows(model, sid)) == canonical(w.probes(sid, version)), "log-roundtrip")
                for k in HEADS:
                    pairs = zip(history(model, sid, k), w.stages(sid, k, version), strict=True)
                    for (t, x), (meta, value) in pairs:
                        require(ci.identical(x, value) and canonical(t) == canonical(meta), "stage-roundtrip")
        if sid in w.selected:
            for k, obj in world(q, sid).items():
                decoded = w.neighbour(sid, k)
                require(ci.identical(obj.V, decoded["V"]) and ci.identical(obj.F, decoded["F"]),
                        "neighbour-roundtrip")
    print("verified", len(w.ids), sha(data), flush=True)


if __name__ == "__main__":
    os.umask(0o077)
    root = location()
    q = read(root, final=True)
    old = controls(q)
    data = assemble(q, old)
    roundtrip(q, old, data)
    dest = root/NAME
    if dest.exists():
        require(dest.read_bytes() == data, "different-package")
    else:
        m.publish(data, dest)
    print(NAME, len(data), sha(data), flush=True)
