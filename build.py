"""Rebuild only the two public source trees from an existing local Git object store."""

import hashlib
import io
import lzma
import os
from pathlib import Path
import subprocess
import sys
import tarfile

ADAPTER = "857519e4c8a0dbb9dba4da61a1ad0b825a7b421b"
OLD = "356f33270ee646327e3c2dae00fa37d53245dd78"
NEW = "29ccbd6f52a2d64a09d5e856be55ff336ded4901"
OLD_BLOB = "0debe136a708a603dbacea0ffdcf77ec80d535ba"
NEW_BLOB = "d50ee1be1ff7272298ff2f926fcd0413724129c8"
MANIFEST_SHA256 = "c23d7d0882bd3606799cf61ad15624c309c94c2c3f66f496eb84384e1a5a9b52"
FRESH = "experiments/route-scan-fresh/"
SCANNER = "muscle-functional/route_scan.py"


def build(repo, dest):
    def git(*args):
        return subprocess.check_output(["git", "-C", repo, "--no-replace-objects", *args],
                                       env=dict(os.environ, GIT_NO_LAZY_FETCH="1"))

    files = {}
    provenance = {}

    def add(target, rev, src, expected=None):
        oid = git("rev-parse", f"{rev}:{src}").decode().strip()
        data = git("cat-file", "blob", oid)
        actual = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
        if actual != oid or (expected and oid != expected) or target in files:
            raise ValueError(target)
        files[target] = data
        provenance[target] = (rev, src, oid, str(len(data)), hashlib.sha256(data).hexdigest())
        return data

    for name in ("fresh.py", "toy_fixture.py", "sources.txt"):
        add("adapter/" + FRESH + name, ADAPTER, FRESH + name)
    add("producer/fixture-857519e4/toy_fixture.py", ADAPTER, FRESH + "toy_fixture.py")
    manifest = files["adapter/" + FRESH + "sources.txt"]
    if hashlib.sha256(manifest).hexdigest() != MANIFEST_SHA256:
        raise ValueError("unexpected adapter manifest")
    for line in manifest.decode("ascii").splitlines():
        blob, name = line.split()
        if not name.endswith(".py") or (name == SCANNER and blob != OLD_BLOB):
            raise ValueError(name)
        src = "experiments/" + name
        if git("rev-parse", f"{ADAPTER}:{src}").decode().strip() != blob:
            raise ValueError(src)
        add("adapter/" + src, OLD, src, blob)
        add("producer/" + src, NEW, src, NEW_BLOB if name == SCANNER else blob)

    names = sorted(files)
    sums = "".join(f"{provenance[n][-1]}  {n}\n" for n in names)
    records = ["archive_path\tcommit\tsource_path\tgit_blob\tbytes\tsha256\n"]
    records += ["\t".join([n, *provenance[n]]) + "\n" for n in names]
    files["SHA256SUMS"] = sums.encode("ascii")
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for name in sorted(files):
            info = tarfile.TarInfo(name)
            info.size, info.mode, info.mtime = len(files[name]), 0o644, 0
            tar.addfile(info, io.BytesIO(files[name]))
    data = lzma.compress(raw.getvalue(), format=lzma.FORMAT_XZ, preset=6)
    dest.mkdir(parents=True)
    (dest / "manifest.tsv").write_bytes("".join(records).encode("ascii"))
    with (dest / "route-sources.tar.xz").open("xb") as f:
        f.write(data)
    print(len(names), "source files,", len(data), "archive bytes,", hashlib.sha256(data).hexdigest())


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: python3 -IB build.py LOCAL_REPOSITORY OUTPUT_DIRECTORY")
    build(Path(sys.argv[1]), Path(sys.argv[2]))
