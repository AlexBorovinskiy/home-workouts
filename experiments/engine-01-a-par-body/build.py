"""Pack verified par A inputs. The result is private and must stay outside Git."""
import argparse
import base64
import hashlib
import io
import json
import re
import runpy
import stat
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
R = runpy.run_path(str(HERE/"start.py"))
read, require, sha = R["read"], R["require"], R["sha"]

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


def text(path):
    return path.read_bytes().replace(b"\r\n", b"\n").decode("utf-8")


def checked(path, pin):
    source = text(path)
    require(sha(source.encode()) == pin, "source-"+path.name)
    return source


def csp(source):
    return "'sha256-"+base64.b64encode(hashlib.sha256(source.encode()).digest()).decode()+"'"


def shell():
    # No general import resolver. Only this list and these byte-exact shared modules.
    player = HERE.parent/"engine-01-a-offline-player"
    lib = HERE.parents[1]/"opensim-lab/vendor"
    modules = {
        "three": checked(lib/"three-anatomy.mjs",
                         "100a695a1f790c119eb782ba37f86ff3fa5aefedda4dfec4b601973b14ba5f66"),
        "archive.mjs": checked(player/"archive.mjs",
                               "64a908b5290715dbe87f3d6559a663e13ca5dd916b83e333b576790192abb8f0"),
        "importer.mjs": checked(player/"importer.mjs",
                                "3c52c974d92d147df28d64621563199cda345bdc5764d309b9ca1e705f11d9af"),
        "contract.mjs": checked(HERE/"contract.mjs",
                                "de3484a8b1bdcb012a4abfbd06b638229affa02e8438628d9ca7d75cf310601d"),
        "bank.mjs": checked(HERE/"bank.mjs",
                            "342633a03e533a450f915437127898256aabd4da2b642b1cc9ee1c3d4e1a53ee"),
        "feed.mjs": checked(HERE/"feed.mjs",
                            "8caac689f4f9688451e599cfe89ba668d276e4e308f3912a5d3c05ac862a98ea"),
        "pair.mjs": checked(HERE/"pair.mjs",
                            "e113747f491304f08ffbaa2f068d8c7c5078f11b05d6999996673e0dacc44249"),
        "stage.mjs": text(HERE/"stage.mjs"),
        "browser.mjs": text(HERE/"browser.mjs")
    }
    imports = {}
    for name, src in modules.items():
        if name != "three":
            src = src.replace("from '../../opensim-lab/vendor/three-anatomy.mjs'", "from 'three'")
            src = src.replace("from '../engine-01-a-offline-player/", "from '").replace("from './", "from '")
            require(all(spec in modules for spec in re.findall(r"from '([^']+)'", src)), "imports")
        imports[name] = "data:text/javascript;base64,"+base64.b64encode(src.encode()).decode()
    mapping = json.dumps({"imports": imports}, separators=(",", ":"))
    boot = "import 'browser.mjs';"
    style = text(HERE/"preview.css")
    policy = ("default-src 'none'; script-src "+csp(mapping)+" "+csp(boot)+
              " 'wasm-unsafe-eval' data:; style-src "+csp(style)+
              "; img-src data:; connect-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'")
    page = text(HERE/"index.html")
    for key, value in (("CSP", policy), ("STYLE", style), ("IMPORTS", mapping), ("BOOT", boot)):
        token = "@@"+key+"@@"
        require(page.count(token) == 1, "page-layout")
        page = page.replace(token, value)
    require(page.count("<!--PAYLOAD-->") == 1, "page-marker")
    return page.encode()


def qa_code():
    # Exact f19aff7a sources only. Neither the launcher nor the browser uses
    # this directory. QA can put it beside the existing 115-role modules.
    names = ("README.md", "audit.mjs", "bank.mjs", "check.mjs", "contract.mjs",
             "feed.mjs", "join.mjs", "lower.mjs", "pair.mjs", "test.mjs")
    source = {name: text(HERE/name).encode() for name in names}
    manifest = "".join(sha(source[name])+"  "+name+"\n" for name in sorted(source))
    require(sha(manifest.encode()) == "ca6816cc484d91504add7ef2643d3ba2bd5b78eeda9921750c122234bc5c08a9",
            "core-sources")
    return {"QA/engine-01-a-par-body/"+k: v for k, v in source.items()}


def parts(bank, par, geometry):
    # The forecast pin is checked before opening either comparison file.
    src = read(bank, R["BANK"], "forecast")
    html = shell()
    app = text(HERE/"start.py")
    tag = '(0, "SHELL_SHA256")'
    require(app.count(tag) == 1, "launcher")
    app = app.replace(tag, '(%d, "%s")' % (len(html), sha(html)))
    license_file = HERE.parents[1]/"opensim-lab/vendor/THREE-MIT-LICENSE.txt"
    license_text = checked(license_file, "8b378ebe60e2fe500158cb0ac71cb5e8b7d92953c2abcc63a0eb90499653b5bc")
    return {
        "inputs/par-a.bank": src,
        "inputs/par-a.record": read(par, R["RECORD"], "par-a"),
        "inputs/c05.zip": read(geometry, R["C05"], "c05"),
        "inputs/view.shell": html,
        "start.py": app.encode(),
        "START.cmd": WINDOWS.replace("\n", "\r\n").encode("ascii"),
        "START.command": MAC.encode("ascii"),
        "START-RU.txt": text(HERE/"START-RU.txt").encode(),
        "THREE-MIT-LICENSE.txt": license_text.encode(),
        **qa_code()
    }


def pack(files):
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
            method = zipfile.ZIP_STORED if name.endswith(".zip") else zipfile.ZIP_DEFLATED
            z.writestr(spec, data, compress_type=method, compresslevel=6)
    out = stream.getvalue()
    with zipfile.ZipFile(io.BytesIO(out)) as z:
        require(z.namelist() == sorted(entries) and z.testzip() is None, "zip-crc")
        for k, v in entries.items():
            require(z.read(k) == v, "zip-roundtrip")
    return out


def main():
    p = argparse.ArgumentParser(allow_abbrev=False)
    for name in ("bank", "par-replay", "c05"):
        p.add_argument("--"+name, type=Path, required=True)
    outputs = p.add_mutually_exclusive_group(required=True)
    outputs.add_argument("--out", type=Path)
    outputs.add_argument("--verify", type=Path)
    args = p.parse_args()
    path = args.out or args.verify
    payload = pack(parts(args.bank, args.par_replay, args.c05))
    require(all(path.resolve() != x.resolve() for x in (args.bank, args.par_replay, args.c05)),
            "file-alias")
    if args.out:
        # A repository uses either a HEAD or a worktree .git file. Some
        # managed workspaces also reserve an empty directory named .git.
        require(not any((a/".git"/"HEAD").is_file() or (a/".git").is_file()
                        for a in path.resolve().parents), "outside-checkout")
        with path.open("xb") as f:
            f.write(payload)
    pin = (len(payload), sha(payload))
    require(read(path, pin, "bundle") == payload, "zip-bytes")
    print("BUILT" if args.out else "VERIFIED", *pin)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, zipfile.BadZipFile) as e:
        print("BLOCKED", str(e) if isinstance(e, ValueError) else "file-or-zip", file=sys.stderr)
        sys.exit(1)
