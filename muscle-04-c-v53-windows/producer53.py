"""Only the pinned upstream smooth v5.3 operator. The observer reads locals, never writes to them."""
from contextlib import contextmanager
import ctypes
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import ModuleType

import numpy as np

from grid53 import BLOBS, HEADS, HERE, METHOD, SOL, ci, m, require, sha
from adapter import check_masks, from_c


@contextmanager
def producer(radii):
    require(not os.environ.get("MUSCLE04_EMULATE_RIM"), "emulation-forbidden")
    blobs = {}
    for name, digest in BLOBS.items():
        spec = f"{METHOD}:experiments/muscle-display/{name}"
        b = subprocess.check_output(["git", "cat-file", "blob", spec], cwd=HERE)
        require(sha(b) == digest, "incorrect-producer")
        blobs[name] = b
    previous = sys.modules.get("pair_contact")
    try:
        for name in ("pair_contact", "triceps_contact"):
            mod = ModuleType(name)
            mod.__file__ = f"{METHOD}/{name}.py"
            exec(compile(blobs[name+".py"], mod.__file__, "exec"), mod.__dict__)
            if name == "pair_contact":
                sys.modules[name] = mod
        tc = mod
    finally:
        if previous is None:
            sys.modules.pop("pair_contact", None)
        else:
            sys.modules["pair_contact"] = previous
    require(tc.PUSH == {"mode": "smooth"} and tc.SMOOTH == {"width": 2, "ring_area": True, "gmax": 1.8}
            and tc.SMOOTH.get("bary", True) and tc.SMOOTH.get("continuous", True) and tc.NAMES == ci.BELLIES
            and (tc.SIDES, tc.SUB) == (32, 9) and tc.ON_SURFACE == 1e-6
            and tc.resolve_smooth.__code__.co_firstlineno == 243
            and ctypes.sizeof(ctypes.c_long) == 8, "producer-version")
    layer = tc.prepare({"rimRadiiM": radii})
    require(tc.MODE["transition"] and layer == {"rimRadiiM": radii}
            and np.all(np.asarray(radii) > 0), "actual-rim")
    tc.build = from_c
    with TemporaryDirectory() as tmp:
        src, lib = Path(tmp)/"winding.c", Path(tmp)/"winding.so"
        src.write_bytes(blobs["winding.c"])
        subprocess.run(["gcc", "-O3", "-march=native", "-shared", "-fPIC",
                        "-o", str(lib), str(src), "-lm"], check=True)
        tc._LIB = ctypes.CDLL(str(lib))
        tc._LIB.winding.restype = None
        yield tc


def preflight(tc, batch):
    for p in batch.manifest["poses"]:
        source = batch.surfaces[p["id"]]
        batch.check_input(p["id"], source)
        check_masks(tc, source, p, "transition")
        for name, state in from_c(source, p, None).items():
            ring, _, centre, _ = tc.labels(state)
            allowed = (ring >= 1) & (ring <= tc.last_movable(state["count"]))
            require(ci.identical(allowed, m.contact_mask(source[name])), "contact-domain")
            require(ci.identical(centre+(state["V"]-centre), state["V"]), "identity")


