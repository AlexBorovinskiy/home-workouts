"""Shared fixed inputs. C and both archived controls are hash-bound before a new evaluation."""
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
WINDOW = HERE.parent/"muscle-04-c-v52-windows"
sys.path.insert(0, str(WINDOW))
from grid52 import Sample, key
from inputs52 import (Inputs, HEADS, GM, GL, SOL, ci, m, check_source, require, sha,
                      location, same_input, prior_state, CONTRACT as WCONTRACT)
from read_windows import Windows
from cycle_io import Batch
from timeline import HOLD, at
from scene52 import capture, load, world
from capture_cycle import EXTRA_SKINS
from neighbours5 import mesh

PREVIOUS = "55f963f069b8aac9c0f3c02a0f7591aded863ba1"
W_HASH = "a4c3f5d88e27bbb8160d6f3ee52e7ff4cf766a45cfaa2a686decbad3a5e4971e"
CONTRACT = dict(schema="muscle-04/exact-C-v52-cycle-1", operator=WCONTRACT,
                window_commit=PREVIOUS, window_sha256=W_HASH, source_grid="13c9d8f3acce4a253ec18038a5bd665cba0ceb8b",
                phase="diagnostic", force=None, emulation=False, player_changes=False)


def fixed(p):
    return Sample(**{k: p[k] for k in Sample.__annotations__})


def windows():
    w = Windows(os.environ["PRIOR52"], W_HASH)
    require(w.manifest["contract"] == WCONTRACT and len(w.ids) == 247, "window-contract")
    return w


def source_grid(old, stored):
    require(len(old.ids) == 751 and len(stored.ids) == 247, "grid-size")
    common = set(old.ids) & set(stored.ids)
    require(common == set(stored.grid["original"]) and len(common) == 71, "controls")
    for s in common:
        a, b = old.poses[s], stored.poses[s]
        require(fixed(a) == fixed(b) and a["input_sha256"] == b["input_sha256"], "time-overlap")
    items = {s: fixed(p) for s, p in {**old.poses, **stored.poses}.items()}
    order = sorted(items.values(), key=lambda x: x.time)
    require(len(items) == len({s.time for s in order}) == 927 and
            [s.id for s in order if s.kind == "key"] == [key(i) for i in range(309)] and
            tuple(s.time for s in order if s.kind == "hold") == HOLD, "clock-union")
    return order


def packed_scene(w, anchor, sid):
    p = {k: v for k, v in w.poses[sid].items() if k not in ("final_sha256", "mask_sha256")}
    src = {}
    for k in ci.NAMES:
        row = w.surface(sid, k, "C")
        src[k] = ci.Surface(sid, k, **{f: row[f] for f in (*ci.STATIC, *ci.DYNAMIC)})
        for attr in ci.STATIC:
            require(ci.identical(getattr(anchor.surfaces["standing"][k], attr), row[attr]), "old-topology")
    check_source(Batch(anchor.manifest, {sid: src}), p)
    other = {}
    for k in EXTRA_SKINS:
        obj = w.neighbour(sid, k)
        other[k] = mesh(obj["V"], obj["F"])
    return p, src, other


class Study(Inputs):
    def __init__(self, root):
        super().__init__()
        self.root = root
        self.w = windows()
        self.initial = source_grid(self.old, self.w)
        self.grid.original = set(self.old.ids)
        self.data, self.states = {}, {}
        self.window_hashes = {p["input_sha256"] for p in self.w.poses.values()}
        self.active_times = {}
        self.records = []

    def capture_fresh(self, samples):
        tasks = [s for s in samples if s.id not in self.w.poses]
        for start in range(0, len(tasks), 48):
            capture(self, self.root/"scene", tasks[start:start+48])

    def acquire_sample(self, record):
        sid = record.id
        require(sid not in self.poses and record.time not in self.active_times, "duplicate-sample")
        if sid in self.w.poses:
            p, src, other = packed_scene(self.w, self.cap.old, sid)
        else:
            p, src, other = load(self, self.root/"scene", sid)
        require(fixed(p) == record == at(self.cap.clock, p["index"], p["time"], sid), "schedule")
        if sid in self.old.poses:
            self.control(p, src, other)
        self.poses[sid], self.source[sid], self.neighbours[sid] = p, src, other
        self.active_times[p["time"]] = sid
        self.records.append(record)
        digest = p["input_sha256"]
        rep = self.unique.setdefault(digest, sid)
        if rep != sid:
            same_input(p, src, self.poses[rep], self.source[rep])
            for k, obj in other.items():
                require(ci.identical(obj.V, self.neighbours[rep][k].V) and
                        ci.identical(obj.F, self.neighbours[rep][k].F), "alias-scene")
        if digest in self.window_hashes:
            require(rep in self.w.poses, "window-precedence")
        elif rep == sid:
            self.jobs.append(sid)
        self.reps[sid] = rep

    def batch(self, samples, check_cache=False):
        samples = sorted(samples, key=lambda s: s.id not in self.w.poses)
        if check_cache:
            self.capture_fresh(samples)
        for s in samples:
            self.acquire_sample(s)
        subset = {s.id: self.source[s.id] for s in samples}
        doc = dict(self.cap.old.manifest, poses=[self.poses[s.id] for s in samples])
        return Batch(doc, subset)

    def ordered(self):
        return sorted(self.poses, key=lambda sid: self.poses[sid]["time"])

    def signature(self):
        return dict(contract=CONTRACT, samples=[self.poses[s] for s in self.ordered()],
                    jobs=self.jobs, reps=self.reps, unique=len(self.unique))


if __name__ == "__main__":
    q = Study(location())
    require(q.w.verify() == 247, "old-window-check")
    q.capture_fresh(q.initial)
    q.batch(q.initial)
    require(len(q.jobs) == 483 and len(q.unique) == 714, "fresh-scope")
    print("sources-verified", len(q.poses), "different", len(q.unique), "new", len(q.jobs),
          sha(ci.canonical(q.signature())), flush=True)
