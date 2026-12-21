"""Explicit Node compatibility mode for the pinned, offline VI process runner."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import shutil
import signal
import struct
import subprocess
import sys

# Match parallel_cycle before importing NumPy. No Node option in the environment.
if __name__ == "__main__":
    for key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS",
                "BLIS_NUM_THREADS", "VTK_SMP_MAX_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[key] = "1"

import parallel_cycle as p
from cycle_report import need

BASE = "02447cb557ec467ba11f504991dc7663d7e7b996"
RUNNER = "ba3c32f0592e33f98d41a8c5c4cbe11b5722f9f6907d3aec32ce297858d9417a"
THREE = "1e71e71b8384bdd161d29b0ccb2663b81535612d55df393ed01a344a8aa9218b"
HERE = Path(__file__).resolve().parent
EMIT = str(HERE.parent/"distal"/"emit.cjs")
PROJECT = str(HERE/"projection.cjs")
FLAG = "--disable-wasm-trap-handler"

# A minimal Wasm module with one exported 64 KiB memory. Observe the
# *child's* soft/hard limits, exercise both ends and wait for natural exit.
PROBE = r"""
const fs=require('node:fs');
const row=fs.readFileSync('/proc/self/limits','utf8').split('\n')
  .find(s=>s.startsWith('Max address space')).trim().split(/\s+/);
const wasm=Uint8Array.of(0,97,115,109,1,0,0,0,5,3,1,0,1,7,5,1,1,109,2,0);
WebAssembly.instantiate(wasm).then(({instance})=>{
  const m=new Uint8Array(instance.exports.m.buffer);
  m[0]=19; m[m.length-1]=23;
  process.stdout.write(JSON.stringify([process.version,process.execPath,
    process.execArgv.slice(0,-2),row.slice(3,5),m.length,m[0]+m[m.length-1]]));
}).catch(()=>{process.exitCode=1;});
"""
# The exact emit.cjs module checks Three r186 and calls vm.runInNewContext.
# Two artificial frames suffice to exercise Matrix4 decomposition and interpolation.
SAMPLER = r"""
const {sampler}=require(process.argv[1]);
const three=require('node:fs').readFileSync(0,'utf8');
const frames=[0,1].map(t=>({t,kneeFlexDeg:t,pelvisDropMm:t,
  matrices:Array.from({length:160},(_,i)=>
    [1,0,0,0,0,1,0,0,0,0,1,0,i===19?2*t:0,0,0,1])}));
