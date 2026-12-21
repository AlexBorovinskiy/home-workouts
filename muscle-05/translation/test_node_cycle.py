"""Runtime-only regressions. No archive, executable replacement or resource bypass."""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import node_cycle as n
from cycle_report import Invalid

p = n.p
CLI = [n.FLAG, "--workers", "1", "--preflight-only"]


def run_child(program, directory, env=None):
    settings = dict(os.environ, **p.THREADS)
    settings.update(env or {})
    return subprocess.run([sys.executable, "-B", "-c",
                           f"import sys; sys.path.insert(0, {str(n.HERE)!r})\n"+program],
                          cwd=directory, env=settings, capture_output=True, text=True, timeout=90)


def late_exit():
    """Actual installed Node. Only the small test program changes, after valid output."""
    p.configure(1)
    with n.installed() as (rt, _, _):
        path = str(rt.node)
    raw = subprocess.run([path, n.FLAG, "-e", n.PROBE], capture_output=True, timeout=20, check=True)
    codes = []
    for statement, expected in (("process.exitCode=1", 1), ("process.kill(process.pid,'SIGTERM')", -15)):
        script = n.PROBE+"\nprocess.once('beforeExit',()=>{"+statement+"});"
        actual = subprocess.run([path, n.FLAG, "-e", script], capture_output=True, timeout=20)
        n.need(actual.stdout == raw.stdout and actual.returncode == expected, "late exit not reproduced")
        out, err = io.StringIO(), io.StringIO()
        with patch.object(n, "PROBE", script), redirect_stdout(out), redirect_stderr(err):
            code = n.main(CLI)
        n.need(not out.getvalue() and code == 2 and f"Node wasm exit {expected}" in err.getvalue(),
               "accepted valid stdout from failed Node")
        codes.append(actual.returncode)
    print(json.dumps(codes))


def bindings():
    p.configure(1)
    # Parent and worker must agree even before allowing the worker's first Node call.
    with patch.object(n.Runtime, "invoke", side_effect=AssertionError("unexpected launch")):
        try:
            with n.installed(expected_launch="wrong"):
                raise AssertionError("wrong path accepted")
        except Invalid as exc:
            n.need("context" in str(exc), "wrong reason")
    for bad in ("process.stdout.write('[]')", "process.stdout.write('not-json')"):
        with patch.object(n, "PROBE", bad):
            try:
                with n.installed():
                    raise AssertionError("bad zero-exit result accepted")
            except ValueError:
                pass
        n.need(all(m.subprocess is subprocess for m in
                   (p, p.original, sys.modules["inputs"], sys.modules["translate"])), "bindings not restored")
    with n.installed() as (rt, v, solver):
        n.need(v.propose is solver.propose and v.emit is sys.modules["inputs"].emit, "changed implementation")
        with patch.dict(os.environ, NODE_OPTIONS="--no-warnings"):
            try:
                rt.check()
                raise AssertionError("inherited flag accepted")
            except Invalid:
                pass
        with patch.object(n.shutil, "which", return_value="node"):
            try:
                rt.check()
                raise AssertionError("relative path accepted")
            except Invalid:
                pass
        try:
            rt.sample_three("unverified")
            raise AssertionError("unverified dependency accepted")
        except Invalid:
            pass
        try:
            rt.run(["node", "--version"], input=b"", timeout=60, capture_output=True)
            raise AssertionError("unknown command accepted")
        except Invalid:
            pass
        try:
            rt.complete(0)
            raise AssertionError("earlier failure lost")
        except Invalid:
            pass
    n.need(not os.environ.get("NODE_OPTIONS") and solver.subprocess is subprocess, "leaked launch settings")
    print("restored")


