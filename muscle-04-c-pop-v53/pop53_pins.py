"""Validate the exact private upstream packages before parsing or executing their content."""
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
POP = "63252264f8e050f127a99c1261e0f57af6c5566d"
C = "fabc8abd140aec7fc0086b4e71e38db05b26c540"
METHOD = "ad015a4d24da3e31b63e8769153e287afc8d1e33"
WINDOWS = "dcc79888bb8116e70adb6b08337fc55db1c0dd90"
POP_ZIP = "7c36f67c810034f524ec6d08d18aa62b128d83b823bb82e76a859e65e81050b1"
C_ZIP = "7a68a329ecfe36fa97ba96e456d1bc366f0dd8c5a5954c5b49dfd9d4b687bc59"
W_ZIP = "37b953e830c975ff42dab87651c3acdc86bded503d7d266e8dbc3021a3c8bd0a"
PIN = dict(pop=POP, popZip=POP_ZIP, C=C, cZip=C_ZIP, method=METHOD, windows=WINDOWS, windowsZip=W_ZIP)
SCOPE = "muscle-04/c-pop-v53-1"
HEADS = ("gastroc_med", "gastroc_lat")
NAME = "MUSCLE-04-c06-R309-POP-C-v5.3.zip"


def sha(data):
    return sha256(data).hexdigest()


def require(test, what):
    if not test:
        raise ValueError(what)


def canonical(obj):
    return json.dumps(obj, separators=(",", ":"), sort_keys=True, allow_nan=False, ensure_ascii=False).encode()


def private():
    os.umask(0o077)
    root = Path(os.environ["D"]).resolve(strict=True)
    require(root.is_dir() and not root.is_relative_to(HERE.parent) and not (root.stat().st_mode & 0o077),
            "D must be a private directory outside the repository")
    return root


def put(path, data):
    if path.exists():
        require(path.read_bytes() == data, "different existing " + path.name)
    else:
        with path.open("xb") as f:
            f.write(data)
    return sha(data)


def scripts(html):
    return re.findall(rb"<script[^>]*>(.*?)</script>", html, re.S)


def archive(path, expected):
    data = Path(path).read_bytes()
    require(sha(data) == expected, "incorrect package hash")
    with ZipFile(BytesIO(data)) as z:
        names = z.namelist()
        require(len(names) == len(set(names)) and all(Path(k).name == k and k not in (".", "..")
                for k in names), "unsafe archive layout")
        files = {k: z.read(k) for k in names}
    return files


def parents():
    pop = archive(os.environ["POP"], POP_ZIP)
    c = archive(os.environ["M04_C"], C_ZIP)
    for batch in (pop, c):
        meta = json.loads(batch["manifest.json"])
        require(meta["htmlSha256"] == sha(batch["index.html"]), "html")
        require(all(sha(batch[k]) == v for k, v in meta["membersSHA256"].items()), "archive manifest")
    p, s = (scripts(f["index.html"]) for f in (pop, c))
    require(len(p) == len(s) == 6 and p[:2] == s[:2] and p[3] == s[2], "skeleton clock or geometry mismatch")
    require(s[4] == (HERE.parent/"muscle-04-triceps"/"display.js").read_bytes(), "C display source")
    return pop, c, p, s


if __name__ == "__main__":
    _, _, p, s = parents()
    for name, block in zip(("renderer", "model", "geometry", "display", "POP player"),
                           (p[0], p[1], p[3], s[4], p[5]), strict=True):
        print(name, sha(block))
