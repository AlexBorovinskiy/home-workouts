"""Package existing observations from one authenticated cycle archive. No solver or QA metrics."""
import argparse
from io import BytesIO
from pathlib import Path
import struct
import sys
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED, ZIP_LZMA

import numpy as np

from read_events import (BIND, COMMIT, HOLD, PARENT, SCHEMA, TARGETS, WINDOWS, Events,
                         canonical, check, clocks, half, key, metadata, partition, schedule, sha, stamp)

HERE = Path(__file__).resolve().parent
READER = HERE.parent / "muscle-04-c-cycle-v51" / "read_cycle.py"
READER_SHA = "3cfa895ea1dfb3832c10ea20e56c15f7833961b61389f7cf8b2c38c7a6ed1a02"


def open_parent(source):
    check(sha(READER.read_bytes()) == READER_SHA, "reader-version")
    sys.path.insert(0, str(READER.parent))
    from read_cycle import Cycle
    raw = source.read_bytes()
    check(sha(raw) == PARENT, "parent-hash")
    archive = Cycle(raw, PARENT)
    check(archive.files["read_cycle.py"] == READER.read_bytes(), "reader-binding")
    with ZipFile(BytesIO(raw)) as z:
        check(z.read("manifest.json") == canonical(archive.manifest)+b"\n", "pose-encoding")
    return archive


def signed(obj):
    return dict(obj, sha256=metadata(obj))


def select(z):
    cases = {}
    for name, i in WINDOWS.items():
        mesh = name.split("_", 1)[1]
        pair = [key(i), key(i+1)]
        adjacent = [[key(i-1), key(i)], [key(i+1), key(i+2)]]
        context = [[half(i-1), key(i)], [key(i+1), half(i+1)]]
        window = z.ids[z.ids.index(key(i-1)):z.ids.index(key(i+2))+1]
        rows = z.report["brackets"][name]
        check(len(rows) == 9 and rows[-1]["split"] is None, "source-rounds")
        levels, previous, pivot = [], pair, half(i)
        for j, row in enumerate(rows):
            chosen = [row["left"], row["right"]]
            check(row["head"] == mesh and [row["peak_change_id"], *row["label"]] == TARGETS[mesh],
                  "source-id")
            if j < 8:
                saved = z.report["trace"]["refinements"][j][name]
                check(saved[:3] == chosen+[row["split"]], "source-split")
            other = partition(previous, pivot, chosen)
            levels.append(dict(level=j, pivot=pivot, event=chosen, control=other))
            previous, pivot = chosen, row["split"]
        for scope, interval in (("keys", pair), ("samples", previous)):
            step = z.report["focus"][scope][name]["step"]
            check([step["left"], step["right"]] == interval and step["head"] == mesh
                  and step["peak_change_id"] == TARGETS[mesh][0], "focus-id")
        cases[name] = signed(dict(head=mesh, target=TARGETS[mesh], keys=pair, levels=levels,
                                  adjacent_keys=adjacent, adjacent_halves=context, window=window))
    return cases


def pose_blocks(z, cases):
    selected = set(HOLD).union(*(c["window"] for c in cases.values()))
    poses = {}
    for index, sid in enumerate(z.ids):
        if sid in selected:
            p = z.poses[sid]
            mat = p["body_to_world"]["tibia"]
            poses[sid] = signed(dict({k: p[k] for k in (*BIND, "id")}, parent_index=index,
                                     time_hex=float(p["time"]).hex(), alpha_hex=float(p["alpha"]).hex(),
                                     tibia=mat, tibia_sha256=stamp(mat),
                                     tibia_f64le_sha256=sha(struct.pack("<16d", *mat)),
                                     profile_sha256=stamp(p["profile"]),
                                     parent_pose_sha256=stamp(p)))
    clocks(poses)
    return poses


def focus_values(z):
    """Copy only pre-existing per-ID descriptors. Never reconstruct a weight."""
    output = {}
    for scope in ("keys", "samples"):
        for name, item in z.report["focus"][scope].items():
            for side in ("left", "right"):
                step = item["step"]
                values = [{k: row[k] for k in ("iteration", "weight", "excluded")}
                          for row in item[side]["trace"]]
                ref = dict(scope=scope, event=name, side=side, id=step["peak_change_id"], values=values)
                output.setdefault((step["head"], step[side]), []).append(ref)
    return output


