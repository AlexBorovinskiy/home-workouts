"""Run pinned smooth cf56ccc on five verified C samples. No emulation or alternative solver path."""
import argparse
from contextlib import contextmanager
import ctypes
from dataclasses import replace
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import ModuleType

import numpy as np

from v51_io import (BLOBS, CONTRACT, HEADS, HERE, METHOD, SOL, Result, ci, contact_mask, pack,
                   private_path, publish, read_geometry, require, encode_row, sha)
from adapter import check_masks, from_c


def sources():
    blobs = {}
    for file, digest in BLOBS.items():
        spec = f"{METHOD}:experiments/muscle-display/{file}"
        b = subprocess.check_output(["git", "cat-file", "blob", spec], cwd=HERE)
        require(sha(b) == digest, "method-digest")
        blobs[file] = b
    return blobs


def module(blobs, name):
    m = ModuleType(name)
    m.__file__ = f"{METHOD}/{name}.py"
    code = blobs[name + ".py"]
    require(sha(code) == BLOBS[name + ".py"], "code-digest")
    exec(compile(code, m.__file__, "exec"), m.__dict__)
    return m


@contextmanager
def producer(batch):
    require(not os.environ.get("MUSCLE04_EMULATE_RIM"), "emulation-forbidden")
    blobs = sources()
    previous = sys.modules.get("pair_contact")
    try:
        sys.modules["pair_contact"] = module(blobs, "pair_contact")
        tc = module(blobs, "triceps_contact")
    finally:
        if previous is None:
            sys.modules.pop("pair_contact", None)
        else:
            sys.modules["pair_contact"] = previous
    require(tc.PUSH == {"mode": "smooth"}
            and tc.SMOOTH == {"width": 2, "ring_area": True, "gmax": 1.8}
            and tc.NAMES == ci.BELLIES and (tc.SIDES, tc.SUB) == (32, 9), "method-contract")
    require(ctypes.sizeof(ctypes.c_long) == 8, "kernel-abi")
    radii = batch.manifest["rim_radii_m"]
    layer = tc.prepare({"rimRadiiM": radii})
    require(tc.MODE["transition"] and layer == {"rimRadiiM": radii}
            and np.all(np.asarray(radii) > 0), "rim-mode")
    tc.build = from_c  # same ID-carrying C input adapter as 76ee454
    for row in batch.surfaces.values():
        for name in ci.BELLIES:
            s = row[name]
            ring = s.ids[:, 1]
            allowed = (ring >= 1) & (ring <= tc.last_movable(s.count))
            require(np.array_equal(allowed, contact_mask(s)), "contact-mask")
    with TemporaryDirectory() as tmp:
        src, lib = Path(tmp) / "winding.c", Path(tmp) / "winding.so"
        src.write_bytes(blobs["winding.c"])
        subprocess.run(["gcc", "-O3", "-march=native", "-shared", "-fPIC",
                        "-o", str(lib), str(src), "-lm"], check=True)
        tc._LIB = ctypes.CDLL(str(lib))
        tc._LIB.winding.restype = None
        yield tc


