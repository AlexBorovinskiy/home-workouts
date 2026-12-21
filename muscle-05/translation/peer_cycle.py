"""Opt-in, single-process VI candidate for the original 1880cdd tree.

Only a duplicate pure SAT query inside one unchanged peer comparison is
memoized. The original CLI and its twelve dependency pins stay untouched.
"""
from __future__ import annotations

from contextlib import contextmanager, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import signal
import sys
from types import SimpleNamespace

import full_cycle as original
from cycle_report import need

BASE = "1880cdd17f091dd2d930d1d2569cf4171aa1a4a3"
RUNNER = {
    "full_cycle.py": "a7574cb5965b434ab418453cac31fc229eadbeefd6d02eea410be410bb73e47c",
    "cycle_report.py": "e8c8b037d62be5a64deb82f846afedf5d698a1b8d8ca64d34508d9011c6e4c54",
}


def identity():
    here = Path(__file__).resolve().parent
    for name, expected in RUNNER.items():
        module = sys.modules[name[:-3]]
        need(Path(module.__file__).resolve() == (here/name).resolve()
             and hashlib.sha256((here/name).read_bytes()).hexdigest() == expected,
             "wrong 1880cdd runner")
    need(original.check_sources() == RUNNER, "unexpected module set")
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def exact(a):
    return a.dtype.str, a.shape, a.tobytes()


class PeerIndex:
    """Lifetime: one peer of one call. Store only after a successful query."""
    def __init__(self, index, counters):
        self.index, self.counts = index, counters
        self.key = None
        self.result = None

    def hits(self, triangles):
        key = exact(triangles)
        if self.key == key:
            self.counts["repeatedSAT"] += 1
            return self.result.copy()
        self.counts["computedSAT"] += 1
        hits = self.index.hits(triangles)
        self.key, self.result = key, hits.copy()
        return hits

    def pairs(self, triangles):
        return self.index.pairs(triangles)


@contextmanager
def unchanged_peers(solver):
    """Private scope of the dedicated single-threaded CLI. Restore on every exit.

    Keep the pinned peer_check body and all signed-distance, enclosure, surface
    and swept checks. No VTK queries, parts of moved surfaces or different
    peers share an answer. Only the two full SAT inputs on the same index can
    coincide. No cross-pose or global result table.
    """
    before = solver.peer_check
    need(before.__module__ == solver.__name__ and before.__name__ == "peer_check",
         "unexpected peer check")
    counters = dict(unchanged=0, changed=0, computedSAT=0, repeatedSAT=0)

    def compare(a, b, peers, faces, band, report):
        if exact(a) != exact(b):
            counters["changed"] += 1
            return before(a, b, peers, faces, band, report)
        counters["unchanged"] += 1
        local = {name: SimpleNamespace(index=PeerIndex(peer.index, counters),
                                       points=peer.points, signed=peer.signed)
                 for name, peer in peers.items()}
        return before(a, b, local, faces, band, report)

    solver.peer_check = compare
    try:
        yield counters
    finally:
        solver.peer_check = before


def main(argv=None):
    """Run the exact CLI, labeling the candidate separately in its final JSON."""
    metadata = dict(base=BASE, experiment="unchanged-peer-sat")
    captured = io.StringIO()
    try:
        source = metadata["sha256"] = identity()
        _, solver = original.implementation()
        # Keep progress on stderr. Forward only a complete, consistent result.
        with unchanged_peers(solver) as counts, redirect_stdout(captured):
            metadata["counts"] = counts
            code = original.main(argv)
        report = json.loads(captured.getvalue())
        need(code == report["exitCode"] and code in (0, 2, 3, 130)
             and report["visible"] is False and report["continuousGuarantee"] is False,
             "inconsistent CLI result")
        need(identity() == source, "candidate changed during run")
    except SystemExit as exc:
        # argparse writes help to stdout, then exits without a ledger.
        if exc.code == 0:
            print(__doc__)
        print(captured.getvalue(), end="", flush=True)
        raise
    except KeyboardInterrupt:
        code, report = original.finish(None, "interrupted", True)
    except Exception as exc:
        code, report = original.finish(None, original.safe_reason(exc))
    report["candidate"] = metadata
    print(json.dumps(report, sort_keys=True, allow_nan=False), flush=True)
    return code


if __name__ == "__main__":
    def stop(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, stop)
    sys.exit(main())