class Store:
    """Deduplicate complete arrays. Each NPY entry is an ordinary stack on axis zero."""
    def __init__(self):
        self.files, self.blocks, self.groups = {}, {}, {}

    def add(self, x, expected=None):
        raw = x.tobytes()
        spec = dict(shape=list(x.shape), dtype=x.dtype.str, sha256=sha(raw))
        if expected is not None:
            check(spec["sha256"] == expected, "parent-field-hash")
        ident = stamp(spec)
        if ident not in self.blocks:
            path = f"blocks/{x.dtype.str[1:]}_" + "x".join(map(str, x.shape))+".npy"
            pool = self.groups.setdefault(path, [])
            self.blocks[ident] = dict(spec, file=path, index=len(pool))
            pool.append(x)
        tag = self.blocks[ident]
        ref = self.groups[tag["file"]][tag["index"]]
        check(ref.dtype == x.dtype and ref.shape == x.shape and ref.tobytes() == raw, "array-alias")
        return ident

    def finish(self):
        for path, arrays in self.groups.items():
            buf = BytesIO()
            np.save(buf, np.stack(arrays), allow_pickle=False)
            decoded = np.load(BytesIO(buf.getvalue()), allow_pickle=False)
            for x, y in zip(arrays, decoded, strict=True):
                check(x.dtype == y.dtype and x.shape == y.shape and x.tobytes() == y.tobytes(),
                      "array-bytes")
            self.files[path] = buf.getvalue()


def topology(z, mesh, store):
    target = TARGETS[mesh]
    src = z.surface("k154", mesh, "C")
    check(src["ids"][target[0]].tolist() == target, "target-id")
    ids = np.flatnonzero((src["F"] == target[0]).any(axis=1))
    for scope in ("keys", "samples"):
        for tag in ("down_", "up_"):
            check(z.report["focus"][scope][tag+mesh]["faces"] == ids.tolist(), "incident-faces")
    static = {k: store.add(src[k]) for k in ("ids", "cap", "fixed_rim", "junction")}
    return signed(dict(static, face_ids=ids.tolist(), local_F=store.add(src["F"][ids]),
                       target=target, count=src["count"], full_F_sha256=sha(src["F"].tobytes())))


def row(z, sid, mesh, focus, pose, store):
    p = z.poses[sid]
    source, result, single = (z.surface(sid, mesh, mode) for mode in ("C", "F64", "F32"))
    history = z.report["history"][p["representative"]]
    trace = []
    for n, step in enumerate(history["steps"], history["offset"]):
        if step["mesh"] == mesh:
            trace.append(signed(dict(parent_index=n, step=step, fields=store.add(z.array("trace/fields")[n]))))
    index = {field: z.manifest["series"][f"{group}/{mesh}/{field}"]["index"][sid]
             for group, fields in (("original", ("V", "C")), ("corrected", ("V64", "touched")))
             for field in fields}
    return signed(dict(id=sid, head=mesh, pose_sha256=pose["sha256"], parent_index=index,
                       parent_binding_sha256=p["binding_sha256"][mesh],
                       V=store.add(source["V"], p["source_float32_sha256"][mesh]),
                       C=store.add(source["C"]), touched=store.add(result["touched"]),
                       V64=store.add(result["V"], p["final_sha256"][mesh]["F64"]),
                       V32=store.add(single["V"], p["final_sha256"][mesh]["F32"]),
                       trace=trace, focus_weights=focus.get((mesh, sid), [])))


