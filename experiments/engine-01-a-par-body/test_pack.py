"""Offline roundtrip of a real par A bundle and the extracted owner's preflight."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent


def require(ok, code):
    if not ok:
        raise ValueError(code)


def run(cwd, args, expected, token=None, reason=None):
    cmd = [sys.executable, "-I", "-B", *args]
    proc = subprocess.run(cmd, cwd=cwd, input=token, capture_output=True, timeout=90)
    require(proc.returncode == expected and b"http://" not in proc.stdout, "code-or-launch")
    if reason:
        require(reason.encode() in proc.stderr, reason)
    return proc.stdout


def verify(args, tmp):
    raw = args.zip.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    result = run(HERE, ["build.py", "--bank", args.bank, "--par-replay", args.par_replay,
                        "--c05", args.c05, "--verify", args.zip], 0)
    require(result.decode().split() == ["VERIFIED", str(len(raw)), digest], "rebuild")
    expected = {"inputs/par-a.bank", "inputs/c05.zip", "inputs/par-a.record", "inputs/view.shell",
                "start.py", "START-RU.txt", "START.cmd", "START.command", "THREE-MIT-LICENSE.txt",
                "SHA256SUMS"}
    expected.update("QA/engine-01-a-par-body/"+name for name in
                    ("README.md", "audit.mjs", "bank.mjs", "check.mjs", "contract.mjs",
                     "feed.mjs", "join.mjs", "lower.mjs", "pair.mjs", "test.mjs"))
    with zipfile.ZipFile(args.zip) as z:
        require(z.namelist() == sorted(expected) and z.testzip() is None, "layout")
        require((z.getinfo("START.command").external_attr >> 16) & 0o100, "executable")
        require(all((i.external_attr >> 16) & 0o170000 == 0o100000 for i in z.infolist()), "regular")
        z.extractall(tmp)
    files = (tmp/"SHA256SUMS").read_text().splitlines()
    require(len(files) == len(expected)-1, "sums")
    for name, line in zip(sorted(expected-{"SHA256SUMS"}), files):
        require(line == hashlib.sha256((tmp/name).read_bytes()).hexdigest()+"  "+name, "sha256")
    require(b"\r\n" in (tmp/"START.cmd").read_bytes(), "windows")
    shell = (tmp/"inputs/view.shell").read_bytes()
    require(b"connect-src 'none'" in shell and b'type="file"' not in shell and
            shell.count(b"<!--PAYLOAD-->") == 1, "shell")
    blank = run(tmp, ["start.py"], 0, b"\n")
    require(blank, "prompt")
    if shutil.which("sh"):
        result = subprocess.run([shutil.which("sh"), tmp/"START.command"], cwd=tmp.parent, input=b"\n",
                                capture_output=True, timeout=40)
        require(result.returncode == 0 and result.stdout == blank, "shell-cancel")
    run(tmp, ["start.py", "--check"], 0)
    run(tmp, ["start.py", "--unknown"], 1, b"1\n", "arguments")
    for name, code in (("par-a.bank", "forecast"), ("par-a.record", "par-a"),
                       ("c05.zip", "c05"), ("view.shell", "app")):
        p = tmp/"inputs"/name
        # Only the throwaway extraction is modified. Replacing a single byte
        # must not carry on to a URL, an alternate mode or another reader.
        with p.open("r+b") as f:
            offset = p.stat().st_size//2
            f.seek(offset)
            orig = f.read(1)
            f.seek(offset)
            f.write(bytes([orig[0] ^ 1]))
        run(tmp, ["start.py", "--manual"], 1, b"1\n", code+"-sha256")
        with p.open("r+b") as f:
            f.seek(offset)
            f.write(orig)
    run(tmp, ["start.py", "--check"], 0)
    (tmp/"inputs/par-a.bank").rename(tmp/"hold.bank")
    (tmp/"inputs/par-a.record").rename(tmp/"hold.record")
    run(tmp, ["start.py", "--check"], 1, None, "forecast-file")
    run(HERE, ["build.py", "--bank", tmp/"inputs/par-a.bank", "--par-replay",
               tmp/"inputs/par-a.record", "--c05", args.c05, "--out", tmp/"missing.zip"],
        1, None, "forecast-file")
    require(not (tmp/"missing.zip").exists(), "partial")
    print(json.dumps(dict(reproduced=True, bytes=len(raw), sha256=digest, crc=len(expected), sums=len(files),
                          preflight=True, cancellation=True, modifiedRejected=4, forecastFirst=True,
                          browser=False, seek2BKeys=0)))


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    for name in ("bank", "par-replay", "c05", "zip"):
        parser.add_argument("--"+name, type=lambda s:Path(s).absolute(), required=True)
    with tempfile.TemporaryDirectory(prefix="par A QA ") as folder:
        verify(parser.parse_args(), Path(folder))


if __name__ == "__main__":
    main()