class Observer:
    """Read committed v5.1 log fields, ignoring temporary bisection trials."""
    def __init__(self, tc, source):
        self.source = source
        self.names = {id(s.ids): k for k, s in source.items()}
        self.smooth = tc.resolve_smooth.__code__
        self.exit_code = tc._exit_fraction.__code__
        self.old = (tc.resolve.__code__, tc.resolve_radial.__code__)
        self.calls, self.passes, self.events = [], [], []
        self.pending = None

    def __call__(self, frame, event, arg):
        if frame.f_code in self.old:
            raise RuntimeError("earlier-solver-forbidden")
        if frame.f_code is self.smooth:
            self.name = self.names[id(frame.f_locals["S"]["ids"])]
            self.calls.append(self.name)
            return self.line
        if frame.f_code is self.exit_code:
            return self.fractions
        return None

    def fractions(self, frame, event, arg):
        if event == "return" and arg is not None:
            outer = frame.f_back
            loc = outer.f_locals
            missing = np.isnan(arg)
            require(np.array_equal(missing, frame.f_locals["wc"] > .5), "exit-centres")
            if outer.f_lineno == 257:
                self.row["vertex_tests"] = len(arg)
                self.row["vertex_no_exit"] = loc["ids"][missing].tolist()
                self.row["vertex_floor"] = int((arg >= .999).sum())
            elif outer.f_lineno == 262:
                self.row["facet_tests"] = len(arg)
                sample = loc["ins"][missing]
                self.row["facet_no_exit"] = np.column_stack(
                    (loc["own"][sample], sample//len(loc["fk"]))).tolist()
                self.row["facet_floor"] = int((arg >= .999).sum())
            else:
                raise RuntimeError("unexpected-exit-call")
        return self.fractions

    def line(self, frame, event, arg):
        if self.pending is not None:
            logs = np.stack([self.shrunk, self.area, frame.f_locals["lu"]])
            self.events.append((self.pending, self.need, logs))
            self.pending = None
        n = frame.f_lineno
        if event != "line" or n not in (253, 261, 268, 270, 271, 279, 296, 297, 301):
            return self.line
        loc = frame.f_locals
        if n == 253:
            s = self.source[self.name]
            eligible = loc["fk"]
            fixed = s.cap[s.F[eligible]]
            self.row = dict(mesh=self.name, iteration=loc["it"]+1,
                            master=self.names[id(loc["M"]["ids"])],
                            sampled_faces=len(eligible), mixed=int((fixed.any(1) & ~fixed.all(1)).sum()),
                            vertex_tests=0, vertex_no_exit=[], vertex_floor=0, facet_tests=0,
                            facet_no_exit=[], facet_floor=0, mixed_inside=0, reverse=0,
                            reverse_clamps=[])
            self.passes.append(self.row)
        elif n == 261:
            s = self.source[self.name]
            self.row["mixed_inside"] = int(s.cap[s.F[loc["own"][loc["ins"]]]].any(1).sum())
        elif n == 268:
            self.row["reverse"] = len(loc["ins"])
        elif n == 270:
            self.new_reverse = True
        elif n == 271:
            if self.new_reverse and loc["t_"] == .999:
                self.row["reverse_clamps"].append(int(loc["f_"]))
            self.new_reverse = False
        elif n == 279:
            self.shrunk, self.need = loc["lu"].copy(), loc["need"].copy()
            self.rings = []
        elif n == 296:
            self.rings.append([loc["i"], (loc["lo"]+loc["hi"])/2])
        elif n == 297:
            self.area = loc["lu"].copy()
            self.weights_sha256 = sha(loc["W"].tobytes())
        elif n == 301:
            self.pending = {"mesh": self.name, "iteration": loc["it"]+1,
                            "weights_sha256": self.weights_sha256,
                            "rings": self.rings, "global": (loc["lo"]+loc["hi"])/2}
        return self.line


def preflight(tc, batch):
    require(tc.resolve_smooth.__code__.co_firstlineno == 237, "trace-source")
    for pose in batch.manifest["poses"]:
        source = batch.surfaces[pose["id"]]
        batch.check_input(pose["id"], source)
        check_masks(tc, source, pose, "transition")
        for state in from_c(source, pose, None).values():
            v = state["V"]
            c = tc.labels(state)[2]
            require(ci.identical(c+(v-c), v), "zero-log-identity")


def run(base, directory):
    batch = ci.load_bytes(base)
    files, hashes = {"base.zip": base}, {}
    with producer(batch) as tc:
        preflight(tc, batch)
        for pose in batch.manifest["poses"]:
            sid = pose["id"]
            source = batch.surfaces[sid]
            observer = Observer(tc, source)
            original = sys.gettrace()
            try:
                sys.settrace(observer)
                r = tc.run_key(source, pose, None, order_control=False)
            finally:
                sys.settrace(original)
            require(tuple(r["fin"]) == ci.BELLIES, "master-order")
            heads = {}
            stats = dict(last_iteration_index=int(r["iters"]), masked_before=r["raw"],
                         masked_final=r["final"], radial_k=r["k"],
                         volume_change_rel_f64=r["V"], passes=observer.passes, calls=observer.calls)
            for name in ci.BELLIES:
                state, s = r["fin"][name], source[name]
                for field in (*ci.STATIC, "C"):
                    require(ci.identical(state[field], getattr(s, field)), "solver-changed-" + field)
                v = state["V"]
                if name == SOL:
                    require(ci.identical(v, s.V.astype("<f8")), "moved-master")
                    continue
                corrected = np.zeros(len(s.V), dtype=bool)
                corrected[r["contact"][name]] = True
                out = replace(s, ids=state["ids"], V=v.astype("<f4"))
                heads[name] = Result(out, v, corrected)
            raw = encode_row(pose, heads, stats, observer.events)
            publish(raw, directory / (sid+".zip"))
            hashes[sid], files[sid+".zip"] = sha(raw), raw
            print(sid, "passes", len(observer.passes), "cycles", len(observer.events),
                  "last index", stats["last_iteration_index"], flush=True)
            require(tuple(observer.calls) == HEADS and observer.pending is None, "smooth-calls")
    geometry = pack(files, dict(contract=CONTRACT, rows=hashes))
    publish(geometry, directory / "geometry.zip")
    read_geometry(geometry, sha(geometry))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("examples", type=Path)
    parser.add_argument("new_directory", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    private_path(args.new_directory.parent / (args.new_directory.name+".zip"))
    args.new_directory.mkdir(mode=0o700)
    run(args.examples.read_bytes(), args.new_directory)
