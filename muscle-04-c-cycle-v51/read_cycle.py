"""Standalone private cycle reader. Python 3.11+, NumPy. No repository or solver required."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np

NAMES = ("soleus", "gastroc_med", "gastroc_lat", "achilles")
HEADS = NAMES[1:3]
STATIC = ("ids", "F", "fixed_rim", "cap", "junction")
SCHEMA = "muscle-04/c-exact-v51-cycle-1"
C_SHA = "7a68a329ecfe36fa97ba96e456d1bc366f0dd8c5a5954c5b49dfd9d4b687bc59"
REFERENCE = "e3982a46f4485d9f4e50a5dac548dcfe9158f54a3aa4f116b992ffd0c863f78e"
METHOD = "cf56ccc54e95c306f9ffb8e3a835a5b145cae406"
ADAPTER = "7fa4a9efa13da5e8772acf5454bc08a6cc5a5a6e"
PLAN = "19f2542cb86ad721bed79f95ed97ec394415a71b"
SCENE = "fabc8abd140aec7fc0086b4e71e38db05b26c540"


def check(ok, label):
    if not ok:
        raise ValueError(label)


def digest(raw):
    return sha256(raw).hexdigest()


def canonical(value):
    return json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()


def bit_equal(x, y):
    return x.shape == y.shape and x.dtype == y.dtype and x.tobytes() == y.tobytes()


def restore(lanes, shape, dtype):
    """Inverse of byte shuffle and temporal XOR. No numerical reconstruction."""
    dt = np.dtype(dtype)
    check(dt.str in ("<i4", "<f4", "<f8", "|b1") and lanes.dtype == np.uint8, "dtype")
    check(lanes.shape == (dt.itemsize, shape[0], int(np.prod(shape[1:]))), "lane-shape")
    data = np.bitwise_xor.accumulate(lanes, axis=1)
    return np.frombuffer(data.transpose(1, 2, 0).tobytes(), dtype=dt).reshape(shape)


def fingerprint(pose, name, row):
    h = sha256(canonical(["muscle-04/c-display-base-v1", C_SHA, pose["id"], pose["time"],
                          pose["index"], pose["alpha"], name]))
    for k in (*STATIC, "V", "C"):
        h.update(row[k].tobytes())
    return h.hexdigest()


class Cycle:
    def __init__(self, source, expected_sha256):
        data = source if isinstance(source, bytes) else Path(source).read_bytes()
        check(digest(data) == expected_sha256, "external-receipt")
        with ZipFile(BytesIO(data)) as z:
            self.manifest = json.loads(z.read("manifest.json"))
            hashes = self.manifest["files_sha256"]
            check(z.namelist() == sorted([*hashes, "manifest.json"]), "members")
            self.files = {k: z.read(k) for k in hashes}
            check(all(digest(self.files[k]) == v for k, v in hashes.items()), "member-hashes")
        doc = self.manifest
        contract = doc["contract"]
        check(contract["schema"] == SCHEMA and contract["source_sha256"] == C_SHA
              and contract["method"] == METHOD and contract["reference"] == REFERENCE
              and contract["scene"] == SCENE and contract["adapter"] == ADAPTER
              and contract["plan"] == PLAN and tuple(contract["order"]) == NAMES[:3]
              and contract["emulation"] is False, "contract")
        self.poses = {p["id"]: p for p in doc["poses"]}
        self.ids = list(self.poses)
        check(len(self.poses) == len(doc["poses"]) and
              all(x["time"] < y["time"] for x, y in zip(doc["poses"], doc["poses"][1:])), "sequence")
        self.keys = [p["id"] for p in self.poses.values() if p["kind"] == "key"]
        check(self.keys == [f"k{i:03d}" for i in range(309)], "key-order")
        self.selected = [s for s in self.ids if s in doc["selected"]]
        check(set(self.selected) == set(doc["selected"]), "scene-samples")
        self.check_clock()
        self.targets = tuple(doc["neighbours"])
        check(len(self.targets) == 27 and {"tibialis_post", "tibia", "fibula"} <= set(self.targets),
              "neighbour-scope")
        self.report = json.loads(self.files["report.json"])
        check(self.report["contract"] == contract, "report-contract")
        self._arrays = {}

    def check_clock(self):
        keys = [self.poses[k]["time"] for k in self.keys]
        check(keys[154] == 2. and keys[155] > 2.5, "key154")
        hold = []
        for sid, p in self.poses.items():
            i, t = p["index"], p["time"]
            check(0 <= i <= 308, "key-index")
            if p["kind"] == "key":
                check(self.keys[i] == sid and p["alpha"] == 0, "key")
            elif p["kind"] == "hold":
                check(i == 154 and p["alpha"] == 0, "hold")
                hold.append(t)
            else:
                start = 2.5 if i == 154 else keys[i]
                check(p["kind"] == "interpolated" and i < 308 and start < t < keys[i+1]
                      and (t-start)/(keys[i+1]-start) == p["alpha"], "alpha")
            check(p["source"] == ("interpolated-pose" if p["alpha"] else "python-key"), "source")
        check(hold == [2.000001, 2.125, 2.25, 2.375, 2.499999, 2.5], "hold-grid")
        for i in range(308):
            p = self.poses[f"m{i:03d}"]
            check(p["index"] == i and p["time"] == ((2.5 if i == 154 else keys[i])+keys[i+1])/2,
                  "midpoint")

    def array(self, name):
        if name not in self._arrays:
            a = np.load(BytesIO(self.files[name+".npy"]), allow_pickle=False)
            check(isinstance(a, np.ndarray), "numpy-format")
            if name in self.manifest["series"]:
                spec = self.manifest["series"][name]
                a = restore(a, spec["shape"], spec["dtype"])
            a.setflags(write=False)
            self._arrays[name] = a
        return self._arrays[name]

    def series(self, sid, name):
        return self.array(name)[self.manifest["series"][name]["index"][sid]]

    def surface(self, sid, name, mode="F64"):
        """Return V in world metres, F in original zero-based order, C and IDs unchanged."""
        check(sid in self.poses and name in NAMES and mode in ("C", "F64", "F32"), "surface")
        row = {k: self.array(f"topology/{name}/{k}") for k in STATIC}
        row["C"] = self.series(sid, f"original/{name}/C")
        row["count"] = len(row["C"])-1
        if name in HEADS and mode != "C":
            v = self.series(sid, f"corrected/{name}/V64")
            if mode == "F32":
                v = v.astype("<f4")
            row["touched"] = self.series(sid, f"corrected/{name}/touched")
        else:
            v = self.series(sid, f"original/{name}/V")
        v.setflags(write=False)
        row["V"] = v
        return row

    def neighbour(self, sid, name):
        """The matched C auxiliary mesh. Bone transforms use the same original pose matrices."""
        check(sid in self.selected and name in self.targets, "neighbour")
        body = self.manifest["neighbours"][name]["body"]
        f = self.array(f"neighbours/{name}/F")
        if body is None:
            v = self.series(sid, f"neighbours/{name}/V")
        else:
            x = self.array(f"neighbours/{name}/V").astype(float)
            m = np.reshape(self.poses[sid]["body_to_world"][body], (4, 4), order="F")
            v = x @ m[:3, :3].T + m[:3, 3]
        return dict(V=v, F=f)

    def audit(self, sid):
        return self.report["audit"][self.poses[sid]["representative"]]

    def requests(self, sid, name, vertex, iteration=1):
        """Negative input requests in the 5x5 stencil of a chosen ID, before spreading."""
        check(name in HEADS, "head")
        row = self.surface(sid, name, "C")
        check(0 <= vertex < len(row["V"]), "vertex")
        ring, slot = row["ids"][vertex, 1:]
        check(1 <= ring < row["count"] and slot >= 0, "pole")
        history = self.report["history"][self.poses[sid]["representative"]]
        for j, event in enumerate(history["steps"]):
            if event["mesh"] == name and event["iteration"] == iteration:
                need = self.array("trace/fields")[history["offset"]+j, 0]
                r, s = row["ids"][:, 1:].T
                distance = np.minimum((s-slot) % 32, (slot-s) % 32)
                ids = np.flatnonzero((abs(r-ring) <= 2) & (s >= 0) & (distance <= 2) & (need < 0))
                return [dict(id=int(i), ring=int(r[i]), slot=int(s[i]), log_radius=float(need[i]))
                        for i in ids]
        return []

    def verify(self, check_scene=True):
        """Per-row raw bindings, corrected hashes, protected bytes and paired caps."""
        doc = self.manifest
        for sid, p in self.poses.items():
            ach = self.surface(sid, "achilles", "C")["V"]
            h = sha256(canonical([doc["contract"], p["profile"], p["body_to_world"]]))
            parts = {}
            for name in NAMES:
                x = self.surface(sid, name, "C")
                for field in (*STATIC, "V", "C"):
                    h.update(x[field].tobytes())
                check(fingerprint(p, name, x) == p["binding_sha256"][name], "C-row")
                check(digest(x["V"].tobytes()) == p["source_float32_sha256"][name], "C-V")
                layout = doc["topology"][name]
                check(digest(x["F"].tobytes()) == layout["faces_int32_sha256"]
                      and x["count"] == layout["count"], "topology")
                rim, target = np.asarray(layout["rim_to_achilles"]).T
                check(np.array_equal(rim, np.flatnonzero(x["fixed_rim"])) and
                      bit_equal(x["V"][rim], ach[target]), "rim")
                center = x["C"][0 if name == "achilles" else -1].astype("<f4")
                check(bit_equal(x["V"][layout["cap_center_slot"]], center), "cap-center")
                if name != "achilles":
                    ids = np.flatnonzero((x["ids"][:, 1] == layout["cap_ring"]) & (x["ids"][:, 2] >= 0))
                    parts[name] = dict(zip(map(tuple, layout["cap_points"]), x["V"][ids], strict=True))
                check(bit_equal(x["V"][layout["join_slot"]], np.asarray(p["profile"]["join"], "<f4")),
                      "join")
                if name in HEADS:
                    fixed = x["cap"] | x["fixed_rim"] | (x["ids"][:, 2] < 0)
                    for prec in ("F64", "F32"):
                        y = self.surface(sid, name, prec)
                        check(np.isfinite(y["V"]).all()
                              and digest(y["V"].tobytes()) == p["final_sha256"][name][prec], "corrected")
                        check(bit_equal(y["V"][fixed], x["V"][fixed].astype(y["V"].dtype))
                              and not y["touched"][fixed].any(), "locked")
                        if sid == "k000":
                            check(bit_equal(y["V"], x["V"].astype(y["V"].dtype)), "standing")
            check(h.hexdigest() == p["input_sha256"] == self.audit(sid)["input_sha256"], "whole-input")
            for i, j, n in ((0, 1, 5), (0, 2, 5), (1, 2, 7)):
                a, b = parts[NAMES[i]], parts[NAMES[j]]
                overlap = a.keys() & b.keys()
                check(len(overlap) == n and all(bit_equal(a[v], b[v]) for v in overlap), "partition")
            rep = self.poses[p["representative"]]
            check(p["input_sha256"] == rep["input_sha256"] and
                  p["final_sha256"] == rep["final_sha256"], "alias")
            if check_scene and sid in self.selected:
                for name in self.targets:
                    n = self.neighbour(sid, name)
                    prior = self.report["neighbours"][sid][name]
                    check(digest(n["F"].tobytes()) == prior["F_sha256"]
                          and digest(n["V"].tobytes()) == prior["V_sha256"], "matched-neighbour")
        pairs = [("k000", "k308")]+[("k154", sid) for sid in self.ids if self.poses[sid]["kind"] == "hold"]
        for a, b in pairs:
            for k in NAMES:
                for mode in ("C", "F64", "F32"):
                    x, y = self.surface(a, k, mode), self.surface(b, k, mode)
                    for field in ("V", "C", *STATIC):
                        check(bit_equal(x[field], y[field]), "closure-hold")
                    if "touched" in x:
                        check(bit_equal(x["touched"], y["touched"]), "hold-mask")
        return len(self.ids)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("sha256")
    parser.add_argument("--without-scene", action="store_true")
    args = parser.parse_args()
    data = Cycle(args.file, args.sha256)
    print(len(data.keys), "keys,", data.verify(not args.without_scene), "checked samples,",
          len(data.selected), "matched neighbour sets in package")
