"""Build or independently reproduce one private, byte-preserving owner ZIP."""
import argparse
import io
import os
from pathlib import Path
import runpy
import stat
import sys
import zipfile

HERE = Path(__file__).resolve().parent
APP = (HERE/"start.py").read_bytes().replace(b"\r\n", b"\n")
# Load the exact UTF-8 source that will run from the owner's folder.
R = runpy.run_path(str(HERE/"start.py"))
require, sha, read = R["require"], R["sha"], R["read"]
PLAYER_FILE, SEEK2_FILE = R["PLAYER_FILE"], R["SEEK2_FILE"]
# Known without B: sizes of stored entries plus ASCII ZIP headers, and the
# expected file list digest. Neither value stands for a hash of a finished ZIP.
OWNER_SIZE = 57216071
OWNER_MANIFEST = "fc06804fb3482fd957f8f56798a5f17b90556821a267752c238a88e92f06ff6e"

WINDOWS = """@echo off
setlocal
cd /d "%~dp0" || exit /b 1
where py >nul 2>&1
if errorlevel 1 goto plain
py -3 -I -B start.py
goto done
:plain
python -I -B start.py
:done
if errorlevel 1 (
  echo Check Python 3.9+ and the original extracted folder.
  pause
  exit /b 1
)
"""

MAC = """#!/bin/sh
cd "$(dirname "$0")" || exit 1
python3 -I -B start.py
status=$?
if [ "$status" -ne 0 ]; then
  printf '%s\\n' 'Check Python 3.9+ and the original extracted folder. Press Enter.'
  read answer
fi
exit "$status"
"""


def launchers():
    return {"start.py": APP,
            "START.cmd": WINDOWS.replace("\n", "\r\n").encode("ascii"),
            "START.command": MAC.encode("ascii"),
            "START-RU.txt": (HERE/"START-RU.txt").read_bytes().replace(b"\r\n", b"\n")}


def check_layout(files):
    info = {name: (len(data), sha(data)) for name, data in files.items()}
    info.update({PLAYER_FILE: R["PLAYER"], SEEK2_FILE: R["SEEK2"]})
    manifest = "".join(row[1]+"  "+name+"\n" for name, row in sorted(info.items())).encode("ascii")
    require(sha(manifest) == OWNER_MANIFEST, "launcher-hash")
    info["SHA256SUMS"] = (len(manifest), OWNER_MANIFEST)
    # 30-byte local header + 46-byte directory entry, each with its filename.
    require(22+sum(76+2*len(name)+row[0] for name, row in info.items()) == OWNER_SIZE,
            "launcher-size")


def pack(files):
    # No machine paths, locale, timestamps or compressor-version differences.
    # Only a closed list supplied by this builder. Nested ZIP bytes are stored as is.
    require("SHA256SUMS" not in files, "manifest")
    entries = dict(files)
    entries["SHA256SUMS"] = "".join(sha(raw)+"  "+name+"\n"
                                     for name, raw in sorted(files.items())).encode("ascii")
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", allowZip64=False) as z:
        for name, data in sorted(entries.items()):
            require(name.isascii() and "\\" not in name and ":" not in name and
                    all(p not in ("", ".", "..") for p in name.split("/")), "archive-path")
            spec = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            spec.create_system = 3
            spec.external_attr = (stat.S_IFREG | (0o700 if name == "START.command" else 0o600)) << 16
            z.writestr(spec, data, compress_type=zipfile.ZIP_STORED)
    result = stream.getvalue()
    with zipfile.ZipFile(io.BytesIO(result)) as z:
        require(z.namelist() == sorted(entries) and z.testzip() is None, "archive-crc")
        for entry in z.infolist():
            require(entry.compress_type == zipfile.ZIP_STORED and
                    z.read(entry) == entries[entry.filename], "archive-roundtrip")
    return result


def assemble(source, target):
    files = launchers()
    check_layout(files)
    raw = read(source, R["PLAYER"], "player")
    html, _ = R["player"](raw)
    R["shell"](html)
    # Only an opaque input at packaging time. No code in either ZIP is run here.
    seek2 = read(target, R["SEEK2"], "seek2")
    out = pack({**files, PLAYER_FILE: raw, SEEK2_FILE: seek2})
    with zipfile.ZipFile(io.BytesIO(out)) as z:
        require(len(out) == OWNER_SIZE and sha(z.read("SHA256SUMS")) == OWNER_MANIFEST,
                "bundle-layout")
    return out


def save(path, raw):
    # Never replace anything, in particular either supplied original.
    try:
        with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY |
                               getattr(os, "O_BINARY", 0), 0o600), "wb") as out:
            out.write(raw)
            out.flush()
            os.fsync(out.fileno())
    except FileExistsError:
        raise ValueError("output-exists") from None
    read(path, (len(raw), sha(raw)), "output")


def main():
    cli = argparse.ArgumentParser(allow_abbrev=False, description=__doc__)
    cli.add_argument("--player", required=True, type=Path)
    cli.add_argument("--seek2", required=True, type=Path)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--verify", type=Path)
    opts = cli.parse_args()
    dest = opts.out or opts.verify
    require(len({p.resolve() for p in (opts.player, opts.seek2, dest)}) == 3, "path-alias")
    if opts.out:
        require(not os.path.lexists(dest), "output-exists")
    raw = assemble(opts.player, opts.seek2)
    if opts.out:
        save(dest, raw)
    else:
        read(dest, (len(raw), sha(raw)), "bundle")
    print("VERIFIED" if opts.verify else "BUILT", len(raw), sha(raw))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        reason = str(exc) if isinstance(exc, ValueError) and str(exc).isascii() and len(str(exc)) < 32 else "input-output"
        print("BLOCKED", reason, file=sys.stderr)
        sys.exit(1)
