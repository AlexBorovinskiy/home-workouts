"""Hash-bound C input and saved controls. Imported code is unchanged from the two deliveries."""
from dataclasses import replace
from pathlib import Path
import os

import numpy as np

from grid52 import HOME, Schedule, REPEATS, local_delta
from cycle_io import ADAPTER, GM, GL, HEADS, SOL, ci, m, require, same_input, sha, check_source
from capture_cycle import Capture
from read_events import Events, PARENT, COMMIT
from read_cycle import Cycle
from scene_cycle import bone_world

METHOD = "46121287059efde42025a4f55d9a7fc5d7e28da0"
BLOBS = dict(m.BLOBS)
BLOBS["triceps_contact.py"] = "0ae9ec8b12ad842b7be29e8782f2560c8c916da2cbe21510d202e40eb887d8fc"
SMALL = "8bd30e7fb1afb80be36e75e9fe9cdf4fdfdaca06bf12105553d3a494a58c4e60"
PLAN = "5475e127dd91c525bca39a7de301081010fd5415"
CONTRACT = dict(schema="muscle-04/exact-C-v52-windows-1", plan=PLAN, method=METHOD,
                method_sha256=BLOBS, compact=SMALL, controls=PARENT, prior_code=COMMIT,
                adapter=ADAPTER, C=ci.REV, source_sha256=ci.C_ZIP, initial_export=ci.SAMPLE_SHA256,
                event_code="03aa14231db27dea71552c393104d53b6f8b8577", order=list(ci.BELLIES),
                space=ci.SPACE, emulation=False, player=False, force=None, registration=None)


def location():
    d = Path(os.environ["D"]).resolve()
    m.private_path(d/"protected-destination.zip")
    return d


def prior_state(z, sid, source, mode):
    return {k: replace(s, V=z.surface(sid, k, mode)["V"]) if k in HEADS else s
            for k, s in source.items()}


class Inputs:
    def __init__(self):
        self.old = Cycle(os.environ["OLD"], PARENT)
        self.small = Events(os.environ["SMALL"], SMALL)
        anchor = ci.load_bytes(Path(os.environ["C_BASE"]).read_bytes())
        self.cap = Capture(Path(os.environ["M04_C"]), anchor)
        self.bones = self.cap.bones()
        self.grid = Schedule(self.old, self.small, self.cap.clock)
        self.topo = anchor.manifest["topology"]
        for field in ("topology", "rim_radii_m", "source"):
            require(self.old.manifest[field] == anchor.manifest[field], "source-"+field)
        self.poses, self.source, self.neighbours = {}, {}, {}
        self.unique, self.jobs, self.reps = {}, [], {}
        self.local = {}

    def control(self, p, source, other):
        sid = p["id"]
        q = self.old.poses[sid]
        require(ci.canonical(p) == ci.canonical({k: q[k] for k in p}), "prior-pose")
        for mesh, s in source.items():
            base = self.old.surface(sid, mesh, "C")
            require(s.count == base["count"], "prior-count")
            for f in (*ci.STATIC, *ci.DYNAMIC):
                require(ci.identical(getattr(s, f), base[f]), "prior-"+f)
            if mesh not in HEADS:
                continue
            d, single = (self.old.surface(sid, mesh, mode) for mode in ("F64", "F32"))
            for a, mode in ((d, "F64"), (single, "F32")):
                require(sha(a["V"].tobytes()) == q["final_sha256"][mesh][mode], "prior-output")
            if sid in self.small.rows[mesh]:
                ready = self.small.data(mesh, sid)
                for f, v in (("V", s.V), ("C", s.C), ("ids", s.ids), ("touched", d["touched"]),
                             ("V64", d["V"]), ("V32", single["V"])):
                    require(ci.identical(v, ready[f]), "compact-"+f)
        if other and sid in self.old.selected:
            for k in self.old.targets:
                obj = other[k] if k in other else bone_world(self.bones[k], p)
                archived = self.old.neighbour(sid, k)
                require(ci.identical(obj.V, archived["V"]) and ci.identical(obj.F, archived["F"]),
                        "prior-neighbour")

    def acquire(self, samples, extras=False):
        batch, neighbours = self.cap.run(samples, extra=extras)
        tasks = []
        for p in batch.manifest["poses"]:
            sid = p["id"]
            require(sid not in self.poses, "repeated-time-id")
            row = batch.surfaces[sid]
            check_source(batch, p)
            if sid in self.grid.original:
                self.control(p, row, neighbours.get(sid))
            self.poses[sid], self.source[sid] = p, row
            base = self.unique.setdefault(p["input_sha256"], sid)
            if base != sid:
                same_input(p, row, self.poses[base], self.source[base])
            rep = sid if sid in REPEATS else base
            if rep == sid:
                self.jobs.append(sid)
                tasks.append(sid)
            self.reps[sid] = rep
        self.neighbours.update(neighbours)
        return batch, tasks

    def record(self, sid, result):
        self.local[sid] = {k: local_delta(self.poses[sid], result[k]["V64"], self.source[sid][k].V)
                           for k in HEADS}

    def delta(self, head, a, b):
        return float(np.linalg.norm(self.local[b][head]-self.local[a][head], axis=1).max())

    def bindings(self):
        return dict(contract=CONTRACT, grid=self.grid.inventory(), representatives=self.reps, jobs=self.jobs,
                    input_sha256={k: p["input_sha256"] for k, p in self.poses.items()})
