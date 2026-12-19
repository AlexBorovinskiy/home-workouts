"""Standalone read-only viewer for the private v5.2 cycle. Python 3.11 and NumPy only."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np

HERE = Path(__file__).resolve().parent
if not (HERE/"read_windows.py").exists():
    sys.path[:0] = [str(HERE.parent/name) for name in ("muscle-04-c-v52-windows", "muscle-04-c-cycle-v51")]
from read_cycle import Cycle, HEADS, NAMES, ADAPTER, SCENE, C_SHA, check, digest
from read_windows import Windows, METHOD52, PARENT, SMALL, clock

SCHEMA = "muscle-04/exact-C-v52-cycle-1"
PRIOR = "a4c3f5d88e27bbb8160d6f3ee52e7ff4cf766a45cfaa2a686decbad3a5e4971e"
METHOD_HASH = "0ae9ec8b12ad842b7be29e8782f2560c8c916da2cbe21510d202e40eb887d8fc"


class Members:
    """Bind the ZIP before interpreting anything. Decompress large members only when requested."""
    def __init__(self, file, receipt):
        h = sha256()
        if isinstance(file, bytes):
            h.update(file)
            self.zip = ZipFile(BytesIO(file))
        else:
            with Path(file).open("rb") as stream:
                for chunk in iter(lambda: stream.read(2**20), b""):
                    h.update(chunk)
            self.zip = ZipFile(file)
        check(h.hexdigest() == receipt, "ZIP-receipt")
        self.manifest = json.loads(self.zip.read("manifest.json"))
        self.hashes = self.manifest["files_sha256"]
        self.namelist = self.zip.namelist()
        check(self.namelist == sorted(["manifest.json", *self.hashes]), "members")

    def __getitem__(self, name):
        raw = self.zip.read(name)
        check(digest(raw) == self.hashes[name], "member-"+name)
        return raw

    def verify(self):
        for name, expected in self.hashes.items():
            h = sha256()
            with self.zip.open(name) as stream:
                for chunk in iter(lambda: stream.read(2**20), b""):
                    h.update(chunk)
            check(h.hexdigest() == expected, "member-"+name)
        return len(self.hashes)


class FullCycle(Windows):
    def __init__(self, archive, receipt):
        self.files = Members(archive, receipt)
        doc = self.manifest = self.files.manifest
        contract = doc["contract"]
        op = contract["operator"]
        check(contract["schema"] == SCHEMA and contract["window_sha256"] == PRIOR
              and contract["window_commit"] == "55f963f069b8aac9c0f3c02a0f7591aded863ba1"
              and contract["source_grid"] == "13c9d8f3acce4a253ec18038a5bd665cba0ceb8b"
              and op["method"] == METHOD52 and op["adapter"] == ADAPTER and op["C"] == SCENE
              and op["source_sha256"] == C_SHA and op["controls"] == PARENT and op["compact"] == SMALL
              and op["method_sha256"]["triceps_contact.py"] == METHOD_HASH
              and op["emulation"] is False and contract["player_changes"] is False, "operator")
        self.poses = {p["id"]: p for p in doc["poses"]}
        self.ids = list(self.poses)
        self.keys = [s for s in self.ids if self.poses[s]["kind"] == "key"]
        self.targets = tuple(doc["neighbours"])
        self.selected = set(self.ids)
        self.run = json.loads(self.files["run.json"])
        self.report = json.loads(self.files["report.json"])
        self.grid = self.run["grid"]
        self.selection = json.loads(self.files["selection.json"])
        self.cycle = json.loads(self.files["cycle.json"])
        self.events = self.selection["tracks"]
        self._arrays = {}
        self._probes = None
        stamps = [p["time"] for p in doc["poses"]]
        check(len(stamps) == len(self.poses) == self.cycle["samples"] and stamps == sorted(set(stamps))
              and self.ids == self.grid["order"] and self.keys == [f"k{i:03d}" for i in range(309)]
              and len(self.grid["original"]) == 751 and len(self.grid["windows"]) == 247
              and len(set(self.grid["original"]) | set(self.grid["windows"])) == 927
              and set(self.grid["baseline"]) == set(self.grid["original"]) | set(self.grid["windows"])
              and set(self.grid["baseline"]) <= set(self.ids)
              and set(self.run["representatives"]) == set(self.ids)
              and set(self.events) == set(self.cycle["paths"]), "sequence")
        check(len(self.targets) == 27 and {"tibialis_post", "tibia", "fibula"} <= set(self.targets), "scene")
        check(self.run["contract"] == self.report["contract"] == contract
              and self.files.hashes["run.json"] == self.report["production"]
              and self.files.hashes["selection.json"] == self.cycle["selection"]
              and self.files.hashes["screen.json"] == self.selection["screen"], "provenance")
        for p in doc["poses"]:
            clock(p, doc["clock"])
        Cycle.check_clock(self)

    def probes(self, sid):
        """Rows per test. Columns are probe ID, triangle ID, distance in mm, retained, excluded."""
        if self._probes is None:
            self._probes = json.loads(self.files["probes.json"])
        rep = self.run["representatives"][sid]
        records = self._probes[rep]
        check(records is not None, "no-observer-at-time")
        arr = self.array("inside")
        for step in records:
            record = dict(step)
            for kind in ("vertex", "facet", "reverse"):
                fields = step[kind]
                start, end = fields["span"]
                data = arr[:, start:end].T
                check(digest(data.tobytes()) == fields["sha256"] and
                      int(data[:, 3].sum()) == fields["retained"], "probe-bytes")
                record[kind] = dict(fields, inside=data)
            yield record

    def verify(self):
        self.files.verify()
        n = super().verify()
        by_input = {}
        for s in self.ids:
            p = self.poses[s]
            r = self.run["representatives"][s]
            check(by_input.setdefault(p["input_sha256"], r) == r and r in self.poses
                  and self.poses[r]["input_sha256"] == p["input_sha256"]
                  and self.run["representatives"][r] == r, "alias")
            for k in HEADS:
                for version in ("F64", "F32"):
                    for attr in ("final_sha256", "mask_sha256"):
                        check(p[attr][k][version] == self.poses[r][attr][k][version], "reuse")
        check(len(by_input) == self.cycle["distinct"] and len(self.run["new"]) == self.cycle["new_calls"]
              and len(set(self.run["new"])) == len(self.run["new"])
              and not set(self.grid["windows"]).intersection(self.run["new"]), "scope")
        for s in by_input.values():
            list(self.probes(s))
        return n


def show(artifact):
    print("Time records", len(artifact.ids), "keys", len(artifact.keys), "decisions", len(artifact.events))
    for tag, spec in artifact.events.items():
        k, j = spec["head"], spec["id"]
        pairs = artifact.cycle["paths"][tag]
        a, b = pairs[-1]["pair"]
        x, y = pairs[-1]["sibling"]
        v = artifact.step(a, b, k)
        print(tag, a, b, "ID", j, "dt_us", 1e6*(artifact.poses[b]["time"]-artifact.poses[a]["time"]),
              "target_mm", v[j], "head_max_mm", v.max(), "max_ID", v.argmax(),
              "sibling_mm", artifact.step(x, y, k)[j])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("archive")
    parser.add_argument("sha256")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    data = FullCycle(args.archive, args.sha256)
    if args.verify:
        print("Verified rows", data.verify())
    show(data)
