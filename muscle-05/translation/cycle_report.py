"""Cycle evidence and chronological differences. No rendering, solver or archive access."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import math

import numpy as np

OFF, ON = "NO_EDIT", "PENDING_REVIEW"
STATES = (OFF, ON, "HIDDEN", "FAIL")
START, SIDES = 28, 24
POINTS = 17*SIDES


class Invalid(ValueError):
    """Fixed non-identifying messages only."""


def need(ok, reason):
    if not ok:
        raise Invalid(reason)


def slots():
    """Expected identities only. Sample times come exclusively from inputs.plan."""
    for i in range(571):
        phase = ("stance" if i == 0 else "descent" if i < 285 else "hold" if i == 285
                 else "ascent" if i < 570 else "return")
        yield f"K{i:03}", "key", i, phase
        if i == 285:
            yield "H225", "hold", i, "hold"
            yield "H250", "hold", i, "hold"
        if i < 570:
            yield f"M{i:03}", "midpoint", i, "descent" if i < 285 else "ascent"


SLOTS = tuple(slots())
IDS = tuple(s[0] for s in SLOTS)
COUNT = len(SLOTS)
CENTRE = (570, 571, 572)
# Adjacent evaluation order is *not* the time axis. Keep mirrored inputs close
# for a literal byte comparison and form edges in calendar order instead.
GROUPS = tuple((i, COUNT-1-i) for i in range(570))+(CENTRE,)


def calendar(plan):
    rows = tuple(dict(row) for row in plan)
    need(len(rows) == COUNT, "incomplete calendar")
    for i, (row, (_, kind, key, phase)) in enumerate(zip(rows, SLOTS, strict=True)):
        need((row["kind"], row["i"], row["phase"]) == (kind, key, phase),
             "wrong calendar identity or phase")
        need(all(math.isfinite(row[k]) for k in ("t", "alpha", "knee", "depth"))
             and (i == 0 or row["t"] > rows[i-1]["t"]), "invalid calendar time")
        need(0 < row["alpha"] < 1 if kind == "midpoint" else row["alpha"] == 0,
             "invalid interpolation kind")
    need([rows[i]["t"] for i in (0, *CENTRE, COUNT-1)] == [0, 2, 2.25, 2.5, 4.5],
         "hold or endpoints changed")
    return rows


def intervals(indices):
    """Lossless ranges of calendar IDs, endpoints inclusive in plan order."""
    out = []
    for i in sorted(indices):
        if not out or i != out[-1][1]+1:
            out.append([i, i])
        else:
            out[-1][1] = i
    return [IDS[i] if i == j else IDS[i]+".."+IDS[j] for i, j in out]


@dataclass(frozen=True)
class Measurement:
    owner: object
    details: dict
    # Only the moving band, kept while an immediate neighbour is outstanding.
    base: np.ndarray | None = None
    candidate: np.ndarray | None = None
    # SAT triangle pairs (VI band, femur). No face indices leave the process.
    patch: frozenset | None = None
    weights: np.ndarray | None = None
    axis: np.ndarray | None = None

    @property
    def state(self):
        return self.details["disposition"]


def maximum(vector):
    sizes = np.linalg.norm(vector, axis=1)
    index = int(np.argmax(sizes))
    if sizes[index] == 0:
        return 0., None, None
    return float(sizes[index]*1000), START+index//SIDES, index % SIDES


def difference(first, last, dt):
    """Steps between corresponding emitted vertices in shaft coordinates."""
    if first.state not in (OFF, ON) or last.state not in (OFF, ON):
        return None
    a, b = first.base, last.base
    x, y = first.candidate, last.candidate
    u, v = x-a, y-b
    value, ring, side = maximum(v-u)
    edge = dict(editStepMm=value, editRing=ring, editSide=side, editRateMmPerS=value/dt,
                fromEditMm=maximum(u)[0], toEditMm=maximum(v)[0])
    for name, delta in (("base", b-a), ("candidate", y-x)):
        value, ring, side = maximum(delta)
        edge.update({name+"StepMm": value, name+"Ring": ring, name+"Side": side})
    before = {j for _, j in first.patch}
    after = {j for _, j in last.patch}
    edge["addedFemurFaces"] = len(after-before)
    edge["removedFemurFaces"] = len(before-after)
    edge["changedFemurFaces"] = edge["addedFemurFaces"]+edge["removedFemurFaces"]
    edge["changedBandFaces"] = len({i for i, _ in first.patch} ^ {i for i, _ in last.patch})
    edge["changedPairs"] = len(first.patch ^ last.patch)
    if first.state == last.state == ON:
        # No direction or solve weights exist on the NO_EDIT side of a switch.
        d, e = first.axis, last.axis
        edge["directionDeg"] = math.degrees(math.atan2(np.linalg.norm(np.cross(d, e)), d@e))
        delta = np.abs(last.weights-first.weights)
        edge.update(weightStep=float(delta.max()),
                    weightRing=START+int(delta.argmax()) if delta.any() else None)
        edges = ("fixedLeft", "fixedRight")
        edge["fencesChanged"] = any(first.details["solve"][k] != last.details["solve"][k] for k in edges)
    return edge


def walk_numbers(data, prefix=""):
    for name, value in data.items():
        key = prefix+name
        if isinstance(value, dict):
            yield from walk_numbers(value, key+".")
        elif type(value) in (int, float):
            yield key, value


class Ledger:
    """One invocation. No import of old results, no geometry in the JSON output."""
    def __init__(self, rows):
        self.clock = calendar(rows)
        self.token = object()
        self.records = {}
        self.frontier = {}
        self.edges = {}
        self.reused = set()
        self.calls = 0
        self.mirrors = {}
        self.controls = None
        self.finished = False

    def edge(self, i):
        a, b = self.clock[i:i+2]
        return dict(start=IDS[i], end=IDS[i+1], fromSeconds=a["t"], toSeconds=b["t"],
                    fromKneeDeg=a["knee"], toKneeDeg=b["knee"],
                    fromPhase=a["phase"], toPhase=b["phase"],
                    fromState=self.records[i]["disposition"],
                    toState=self.records[i+1]["disposition"], **(self.edges[i] or {}))

    def add(self, i, row, result, reused=False):
        need(not self.finished and result.owner is self.token, "stale run result")
        need(0 <= i < COUNT and i not in self.records and row == self.clock[i],
             "duplicate or mismatched emitted ID")
        need(result.state in STATES, "unsupported result status")
        ok = result.state in (OFF, ON)
        if ok:
            need(all(isinstance(a, np.ndarray) and a.shape == (POINTS, 3)
                     and a.dtype == np.float64 and np.isfinite(a).all()
                     for a in (result.base, result.candidate)) and result.patch is not None,
                 "missing measurement buffers")
            need((result.state == OFF) == np.array_equal(result.base, result.candidate),
                 "stale edit state")
            if result.state == ON:
                need(result.weights is not None and result.weights.shape == (POINTS//SIDES,)
                     and np.isfinite(result.weights).all() and result.axis is not None
                     and result.axis.shape == (3,) and np.isfinite(result.axis).all()
                     and np.any(result.axis), "missing solve observations")
        else:
            need(result.candidate is None, "invalid hidden output")
        if reused:
            self.reused.add(i)
        self.records[i] = result.details
        self.frontier[i] = result
        for j in (i-1, i):
            if j in self.frontier and j+1 in self.frontier:
                need(j not in self.edges, "duplicate step")
                self.edges[j] = difference(self.frontier[j], self.frontier[j+1],
                                           self.clock[j+1]["t"]-self.clock[j]["t"])
        for j in tuple(self.frontier):
            if (j == 0 or j-1 in self.edges) and (j == COUNT-1 or j in self.edges):
                del self.frontier[j]
        need(len(self.frontier) <= 3, "non-streaming order")

    def complete(self):
        need(set(self.records) == set(range(COUNT)), "missing observation ID")
        need(not self.frontier and set(self.edges) == set(range(COUNT-1)), "missing transition")
        need(set(self.mirrors) == set(range(570)), "incomplete mirrored observations")
        need(self.controls is not None, "missing six reference observations")
        need(all(r.get("disposition") in STATES for r in self.records.values()), "unsupported result status")
        need(self.calls+len(self.reused) == COUNT, "unaccounted solver call")
        self.finished = True

    def temporal(self):
        seen = sorted(i for i, edge in self.edges.items() if edge is not None)
        absent = set(range(COUNT-1))-set(seen)
        events = {"on": [], "off": []}
        for i in seen:
            a, b = (self.records[k]["disposition"] for k in (i, i+1))
            if a != b:
                events["on" if b == ON else "off"].append(self.edge(i))
        peaks = {}
        for key in ("editStepMm", "editRateMmPerS", "baseStepMm", "candidateStepMm",
                    "directionDeg", "weightStep", "changedFemurFaces", "changedBandFaces",
                    "changedPairs"):
            valid = [i for i in seen if key in self.edges[i]]
            peaks[key] = dict(observed=len(valid),
                              worst=self.edge(max(valid, key=lambda i: self.edges[i][key])) if valid else None)
        boundary = {}
        for i in (0, 569, 570, 571, 572, COUNT-2):
            boundary[IDS[i]] = self.edge(i) if i in self.edges and self.edges[i] is not None else None
        by_phase = {}
        for i in seen:
            k = self.clock[i]["phase"]+"->"+self.clock[i+1]["phase"]
            group = by_phase.setdefault(k, dict(steps=0, worst=None))
            group["steps"] += 1
            if group["worst"] is None or self.edges[i]["editStepMm"] > group["worst"]["editStepMm"]:
                group["worst"] = self.edge(i)
        changes = [i for i in seen if self.edges[i]["changedPairs"]]
        fences = [i for i in seen if self.edges[i].get("fencesChanged")]
        return dict(expected=COUNT-1, measured=len(seen), unavailableStartIDs=intervals(absent),
                    switches=events, extremes=peaks, byPhase=by_phase, holdAndEnds=boundary,
                    patchChanges=len(changes), patchChangeStartIDs=intervals(changes),
                    fenceChanges=len(fences), fenceChangeStartIDs=intervals(fences))

    def metrics(self):
        # Presence counts matter: a missing gate is never pooled as zero.
        fields = {}
        for i in sorted(self.records):
            for name, value in walk_numbers(self.records[i]):
                ext = fields.setdefault(name, dict(n=0, byState=Counter()))
                ext["n"] += 1
                state = self.records[i]["disposition"]
                ext["byState"][state] += 1
                for k, cmp in (("min", min), ("max", max)):
                    if k not in ext or cmp(value, ext[k]["value"]) != ext[k]["value"]:
                        ext[k] = dict(id=IDS[i], seconds=self.clock[i]["t"], value=value, state=state)
        return fields

    def symmetry(self):
        report = {}
        for name in ("key", "midpoint"):
            pairs = {i: v for i, v in self.mirrors.items() if SLOTS[i][1] == name}
            report[name] = dict(expected=285, observed=len(pairs),
                                differentInputs=intervals(i for i, pair in pairs.items() if not pair[0]),
                                differentOutputs=intervals(i for i, pair in pairs.items() if pair[1] is False),
                                unavailableOutputs=intervals(i for i, pair in pairs.items() if pair[1] is None))
        return report

    def summary(self):
        records = self.records
        outcomes = {i: v["disposition"] for i, v in records.items()}
        counted = Counter(outcomes.values())
        reasons = {}
        for i in sorted(records):
            if outcomes[i] in ("FAIL", "HIDDEN"):
                k = outcomes[i]+": "+records[i]["reason"]
                reasons.setdefault(k, []).append(i)
        def failure(ids):
            first = self.records[ids[0]]
            return dict(n=len(ids), ids=intervals(ids), firstID=IDS[ids[0]],
                        firstSeconds=self.clock[ids[0]]["t"],
                        before=first.get("before"), solve=first.get("solve"),
                        stagesReported=[k for k in ("contour", "bones", "peers") if k in first])

        return dict(coverage=coverage(outcomes), solverCalls=self.calls,
                    byteReuses=len(self.reused), reusedIDs=intervals(self.reused),
                    reasons={k: failure(ids) for k, ids in reasons.items()},
                    measuredOutputCount=counted[OFF]+counted[ON], metrics=self.metrics(),
                    controls=self.controls, mirrored=self.symmetry(), transitions=self.temporal())


def coverage(outcomes):
    def counts(indices):
        values = Counter(outcomes.get(i, "MISSING") for i in indices)
        return {s: values[s] for s in (*STATES, "MISSING")}
    def groups(k):
        return {name: counts(i for i, s in enumerate(SLOTS) if s[k] == name)
                for name in sorted({s[k] for s in SLOTS})}
    return dict(expected=COUNT, observed=len(outcomes), states=counts(range(COUNT)),
                byKind=groups(1), byPhase=groups(3),
                ids={s: intervals(i for i in range(COUNT) if outcomes.get(i, "MISSING") == s)
                     for s in (*STATES, "MISSING")})
