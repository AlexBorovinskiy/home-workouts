"""Check the real CLI, byte transport and launch gate. This test never accepts B."""
import argparse
import io
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
BUILD = runpy.run_path(str(HERE/"build.py"))
APP = BUILD["R"]
require, sha = APP["require"], APP["sha"]


def invoke(script, *args, reply="", code=1, reason=None):
    result = subprocess.run([sys.executable, "-I", "-B", str(script), *map(str, args)],
                            input=reply.encode("ascii"), capture_output=True, timeout=30)
    require(result.returncode == code and b"http://" not in result.stdout, "unexpected-launch")
    if reason is not None:
        require(reason.encode() in result.stderr, "expected-"+reason)


def exercise(path):
    raw = APP["read"](path, APP["PLAYER"], "player")
    html, profile = APP["player"](raw)
    header, imports, original, main, _ = APP["shell"](html)
    require("connect-src 'none'" in header and 'type="file"' not in header and
            "openDemo" not in main and "await demo()" not in main, "entry")
    require(original[original.index("async function chooseArchive"):original.index("function jump")] in main and
            original[original.index("function jump"):original.index("function guide")] in main and
            original[original.index("async function activate"):original.index("async function demo")] in main and
            main.index("await chooseProfile(") < main.index("await chooseArchive("), "guards-or-controls")
    require(sha(imports.encode()) == "d7fdb5d22babbe2436fcff47c9831a0b29b78025a18c8cdf7f11994b4a9687eb",
            "module-map")

    # Exercise pack() determinism and extraction only on a deliberately INCOMPLETE
    # layout. No fake B entry. This layout must always fail the production preflight.
    scripts = BUILD["launchers"]()
    BUILD["check_layout"](scripts)
    try:
        BUILD["check_layout"]({**scripts, "start.py": scripts["start.py"]+b" "})
    except ValueError as exc:
        require(str(exc) == "launcher-hash", "changed-code")
    else:
        raise ValueError("accepted-changed-code")
    files = {**scripts, APP["PLAYER_FILE"]: raw}
    data = BUILD["pack"](files)
    require(data == BUILD["pack"](dict(reversed(list(files.items())))), "nondeterministic")
    with tempfile.TemporaryDirectory(prefix="QA 45 ") as folder:
        root = Path(folder)
        with zipfile.ZipFile(io.BytesIO(data)) as zipped:
            require(APP["SEEK2_FILE"] not in zipped.namelist() and zipped.testzip() is None and
                    zipped.read(APP["PLAYER_FILE"]) == raw, "roundtrip")
            require((zipped.getinfo("START.command").external_attr >> 16) & 0o100, "mac-mode")
            zipped.extractall(root)
        require((root/"START.command").read_bytes().startswith(b"#!/bin/sh\n") and
                b"\r\n" in (root/"START.cmd").read_bytes(), "launchers")
        # Exercise the portable shell launcher from a different working directory.
        # No successful owner launch is possible without the authentic second input.
        sh = shutil.which("sh")
        if sh:
            for answer, status in [(b"\n", 0), (b"1\n\n", 1)]:
                attempt = subprocess.run([sh, str(root/"START.command")], input=answer, cwd=root.parent,
                                         capture_output=True, timeout=30)
                require(attempt.returncode == status and b"http://" not in attempt.stdout and
                        (status == 0 or b"seek2-file" in attempt.stderr), "shell-launch")
        player, missing = root/APP["PLAYER_FILE"], root/APP["SEEK2_FILE"]
        for row in (root/"SHA256SUMS").read_text(encoding="ascii").splitlines():
            expected, name = row.split("  ")
            require(sha((root/name).read_bytes()) == expected, "manifest")
        # Even an incomplete folder can decline launch without an input lookup.
        invoke(root/"start.py", "--manual", reply="\n", code=0)
        invoke(root/"start.py", "--manual", reply="1\n", reason="seek2-file")
        invoke(root/"start.py", "--check", reason="seek2-file")
        invoke(root/"start.py", "--demo", reason="arguments")
        exe = HERE/"build.py"
        out = root/"never-created.zip"
        def blocked(a, b, reason, flag="--out", dest=out):
            invoke(exe, "--player", a, "--seek2", b, flag, dest, reason=reason)
            require(not out.exists(), "partial-output")

        damaged = bytearray(raw)
        damaged[len(raw)//2] ^= 1
        bad = root/"damaged-player.zip"
        bad.write_bytes(damaged)
        cut = root/"truncated-player.zip"
        cut.write_bytes(raw[:-1])
        blocked(player, missing, "seek2-file")
        blocked(bad, missing, "player-sha256")
        blocked(cut, missing, "player-size")
        blocked(missing, player, "player-file")
        blocked(player, bad, "seek2-size")
        blocked(player, player, "path-alias")
        blocked(player, missing, "path-alias", dest=player)
        blocked(player, missing, "output-exists", dest=cut)
        blocked(player, missing, "seek2-file", "--verify")
        invoke(exe, "--player", player, "--out", out, code=2)
        require(not out.exists() and player.read_bytes() == raw and cut.read_bytes() == raw[:-1],
                "overwritten-input")
        player.write_bytes(damaged)
        invoke(root/"start.py", "--manual", reply="1\n", reason="player-sha256")
        # A re-opened bundle whose content changed must fail even at unchanged length.
        sealed = root/"check.bin"
        BUILD["save"](sealed, data)
        try:
            BUILD["save"](sealed, data)
        except ValueError as e:
            require(str(e) == "output-exists", "existing")
        else:
            raise ValueError("replaced-output")
        with sealed.open("r+b") as fp:
            fp.write(b"Q")
        try:
            APP["read"](sealed, (len(data), sha(data)), "bundle")
        except ValueError as e:
            require(str(e) == "bundle-sha256", "mutation")
        else:
            raise ValueError("unnoticed-mutation")
    return {"scope": "player-only-incomplete", "productionBuilds": 0, "seek2Opened": 0,
            "plannedOwnerSize": BUILD["OWNER_SIZE"], "plannedOwnerManifest": BUILD["OWNER_MANIFEST"],
            "player": sha(raw), "profile": sha(profile), "moduleMap": sha(imports.encode()),
            "assemblyCode": sha(main.encode()), "repeatableIncompleteLayout": sha(data),
            "rejectedBuildCalls": 10, "decline": True, "shellGateTested": bool(sh),
            "missingOrChangedSourceBlocked": True}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--player", type=Path, required=True)
    print(json.dumps(exercise(parser.parse_args().player)))
