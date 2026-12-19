"""Portable private data reader. Requires read_cycle.py from the package and NumPy, no solver."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from read_cycle import (ADAPTER, C_SHA, SCENE, Cycle, HEADS, NAMES, STATIC, canonical,
                        check, digest, fingerprint)

METHOD52 = "46121287059efde42025a4f55d9a7fc5d7e28da0"
PARENT = "bd8dac7ceeb075f50e207fe9c5d607698779417afda23b336c68016f223d5a1c"
SMALL = "8bd30e7fb1afb80be36e75e9fe9cdf4fdfdaca06bf12105553d3a494a58c4e60"
SCHEMA = "muscle-04/exact-C-v52-windows-1"
TARGETS = dict(zip(HEADS, ([2242, 71, 1], [2335, 73, 30]), strict=True))


def equal(a, b):
    return a.dtype == b.dtype and a.shape == b.shape and a.tobytes() == b.tobytes()


def clock(p, times):
    i, t = p["index"], p["time"]
    check(0 <= i <= 308, "key-index")
    if p["kind"] == "key":
        check(p["id"] == f"k{i:03d}" and t == times[i][0] and p["alpha"] == 0, "key")
    elif p["kind"] == "hold":
        check(i == 154 and 2. < t <= 2.5 and p["alpha"] == 0, "hold")
    else:
        check(p["kind"] == "interpolated" and i < 308, "kind")
        start, end = times[i][1] or times[i][0], times[i+1][0]
        check(start < t < end and (t-start)/(end-start) == p["alpha"], "clock")
    check(p["source"] == ("interpolated-pose" if p["alpha"] else "python-key"), "provenance")


class Windows:
    # Reuse only the pinned v5.1 byte-lane, topology and pose readers; never its cycle validator.
    array = Cycle.array
    series = Cycle.series
    neighbour = Cycle.neighbour

    def __init__(self, source, expected_sha256):
        raw = source if isinstance(source, bytes) else Path(source).read_bytes()
        check(digest(raw) == expected_sha256, "external-receipt")
        with ZipFile(BytesIO(raw)) as z:
            doc = self.manifest = json.loads(z.read("manifest.json"))
            hashes = doc["files_sha256"]
            check(z.namelist() == sorted(["manifest.json", *hashes]), "members")
            self.files = {k: z.read(k) for k in hashes}
            check(all(digest(b) == hashes[k] for k, b in self.files.items()), "member-hashes")
        con = doc["contract"]
        check(con["schema"] == SCHEMA and con["method"] == METHOD52 and con["adapter"] == ADAPTER
              and con["source_sha256"] == C_SHA and con["C"] == SCENE and con["emulation"] is False
              and con["controls"] == PARENT and con["compact"] == SMALL, "contract")
        self.poses = {p["id"]: p for p in doc["poses"]}
        self.ids = list(self.poses)
        self.run = json.loads(self.files["run.json"])
        self.report = json.loads(self.files["report.json"])
        self.grid = self.run["grid"]
        self.events = doc["events"]
        self.selected, self.targets = set(self.ids), set(doc["neighbours"])
        self._arrays = {}
        stamps = [p["time"] for p in doc["poses"]]
        check(self.ids == self.grid["order"] and stamps == sorted(set(stamps))
              and len(self.ids) == len(stamps) and len(self.grid["original"]) == 71, "schedule")
        check(self.run["contract"] == con == self.report["contract"] and
              digest(self.files["run.json"]) == self.report["production"], "report")
        for p in doc["poses"]:
            clock(p, doc["clock"])

    def surface(self, sid, head, mode="F64"):
        """C, F64/F32 (v5.2), v51_64/v51_32 (only at actual control times). Metres."""
        if mode in ("C", "F64", "F32"):
            return Cycle.surface(self, sid, head, mode)
        check(mode in ("v51_64", "v51_32") and sid in self.grid["original"], "no-v51-at-time")
        obj = Cycle.surface(self, sid, head, "C")
        if head in HEADS:
            v = self.series(sid, f"v51/{head}/V64")
            obj["V"] = v if mode == "v51_64" else v.astype("<f4")
            obj["touched"] = self.series(sid, f"v51/{head}/touched")
        return obj

    def stages(self, sid, head, version="v52"):
        check(version in ("v52", "v51") and head in HEADS, "trace-request")
        ref = self.run["representatives"][sid] if version == "v52" else sid
        check(ref in self.manifest["history"][version], "trace-time")
        for item in self.manifest["history"][version][ref][head]:
            fields = self.series(item["index"], version+"/fields")
            check(digest(fields.tobytes()) == item["digest"], "fields")
            yield item["meta"], fields

    def step(self, a, b, head, mode="F64", local=True):
        """All ID-wise changes of the correction vector, in mm, rotated at each separate endpoint."""
        delta = []
        for sid in (a, b):
            src, final = (self.surface(sid, head, tag)["V"] for tag in ("C", mode))
            diff = (final.astype(float)-src)*1000
            matrix = np.reshape(self.poses[sid]["body_to_world"]["tibia"], (4, 4), order="F")
            delta.append(diff @ matrix[:3, :3] if local else diff)
        return np.linalg.norm(delta[1]-delta[0], axis=1)

    def verify(self):
        doc = self.manifest
        for sid, p in self.poses.items():
            control = sid in self.grid["original"]
            h = sha256(canonical([doc["input_contract"], p["profile"], p["body_to_world"]]))
            for head in NAMES:
                ref = self.surface(sid, head, "C")
                for f in (*STATIC, "V", "C"):
                    h.update(ref[f].tobytes())
                check(fingerprint(p, head, ref) == p["binding_sha256"][head]
                      and digest(ref["V"].tobytes()) == p["source_float32_sha256"][head], "input-binding")
                if head not in HEADS:
                    continue
                target = TARGETS[head]
                check(ref["ids"][target[0]].tolist() == target, "identity")
                lock = ref["cap"] | ref["fixed_rim"] | (ref["ids"][:, 2] < 0)
                modes = ["F64", "F32"] + (["v51_64", "v51_32"] if control else [])
                for mode in modes:
                    s = self.surface(sid, head, mode)
                    v = s["V"]
                    check(digest(v.tobytes()) == p["final_sha256"][head][mode]
                          and equal(v[lock], ref["V"][lock].astype(v.dtype)), "output-binding")
                    check(digest(s["touched"].tobytes()) == p["mask_sha256"][head][mode], "mask")
                for label in (["v52", "v51"] if control else ["v52"]):
                    for i, (meta, fields) in enumerate(self.stages(sid, head, label), 1):
                        check(fields.shape == (6 if label == "v52" else 4, len(ref["V"]))
                              and meta["mesh"] == head and meta["iteration"] == i, "stage-order")
            check(h.hexdigest() == p["input_sha256"] == self.run["input_sha256"][sid]
                  == self.report["audit"][sid]["input_sha256"], "whole-input")
            for name in self.targets:
                obj = self.neighbour(sid, name)
                check(digest(obj["F"].tobytes()) == doc["neighbours"][name]["F_sha256"]
                      and digest(obj["V"].tobytes()) == self.report["audit"][sid]["other"][name]["V_sha256"],
                      "scene")
        for a, b in [("k000", "k308")]+[("k154", "h"+str(i)) for i in range(6)]:
            for key in ("input_sha256", "final_sha256", "mask_sha256"):
                check(self.poses[a][key] == self.poses[b][key], "repeat")
        return len(self.ids)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("archive")
    parser.add_argument("sha256")
    args = parser.parse_args()
    data = Windows(args.archive, args.sha256)
    print("Verified rows", data.verify())
    for name, event in data.events.items():
        k = event["head"]
        pair = event["levels"][-1]["event"]
        print(name, "prior interval", "target", event["target"][0])
        for v in ("v51_64", "v51_32", "F64", "F32"):
            x = data.step(*pair, k, v)
            print(v, "target mm", x[event["target"][0]], "maximum mm", x.max(), "ID", x.argmax())
    for label, path in data.grid["paths"].items():
        record = path[-1]
        x = data.step(*record["pair"], record["head"])
        print(label, record["ticks"], "maximum mm", x.max(), "ID", x.argmax())


if __name__ == "__main__":
    main()
