"""Opt-in Linux foreground process runner for the saved R1. No resume or replay of results."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from dataclasses import replace
import gc
import hashlib
import json
from multiprocessing.connection import Connection, wait
import os
from pathlib import Path
import resource
import signal
import socket
import subprocess
import sys
import tempfile
from types import SimpleNamespace

THREADS = {k: "1" for k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS",
                             "BLIS_NUM_THREADS", "VTK_SMP_MAX_THREADS", "NUMEXPR_NUM_THREADS")}
if __name__ == "__main__":
    os.environ.update(THREADS)

import numpy as np
import full_cycle as original
from cycle_report import COUNT, GROUPS, IDS, OFF, ON, STATES, need

BASE = "1880cdd17f091dd2d930d1d2569cf4171aa1a4a3"
PINS = {
    "full_cycle.py": "a7574cb5965b434ab418453cac31fc229eadbeefd6d02eea410be410bb73e47c",
    "cycle_report.py": "e8c8b037d62be5a64deb82f846afedf5d698a1b8d8ca64d34508d9011c6e4c54",
}
HERE = Path(__file__).resolve().parent
MIB = 1024**2
MAX_AS = 1664*MIB
COUNTS = (1, 2, 4)


def identity():
    import cycle_report
    for module in (original, cycle_report):
        need(Path(module.__file__).resolve() == HERE/(module.__name__+".py"), "wrong runner import")
    need(original.check_sources() == PINS, "wrong 1880cdd runner")
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def resources():
    """Visible cgroup v2 ancestors and this process's allowed logical CPUs."""
    cg = Path("/sys/fs/cgroup")
    relative = next(r[3:] for r in Path("/proc/self/cgroup").read_text().splitlines()
                    if r.startswith("0::/"))
    here = (cg/relative.lstrip("/")).resolve()
    need(here.is_relative_to(cg) and (here/"cpu.max").exists(), "cgroup v2 limits unavailable")
    cpus = sorted(os.sched_getaffinity(0))
    limits, memory = [], []
    available = next(int(r.split()[1])*1024 for r in Path("/proc/meminfo").read_text().splitlines()
                     if r.startswith("MemAvailable:"))
    while True:
        if (here/"cpu.max").is_file():
            quota, period = (here/"cpu.max").read_text().split()
            if quota != "max":
                limits.append((int(quota), int(period)))
        for name in ("memory.max", "memory.high"):
            path = here/name
            if path.is_file() and (value := path.read_text().strip()) != "max":
                memory.append(int(value))
                available = min(available, int(value)-int((here/"memory.current").read_text()))
        if here == cg:
            break
        here = here.parent
    return dict(affinity=cpus, cpuMax=limits, usable=min([len(cpus), 4]+[q//p for q, p in limits]),
                memoryLimitMiB=min(memory)//MIB if memory else None, availableMiB=available//MIB)


def configure(count):
    info = resources()
    need(type(count) is int and count in COUNTS and count <= info["usable"], "worker CPU limit")
    need(info["availableMiB"] >= 1024*(count+1), "insufficient memory headroom")
    need(all(os.environ.get(k) == val for k, val in THREADS.items()), "thread settings")
    # Lower both soft and hard ceilings. The original Node children inherit them too.
    limit = min([MAX_AS]+[x for x in resource.getrlimit(resource.RLIMIT_AS) if x != resource.RLIM_INFINITY])
    resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    os.sched_setaffinity(0, info["affinity"][:count])
    need(len(os.sched_getaffinity(0)) == count, "affinity limit")
    return dict(**info, workers=count, addressLimitBytes=limit, maxProcesses=1+2*count)


def support_signature(bones, local, caps):
    """Verify independent reconstruction including order, weld, closure and all cap IDs."""
    h = hashlib.sha256(json.dumps(caps, sort_keys=True, allow_nan=False).encode())
    h.update(local.tobytes())
    for slot, b in sorted(bones.items()):
        h.update(str((slot, b.closed)).encode())
        for a in (b.index.tri, b.points, b.faces):
            a.setflags(write=False)
            h.update(str((a.dtype.str, a.shape)).encode())
            h.update(a.tobytes())
    return h.digest()


def evaluate_group(evaluator, group, packets):
    need(type(group) is int and 0 <= group < len(GROUPS), "invalid group")
    first, rows = None, []
    for i, (row, matrices, swapped, faces, raw, distal, stats) in zip(GROUPS[group], packets, strict=True):
        poses = matrices.swapaxes(-1, -2) if swapped else matrices
        packet = row, poses, SimpleNamespace(faces=faces), raw, distal, stats
        trial, reused = original.Cycle.evaluate(evaluator, packet, first)
        rows.append((i, row, trial, reused))
        if first is None:
            first = trial
    return rows


def serve(fd):
    """Fresh interpreter, only a private inherited socket, no user-supplied result files."""
    try:
        with Connection(fd) as pipe:
            source = identity()
            v, solver = original.implementation()
            nonce, triangles, local, caps = pipe.recv()
            bones = {slot: v.Bone(t) for slot, t in triangles.items()}
            signature = support_signature(bones, local, caps)
            api = SimpleNamespace(FACE_IDS=caps, FEMUR=v.FEMUR, PATELLA=v.PATELLA,
                                  BAND=v.BAND, MOVABLE=v.MOVABLE, propose=v.propose)
            log = SimpleNamespace(token=object(), calls=0)
            evaluator = SimpleNamespace(v=api, solver=solver, local=local, bones=bones,
                                        face_ids=dict(caps), topology=None, log=log)
            pipe.send((nonce, "ready", source, signature))
            seen = set()
            while (message := pipe.recv()) is not None:
                key, group, packets = message
                need(key == nonce and group not in seen, "duplicate or stale request")
                seen.add(group)
                pipe.send((nonce, group, evaluate_group(evaluator, group, packets)))
            need(signature == support_signature(bones, local, caps), "changed support")
            pipe.send((nonce, "done", identity(), seen, log.calls))
    except Exception as exc:
        print("worker failure", original.safe_reason(exc), file=sys.stderr, flush=True)
        sys.exit(2)


def wire(packet):
    # Node yields transposed views of column-major matrices. Keep their exact
    # strides so BLAS sees the same operands after process serialization.
    row, poses, zones, raw, distal, stats = packet
    swapped = not poses.flags.c_contiguous
    matrices = poses.swapaxes(-1, -2) if swapped else poses
    need(matrices.flags.c_contiguous, "unsupported pose layout")
    return row, matrices, swapped, zones.faces, raw, distal, stats


def check_reply(nonce, group, reply):
    key, number, rows = reply
    need(key == nonce and type(number) is int and number == group, "stale or wrong reply")
    need(all(type(r[0]) is int for r in rows) and tuple(r[0] for r in rows) == GROUPS[group],
         "missing, duplicate or out-of-order ID")
    return rows


class Pool:
    """One in-flight group per worker. At most two waves including buffered replies."""
    def __init__(self, cycle, count):
        need(type(count) is int and count in COUNTS and count <= resources()["usable"], "worker CPU limit")
        self.cycle, self.count = cycle, count
        self.children, self.assigned, self.calls = {}, {}, {}
        self.nonce = os.urandom(16)
        self.source = identity()

    def open(self):
        c = self.cycle
        signature = support_signature(c.bones, c.local, c.face_ids)
        triangles = {k: b.index.tri for k, b in c.bones.items()}
        for _ in range(self.count):
            local, remote = socket.socketpair()
            with local, remote:
                fd = remote.fileno()
                child = subprocess.Popen([sys.executable, "-B", "-c",
                    f"from parallel_cycle import serve; serve({fd})"], cwd=HERE,
                    pass_fds=(fd,), process_group=0, stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL, env=dict(os.environ, **THREADS))
                pipe = Connection(local.detach())
                self.children[pipe] = child
                self.assigned[pipe], self.calls[pipe] = set(), 0
        for pipe in self.children:
            pipe.send((self.nonce, triangles, c.local, c.face_ids))
        for pipe in self.children:
            need(pipe.recv() == (self.nonce, "ready", self.source, signature), "worker identity")

    def ordered(self, start, batch):
        pending, ready = {}, {}
        take = send = start
        stop = start+len(batch)
        need(0 <= start < stop <= len(GROUPS) and len(batch) <= original.GROUPS_PER_BATCH, "invalid batch")
        while take < stop:
            for pipe in self.children:
                if pipe in pending or send == stop or send >= take+2*self.count:
                    continue
                packets = batch[send-start]
                for i, packet in zip(GROUPS[send], packets, strict=True):
                    need(packet[0] == self.cycle.log.clock[i], "stale emitted row")
                pipe.send((self.nonce, send, [wire(p) for p in packets]))
                self.assigned[pipe].add(send)
                pending[pipe] = send
                send += 1
            need(pending, "missing group")
            for pipe in wait(pending):
                group = pending.pop(pipe)
                rows = check_reply(self.nonce, group, pipe.recv())
                self.calls[pipe] += sum(not row[3] for row in rows)
                ready[group] = rows
            while take in ready:
                yield take, ready.pop(take)
                take += 1
        need(not pending and not ready and send == stop, "incomplete batch")

    def finish(self):
        for pipe in self.children:
            pipe.send(None)
        for pipe, child in self.children.items():
            expected = self.nonce, "done", self.source, self.assigned[pipe], self.calls[pipe]
            need(pipe.recv() == expected, "incomplete worker accounting")
            try:
                pipe.recv()
            except EOFError:
                pass
            else:
                need(False, "extra worker reply")
            need(child.wait() == 0, "worker exit")
        need(sum(self.calls.values()) == self.cycle.log.calls, "proposal accounting")

    def close(self):
        for pipe, child in self.children.items():
            if child.returncode is None:
                # The group also owns any still-running projection subprocess.
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            pipe.close()
        for child in self.children.values():
            child.wait()


@contextmanager
def pool_for(cycle, count):
    pool = Pool(cycle, count)
    try:
        pool.open()
        yield pool
        pool.finish()
    finally:
        pool.close()


class Parallel(original.Cycle):
    """Fold only the current invocation's verified replies through the original ledger."""
    def evaluate(self, item, prior):
        row, packet, trial, reused = item
        _, poses, zones, raw, distal, stats = packet
        v, log = self.v, self.log
        current = original.snapshot(poses, poses[v.FEMUR]@self.local, zones.faces, raw, distal, stats)
        if self.topology is None:
            self.topology = current[0][2]
        need(self.topology == current[0][2] and self.face_ids == v.FACE_IDS,
             "topology or cap IDs changed")
        need(row == packet[0] and trial.matches(trial.owner, current), "wrong result input")
        expected = prior is not None and prior.matches(log.token, current) and prior.value.state != "FAIL"
        need(reused is expected, "wrong group reuse")
        value = trial.value
        need(value.state in STATES, "unsupported worker status")
        if reused:
            need(prior.output == trial.output and prior.value.details == value.details, "changed reuse")
            return prior, True
        log.calls += 1
        if value.state in (OFF, ON):
            source = distal[2]
            need(source is not None and type(trial.output) is bytes and len(trial.output) == source.nbytes,
                 "missing worker output")
            out = np.frombuffer(trial.output, dtype=source.dtype).reshape(source.shape)
            m = v.MOVABLE
            need(out[:m.start].tobytes() == source[:m.start].tobytes()
                 and out[m.stop:].tobytes() == source[m.stop:].tobytes()
                 and out[m].astype(float).tobytes() == value.candidate.tobytes()
                 and source[m].astype(float).tobytes() == value.base.tobytes(), "worker output mismatch")
        else:
            need(trial.output is None, "unexpected hidden output")
        return original.Trial(log.token, current, replace(value, owner=log.token), trial.output), False

    def fold(self, pool, start, batch):
        for number, rows in pool.ordered(start, batch):
            inputs = batch[number-start]
            stream = ((row, p, t, reused) for p, (_, row, t, reused) in zip(inputs, rows, strict=True))
            self.group(GROUPS[number], stream)

    def run(self, count, progress=None):
        need(not self.log.records and self.log.calls == 0, "stale run")
        with pool_for(self, count) as pool:
            for start in range(0, len(GROUPS), original.GROUPS_PER_BATCH):
                groups = GROUPS[start:start+original.GROUPS_PER_BATCH]
                rows = [dict(self.log.clock[i]) for g in groups for i in g]
                self.max_rows = max(self.max_rows, len(rows))
                need(self.max_rows <= 65, "emission batch limit")
                stream = self.v.emit(self.recipe, self.frames, rows, self.three,
                                     self.bones[self.v.PATELLA], dict(self.face_ids))
                # Exhaust each pinned emitter, including its trailing-byte check.
                batch = [[next(stream, None) for _ in g] for g in groups]
                end = object()
                need(all(p is not None for group in batch for p in group), "truncated emission")
                need(next(stream, end) is end, "unexpected extra emitted row")
                self.fold(pool, start, batch)
                del batch
                if progress:
                    progress(self.log)
                gc.collect()
        self.current = None
        self.controls()
        self.log.complete()


def publish(target, report):
    """Atomic, no clobber. A failed or truncated run cannot publish a final file."""
    states = report["coverage"]["states"]
    need(report["completeCalendar"] and report["exitCode"] in (0, 3)
         and report["coverage"]["observed"] == COUNT and states[OFF]+states[ON] == COUNT
         and states["FAIL"] == states["HIDDEN"] == states["MISSING"] == 0
         and report["transitions"]["measured"] == COUNT-1, "incomplete final evidence")
    data = (json.dumps(report, sort_keys=True, allow_nan=False)+"\n").encode()
    temp = tempfile.NamedTemporaryFile(dir=target.parent, prefix=".vi-", delete=False)
    try:
        with temp:
            temp.write(data)
            temp.flush()
            os.fsync(temp.fileno())
        os.link(temp.name, target)
    finally:
        os.unlink(temp.name)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("r1", type=Path)
    parser.add_argument("--workers", required=True, type=int, choices=COUNTS)
    parser.add_argument("--report", required=True, type=Path)
    args = parser.parse_args(argv)
    audit = None
    try:
        need(args.report.parent.is_dir() and not os.path.lexists(args.report), "fresh report path required")
        limits = configure(args.workers)
        before = identity()
        v, solver = original.implementation()
        versions = original.versions()
        audit = Parallel(v, solver, *v.original(args.r1))
        audit.run(args.workers, original.progress)
        need(identity() == before, "source changed during execution")
        code, report = original.finish(audit)
        report.update(runnerSha256=PINS, versions=versions, verifiedR1=v.R1_SHA, original=v.R1,
                      distal=v.BASE, recipe=v.RECIPE, replay=v.B_REPLAY,
                      parallel=dict(base=BASE, sha256=before, limits=limits))
        if code in (0, 3) and report["transitions"]["measured"] == COUNT-1:
            publish(args.report, report)
            return code
        # Preserve reasons, IDs and missing edges without publishing partial results.
        print("NO FINAL", json.dumps(report, sort_keys=True, allow_nan=False), file=sys.stderr)
        return code or 2
    except KeyboardInterrupt:
        print("INTERRUPTED", file=sys.stderr)
        return 130
    except Exception as exc:
        label = "BLOCKED" if audit is None else "FAIL"
        print(label, original.safe_reason(exc), file=sys.stderr)
        if audit is not None:
            original.progress(audit.log)
        return 2


if __name__ == "__main__":
    def stop(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, stop)
    sys.exit(main())
