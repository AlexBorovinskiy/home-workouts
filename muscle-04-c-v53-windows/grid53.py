"""Closed set of source frames, prior brackets, and a dyadic clock inside ten active intervals."""
from dataclasses import asdict
from pathlib import Path
from zipfile import ZipFile
import json
import os
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
BASE = HERE.parent/"muscle-04-c-cycle-v52"
sys.path.insert(0, str(BASE))
from base52 import (Batch, GM, GL, SOL, HEADS, Sample, at, key, ci, fixed, m, require,
                    location, sha, world, same_input, capture)
from read_full import FullCycle, PRIOR
from inputs52 import BLOBS as PRIOR_BLOBS
from cycle_io import ADAPTER

PLAN = "4a064377145c6acd7538ed97b82227b4316f5cd7"
METHOD = "ad015a4d24da3e31b63e8769153e287afc8d1e33"
CONTROL = "da18e6433150eb55a9ed1ab51435f836ef8b098a"
ARCHIVE = "5779f3a24d01f6c4d85fbb51519c3b3971d7ab58425d943c80a1a23842c5c4b1"
BLOBS = dict(PRIOR_BLOBS)
BLOBS["triceps_contact.py"] = "bdf20635ee79a681cd71f8c1531ae9e877f2b70b7a2a80afbe5382428f15260b"
CONTRACT = dict(schema="muscle-04/exact-C-v53-windows-1", plan=PLAN, method=METHOD,
                method_sha256=BLOBS, adapter=ADAPTER, C=ci.REV, source_sha256=ci.C_ZIP,
                initial_export=ci.SAMPLE_SHA256, control_commit=CONTROL, control_sha256=ARCHIVE,
                prior_paths_sha256=PRIOR, order=list(ci.BELLIES), emulation=False, player_changes=False)
WINDOWS = (76, 91, 94, 139, 150, 157, 168, 213, 216, 231)
BORDERS = (153, 154)
UNIT = 1 << 21
LEVELS = 7


def scoped(p):
    return (p["index"] in WINDOWS+BORDERS or p["id"] in ("k000", "k308") or
            (p["kind"] == "key" and p["index"]-1 in WINDOWS+BORDERS))


def old_brackets(w):
    """All older divisions, including alternative 3/8 and 4/8 residuals, on the saved clock."""
    tracks = {}
    for tag, entry in w.events.items():
        if entry["index"] not in WINDOWS:
            continue
        path = w.cycle["paths"][tag]
        tracks[tag] = dict(index=entry["index"], head=entry["head"], id=entry["id"],
                           levels=[{n: item[n] for n in ("pair", "sibling") if n in item} for item in path])
    src = Path(os.environ["W52"])
    require(sha(src.read_bytes()) == PRIOR, "residual-archive")
    with ZipFile(src) as z:
        previous = json.loads(z.read("run.json"))["grid"]["paths"]
    for name, values in previous.items():
        row = values[0]
        i = row["ticks"][0]
        if i not in (91, 216):
            continue
        head = row["head"]
        levels = [{n: item[n] for n in ("pair", "sibling") if n in item} for item in values]
        tracks[name] = dict(index=i, head=head, id=1531 if head == GM else 1425, levels=levels)
    for tag, t in tracks.items():
        for j, item in enumerate(t["levels"]):
            if j:
                old = t["levels"][j-1]["pair"]
                u, v = sorted((item["pair"], item["sibling"]), key=lambda x: w.poses[x[0]]["time"])
                require([u[0], v[1]] == old and u[1] == v[0], "saved-interval")
                a, b, c = [w.poses[s]["time"] for s in (*u, v[1])]
                require(a < b < c and abs((a+c)/2-b) <= 8*np.spacing(c), "saved-bisection")
        require(all(scoped(w.poses[s]) for r in t["levels"] for pair in r.values() for s in pair),
                "saved-bounds")
    return tracks


def time_at(clock, i, tick):
    require(i in WINDOWS and 0 <= tick <= UNIT, "allowed-time")
    a, b = clock[i][0], clock[i+1][0]
    return a+(b-a)*(tick/UNIT)


def tick_of(p, clock):
    tick = round(p.alpha*UNIT)
    t = time_at(clock, p.index, tick)
    require(0 <= tick < UNIT and abs(t-p.time) <= 8*np.spacing(clock[p.index+1][0]), "saved-tick")
    return tick


class Schedule:
    def __init__(self, old):
        self.clock = old.manifest["clock"]
        self.common = [s for s in old.ids if scoped(old.poses[s])]
        self.points = {s: fixed(old.poses[s]) for s in self.common}
        require(len(self.common) == 331 and len(self.clock) == 309 and
                self.clock[154] == [2., 2.5], "control-clock")
        self.tracks = old_brackets(old)
        self.by_tick = {i: {0: key(i), UNIT: key(i+1)} for i in WINDOWS}
        for p in self.points.values():
            if p.index in WINDOWS and p.alpha:
                t = tick_of(p, self.clock)
                require(t not in self.by_tick[p.index], "duplicate-control")
                self.by_tick[p.index][t] = p.id
        self.uniform = {}
        for i in WINDOWS:
            n = 64 if i in (91, 216) else 32
            self.uniform[i] = [self.reserve(i, t) for t in range(0, UNIT+1, UNIT//n)]
        self.initial = self.ordered()
        require(len(self.initial) == len({p.time for p in self.initial}), "time-collision")

    def reserve(self, i, t):
        zone = self.by_tick[i]
        if t not in zone:
            name = f"w{i:03d}_{t:07d}"
            require(name not in self.points, "overlap")
            zone[t] = name
            self.points[name] = at(self.clock, i, time_at(self.clock, i, t), name)
        return zone[t]

    def half(self, i, pair):
        reverse = {s: j for j, s in self.by_tick[i].items()}
        a, b = [reverse[s] for s in pair]
        require(a < b and (a+b) % 2 == 0, "bisection")
        return self.reserve(i, (a+b)//2)

    def ordered(self):
        return sorted(self.points.values(), key=lambda p: p.time)

    def dump(self):
        return dict(common=self.common, tracks=self.tracks, uniform=self.uniform,
                    base=[p.id for p in self.initial], all=[asdict(p) for p in self.ordered()])


if __name__ == "__main__":
    old = FullCycle(os.environ["OLD52"], ARCHIVE)
    grid = Schedule(old)
    print("times", len(grid.initial), "common", len(grid.common), "tracks", len(grid.tracks),
          "schedule", sha(ci.canonical(grid.dump())), flush=True)
    print("private v5.2 verified", old.verify(), flush=True)
