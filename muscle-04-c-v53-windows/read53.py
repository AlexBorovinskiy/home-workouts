"""Read-only self-contained v5.3 window decoder. Python 3.11+ and NumPy. No solver."""
from hashlib import sha256
from io import BytesIO
import argparse
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np

HERE = Path(__file__).resolve().parent
if not (HERE/"read_cycle.py").is_file():
    sys.path.insert(0, str(HERE.parent/"muscle-04-c-cycle-v51"))
from read_cycle import (ADAPTER, C_SHA, SCENE, Cycle, HEADS, NAMES, STATIC,
                        check, canonical, digest, bit_equal, fingerprint)

CONTROL = "5779f3a24d01f6c4d85fbb51519c3b3971d7ab58425d943c80a1a23842c5c4b1"
METHOD = "ad015a4d24da3e31b63e8769153e287afc8d1e33"
BLOB = "bdf20635ee79a681cd71f8c1531ae9e877f2b70b7a2a80afbe5382428f15260b"
HOLD = [2.000001, 2.125, 2.25, 2.375, 2.499999, 2.5]
INTERVALS = (76, 91, 94, 139, 150, 153, 154, 157, 168, 213, 216, 231)


def clock(p, table):
    s, i, t = p["id"], p["index"], p["time"]
    check(i in range(309) and np.isfinite(t), "index")
    if p["kind"] == "key":
        check(s == f"k{i:03d}" and t == table[i][0] and p["alpha"] == 0, "key")
    elif p["kind"] == "hold":
        check(i == 154 and t in HOLD and s == "h"+str(HOLD.index(t)) and p["alpha"] == 0, "hold")
    else:
        check(i in INTERVALS and p["kind"] == "interpolated", "interval")
        a, b = table[i][1] or table[i][0], table[i+1][0]
        check(a < t < b and (t-a)/(b-a) == p["alpha"], "clock")
    check(p["source"] == ("interpolated-pose" if p["alpha"] else "python-key"), "source")


