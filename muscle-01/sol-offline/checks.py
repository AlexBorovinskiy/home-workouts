"""Offline delivery controls. Only generated disposable stores are written."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zlib

RECEIVER = Path(__file__).with_name("receive.py").resolve()


def check(cwd, *args, code=0, contains=""):
    r = subprocess.run([sys.executable, "-IB", str(RECEIVER), *map(str, args)],
                       cwd=cwd, capture_output=True, text=True)
    if r.returncode != code or contains not in (r.stdout + r.stderr):
        raise RuntimeError("unexpected result for %s: exit=%d, expected %d %s" %
                           (args[0], r.returncode, code, contains))
    return r.stdout


def test(root, src, ui, repo):
    manifest = json.loads(check(root, "plan"))
    args = ["--src", src]
    check(root, "code", *args, "--ui", ui, contains="UI_OK")
    print("OK controlled source set and separate UI")
    damaged = root / "damaged"
    damaged.mkdir()
    files = list(manifest["sources"])
    for name in files:
        if name != "review.py":
            (damaged / name).write_bytes((src / name).read_bytes())
    check(root, "code", "--src", damaged, code=10, contains="SOURCE_MISSING_OR_LINK review.py")
    raw = (src / "review.py").read_bytes()
    (damaged / "review.py").write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
    check(root, "synthetic", "--src", damaged, "--ui", ui, code=11, contains="SOURCE_MISMATCH review.py")
    (damaged / "review.py").write_bytes(raw)
    (damaged / "extra").write_bytes(b"synthetic")
    check(root, "code", "--src", damaged, code=10, contains="UNEXPECTED_SOURCE_ENTRY")
    check(root, "code", *args, "--ui", damaged / "extra", code=11, contains="SOURCE_MISMATCH editor UI")
    print("OK missing file, same-size byte change, unexpected file and wrong UI refused")

    # Intentionally supply neither a checkout nor a private input to the stock synthetic test.
    check(root, "synthetic", *args, "--ui", ui, contains="SYNTHETIC_ONLY_OK")
    print("OK original synthetic browser entry without a repository")

    check(root, "objects", "--repo", root, code=13, contains="LOCAL_REPO_REQUIRED")
    empty = root / "empty.git"
    clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    clean["GIT_ALLOW_PROTOCOL"] = ""
    subprocess.run(["git", "init", "--quiet", "--bare", "--object-format=sha1", str(empty)],
                   cwd=root, env=clean, check=True)
    check(root, "load", *args, "--repo", empty, code=14, contains="MISSING_OR_UNREADABLE")
    # A deliberately mislabeled, entirely synthetic object in our disposable empty store.
    # The real store is neither linked nor copied. Its bytes and config are never written.
    registry = "549b20319684e2c0ab9896b0785566f40f0e5c22"
    folder = empty / "objects" / registry[:2]
    folder.mkdir(exist_ok=True)
    payload = b"x" * 15579
    (folder / registry[2:]).write_bytes(zlib.compress(b"blob 15579\0"+payload))
    check(root, "load", *args, "--repo", empty, code=15, contains="OBJECT_MISMATCH blob "+registry)
    print("OK missing store, missing objects and substituted registry refused")
    if repo is not None:
        check(root, "load", *args, "--repo", repo, contains="ORIGINAL_GEOMETRY_LOAD_OK")
        check(root, "verify", *args, "--repo", repo, "--html", damaged / "extra",
              code=17, contains="Soleus-3D.html SHA-256")
        print("OK unchanged geometry.load with local objects; original review.py rejected a dummy input")
    print("No private HTML or real drafts used in these delivery checks.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--src", required=True, type=Path)
    p.add_argument("--ui", required=True, type=Path)
    p.add_argument("--repo", type=Path, help="optional existing local Git store to check read-only")
    a = p.parse_args()
    with tempfile.TemporaryDirectory(prefix="sol-delivery-") as directory:
        test(Path(directory), a.src.resolve(), a.ui.resolve(), a.repo.resolve() if a.repo else None)
