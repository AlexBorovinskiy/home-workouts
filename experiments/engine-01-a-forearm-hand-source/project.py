"""A separate source projection for the 58 C05 forearm and hand instances."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "engine-01-a-shoulder-source"))
try:
    import extract as shoulder
finally:
    sys.path.pop(0)
w = shoulder.w
TOPOLOGY = HERE.parents[1] / "unified-rig" / "topology.json"
GRAPH_BLOB = "47ff56cf580752b3b8274b20da50673d1855577b"
GRAPH_SHA = "fd72d8de483a798181c00e4da681d823a98e3cdd14efb6ac3eb3113435590ee8"
GRAPH_COMMIT = "00d58361cd247c5cd0a76e1eeea911b25f6a342a"
CHUNKS = {
    "ct-geometry-01.js": "07f5707270382f30ac787d85ccaaeba4065ef750f1efb35d573b7f2db84af821",
    "ct-geometry-02.js": "bde351586b2fa7a80b7e801e535630b541090725269ddc7e6529c900b491dd27",
}
SIDES = {"left": 42, "right": 72}
CODES = ("1H", "2R", "2U", *("3" + c for c in "CHLOPQST"),
         *(f"4M{i}" for i in range(1, 6)), *(f"5P{i}" for i in range(1, 6)),
         "6D1", *(f"6M{i}" for i in range(2, 6)), *(f"7D{i}" for i in range(2, 6)))
SIZE = 55830
SHA = "9ea74fd52af4bf3cd64bc9138e6616add28402a17ed86491552f2f231bacce56"


def graph():
    data = w.read_file(TOPOLOGY, 34397, "topology")
    w.need(hashlib.sha1(b"blob 34397\0" + data).hexdigest() == GRAPH_BLOB and
           w.sha(data) == GRAPH_SHA, "topology-identity")
    topo = json.loads(data)
    sources, routes = {}, {}
    for side, anchor in SIDES.items():
        prefix = side[0].upper() + "A"
        slots = {prefix + c: anchor + i for i, c in enumerate(CODES)}
        edges = [j for j in topo["joints"] if j["source"] == side]
        by_child = {j["child"]: j for j in edges}
        w.need(len(by_child) == len(edges) and slots.keys() <= by_child.keys(), "topology-bodies")
        sources[side] = topo["source_hashes"][side]
        for role, slot in slots.items():
            if slot == anchor:
                continue
            # Joint names do not always spell out the actual socket parent.
            # Keep both original edges across the one invisible thumb frame.
            link, path = role, []
            while True:
                joint = by_child[link]
                path.append({k: joint[k] for k in ("joint", "parent", "child")})
                link = joint["parent"]
                if link in slots:
                    break
                w.need(link == prefix + "4M1_PHANT" and role == prefix + "4M1" and
                       len(path) == 1, "missing-placement")
            routes[slot] = dict(side=side, role=role, parent=slots[link],
                                ray=int(role[-1]) if role[-1].isdigit() else None,
                                path=path[::-1])
        for slot in range(anchor + 1, anchor + 30):
            parent, seen = slot, set()
            while parent != anchor:
                w.need(parent not in seen and routes[parent]["side"] == side, "parent-route")
                seen.add(parent)
                parent = routes[parent]["parent"]
    w.need(len(routes) == 58 and sum(len(d["path"]) for d in routes.values()) == 60, "routes")
    return sources, routes


def project(folder):
    w.need(folder.is_dir() and not folder.is_symlink(), "source-dir")
    sources, routes = graph()
    e = w.evidence()
    raw = w.source(e, folder, "c05ShellBlob")
    data = w.member(raw, w.C05_ZIP, 19, "replay-data.js", w.C05_JS)
    w.table(data, e)
    first = data["frames"][0]
    w.need(data["modelRevision"] == 5 and len(data["frames"]) == 337 and
           first["t"] == first["pelvisDropMm"] == 0 and len(first["matrices"]) == 160,
           "c05-stance")
    rows = []
    for side, anchor in SIDES.items():
        for offset, code in enumerate(CODES):
            slot = anchor + offset
            m = data["meshes"][slot]
            key = json.loads(m["id"])
            role = side[0].upper() + "A" + code
            w.need(len(key) == 6 and key[:4] == ["AAH", side, role, None] and key[-1] == "mesh"
                   and m["mirrorZ"] is (side == "left") and m["group"] == ("arm" if offset < 3 else "hand")
                   and m["geometry"] == data["meshes"][SIDES["right"] + offset]["id"], "instance")
            if not offset:  # Humeral placement supplied by the pinned upstream projection.
                continue
            world = first["matrices"][slot]
            w.need(len(world) == 16 and np.isfinite(world).all(), "placement")
            rows.append(dict(slot=slot, **routes[slot], mesh=m, world=world))
    w.need(len({tuple(r["world"]) for r in rows}) == 58, "placements")
    prefix = b"window.CT_REPLAY.geometry.push("
    with ZipFile(io.BytesIO(raw)) as z:
        report = z.read("mvp-report.json")
        w.need(w.sha(report) == shoulder.REPORT, "report")
        doc = json.loads(report)
        w.need(doc["motionSha256"] == w.C05_JS and doc["upperAssetManifestSha256"] == shoulder.ASSETS
               and doc["mode"] == "mvp11-frontal-chain-c05" and doc["frames"] == 337, "upper-lineage")
        for name, expected in CHUNKS.items():
            part = z.read(name)
            w.need(w.sha(part) == expected and part.startswith(prefix) and part.endswith(b");\n"),
                   "geometry-member")
            for item in json.loads(b"[" + part[len(prefix):-3] + b"]"):
                for r in rows:
                    if item["id"] != r["mesh"]["geometry"]:
                        continue
                    w.need("buffer" not in r, "duplicate-buffer")
                    hashes = shoulder.buffer(item, r["mesh"]["mirrorZ"])
                    w.need(hashes["indices"] is not None, "index")
                    r["buffer"] = dict(chunk=name, chunkSha256=expected, **hashes)
    w.need(all("buffer" in r for r in rows) and len({r["buffer"]["rawXYZ"] for r in rows}) == 29
           and len({r["buffer"]["localXYZ"] for r in rows}) == 58, "buffers")
    return w.canonical(dict(schema="engine01.par-forearm-hand/1", builder=e["builderCommit"],
                            c05=e["c05Commit"], blob=e["c05ShellBlob"], archive=w.C05_ZIP,
                            replay=w.C05_JS, report=shoulder.REPORT, upperManifest=shoulder.ASSETS,
                            table=e["meshTableSha256"], modelRevision=5, axes=e["axes"],
                            units=e["units"], layout=e["matrixLayout"], upper=shoulder.UPPER_SHA,
                            topology=dict(commit=GRAPH_COMMIT, blob=GRAPH_BLOB, sha256=GRAPH_SHA,
                                          sources=sources), placements=rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(allow_abbrev=False, description=__doc__)
    parser.add_argument("--source-dir", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    try:
        w.need(not args.out.resolve().is_relative_to(HERE.parents[1]), "private-output")
        payload = project(args.source_dir)
        w.need(len(payload) == SIZE and w.sha(payload) == SHA, "projection-identity")
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
        with os.fdopen(os.open(args.out, flags, 0o600), "wb") as dest:
            dest.write(payload)
        print(json.dumps(dict(bytes=len(payload), sha256=w.sha(payload))))
    except w.Reject as exc:
        raise SystemExit(str(exc)) from None
    except (OSError, ValueError):
        raise SystemExit("source-or-output") from None
