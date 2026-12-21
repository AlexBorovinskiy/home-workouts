"""Byte comparison only, on the pinned public fixtures. No archive argument."""
from __future__ import annotations

import argparse
from contextlib import nullcontext
import json
import os
from pathlib import Path
import signal
import subprocess
import sys

import bench_parallel as fixture
import node_cycle as n
from cycle_report import need

FIXTURE = "bf1b7687208c7281441510c343c8d41f7cb95f50e568712e72b55d79993d5ca6"


def short_emit(evidence):
    # Also exercise both ends, the two midpoints adjoining the hold, and
    # the three hold rows in the short check. Keep its IDs separate.
    f = fixture.fixture()
    v, _, recipe, frames, three, bones = f.args
    indices = (0, 1, 569, 570, 571, 572, 573, 1141, 1142)
    rows = [f.rows[i] for i in indices]
    stream = v.emit(recipe, frames, rows, three, bones[v.PATELLA], v.FACE_IDS)
    for i, packet in zip(indices, stream, strict=True):
        row, poses, zones, raw, distal, stats = packet
        need(row == f.rows[i], "wrong short emitter row")
        label = n.p.IDS[i]
        evidence.write(label, fixture.encoded([label, row, stats]))
        for a in (poses, zones.faces, *raw, *distal):
            evidence.write(label, fixture.encoded(None if a is None else [a.dtype.str, a.shape]))
            if a is not None:
                evidence.write(label, a.tobytes())


def stop(*_):
    raise KeyboardInterrupt


def one(mode, count, short, fd, record):
    signal.signal(signal.SIGTERM, stop)
    p = n.p
    need(n.binary_digest(Path(fixture.__file__)) == FIXTURE, "wrong public fixture driver")
    parallel = mode == "compatible-parallel"
    workers = count if parallel else 0
    p.configure(workers or 1)
    source = n.identity()
    executable = n.binary_digest(n.installed_node())
    context = nullcontext() if mode == "original-serial" else n.installed()
    with os.fdopen(fd, "wb" if record else "rb") as stream, context as binding:
        evidence = fixture.Evidence(stream, record)
        rt = binding[0] if binding else None
        if rt:
            rt.sample_three((n.HERE.parent.parent/"phone"/"three-offline.js").read_bytes().decode())
        if short:
            short_emit(evidence)
        # Reuse the frozen 02447cb traversal, byte comparator and contact assertions.
        # The compatibility result contains no timing or performance estimates.
        data = fixture.run_case(workers, short, evidence)
        need(data["records"] == (12 if short else 1155), "missing observations")
        result = {k: data[k] for k in ("versions", "records", "streamSha256", "tube")}
        result["tube"].pop("seconds")
        if not short:
            result["calendar"] = data["calendar"]
            result["calendar"].pop("seconds")
        runtime = None
        if rt:
            # Calendar and tube are separate synthetic cases with independent pools.
            runtime = rt.complete(workers*(1 if short else 2))
            need(rt.counts["emit"] == (1 if short else 18), "emitter exit count")
            # One setup projection constructs the clear tube. Three more
            # projections belong to distinct active calls in the mixed strip.
            need(rt.counts["projection"] == (1 if parallel else 4)
                 and runtime["workerProjectionExits0"] == (3 if parallel else 0), "projection exit count")
        need(n.identity() == source and n.binary_digest(n.installed_node()) == executable,
             "source or executable changed")
    print(json.dumps(dict(mode=mode, candidate=source, executable=executable,
                          result=result, runtime=runtime), sort_keys=True, allow_nan=False))


def compare(workers, short, include_original):
    modes = ["compatible-serial", "compatible-parallel"]
    if include_original:
        modes.insert(0, "original-serial")
    runs = []
    fd = os.memfd_create("public-node-comparison", flags=os.MFD_CLOEXEC)
    try:
        for index, mode in enumerate(modes):
            os.lseek(fd, 0, os.SEEK_SET)
            command = [sys.executable, "-B", "-c",
                       f"from check_node import one; one({mode!r},{workers},{short},{fd},{index == 0})"]
            with subprocess.Popen(command, env=dict(os.environ, **n.p.THREADS), cwd=n.HERE,
                                  pass_fds=(fd,), stdout=subprocess.PIPE) as child:
                try:
                    out, _ = child.communicate()
                except BaseException:
                    child.terminate()
                    raise
                need(child.returncode == 0, f"{mode} failed with exit {child.returncode}")
            row = json.loads(out)
            if index == 0:
                reader = os.open(f"/proc/self/fd/{fd}", os.O_RDONLY | os.O_CLOEXEC)
                os.close(fd)
                fd = reader
            else:
                for k in ("result", "candidate", "executable"):
                    need(row[k] == runs[0][k], "comparison mismatch "+k)
            runs.append(dict(**row, processExit=child.returncode))
            print(mode, "exit", child.returncode, row["result"]["records"], "observations",
                  file=sys.stderr, flush=True)
        return dict(base=n.BASE, publicSyntheticOnly=True, short=short, workers=workers,
                    comparedBytes=os.fstat(fd).st_size, driverSha256=n.binary_digest(Path(__file__)),
                    runs=runs)
    finally:
        os.close(fd)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, stop)
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument(n.FLAG, action="store_true", required=True)
    parser.add_argument("--workers", type=int, choices=n.p.COUNTS, required=True)
    parser.add_argument("--short", action="store_true")
    parser.add_argument("--include-original", action="store_true",
                        help="also require the unflagged Node control to work under the same cap")
    opts = parser.parse_args()
    print(json.dumps(compare(opts.workers, opts.short, opts.include_original),
                     allow_nan=False, sort_keys=True, indent=2))
