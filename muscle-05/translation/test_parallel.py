"""Public synthetic process, protocol, cancellation and publication controls."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import bench_parallel as b
import parallel_cycle as p
from cycle_report import Invalid
import test_full_cycle as accounting


def fault_session(fault):
    """Run only in a subprocess. Interrupt after actual dispatch, before collection."""
    def stop(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, stop)
    p.configure(1)
    cycle = p.Parallel(*b.fixture().args)
    opening, waiting = p.Pool.open, p.wait
    children = []

    def remember(pool):
        opening(pool)
        children.extend(pool.children.values())

    def interrupt(pending):
        if fault == "cancel":
            os.kill(os.getpid(), signal.SIGTERM)
        elif fault == "crash":
            children[0].kill()
        return waiting(pending)

    with patch.object(p.Pool, "open", remember), patch.object(p, "wait", interrupt):
        try:
            cycle.run(1)
        except KeyboardInterrupt:
            if fault != "cancel":
                raise
            code, data = p.original.finish(cycle, "interrupted", True)
        except (OSError, EOFError):
            if fault != "crash":
                raise
            code, data = p.original.finish(cycle, "worker lost")
        else:
            raise AssertionError("unexpected completion")
    if not children or any(child.returncode is None for child in children):
        raise AssertionError("unreaped worker")
    try:
        p.publish(Path("final.json"), data)
    except Invalid:
        pass
    else:
        raise AssertionError("partial evidence published")
    print(json.dumps([code, data["completeCalendar"], data["coverage"]["states"]["MISSING"]]))


class ProcessContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = b.fixture()
        cls.args, cls.batch = b.tube(cls.fixture)

    def test_pins_affinity_and_quota_admission(self):
        self.assertEqual(p.original.check_sources(), p.PINS)
        with patch.dict(p.PINS, {"full_cycle.py": "0"*64}), self.assertRaises(Invalid):
            p.identity()
        read = Path.read_text

        def fraction(path, *args, **kwargs):
            if path.name == "cpu.max":
                return "199999 100000"
            return read(path, *args, **kwargs)

        with patch.object(Path, "read_text", fraction), patch.object(os, "sched_getaffinity",
                                                                   return_value=set(range(8))):
            self.assertEqual(p.resources()["usable"], 1)
            for count in (0, 2, 3, 4, 8):
                with self.subTest(count=count), self.assertRaises(Invalid):
                    p.configure(count)
        with patch.object(p, "resources", return_value=dict(usable=4, availableMiB=1023)):
            with self.assertRaisesRegex(Invalid, "memory"):
                p.configure(1)

    def test_lost_worker_and_signal_cancel_reap_and_publish_nothing(self):
        for kind, expected in (("crash", 2), ("cancel", 130)):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as directory:
                cmd = [sys.executable, "-B", "-c",
                       f"from test_parallel import fault_session; fault_session({kind!r})"]
                child = subprocess.run(cmd, capture_output=True, text=True, timeout=60,
                                       env=dict(os.environ, PYTHONPATH=str(p.HERE), **p.THREADS),
                                       cwd=directory)
                self.assertEqual(child.returncode, 0, child.stderr)
                self.assertEqual(json.loads(child.stdout), [expected, False, 1143])
                self.assertEqual(list(Path(directory).iterdir()), [])

    def test_wrong_count_input_and_existing_report(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)/"final.json"
            for workers, old in ((3, False), (1, False), (1, True)):
                if old:
                    target.write_bytes(b"older unrelated file")
                cmd = [sys.executable, "-B", str(p.HERE/"parallel_cycle.py"), "--workers",
                       str(workers), "--report", str(target), str(Path(directory)/"missing")]
                q = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
                self.assertEqual(q.returncode, 2, q.stderr)
                self.assertFalse(q.stdout)
                self.assertNotIn(directory, q.stderr)
                if old:
                    self.assertIn("fresh report", q.stderr)
                    self.assertEqual(target.read_bytes(), b"older unrelated file")
                else:
                    self.assertFalse(target.exists())

    def test_duplicate_missing_wrong_nonce_group_and_intragroup_order(self):
        rows = [(0,), (1142,)]
        self.assertEqual(p.check_reply(b"run", 0, (b"run", 0, rows)), rows)
        for bad in ((b"old", 0, rows), (b"run", 1, rows), (b"run", 0, rows[::-1]),
                    (b"run", 0, rows[:1]), (b"run", 0, rows*2), (b"run", 0, [(0,), (0,)])):
            with self.subTest(bad=bad), self.assertRaises(Invalid):
                p.check_reply(b"run", 0, bad)

    def test_stale_or_edited_result_and_wrong_reuse(self):
        c = p.Parallel(*self.args)
        packet = self.batch[1][0]
        trial, _ = p.original.Cycle.evaluate(p.original.Cycle(*self.args), packet, None)
        changed = replace(trial, output=bytes([trial.output[0] ^ 1])+trial.output[1:])
        unsupported = replace(trial, value=replace(trial.value, details={"disposition": "BAD"}))
        for bad in (replace(trial, inputs=()), replace(trial, owner=object()), changed, unsupported):
            with self.assertRaises(Invalid):
                c.evaluate((packet[0], packet, bad, False), None)
        prior, _ = c.evaluate((packet[0], packet, trial, False), None)
        with self.assertRaisesRegex(Invalid, "wrong group reuse"):
            c.evaluate((packet[0], packet, trial, False), prior)
        with self.assertRaisesRegex(Invalid, "changed reuse"):
            c.evaluate((packet[0], packet, changed, True), prior)

    def test_signed_zero_forces_fresh_proposal_and_late_worker_exit_blocks(self):
        c = p.Parallel(*self.args)
        pair = [deepcopy(packet) for packet in self.batch[0]]
        self.assertEqual(pair[0][1][7, 3, 0], 0)
        pair[1][1][7, 3, 0] = -0.
        with self.assertRaises((OSError, EOFError)):
            with p.pool_for(c, 1) as pool:
                c.fold(pool, 0, [pair])
                self.assertEqual(c.log.calls, 2)
                self.assertEqual(c.log.mirrors[0], (False, True))
                child, = pool.children.values()
                child.kill()
                child.wait()
        self.assertFalse(c.log.finished)
        self.assertEqual(p.original.finish(c)[0], 2)

    def test_out_of_order_completion_and_steps_across_batches(self):
        if p.resources()["usable"] < 2:
            self.skipTest("needs two CPUs for out-of-order completion")
        expected, actual = p.original.Cycle(*self.args), p.Parallel(*self.args)
        for i, pair in enumerate(self.batch):
            expected.group(p.GROUPS[i], iter(pair))
        order = []
        waiting = p.wait

        def newest_first(pending):
            selected = list(pending)[-1]
            order.append(pending[selected])
            return waiting([selected])

        with p.pool_for(actual, 2) as pool, patch.object(p, "wait", newest_first):
            actual.fold(pool, 0, self.batch[:2])
            actual.fold(pool, 2, self.batch[2:])
        self.assertEqual(order[:2], [1, 0])
        for name in ("records", "edges", "mirrors", "calls", "reused"):
            self.assertEqual(getattr(expected.log, name), getattr(actual.log, name))
        self.assertEqual(actual.log.edges[1]["directionDeg"], 0)
        self.assertGreater(actual.log.edges[0]["toEditMm"], 0)
        self.assertEqual(actual.log.edges[2]["toEditMm"], 0)
        self.assertIsNone(actual.log.edges[3])

    def test_active_hold_whole_and_boundary_switches(self):
        # Two short synthetic assignments around the bottom. The hold is
        # never split. The left and right neighbours have zero edit.
        expected, actual = p.original.Cycle(*self.args), p.Parallel(*self.args)
        batch = []
        for number, example in ((569, self.batch[0][0]), (570, self.batch[1][0])):
            packets = [(self.fixture.rows[i], *example[1:]) for i in p.GROUPS[number]]
            batch.append(packets)
            expected.group(p.GROUPS[number], iter(packets))
        with p.pool_for(actual, 1) as pool:
            actual.fold(pool, 569, batch[:1])
            actual.fold(pool, 570, batch[1:])
        self.assertEqual(actual.log.calls, 2)
        self.assertEqual(actual.log.reused, {571, 572, 573})
        self.assertEqual(actual.log.edges, expected.log.edges)
        self.assertEqual(set(actual.log.edges), {569, 570, 571, 572})
        self.assertEqual(actual.log.edge(569)["fromState"], p.OFF)
        self.assertEqual(actual.log.edge(569)["toState"], p.ON)
        self.assertEqual(actual.log.edge(572)["fromState"], p.ON)
        self.assertEqual(actual.log.edge(572)["toState"], p.OFF)
        for i in (570, 571, 572):
            self.assertEqual(actual.anchors[i].inputs, expected.anchors[570].inputs)
            self.assertEqual(actual.anchors[i].output, expected.anchors[570].output)
            self.assertIsNotNone(actual.anchors[i].output)

    def test_worker_exit_after_ack_and_malformed_emission(self):
        c = p.Parallel(*self.args)
        with self.assertRaisesRegex(Invalid, "worker exit"):
            with p.pool_for(c, 1) as pool:
                child, = pool.children.values()
                real_wait = child.wait

                def nonzero():
                    real_wait()
                    return 7

                child.wait = nonzero
        self.assertIsNotNone(child.returncode)
        self.assertFalse(c.log.finished)
        for mode in ("missing", "duplicate", "trailer"):
            c = p.Parallel(*self.args)
            times = c.log.clock

            def emit(*args):
                for index, row in enumerate(args[2]):
                    if index == 2 and mode == "missing":
                        return
                    if index == 1 and mode == "duplicate":
                        row = times[0]
                    yield (row, *self.batch[0][0][1:])
                if mode == "trailer":
                    yield None

            with self.subTest(mode=mode), patch.object(c.v, "emit", emit), self.assertRaises(Invalid):
                c.run(1)
            self.assertFalse(c.log.records or c.log.finished)

    def test_atomic_no_clobber_and_missing_evidence(self):
        # Original accounting-only sentinel. No archive or production API substitution.
        accounting.FullCycle.setUpClass()
        case = accounting.FullCycle()
        code, report = case.exercise()
        self.assertEqual(code, 0)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/"final.json"
            for mode in ("hidden", "mix"):
                _, rejected = case.exercise(mode)
                with self.assertRaises(Invalid):
                    p.publish(path, rejected)
            with patch.object(os, "link", side_effect=OSError), self.assertRaises(OSError):
                p.publish(path, report)
            self.assertEqual(list(Path(directory).iterdir()), [])
            link = os.link

            def inspect(temp, dest):
                self.assertFalse(path.exists())
                self.assertEqual(json.loads(Path(temp).read_bytes()), report)
                link(temp, dest)

            with patch.object(os, "link", inspect):
                p.publish(path, report)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            _, mismatch = case.exercise("mismatch")
            self.assertEqual(mismatch["exitCode"], 3)
            with self.assertRaises(FileExistsError):
                p.publish(path, mismatch)
            self.assertEqual(json.loads(path.read_bytes()), report)
            self.assertEqual(list(Path(directory).iterdir()), [path])
            rejected = Path(directory)/"mismatch.json"
            p.publish(rejected, mismatch)
            self.assertEqual(json.loads(rejected.read_bytes())["disposition"], "HIDDEN")


if __name__ == "__main__":
    unittest.main()
