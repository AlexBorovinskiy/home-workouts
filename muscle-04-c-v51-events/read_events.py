"""Stand-alone reader for a private slice of the frozen C v5.1 archive.

Python 3.11+ and NumPy only. Checks byte and index bindings. No motion metrics.
"""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import struct
from zipfile import ZipFile

import numpy as np

PARENT = "bd8dac7ceeb075f50e207fe9c5d607698779417afda23b336c68016f223d5a1c"
COMMIT = "13c9d8f3acce4a253ec18038a5bd665cba0ceb8b"
CLOCK = "10a7b47df7329c7d2a34aecdf2bd4bbadf8e70ae0f3e214d29862636aa8365fa"
BINDINGS = "2c13c8443221161c77dadc4006d9faca89b8884ebdd8fdbcf995f86eeb42f65b"
SCHEMA = "muscle-04/c-v51-events/1"
GM, GL = "gastroc_med", "gastroc_lat"
TARGETS = {GM: [2242, 71, 1], GL: [2335, 73, 30]}
WINDOWS = {"down_"+GM: 91, "down_"+GL: 100, "up_"+GL: 207, "up_"+GM: 216}
HOLD = ["k154", "h2"]
BIND = ("time", "index", "alpha", "kind", "source", "representative", "input_sha256")
VERTICES = 2562


def check(test, message):
    if not test:
        raise ValueError(message)


def sha(raw):
    return sha256(raw).hexdigest()


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def stamp(obj):
    return sha(canonical(obj))


def metadata(obj):
    return stamp({k: v for k, v in obj.items() if k != "sha256"})


def clocks(poses):
    rows = sorted([[p["parent_index"], sid, *(p[k] for k in BIND)] for sid, p in poses.items()])
    check(len(rows) == 62 and stamp(rows) == CLOCK, "time-or-pose")
    for sid, p in poses.items():
        check(sid == p["id"] and float(p["time"]).hex() == p["time_hex"] and
              float(p["alpha"]).hex() == p["alpha_hex"], "clock-bits")
        check(len(p["tibia"]) == 16 and stamp(p["tibia"]) == p["tibia_sha256"], "tibia")
        check(sha(struct.pack("<16d", *p["tibia"])) == p["tibia_f64le_sha256"], "tibia-bits")
        check(metadata(p) == p["sha256"], "pose-bytes")


def key(i):
    return f"k{i:03d}"


def half(i):
    return f"m{i:03d}"


def partition(pair, pivot, selected):
    """Return the other member of a bisection. No recomputation of the ranking."""
    a, b = pair
    l, r = [a, pivot], [pivot, b]
    check(selected in (l, r), "split-identity")
    return r if selected == l else l


def schedule(events, poses):
    """Check that every saved bracket, sibling and adjacent control names the right rows."""
    check(set(events) == set(WINDOWS), "event-list")
    wanted = {mesh: set(HOLD) for mesh in TARGETS}
    for name, i in WINDOWS.items():
        case, mesh = events[name], name.split("_", 1)[1]
        check(case["head"] == mesh and case["target"] == TARGETS[mesh], "event-id")
        pair = [key(i), key(i+1)]
        check(case["keys"] == pair and len(case["levels"]) == 9, "key-interval")
        sides = [[key(i-1), key(i)], [key(i+1), key(i+2)]]
        halves = [[half(i-1), key(i)], [key(i+1), half(i+1)]]
        check(case["adjacent_keys"] == sides and case["adjacent_halves"] == halves, "controls")
        expected = {s for x in sides+halves for s in x}
        for j, level in enumerate(case["levels"]):
            pivot = level["pivot"]
            left, right, middle = (poses[x] for x in (*pair, pivot))
            check(middle["time"] == (left["time"]+right["time"])/2, "split-time")
            check(level["level"] == j and (pivot == half(i) if j == 0 else
                  pivot.startswith(f"b{j-1}_{i:03d}_")), "split-index")
            check(level["control"] == partition(pair, pivot, level["event"]), "control-pair")
            pair = level["event"]
            expected.add(pivot)
        ordered = sorted(expected, key=lambda s: poses[s]["parent_index"])
        first = poses[ordered[0]]["parent_index"]
        check(len(ordered) == 15 and ordered == case["window"] and
              [poses[s]["parent_index"] for s in ordered] == list(range(first, first+15)),
              "window-coverage")
        wanted[mesh].update(expected)
        check(metadata(case) == case["sha256"], "event-bytes")
    check(set.union(*wanted.values()) == set(poses), "pose-list")
    return wanted


