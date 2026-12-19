"""Re-export the original player's pose and verify each common frame against the pinned packet."""
from pathlib import Path
import json
import os

from grid53 import (ARCHIVE, CONTRACT, Schedule, FullCycle, Batch, HEADS, at, capture, ci,
                    fixed, location, require, same_input, sha, world)
from capture_cycle import Capture
from scene52 import load
from produce import seal
from cycle_io import signature

GRID_HASH = "7b569f628a3bd7709a904fedf3914ada2b33de556988c8fbc553c0087b6e9032"


class Study:
    def __init__(self, root):
        self.root = root
        self.old = FullCycle(os.environ["OLD52"], ARCHIVE)
        self.grid = Schedule(self.old)
        require(sha(ci.canonical(self.grid.dump())) == GRID_HASH, "initial-plan")
        self.cap = Capture(Path(os.environ["M04_C"]), ci.load_bytes(Path(os.environ["C_BASE"]).read_bytes()))
        self.topo = self.cap.old.manifest["topology"]
        require(ci.canonical(self.cap.clock) == ci.canonical(self.grid.clock)
                and self.topo == self.old.manifest["topology"]
                and self.cap.rim == self.old.manifest["rim_radii_m"], "source-scene")
        self.bones = self.cap.bones()
        self.poses, self.source, self.neighbours = {}, {}, {}
        self.unique, self.reps, self.jobs = {}, {}, []
        self.local, self.data, self.states = {}, {}, {}

    def verify_control(self, s):
        p = self.poses[s]
        old = self.old
        require(p == {k: old.poses[s][k] for k in p}, "time-and-kinematics")
        for k, obj in self.source[s].items():
            saved = old.surface(s, k, "C")
            require(obj.count == saved["count"] and all(ci.identical(saved[f], getattr(obj, f))
                    for f in (*ci.STATIC, *ci.DYNAMIC)), "control-surface")
        for k, obj in world(self, s).items():
            saved = old.neighbour(s, k)
            require(ci.identical(saved["V"], obj.V) and ci.identical(saved["F"], obj.F), "scene-match")

    def acquire(self, records, export=False):
        records = sorted(records, key=lambda p: p.time)
        if export:
            for j in range(0, len(records), 48):
                capture(self, self.root/"scene", records[j:j+48])
        for rec in records:
            s = rec.id
            require(s not in self.poses and self.grid.points[s] == rec, "scope")
            p, src, scene = load(self, self.root/"scene", s)
            require(rec == fixed(p) == at(self.cap.clock, p["index"], p["time"], s), "clock")
            require(p["input_sha256"] == signature(p, src), "source-hash")
            self.poses[s], self.source[s], self.neighbours[s] = p, src, scene
            if s in self.old.poses:
                require(s in self.grid.common, "control-index")
                self.verify_control(s)
            else:
                require(not any(t["time"] == p["time"] for t in self.old.poses.values()), "missed-control")
            r = self.reps[s] = self.unique.setdefault(p["input_sha256"], s)
            if r == s:
                self.jobs.append(s)
            else:
                same_input(p, src, self.poses[r], self.source[r])
                for k, other in scene.items():
                    ref = self.neighbours[r][k]
                    require(ci.identical(other.V, ref.V) and ci.identical(other.F, ref.F), "scene-alias")
        return Batch(dict(self.cap.old.manifest, poses=[self.poses[p.id] for p in records]),
                     {p.id: self.source[p.id] for p in records})

    def ordered(self):
        return sorted(self.poses, key=lambda s: self.poses[s]["time"])

    def binding(self):
        return dict(contract=CONTRACT, jobs=self.jobs, reps=self.reps, grid=self.grid.dump(),
                    input_sha256={s: p["input_sha256"] for s, p in self.poses.items()})

    def baseline(self, export=False):
        batch = self.acquire(self.grid.initial, export)
        digest = sha(ci.canonical(self.binding()))
        if export:
            require(seal(self.root/"base.schedule", self.binding()) == digest, "schedule")
        else:
            require(sha((self.root/"base.schedule").read_bytes()) == digest, "changed-frames")
        return batch


if __name__ == "__main__":
    q = Study(location())
    print("exact C", len(q.grid.initial), "reference samples", len(q.grid.common), flush=True)
    q.baseline(export=True)
    print("bound", len(q.poses), len(q.jobs), sha(ci.canonical(q.binding())), flush=True)