class Observer:
    def __init__(self, tc, source):
        self.names = {id(s.ids): k for k, s in source.items()}
        self.smooth = tc.resolve_smooth.__code__
        self.exit = tc._exit_fraction.__code__
        self.inside = tc.inside.__code__
        self.other = tc.resolve.__code__, tc.resolve_radial.__code__
        self.events, self.passes, self.calls = [], [], []
        self.pending = False

    def __call__(self, frame, event, arg):
        if frame.f_code in self.other:
            raise RuntimeError("wrong-solver")
        if frame.f_code is self.smooth:
            self.mesh = self.names[id(frame.f_locals["S"]["ids"])]
            self.calls.append(self.mesh)
            return self.line
        if frame.f_code in (self.exit, self.inside) and frame.f_back.f_code is self.smooth:
            return self.screen
        return None

    def screen(self, frame, event, arg):
        if event != "return" or arg is None:
            return self.screen
        loc, outer = frame.f_locals, frame.f_back
        line, parent = outer.f_lineno, outer.f_locals
        if frame.f_code is self.exit:
            field = "vertex" if line == 263 else "facet"
            missing = np.isnan(arg)
            self.pass_[field].update(no_exit=int(missing.sum()), floor=int((arg >= .999).sum()))
            return self.screen
        field = {259: "vertex", 266: "facet", 273: "reverse"}[line]
        inside = loc.get("ins", ())
        observed = []
        if len(inside):
            if field == "vertex":
                point = parent["tid"][inside]
            elif field == "facet":
                point = 4*parent["own"][inside]+inside//len(parent["fk"])
            else:
                point = parent["mt"][inside]
            dist = np.linalg.norm(loc["Pv"][inside]-loc["Q"], axis=1)*1000
            observed = [[int(v), int(f), float(d), bool(flag), bool(loc["Mlab"][3][f])]
                        for v, f, d, flag in zip(point, loc["fi"], dist, loc["keep"], strict=True)]
        self.pass_[field] = dict(retained=len(arg[0]), inside=observed, no_exit=0, floor=0)
        if field == "reverse":
            self.pass_["bary"] = []
        return self.screen

    def line(self, frame, event, arg):
        if event != "line":
            return self.line
        n = frame.f_lineno
        if self.pending:
            loc = frame.f_locals
            self.events.append((dict(mesh=self.mesh, iteration=loc["it"]+1,
                                     rings=self.rings, factor=float(loc["k"])),
                                np.stack([self.need, self.shrink, self.area, loc["lu"],
                                          self.W, self.wg])))
            self.pending = False
        if n not in (259, 273, 278, 282, 291, 299, 312, 313, 316, 317, 321):
            return self.line
        loc = frame.f_locals
        if n in (282, 299, 316):
            raise RuntimeError("wrong-mode")
        if n == 259:
            self.pass_ = dict(mesh=self.mesh, iteration=loc["it"]+1, reverse_clamps=0,
                              master=self.names[id(loc["M"]["ids"])])
            self.passes.append(self.pass_)
        elif n == 273:
            # Values accumulated by forward vertex and face requests before the reverse probe.
            indices = np.flatnonzero(loc["need"])
            self.pass_["before_reverse"] = [indices.tolist(), loc["need"][indices].tolist()]
        elif n == 278:
            self.pass_["reverse_clamps"] += int(loc["t_"] == .999)
            self.pass_["bary"].append([int(loc["f_"]), *loc["bc_"].tolist(), float(loc["t_"])])
        elif n == 291 and loc["moved"]:
            self.need, self.shrink, self.rings = loc["need"].copy(), loc["lu"].copy(), []
        elif n == 312:
            self.rings.append([int(loc["i"]), float((loc["lo"]+loc["hi"])/2)])
        elif n == 313:
            self.area = loc["lu"].copy()
            self.W = np.zeros_like(self.area)
            self.W[1:-1] = loc["W"].ravel()
        elif n == 317:
            self.wg = loc["wg"].copy()
        elif n == 321:
            self.pending = True
        return self.line


def once(tc, source, p):
    trace = Observer(tc, source)
    original = sys.gettrace()
    try:
        sys.settrace(trace)
        result = tc.run_key(source, p, None, order_control=False)
    finally:
        sys.settrace(original)
    require(tuple(result["fin"]) == ci.BELLIES and tuple(trace.calls) == HEADS
            and not trace.pending, "smooth-order")
    for item in trace.passes:
        require(len(item["bary"]) == item["reverse"]["retained"], "observed-barycentric-count")
    arrays = {}
    for k in ci.BELLIES:
        a, b = source[k], result["fin"][k]
        require(a.count == b["count"], "count")
        for name in (*ci.STATIC, "C"):
            require(ci.identical(getattr(a, name), b[name]), "changed-"+name)
        if k == SOL:
            require(ci.identical(a.V.astype(float), b["V"]), "master")
            continue
        touched = np.zeros(len(a.V), bool)
        touched[result["contact"][k]] = True
        arrays[k] = dict(V64=b["V"], touched=touched)
    info = dict(passes=trace.passes, stats={k: result[k] for k in ("raw", "final", "k", "V", "iters")})
    return arrays, trace.events, info