def checked_slot(array, idx):
    check(1 <= idx <= 2560 and array[idx].tolist() == [idx, (idx-1)//32+1, (idx-1) % 32], "slot")


def blocks(file, expected):
    data = file if isinstance(file, bytes) else Path(file).read_bytes()
    check(digest(data) == expected, "zip-receipt")
    with ZipFile(BytesIO(data)) as z:
        doc = json.loads(z.read("manifest.json"))
        hashes = doc["files_sha256"]
        check(z.namelist() == sorted(["manifest.json", *hashes]), "archive-members")
        files = {name: z.read(name) for name in hashes}
        check(all(digest(files[name]) == value for name, value in hashes.items()), "block-hash")
    return doc, files


class Windows53:
    array = Cycle.array
    series = Cycle.series
    neighbour = Cycle.neighbour

    def __init__(self, path, sha):
        doc, files = self.manifest, self.files = blocks(path, sha)
        op = doc["contract"]
        check(op["schema"] == "muscle-04/exact-C-v53-windows-1" and op["method"] == METHOD
              and op["method_sha256"]["triceps_contact.py"] == BLOB
              and op["source_sha256"] == C_SHA and op["C"] == SCENE and op["control_sha256"] == CONTROL
              and op["control_commit"] == "da18e6433150eb55a9ed1ab51435f836ef8b098a"
              and op["adapter"] == ADAPTER and tuple(op["order"]) == NAMES[:3] and
              op["player_changes"] is False and op["emulation"] is False, "contract")
        self.poses = {p["id"]: p for p in doc["poses"]}
        self.ids = list(self.poses)
        self.run = json.loads(files["run.json"])
        self.grid = self.run["binding"]["grid"]
        self.common = set(self.grid["common"])
        self.selected = set(doc["selected"])
        self.targets = tuple(doc["neighbours"])
        self.views = json.loads(files["views.json"])
        self.report = json.loads(files["summary.json"])
        self._arrays = {}
        table = doc["clock"]
        check(len(table) == 309 and table[154] == [2., 2.5], "hold-clock")
        check(len(self.common) == 331 and self.common <= set(self.ids)
              and len(self.ids) == len(doc["poses"]) == len(self.grid["all"])
              and len(self.grid["base"]) == 525 and 525 <= len(self.ids) <= 735, "count")
        stamps = []
        for p, ref in zip(doc["poses"], self.grid["all"], strict=True):
            clock(p, table)
            check({k: p[k] for k in ref} == ref, "pose")
            stamps.append(p["time"])
        check(stamps == sorted(set(stamps)), "time-order")
        expected_keys = {f"k{i:03d}" for i in {0, 308, *INTERVALS, *(j+1 for j in INTERVALS)}}
        check({s for s in self.ids if self.poses[s]["kind"] == "key"} == expected_keys
              and [p["time"] for p in doc["poses"] if p["kind"] == "hold"] == HOLD, "grid")
        check(self.selected <= set(self.ids) and len(self.targets) == 27
              and {"tibialis_post", "tibia", "fibula"} <= set(self.targets)
              and all(set(v["times"]) <= self.selected for v in self.views.values()), "context")
        check(op == self.report["contract"] == self.run["binding"]["contract"]
              and all(digest(files[k]) == v for k, v in self.report["members"].items())
              and digest(files["selection.json"]) == self.run["selection"]
              and digest(files["screen.json"]) == json.loads(files["selection.json"])["screen"],
              "report-chain")

    def surface(self, sid, name, mode="F64", version="v53"):
        check(version == "v53" or (version == "v52" and sid in self.common), "no-archived-result")
        if mode == "C" or version == "v53" or name not in HEADS:
            return Cycle.surface(self, sid, name, mode)
        check(mode in ("F32", "F64"), "precision")
        row = Cycle.surface(self, sid, name, "C")
        v = self.series(sid, f"v52/{name}/V64")
        row["V"] = v if mode == "F64" else v.astype("<f4")
        row["V"].setflags(write=False)
        row["touched"] = self.series(sid, f"v52/{name}/touched")
        return row

    def delta(self, sid, k, mode="F64", version="v53", local=True):
        ref = self.surface(sid, k, "C")["V"]
        final = self.surface(sid, k, mode, version)["V"]
        d = (final.astype(float)-ref)*1000.
        if local:
            r = np.reshape(self.poses[sid]["body_to_world"]["tibia"], (4, 4), order="F")[:3, :3]
            d = d @ r
        return d

    def step(self, a, b, k, mode="F64", version="v53", local=True):
        x, y = [self.delta(s, k, mode, version, local) for s in (a, b)]
        return np.linalg.norm(y-x, axis=1)

    def stages(self, sid, k, version="v53"):
        for step in self.manifest["history"][version][sid][k]:
            value = self.series(step["index"], version+"/fields")
            check(digest(value.tobytes()) == step["sha256"], "trace-block")
            yield step["meta"], value

    def probes(self, sid, version="v53"):
        return json.loads(self.files[f"probes/{version}/{sid}.json"])

    def verify(self):
        doc = self.manifest
        reps = self.run["binding"]["reps"]
        jobs = self.run["binding"]["jobs"]
        check(len(set(reps.values())) == len(jobs) == len(set(jobs))
              and set(jobs) == set(reps.values()) and set(reps) == set(self.ids), "reuse")
        seen = {}
        for s, p in self.poses.items():
            h = sha256(canonical([doc["input_contract"], p["profile"], p["body_to_world"]]))
            ach = self.surface(s, "achilles", "C")["V"]
            parts = {}
            for k in NAMES:
                ref = self.surface(s, k, "C")
                for f in (*STATIC, "V", "C"):
                    h.update(ref[f].tobytes())
                layout = doc["topology"][k]
                check(fingerprint(p, k, ref) == p["binding_sha256"][k]
                      and digest(ref["V"].tobytes()) == p["source_float32_sha256"][k]
                      and digest(ref["F"].tobytes()) == layout["faces_int32_sha256"]
                      and layout["count"] == ref["count"], "input-row")
                left, right = np.asarray(layout["rim_to_achilles"]).T
                check(np.array_equal(left, np.flatnonzero(ref["fixed_rim"])) and
                      bit_equal(ref["V"][left], ach[right]), "rim")
                center = ref["C"][0 if k == "achilles" else -1].astype("<f4")
                check(bit_equal(ref["V"][layout["cap_center_slot"]], center)
                      and bit_equal(ref["V"][layout["join_slot"]], np.array(p["profile"]["join"], "<f4")),
                      "cap-center")
                if k != "achilles":
                    at_end = (ref["ids"][:, 1] == layout["cap_ring"]) & (ref["ids"][:, 2] >= 0)
                    parts[k] = dict(zip(map(tuple, layout["cap_points"]), ref["V"][at_end], strict=True))
                if k not in HEADS:
                    continue
                lock = ref["cap"] | ref["fixed_rim"] | (ref["ids"][:, 2] < 0)
                check(len(ref["V"]) == 2562 and np.count_nonzero(lock) >= 33
                      and np.array_equal(ref["ids"][:, 0], np.arange(2562)), "head-ids")
                for j in (1531, 1425, 1593, 2218, 2250, 2286):
                    checked_slot(ref["ids"], j)
                for label in ("v53", "v52") if s in self.common else ("v53",):
                    hashes = p["results"][label][k]
                    for mode in ("F64", "F32"):
                        obj = self.surface(s, k, mode, label)
                        out = obj["V"]
                        check(digest(out.tobytes()) == hashes[mode] and digest(obj["touched"].tobytes()) ==
                              hashes["touched"] and np.isfinite(out).all(), "result")
                        check(bit_equal(out[lock], ref["V"][lock].astype(out.dtype)) and
                              not obj["touched"][lock].any(), "protected")
                        if s in ("k000", "k308"):
                            check(bit_equal(out, ref["V"].astype(out.dtype)), "standing")
                    if s in doc["history"][label]:
                        for n, (meta, fields) in enumerate(self.stages(s, k, label), 1):
                            check(meta["mesh"] == k and n == meta["iteration"]
                                  and fields.shape == (6, 2562), "history")
            for i, j, n in ((0, 1, 5), (0, 2, 5), (1, 2, 7)):
                a, b = parts[NAMES[i]], parts[NAMES[j]]
                overlap = a.keys() & b.keys()
                check(len(overlap) == n and all(bit_equal(a[v], b[v]) for v in overlap), "partition")
            check(h.hexdigest() == p["input_sha256"] == self.run["binding"]["input_sha256"][s], "input")
            r = reps[s]
            check(seen.setdefault(p["input_sha256"], r) == r and reps[r] == r and
                  self.poses[r]["input_sha256"] == p["input_sha256"] and
                  self.poses[r]["results"]["v53"] == p["results"]["v53"], "alias")
            if s in self.selected:
                for name in self.targets:
                    obj = self.neighbour(s, name)
                    check(digest(obj["V"].tobytes()) == doc["scene_hashes"][s][name] and
                          digest(obj["F"].tobytes()) == doc["neighbours"][name]["F_sha256"], "scene")
        for a, b in [("k000", "k308")]+[("k154", f"h{i}") for i in range(6)]:
            for field in ("input_sha256", "results"):
                check(self.poses[a][field] == self.poses[b][field], "repeat")
        return len(self.ids)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("packet")
    parser.add_argument("sha256")
    args = parser.parse_args()
    w = Windows53(args.packet, args.sha256)
    print("verified", w.verify(), "common", len(w.common), "with context", len(w.selected))
    for tag, t in w.grid["tracks"].items():
        u = t["levels"][-1]
        print(tag, t["id"], "v52/v53 + sibling, mm",
              [[w.step(*u[role], t["head"], version=v)[t["id"]] for role in ("pair","sibling")]
               for v in ("v52","v53")])