class Compatibility(unittest.TestCase):
    def test_version_and_pinned_runner(self):
        for raw in (b"v22.1.0\n", b"v20.18.0\n", b"v22.16.0-rc1\n", b"v24.0.0\nextra"):
            with self.subTest(raw=raw), self.assertRaises(Invalid):
                n.version(raw)
        self.assertEqual(n.version(b"v22.2.0\n"), "v22.2.0")
        self.assertEqual(n.version(b"v22.16.0\n"), "v22.16.0")  # parser only
        with patch.object(n, "RUNNER", "0"*64), self.assertRaisesRegex(Invalid, "02447cb"):
            n.identity()

    def test_real_late_nonzero_and_signal_discard_valid_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            q = run_child("from test_node_cycle import late_exit; late_exit()", tmp)
            self.assertEqual(q.returncode, 0, q.stderr)
            self.assertEqual(json.loads(q.stdout), [1, -15])
            self.assertFalse(list(Path(tmp).iterdir()))

    def test_bindings_workers_and_bad_zero_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            q = run_child("from test_node_cycle import bindings; bindings()", tmp)
            self.assertEqual(q.returncode, 0, q.stderr)
            self.assertEqual(q.stdout.strip(), "restored")

    def test_real_emit_and_projection_error_paths(self):
        program = """
from test_node_cycle import n, p, Invalid
p.configure(1)
with n.installed() as (rt, _, _):
    key = rt.launch_key
    try:
        rt.run(["node", n.EMIT], input=b"{}", capture_output=True, timeout=600)
    except Invalid as exc:
        n.need(str(exc) == "Node emit exit 1" and rt.failed, "emitter failure lost")
    else:
        raise AssertionError("accepted invalid emitter input")
with n.installed(expected_launch=key) as (rt, _, _):
    try:
        rt.run(["node", n.PROJECT], input=b"bad-stride", capture_output=True, timeout=60)
    except SystemExit as exc:
        n.need(exc.code == 2 and rt.failed, "worker failure lost")
    else:
        raise AssertionError("accepted invalid projection")
"""
        with tempfile.TemporaryDirectory() as tmp:
            q = run_child(program, tmp)
            self.assertEqual(q.returncode, 0, q.stderr)
            self.assertEqual(q.stdout, "")
            self.assertIn("worker Node failure Node projection exit 1", q.stderr)
            self.assertFalse(list(Path(tmp).iterdir()))

    def test_preflight_with_stricter_limit_and_public_sampler(self):
        # Lower the ceiling in the isolated child only. Never relax an inherited one.
        program = """
import resource, node_cycle as n
limit = min([n.p.MAX_AS-4096]+[x for x in resource.getrlimit(resource.RLIMIT_AS) if x > 0])
resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
sys.exit(n.main([n.FLAG, '--workers', '1', '--preflight-only', '--public-three']))
"""
        with tempfile.TemporaryDirectory() as tmp:
            q = run_child(program, tmp)
            self.assertEqual(q.returncode, 0, q.stderr)
            data = json.loads(q.stdout)
            info = data["nodeRuntime"]
            self.assertEqual(data["disposition"], "PREFLIGHT_ONLY")
            self.assertFalse(data["completeCalendar"] or data["visible"])
            limit = data["limits"]["addressLimitBytes"]
            self.assertLess(limit, p.MAX_AS)
            self.assertEqual(info["addressLimitBytes"], [limit, limit])
            self.assertEqual(info["preflightExit"], {"version": 0, "wasm": 0, "pair": 0})
            self.assertEqual((info["samplerExit"], info["argvOption"], info["wasmSum"]), (0, n.FLAG, 42))
            self.assertNotIn(str(n.installed_node()), q.stdout)
            self.assertFalse(list(Path(tmp).iterdir()))

    def test_missing_cgroup_blocks_before_node_or_input(self):
        exists = Path.exists
        with patch.object(Path, "exists", lambda path: path.name != "cpu.max" and exists(path)), \
                patch.object(n, "installed") as launch, redirect_stderr(io.StringIO()) as err:
            self.assertEqual(n.main(CLI), 2)
        launch.assert_not_called()
        self.assertIn("cgroup v2 limits unavailable", err.getvalue())

    def test_no_ambient_flags_opt_in_or_stale_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"old.json"
            path.write_bytes(b"keep")
            cases = [(CLI[1:], "", "required"), (CLI, n.FLAG, "NODE_OPTIONS"),
                     (CLI, "--no-warnings", "NODE_OPTIONS"),
                     (CLI+["--max-old-space-size=8000"], "", "unrecognized"),
                     (CLI+["--report", str(path)], "", "preflight"),
                     (CLI[:-1]+["--report", str(path), "missing"], "", "fresh report"),
                     (CLI[:-1]+["--report", "fresh.json", "missing"], "", "exact R1 size")]
            for args, opts, label in cases:
                with self.subTest(label=label):
                    cmd = [sys.executable, "-B", str(n.HERE/"node_cycle.py"), *args]
                    q = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True, timeout=45,
                                       env=dict(os.environ, NODE_OPTIONS=opts))
                    self.assertEqual(q.returncode, 2, q.stderr)
                    self.assertIn(label, q.stderr)
                    self.assertEqual(q.stdout, "")
                    self.assertEqual(path.read_bytes(), b"keep")
                    self.assertFalse((Path(tmp)/"fresh.json").exists())

    def test_projection_accounting_excludes_reuse(self):
        rows = {i: {"disposition": p.ON if i in (1, 2) else p.OFF} for i in range(p.COUNT)}
        log = SimpleNamespace(records=rows, reused={2}, finished=True,
                              edges=dict.fromkeys(range(p.COUNT-1), {}))
        data = dict(parentExits0={"emit": 18, "sampler": 1}, workerProjectionExits0=1)
        n.attest_cycle(log, data)
        with self.assertRaisesRegex(Invalid, "projection"):
            n.attest_cycle(log, dict(data, workerProjectionExits0=0))
        with self.assertRaisesRegex(Invalid, "emission"):
            n.attest_cycle(log, dict(data, parentExits0={"emit": 17, "sampler": 1}))

    def test_original_crash_cancel_controls_through_new_worker_launcher(self):
        for mode, expected in (("crash", 2), ("cancel", 130)):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                program = ("import node_cycle as n, test_parallel as controls\n"
                           "n.p.configure(1)\nwith n.installed():\n"
                           f"    controls.fault_session({mode!r})")
                q = run_child(program, tmp)
                self.assertEqual(q.returncode, 0, q.stderr)
                self.assertEqual(json.loads(q.stdout), [expected, False, 1143])
                self.assertFalse(list(Path(tmp).iterdir()))


if __name__ == "__main__":
    unittest.main()