process.stdout.write(JSON.stringify(sampler(three,frames)(.5).matrices[19]));
"""
# Two coincident 2-D triangles, unit weight and constant gap 2.
TEST_PAIR = struct.pack("<24d", 0,0,0,1, 1,0,0,1, 0,1,0,1,
                        0,0,2,0, 1,0,2,0, 0,1,2,0)


def identity():
    need(Path(p.__file__).resolve() == HERE/"parallel_cycle.py" and p.identity() == RUNNER,
         "wrong 02447cb process runner")
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def binary_digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def installed_node():
    need(not os.environ.get("NODE_OPTIONS"), "nonempty NODE_OPTIONS unsupported")
    located = shutil.which("node")
    need(located and Path(located).is_absolute(), "absolute Node resolution required")
    return Path(located).resolve(strict=True)


def version(raw):
    match = re.fullmatch(rb"v([0-9]+)\.([0-9]+)\.([0-9]+)\n", raw)
    need(match and tuple(map(int, match.groups())) >= (22, 2, 0), "requires Node >=22.2.0")
    return raw.decode("ascii").strip()


def stamp(path):
    s = path.stat()
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns


class Runtime:
    """Scoped launch adapter for four known module bindings in this CLI only."""
    PIPE, DEVNULL, SubprocessError = subprocess.PIPE, subprocess.DEVNULL, subprocess.SubprocessError

    def __init__(self, worker=False):
        self.worker = worker
        self.source = identity()
        self.node = installed_node()
        self.stamp = stamp(self.node)
        self.binary = binary_digest(self.node)
        self.limits = resource.getrlimit(resource.RLIMIT_AS)
        self.cpus = sorted(os.sched_getaffinity(0))
        need(0 < self.limits[0] == self.limits[1] <= p.MAX_AS and len(self.cpus) in p.COUNTS
             and all(os.environ.get(k) == value for k, value in p.THREADS.items()),
             "missing inherited limits")
        fingerprint = [self.source, self.binary, str(self.node), self.stamp, self.limits, self.cpus]
        self.launch_key = hashlib.sha256(json.dumps(fingerprint).encode()).hexdigest()
        self.children = []
        self.counts = Counter()
        self.failed = False
        self.check()

    def check(self):
        need(not self.failed, "prior Node failure")
        need(installed_node() == self.node and stamp(self.node) == self.stamp, "changed Node executable")
        need(resource.getrlimit(resource.RLIMIT_AS) == self.limits and
             sorted(os.sched_getaffinity(0)) == self.cpus, "changed runtime limits")

    def invoke(self, stage, args, payload, timeout):
        self.check()
        self.failed = True
        # No shell, PATH wrapper, env extension or arbitrary CLI flag. Do not
        # consume even a well-formed result until the process has exited cleanly.
        result = subprocess.run([str(self.node), FLAG, *args], input=payload,
                                capture_output=True, timeout=timeout)
        need(result.returncode == 0, f"Node {stage} exit {result.returncode}")
        self.counts[stage] += 1
        self.failed = False
        return result

    def check_output(self, command, **kw):
        need(command == ["node", "--version"] and kw == dict(stderr=self.PIPE, timeout=15),
             "unexpected version command")
        self.version_bytes = self.invoke("version", ["--version"], b"", 15).stdout
        return self.version_bytes

    def run(self, command, *, input, capture_output, timeout):
        # These are the only two actual Node launch sites of the pinned solver.
        try:
            script = command[1]
            need(command == ["node", script] and capture_output is True and isinstance(input, bytes)
                 and (script, timeout) in ((EMIT, 600), (PROJECT, 60)), "unexpected Node command")
            return self.invoke("emit" if script == EMIT else "projection", [script], input, timeout)
        except Exception as exc:
            self.failed = True
            if self.worker:
                # A runtime failure must not turn into an ordinary geometric rejection.
                print("worker Node failure", p.original.safe_reason(exc), file=sys.stderr, flush=True)
                raise SystemExit(2) from None
            raise

    def preflight(self):
        self.versions = p.original.versions()
        self.version = version(self.version_bytes)
        need(self.versions["node"] == self.version, "version disagreement")
        test = self.invoke("wasm", ["-e", PROBE], b"", 20)
        expected = [self.version, str(self.node), [FLAG], list(map(str, self.limits)), 65536, 42]
        need(json.loads(test.stdout) == expected, "invalid Node preflight result")
        probe = self.invoke("pair", [PROJECT], TEST_PAIR, 60)
        need(probe.stdout == b'{"blocked":false,"travel":2}', "invalid Node projection result")
        self.proof = dict(source=BASE, runnerSha256=RUNNER, candidateSha256=self.source,
                          node=self.version, executableSha256=self.binary, argvOption=FLAG,
                          addressLimitBytes=list(self.limits), cpus=self.cpus,
                          preflightExit=dict(version=0, wasm=0, pair=0), wasmBytes=65536,
                          wasmSum=42, pairTravel=2)
        # Keep host-specific paths out of diagnostics. Match the resolved
        # executable, source, option and inherited resources across processes.
        data = json.dumps([self.proof, self.launch_key], sort_keys=True).encode()
        self.key = hashlib.sha256(data).hexdigest()

    def sample_three(self, three):
        data = three.encode("utf-8")
        need(hashlib.sha256(data).hexdigest() == THREE, "wrong Three dependency")
        result = self.invoke("sampler", ["-e", SAMPLER, EMIT], data, 30)
        need(result.stdout == b'[1,0,0,0,0,1,0,0,0,0,1,0,1,0,0,1]', "invalid Three interpolation")

    def Popen(self, command, **kw):
        """Keep the exact private fd, process group, thread limits and pool protocol."""
        self.check()
        fd, = kw["pass_fds"]
        need(not self.worker and command == [sys.executable, "-B", "-c",
             f"from parallel_cycle import serve; serve({fd})"] and kw == dict(
                 cwd=HERE, pass_fds=(fd,), process_group=0, stdin=self.DEVNULL,
                 stdout=self.DEVNULL, env=dict(os.environ, **p.THREADS)), "unexpected worker command")
        # A separate tiny pipe carries only terminal counts. The original
        # worker's private data socket, acknowledgements and exit checks remain intact.
        reader, writer = os.pipe()
        try:
            start = (f"from node_cycle import worker; "
                     f"worker({fd},{writer},'{self.launch_key}','{self.key}')")
            kw["pass_fds"] = (fd, writer)
            child = subprocess.Popen([sys.executable, "-B", "-c", start], **kw)
        except BaseException:
            os.close(reader)
            raise
        finally:
            os.close(writer)
        self.children.append((child, os.fdopen(reader, "rb")))
        return child

    def complete(self, count):
        self.check()
        need(identity() == self.source and binary_digest(self.node) == self.binary,
             "changed candidate or Node")
        need(len(self.children) == count, "wrong worker count")
        projections = 0
        for child, stream in self.children:
            need(child.returncode == 0, "unconfirmed worker exit")
            message = json.loads(stream.read(1024))
            need(message[0] == self.key and len(message) == 2 and type(message[1]) is int
                 and message[1] >= 0 and not stream.read(1), "missing Node worker evidence")
            projections += message[1]
        return dict(**self.proof, checkedWorkers=count, workerProjectionExits0=projections,
                    samplerExit=0 if self.counts["sampler"] else None,
                    parentExits0=dict(self.counts))


@contextmanager
def installed(expected_launch=None):
    """Single-threaded CLI only. Bind the launch sites, never subprocess itself."""
    rt = Runtime(worker=expected_launch is not None)
    if expected_launch is not None:
        need(rt.launch_key == expected_launch, "worker launch context mismatch")
    v, solver = p.original.implementation()
    modules = (p, p.original, sys.modules["inputs"], solver)
    need(all(m.subprocess is subprocess for m in modules), "unexpected launcher binding")
    try:
        for module in modules:
            module.subprocess = rt
        rt.preflight()
        yield rt, v, solver
    finally:
        for module in modules:
            module.subprocess = subprocess
        for _, stream in rt.children:
            stream.close()


def worker(fd, writer, launch_key, key):
    try:
        with os.fdopen(writer, "wb") as result, installed(launch_key) as (rt, _, _):
            need(rt.key == key, "worker Node preflight mismatch")
            p.serve(fd)
            rt.complete(0)
            result.write(json.dumps([rt.key, rt.counts["projection"]]).encode())
    except Exception as exc:
        print("Node worker blocked", p.original.safe_reason(exc), file=sys.stderr, flush=True)
        sys.exit(2)


def attest_cycle(log, evidence):
    # Count only real proposals, never mirrored reuses. Each successful
    # nonzero solve in 02447cb executes exactly one projection subprocess.
    calls = evidence["parentExits0"]
    batches = (len(p.GROUPS)+p.original.GROUPS_PER_BATCH-1)//p.original.GROUPS_PER_BATCH
    need(calls.get("emit") == batches and calls.get("sampler") == 1, "incomplete Node emission")
    if log.finished and len(log.edges) == p.COUNT-1 and all(x is not None for x in log.edges.values()):
        active = sum(row["disposition"] == p.ON and i not in log.reused for i, row in log.records.items())
        need(evidence["workerProjectionExits0"] == active and not calls.get("projection"),
             "projection exit accounting")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument(FLAG, action="store_true", required=True, help="explicit Node argv opt-in")
    parser.add_argument("--workers", required=True, type=int, choices=p.COUNTS)
    parser.add_argument("--preflight-only", action="store_true", help="no archive, poses or final report")
    parser.add_argument("--public-three", action="store_true", help="also test pinned repository Three offline")
    parser.add_argument("--report", type=Path)
    parser.add_argument("r1", type=Path, nargs="?")
    args = parser.parse_args(argv)
    if args.preflight_only:
        if args.r1 or args.report:
            parser.error("preflight does not accept an archive or report")
    elif args.public_three:
        parser.error("--public-three is only for --preflight-only")
    elif not args.r1 or not args.report:
        parser.error("archive and fresh --report required")
    audit = None
    try:
        if args.report:
            need(args.report.parent.is_dir() and not os.path.lexists(args.report), "fresh report path required")
        limits = p.configure(args.workers)
        with installed() as (rt, v, solver):
            if args.preflight_only:
                if args.public_three:
                    rt.sample_three((HERE.parent.parent/"phone"/"three-offline.js").read_bytes().decode("utf-8"))
                print(json.dumps(dict(disposition="PREFLIGHT_ONLY", visible=False, completeCalendar=False,
                                      nodeRuntime=rt.complete(0), limits=limits), sort_keys=True))
                return 0
            recipe, frames, three, bones = v.original(args.r1)
            rt.sample_three(three)
            audit = p.Parallel(v, solver, recipe, frames, three, bones)
            audit.run(args.workers, p.original.progress)
            evidence = rt.complete(args.workers)
            attest_cycle(audit.log, evidence)
            code, report = p.original.finish(audit)
            report.update(runnerSha256=p.PINS, versions=rt.versions, verifiedR1=v.R1_SHA,
                          original=v.R1, distal=v.BASE, recipe=v.RECIPE, replay=v.B_REPLAY,
                          parallel=dict(base=p.BASE, sha256=RUNNER, limits=limits), nodeRuntime=evidence)
            if code in (0, 3) and report["transitions"]["measured"] == p.COUNT-1:
                p.publish(args.report, report)
                return code
            print("NO FINAL", json.dumps(report, sort_keys=True, allow_nan=False), file=sys.stderr)
            return code or 2
    except KeyboardInterrupt:
        print("INTERRUPTED", file=sys.stderr)
        return 130
    except Exception as exc:
        print("BLOCKED" if audit is None else "FAIL", p.original.safe_reason(exc), file=sys.stderr)
        if audit is not None:
            p.original.progress(audit.log)
        return 2


if __name__ == "__main__":
    def stop(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, stop)
    sys.exit(main())