class Events:
    """The manifest and ordinary NPY files are sufficient even without this convenience API."""
    def __init__(self, source, expected_sha256):
        raw = source if isinstance(source, bytes) else Path(source).read_bytes()
        check(sha(raw) == expected_sha256, "zip-hash")
        with ZipFile(BytesIO(raw)) as arc:
            doc = self.manifest = json.loads(arc.read("manifest.json"))
            check(doc["schema"] == SCHEMA and doc["parent_sha256"] == PARENT
                  and doc["parent_commit"] == COMMIT, "parent-hash")
            files = doc["files_sha256"]
            check(arc.namelist() == sorted([*files, "manifest.json"]), "file-list")
            self._arrays, stacks = {}, {}
            for name, digest in files.items():
                buf = arc.read(name)
                check(sha(buf) == digest, "member-hash")
                if name.endswith(".npy"):
                    x = np.load(BytesIO(buf), allow_pickle=False)
                    check(x.flags.c_contiguous and x.dtype.str in {"|b1", "<i4", "<f4", "<f8"},
                          "field-type")
                    x.setflags(write=False)
                    stacks[name] = x
            slots = {(name, i) for name, x in stacks.items() for i in range(len(x))}
            for ident, tag in doc["blocks"].items():
                where = tag["file"], tag["index"]
                check(where in slots, "block-index")
                slots.remove(where)
                x = stacks[where[0]][where[1]]
                spec = dict(dtype=x.dtype.str, shape=list(x.shape), sha256=sha(x.tobytes()))
                check(stamp(spec) == ident and tag == dict(spec, file=where[0], index=where[1]),
                      "block-hash")
                self._arrays[ident] = x
            check(not slots, "unused-slice")
        self.poses, self.events, self.rows = doc["poses"], doc["events"], doc["rows"]
        self.hold = doc["hold"]
        check(self.hold == HOLD, "hold-pair")
        clocks(self.poses)
        wanted = schedule(self.events, self.poses)
        self._used = set()
        check(set(self.rows) == set(doc["topology"]) == set(TARGETS), "head-list")
        for mesh, expected in wanted.items():
            check(set(self.rows[mesh]) == expected, "scope")
            topo = doc["topology"][mesh]
            ids = self._field(topo, "ids", "<i4", (VERTICES, 3))
            target = TARGETS[mesh]
            check(topo["target"] == target and ids[target[0]].tolist() == target
                  and np.array_equal(ids[:, 0], np.arange(VERTICES)), "vertex-id")
            f = self._field(topo, "local_F", "<i4", (6, 3))
            check(len(set(topo["face_ids"])) == 6 and (f == target[0]).any(1).all()
                  and f.min() >= 0 and f.max() < VERTICES, "local-face-id")
            for k in ("cap", "junction", "fixed_rim"):
                self._field(topo, k, "|b1", (VERTICES,))
            check(metadata(topo) == topo["sha256"], "topology-bytes")
            for sid in expected:
                rec = self.rows[mesh][sid]
                check(rec["id"] == sid and rec["head"] == mesh and
                      rec["pose_sha256"] == self.poses[sid]["sha256"], "row-id")
                self._field(rec, "V", "<f4", (VERTICES, 3))
                self._field(rec, "C", "<f8", (82, 3))
                self._field(rec, "V64", "<f8", (VERTICES, 3))
                self._field(rec, "V32", "<f4", (VERTICES, 3))
                self._field(rec, "touched", "|b1", (VERTICES,))
                for stage in rec["trace"]:
                    check(stage["step"]["mesh"] == mesh and metadata(stage) == stage["sha256"],
                          "trace-head")
                    self._field(stage, "fields", "<f8", (4, VERTICES))
                check(metadata(rec) == rec["sha256"], "row-bytes")
        check(self._used == self._arrays.keys() == doc["blocks"].keys(), "excess-blocks")
        check(stamp({k: v for k, v in doc.items() if k != "files_sha256"}) == BINDINGS,
              "parent-binding")

    def _field(self, record, field, dtype, shape):
        name = record[field]
        x = self._arrays[name]
        self._used.add(name)
        check(x.dtype.str == dtype and x.shape == shape, "field-layout")
        return x

    def data(self, mesh, sid):
        """V, V64, V32 in world metres. C holds the source centreline, not V."""
        row = self.rows[mesh][sid]
        topo = self.manifest["topology"][mesh]
        out = {k: self._arrays[row[k]] for k in ("V", "C", "V64", "V32", "touched")}
        for k in ("ids", "local_F", "cap", "junction", "fixed_rim"):
            out[k] = self._arrays[topo[k]]
        out["face_ids"] = topo["face_ids"]
        out["pose"] = self.poses[sid]
        out["tibia"] = np.reshape(out["pose"]["tibia"], (4, 4), order="F")
        out["trace"] = [dict(source=t, fields=self._arrays[t["fields"]]) for t in row["trace"]]
        out["focus_weights"] = row["focus_weights"]
        return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("sha256")
    args = parser.parse_args()
    archive = Events(args.file, args.sha256)
    print(len(archive.events), "windows,", len(archive.poses), "times,",
          sum(map(len, archive.rows.values())), "head/time rows,",
          len(archive.manifest["blocks"]), "verified blocks")
