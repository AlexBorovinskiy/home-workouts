"""The schedule and all adaptive choices are fixed before the sole v5.2 invocation series."""
from dataclasses import dataclass
from pathlib import Path
import sys

import numpy as np

HOME = Path(__file__).resolve().parent
sys.path[:0] = [str(HOME.parent/k) for k in ("muscle-04-c-cycle-v51", "muscle-04-c-v51-events")]
from timeline import Sample, at, key
from read_events import TARGETS, WINDOWS
from read_cycle import check

DEPTH = 6
UNIT = 4096
DIVISIONS = {91: 64, 100: 8, 207: 8, 216: 64}
SPECIAL = {91: (24, 32), 216: (32, 40)}
REPEATS = {"k000", "k308", "k154", "h2"}
EXTRA = {"k000", "k308", "m153", "m154", *(f"h{i}" for i in range(6))}


def local_delta(p, v, raw):
    rotation = np.reshape(p["body_to_world"]["tibia"], (4, 4), order="F")[:3, :3]
    return ((v.astype(float)-raw)*1000) @ rotation


@dataclass(frozen=True)
class Edge:
    i: int
    lo: int
    hi: int

    def halves(self):
        check(self.hi > self.lo and (self.lo+self.hi) % 2 == 0, "grid-split")
        m = (self.lo+self.hi)//2
        return Edge(self.i, self.lo, m), Edge(self.i, m, self.hi)


class Schedule:
    def __init__(self, old, small, clock):
        self.clock = clock
        self.original = set(small.poses) | EXTRA
        self.points = {}
        self.by_tick = {}
        self.tracks = {}
        self.paths = {}
        self.events = small.events
        check(len(self.original) == 71 and set(self.events) == set(WINDOWS), "original-windows")
        for s in old.ids:
            if s in self.original:
                p = old.poses[s]
                self.points[s] = Sample(**{k: p[k] for k in Sample.__annotations__})
                if s in small.poses:
                    check(all(p[k] == small.poses[s][k] for k in (*Sample.__annotations__, "input_sha256")),
                          "compact-identity")
        for i, divisions in DIVISIONS.items():
            start, end = clock[i][0], clock[i+1][0]
            ticks = self.by_tick[i] = {}
            for p in self.points.values():
                if not start <= p.time <= end:
                    continue
                tick = round((p.time-start)/(end-start)*UNIT)
                check(tick % 8 == 0 and tick not in ticks, "non-dyadic-original")
                ticks[tick] = p.id
            check(len(ticks) == 11 and ticks[0] == key(i) and ticks[UNIT] == key(i+1), "source-grid")
            for t in range(0, UNIT+1, UNIT//divisions):
                self.reserve(i, t)
            self.tracks[f"pair_{i}"] = self.edges(i, 0, divisions)
            if i in SPECIAL:
                self.tracks[f"eighth_{i}"] = self.edges(i, *SPECIAL[i])
        self.initial = self.ordered()

    def ordered(self):
        return sorted(self.points.values(), key=lambda p: p.time)

    def reserve(self, i, tick):
        ticks = self.by_tick[i]
        if tick not in ticks:
            check(0 < tick < UNIT, "outside")
            a, b = self.clock[i][0], self.clock[i+1][0]
            name = f"q{i:03d}_{tick:04d}"
            ticks[tick] = name
            self.points[name] = at(self.clock, i, a+(b-a)*(tick/UNIT), name)
        return ticks[tick]

    def edges(self, i, start, end):
        w = UNIT//DIVISIONS[i]
        return [Edge(i, j*w, (j+1)*w) for j in range(start, end)]

    def pair(self, e):
        return [self.by_tick[e.i][e.lo], self.by_tick[e.i][e.hi]]

    def refine(self, level, delta):
        """Ties go to the earlier edge. Preserve the losing sibling on each split."""
        previous = set(self.points)
        for label, edges in self.tracks.items():
            for head in TARGETS:
                path = self.paths.setdefault(label+"_"+head, [])
                check(level == len(path), "level-order")
                if level:
                    choices = Edge(*path[-1]["ticks"]).halves()
                else:
                    choices = edges
                picked = max(choices, key=lambda e: delta(head, *self.pair(e)))
                info = dict(level=level, head=head, track=label, pair=self.pair(picked),
                            ticks=[picked.i, picked.lo, picked.hi])
                if level:
                    info["sibling"] = self.pair(next(e for e in choices if e != picked))
                if level < DEPTH:
                    info["split"] = self.reserve(picked.i, (picked.lo+picked.hi)//2)
                path.append(info)
        return [p for p in self.ordered() if p.id not in previous]

    def inventory(self):
        return dict(original=sorted(self.original), paths=self.paths,
                    tracks={name: [self.pair(e) for e in edges] for name, edges in self.tracks.items()},
                    by_tick={str(i): {str(t): sid for t, sid in group.items()}
                             for i, group in self.by_tick.items()},
                    order=[p.id for p in self.ordered()])
