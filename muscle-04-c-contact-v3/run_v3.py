"""Run pinned 0c389ab on five verified C samples. No emulation or alternative solver path."""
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

from v3_io import (BLOBS, CONTRACT, HEADS, HERE, METHOD, ci, contact_mask, pack,
                   private_path, publish, read_geometry, read_row, require, save_row, sha)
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
    require(tc.NAMES == ci.BELLIES and (tc.SIDES, tc.SUB) == (32, 9), "method-contract")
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


class Writes:
    """Observe, never modify, V at the four assignment lines of the hash-pinned resolve."""
    phases = {138: "vertex", 149: "facet", 158: "reverse", 164: "radial"}

    def __init__(self, tc, source):
        self.code = tc.resolve.__code__
        self.names = {id(s.ids): name for name, s in source.items()}
        self.events = []
        self.calls = []
        self.pending = None

    def __call__(self, frame, event, arg):
        if frame.f_code is self.code:
            self.calls.append(self.names[id(frame.f_locals["S"]["ids"])])
            return self.line
        return None

    def line(self, frame, event, arg):
        if self.pending is not None:
            step, before = self.pending
            self.pending = None
            after = frame.f_locals["V"]
            changed = np.flatnonzero((before.view("<u8") != after.view("<u8")).any(1))
            if len(changed):
                self.events.append((step, changed.astype("<i4"), after[changed].copy()))
        if event == "line" and frame.f_lineno in self.phases:
            loc = frame.f_locals
            phase = self.phases[frame.f_lineno]
            step = dict(mesh=self.calls[-1], iteration=loc["it"] + 1, phase=phase,
                        master=None if phase == "radial" else self.names[id(loc["M"]["ids"])])
            self.pending = (step, loc["V"].copy())
        return self.line


def run(base, directory):
    batch = ci.load_bytes(base)
    target = directory / "geometry.zip"
    private_path(target)
    files, hashes = {"base.zip": base}, {}
    with producer(batch) as tc:
        for pose in batch.manifest["poses"]:
            sid = pose["id"]
            monitor = Writes(tc, batch.surfaces[sid])
            original = sys.gettrace()
            try:
                sys.settrace(monitor)
                # solve_pose invokes the supplied module's run_key once, order_control=False.
                # "transition" selects the adapter's validation policy, never the v2 method.
                heads, stats = solve_pose(tc, "transition", batch, pose)
            finally:
                sys.settrace(original)
            require(tuple(monitor.calls) == HEADS and monitor.pending is None, "call-order")
            raw = save_row(pose, heads, stats, monitor.events)
            publish(raw, directory / (sid+".zip"))
            hashes[sid] = sha(raw)
            files[sid+".zip"] = raw
            read_row(raw, hashes[sid], batch, pose)
            print(sid, "writes", len(monitor.events), "last index", stats["last_iteration_index"],
                  "k", stats["radial_k"], flush=True)
    geometry = pack(files, dict(contract=CONTRACT, rows=hashes))
    read_geometry(geometry, sha(geometry))
    publish(geometry, target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("examples", type=Path)
    parser.add_argument("new_directory", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    private_path(args.new_directory.parent / (args.new_directory.name+".zip"))
    args.new_directory.mkdir(mode=0o700)
    run(args.examples.read_bytes(), args.new_directory)
