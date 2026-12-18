"""Run pinned radial f1d8d83 on five verified C samples. No emulation or alternative solver path."""
import argparse
from contextlib import contextmanager
import ctypes
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import ModuleType

import numpy as np

from v4_io import (BLOBS, CONTRACT, HEADS, HERE, METHOD, ci, contact_mask, pack,
                   private_path, publish, read_geometry, require, encode_row, sha)
from adapter import from_c
from solve import solve_pose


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
    require(tc.PUSH == {"mode": "radial"} and tc.NAMES == ci.BELLIES and (tc.SIDES, tc.SUB) == (32, 9), "method-contract")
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
    """Read CPython trace events from the pinned module without modifying its functions."""
    def __init__(self, tc, source):
        self.source = source
        self.names = {id(s.ids): k for k, s in source.items()}
        self.radial = tc.resolve_radial.__code__
        self.exit_code = tc._exit_fraction.__code__
        self.old = tc.resolve.__code__
        self.calls, self.passes, self.events = [], [], []
        self.pending = None

    def __call__(self, frame, event, arg):
        if frame.f_code is self.old:
            raise RuntimeError("closest-solver-forbidden")
        if frame.f_code is self.radial:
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
            if outer.f_lineno == 195:
                self.row["vertex_tests"] = len(arg)
                self.row["fallback"] = loc["ids"][missing].tolist()
            elif outer.f_lineno == 201:
                # The published facet branch substitutes t=0 for NaN, not a closest point.
                self.row["facet_tests"] = len(arg)
                sample = loc["ins"][missing]
                self.row["facet_no_exit"] = np.column_stack(
                    (loc["own"][sample], sample//len(loc["fk"]))).tolist()
            else:
                raise RuntimeError("unexpected-exit-call")
        return self.fractions

    def line(self, frame, event, arg):
        if self.pending is not None:
            meta, ids = self.pending
            self.events.append((meta, ids, frame.f_locals["V"][ids].copy()))
            self.pending = None
        n = frame.f_lineno
        if event != "line" or n not in (190, 196, 200, 207, 209, 210, 214, 220):
            return self.line
        loc = frame.f_locals
        if n == 190:
            s = self.source[self.name]
            eligible = loc["fk"]
            fixed = s.cap[s.F[eligible]]
            self.row = dict(mesh=self.name, iteration=loc["it"]+1,
                            master=self.names[id(loc["M"]["ids"])],
                            sampled_faces=len(eligible),
                            mixed=int((fixed.any(1) & ~fixed.all(1)).sum()),
                            vertex_tests=0, fallback=[], facet_tests=0,
                            facet_no_exit=[], mixed_inside=0, reverse=0, reverse_clamps=[])
            self.passes.append(self.row)
        elif n == 200:
            s = self.source[self.name]
            self.row["mixed_inside"] = int(s.cap[s.F[loc["own"][loc["ins"]]]].any(1).sum())
        elif n == 207:
            self.row["reverse"] = len(loc["ins"])
        elif n == 209:
            self.new_reverse = True
        elif n == 210:
            if self.new_reverse and loc["t_"] == 1:
                self.row["reverse_clamps"].append(int(loc["f_"]))
            self.new_reverse = False
        else:
            meta = dict(mesh=self.name, iteration=loc["it"]+1, master=self.row["master"])
            if n == 196:
                ids = loc["ids"][loc["bad"]]
                require(ids.tolist() == self.row["fallback"], "fallback-assignment")
                meta.update(phase="fallback")
            elif n == 214:
                ids = loc["sv"]
                meta.update(phase="shrink", fractions=loc["shrink"][ids].tolist())
            else:
                ids = np.flatnonzero(loc["free"])
                # k is assigned on this same source line. The final bisection bounds are ready.
                meta.update(phase="volume", master=None, factor=(loc["lo"]+loc["hi"])/2)
            if len(ids):
                self.pending = meta, ids.astype("<i4")
        return self.line


def run(base, directory):
    batch = ci.load_bytes(base)
    files, hashes = {"base.zip": base}, {}
    with producer(batch) as tc:
        for pose in batch.manifest["poses"]:
            sid = pose["id"]
            observer = Observer(tc, batch.surfaces[sid])
            original = sys.gettrace()
            try:
                sys.settrace(observer)
                # 'transition' is the shared adapter validation policy. No mask override.
                heads, stats = solve_pose(tc, "transition", batch, pose)
            finally:
                sys.settrace(original)
            stats["passes"] = observer.passes
            stats["calls"] = observer.calls
            raw = encode_row(pose, heads, stats, observer.events)
            publish(raw, directory / (sid+".zip"))
            hashes[sid], files[sid+".zip"] = sha(raw), raw
            print(sid, "passes", len(observer.passes), "writes", len(observer.events),
                  "fallback", sum(len(x["fallback"]) for x in observer.passes),
                  "last index", stats["last_iteration_index"], flush=True)
            require(tuple(observer.calls) == HEADS and observer.pending is None, "radial-calls")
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