def extract(z):
    cases = select(z)
    poses = pose_blocks(z, cases)
    wanted = schedule(cases, poses)
    store = Store()
    topo = {k: topology(z, k, store) for k in TARGETS}
    focus = focus_values(z)
    rows = {k: {s: row(z, s, k, focus, poses[s], store) for s in poses if s in wanted[k]}
            for k in TARGETS}
    for c in cases.values():
        mesh, v = c["head"], c["target"][0]
        field = f"corrected/{mesh}/touched"
        controls = [level["control"] for level in c["levels"]]+c["adjacent_keys"]+c["adjacent_halves"]
        for a, b in controls:
            check(z.series(a, field)[v].tobytes() == z.series(b, field)[v].tobytes(), "control-mask-byte")
    store.finish()
    store.files["CREDITS.txt"] = z.files["CREDITS.txt"]
    store.files["GUIDE.md"] = (HERE/"GUIDE.md").read_bytes()
    store.files["read_events.py"] = (HERE/"read_events.py").read_bytes()
    source = {name: h for name, h in z.manifest["files_sha256"].items()
              if name in ("report.json", "trace/fields.npy", "CREDITS.txt", "read_cycle.py")
              or name.startswith(tuple(f"{group}/{head}/" for head in TARGETS
                                       for group in ("original", "corrected", "topology")))}
    doc = dict(schema=SCHEMA, parent_sha256=PARENT, parent_commit=COMMIT,
               parent_manifest_sha256=sha(canonical(z.manifest)+b"\n"),
               parent_members_sha256=source, parent_clock_sha256=z.manifest["source"]["clock_sha256"],
               contract=z.manifest["contract"], hold=HOLD, poses=poses, events=cases,
               topology=topo, rows=rows, blocks=store.blocks, raw_weight_arrays_present=False,
               stored_weight_source="report.json/focus only, not raw producer arrays",
               trace_order=["need", "spread", "area", "global"],
               V32_source="parent read_cycle.Cycle.surface F32, bound by final_sha256.F32",
               files_sha256={k: sha(data) for k, data in store.files.items()})
    return dict(store.files, **{"manifest.json": canonical(doc)+b"\n"})


def pack(files):
    stream = BytesIO()
    with ZipFile(stream, "w") as arc:
        for name, raw in sorted(files.items()):
            info = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100600 << 16
            method = ZIP_LZMA if name.endswith(".npy") and len(raw) > 65536 else ZIP_DEFLATED
            arc.writestr(info, raw, compress_type=method, compresslevel=6)
    return stream.getvalue()


def compare(z, data, digest):
    """Compare decoded bytes with the pinned source, without calculating a displacement."""
    small = Events(data, digest)
    doc = small.manifest
    check(doc["events"] == select(z) and doc["poses"] == pose_blocks(z, doc["events"]),
          "selection-source")
    check(doc["contract"] == z.manifest["contract"] and not doc["raw_weight_arrays_present"],
          "source-contract")
    focus = focus_values(z)
    count = 0

    def same(a, b):
        nonlocal count
        check(a.shape == b.shape and a.dtype == b.dtype and a.tobytes() == b.tobytes(),
              "source-bytes")
        count += 1

    for mesh, records in small.rows.items():
        for sid, record in records.items():
            x = small.data(mesh, sid)
            p = z.poses[sid]
            same(x["tibia"].ravel(order="F"), np.array(p["body_to_world"]["tibia"]))
            source = z.surface(sid, mesh, "C")
            for k in ("V", "C", "ids", "fixed_rim", "cap", "junction"):
                same(x[k], source[k])
            same(x["local_F"], source["F"][x["face_ids"]])
            for mode in ("F64", "F32"):
                out = z.surface(sid, mesh, mode)
                same(x["V"+mode[1:]], out["V"])
                same(x["touched"], out["touched"])
            history = z.report["history"][p["representative"]]
            ids = [i for i, step in enumerate(history["steps"], history["offset"]) if step["mesh"] == mesh]
            for stage, n in zip(x["trace"], ids, strict=True):
                meta = stage["source"]
                check(n == meta["parent_index"] and metadata(meta) == meta["sha256"]
                      and canonical(meta["step"]) == canonical(history["steps"][n-history["offset"]]),
                      "step-metadata")
                same(stage["fields"], z.array("trace/fields")[n])
            check(canonical(x["focus_weights"]) == canonical(focus.get((mesh, sid), [])), "focus-copy")
            check(record["parent_binding_sha256"] == p["binding_sha256"][mesh], "pose-binding")
    print("Matched", count, "array references against source bytes.")
    return small


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("parent", type=Path)
    parser.add_argument("package", type=Path)
    parser.add_argument("--check", metavar="PACKAGE_SHA256", help="Read-only comparison to the parent.")
    args = parser.parse_args()
    z = open_parent(args.parent)
    if args.check is not None:
        raw = args.package.read_bytes()
        compare(z, raw, args.check)
    else:
        dest = args.package.resolve()
        check(not dest.is_relative_to(HERE.parent) and dest.suffix == ".zip", "private-destination")
        raw = pack(extract(z))
        compare(z, raw, sha(raw))
        with dest.open("xb") as f:
            f.write(raw)
        check(dest.read_bytes() == raw, "written-bytes")
    print(len(raw), "bytes, SHA-256", sha(raw))


if __name__ == "__main__":
    main()
