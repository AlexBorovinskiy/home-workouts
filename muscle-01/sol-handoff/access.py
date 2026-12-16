"""Preflight for an authorized SOL reviewer. Only --fetch may contact origin."""
import argparse
import hashlib
from http.client import HTTPConnection, HTTPException
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading

EDITOR = "6b60b87a089371d5044f3fca86fd4200cb80037e"
FOLDER = "muscle-01/sol-review/"
INPUTS = {
    "bindings": ("af08353e9637fe28960a8a49901f4639961afc4b", "muscle-01/bindings/right.json",
                 "ed8bd669a8f0bde482d1e216114cf51268e5792a00ca8b708141b56240d17a74"),
    "atlas": ("89238d8e1c87b0c94fe23db3c7b277b44e0b4265", "ct-ankle-atlas.zip",
              "f14ab3a97cd7adf035d8177727397bee6e1907ad86f68e03a3699db92f3fd2ba"),
    "trajectory": ("30e58d4082af49b1647e159bde86184be10ba068",
                   "experiments/ankle-recalibration/results/squat_frames_tripod_sup.json",
                   "98938fe52a460230e6f09ada831caff6b106e35df592afd58e2ec048948f7e5b"),
}
FILES = {
    "review.py": "ae236e98cfd12116e7418914cf8b06f1f09c8c8bbdea62da7b94ac2578f983b4",
    "geometry.py": "89499c4c634e0ac2f69f087d64e8fe116e7b3af6a6e59417e03204be617a2b19",
    "seeds.py": "e8f6dacfec2a8b5db6881b94ea21e5957968bd0d63fde6c71e0b30ddae8df294",
    "index.html": "c226540c878d4874abda52d66ae02407dd299debe58af35b69626a0afc1a480a",
    "style.css": "c62179d2996012d6ce0289f604a3f7749c176f3b7a39032553dceac15f718877",
    "app.js": "2b48184bf6644a9ac8a51cae2e3820bb03f41cc09826d404dd2ab9ebe40cb3a0",
    "surface.js": "7cf7992019c91592ee3fa8422fd498de123188b02f2e4b2c1667aacf7e13ce54",
    "seeds.json": "7c185b7588a40f5908aac5b50787c2e97a181d749ff64f0fa014361525f310d3",
}
HOST = "127.0.0.1"


def fail(code, message):
    print(message, file=sys.stderr, flush=True)
    raise SystemExit(code)


def git(*args):
    return subprocess.run(["git", *args], stdin=subprocess.DEVNULL, capture_output=True)


def fetch():
    # Never include remote URLs, credentials, paths or raw Git errors in diagnostics.
    origin = git("remote", "get-url", "origin").stdout.strip().lower()
    if origin not in {prefix + b"alexborovinskiy/home-workouts" + ext
                      for prefix in (b"https://github.com/", b"git@github.com:")
                      for ext in (b"", b".git")}:
        fail(12, "ORIGIN_MISMATCH expected GitHub AlexBorovinskiy/home-workouts")
    result = git("fetch", "--depth=1", "--no-tags", "--no-recurse-submodules",
                 "--no-write-fetch-head", "origin", EDITOR, *(v[0] for v in INPUTS.values()))
    if result.returncode:
        error = result.stderr.lower()
        if any(x in error for x in (b"not our ref", b"unadvertised", b"couldn't find remote ref")):
            fail(14, "REMOTE_OBJECT_UNAVAILABLE")
        if any(x in error for x in (b"authenticat", b"permission denied", b"403", b"401",
                                    b"could not read username", b"repository not found", b"404")):
            fail(13, "ACCESS_DENIED_OR_PRIVATE_REPO_HIDDEN")
        if any(x in error for x in (b"resolve host", b"timed out", b"connect", b"ssl", b"certificate")):
            fail(15, "ORIGIN_NETWORK_OR_TLS")
        fail(15, "FETCH_FAILED check Git access, connectivity and disk space")


def verify(raw, expected, label):
    if hashlib.sha256(raw).hexdigest() != expected:
        fail(16, "HASH_MISMATCH " + label)


def stage(folder):
    assets = [(name, EDITOR, FOLDER + name, digest) for name, digest in FILES.items()]
    assets.extend((label, *spec) for label, spec in INPUTS.items())
    assets.append(("license", INPUTS["atlas"][0], "CT-SOURCE.txt",
                   "b90ef833c7eae3f50d88fb2da94328b0c1c1143b96cfebb546a8ca6523d8ad0a"))
    missing = set()
    for label, commit, path, digest in assets:
        item = git("cat-file", "blob", commit + ":" + path)
        if item.returncode:
            err = item.stderr.lower()
            if b"permission denied" in err:
                fail(13, "LOCAL_ACCESS_DENIED " + label)
            if b"corrupt" in err or b"inflate" in err:
                fail(16, "OBJECT_CORRUPT " + label)
            missing.add((commit, path))
            continue
        verify(item.stdout, digest, label)
        if commit == EDITOR:
            (folder / label).write_bytes(item.stdout)
        else:
            print("VERIFIED", label, len(item.stdout), "bytes")
    if missing:
        for commit, path in sorted(missing):
            print("MISSING_OBJECT", commit, path, file=sys.stderr)
        fail(14, "Use --fetch in the authorized clone")


def probe(server, path, digest):
    # Numeric loopback, no proxy, redirects or browser. Discard response bytes.
    conn = HTTPConnection(HOST, server.server_port, timeout=10)
    try:
        conn.request("GET", path, headers={"X-SOL": "1"})
        response = conn.getresponse()
        if response.status != 200:
            fail(19, "HTTP_ERROR " + path + " " + str(response.status))
        raw = response.read()
        verify(raw, digest, path)
        print("LOOPBACK_OK", path, len(raw), "bytes", digest, flush=True)
    except (OSError, HTTPException):
        fail(19, "LOOPBACK_UNAVAILABLE " + path)
    finally:
        conn.close()


def run(folder, args):
    sys.path.insert(0, str(folder))
    import review
    try:
        data = review.Review()
    except ValueError as exc:
        if any(k in str(exc) for k in ("SHA-256", "hash", "identity")):
            fail(16, "HASH_MISMATCH editor preflight")
        fail(17, "EDITOR_REJECTED_INPUT")
    try:
        server = review.ThreadingHTTPServer((HOST, args.port), review.Handler)
    except OSError as exc:
        fail(18, f"PORT_UNAVAILABLE port={args.port} errno={exc.errno} try --port 0")
    with server:
        server.review = data
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            for file in ("index.html", "style.css", "app.js", "surface.js"):
                probe(server, "/" if file == "index.html" else "/" + file, FILES[file])
            probe(server, "/session", FILES["seeds.json"])
            for name, bone in data.meta["bones"].items():
                probe(server, "/positions/" + name, bone["mesh_sha256"])
            print("READY_LOCAL_ONLY", EDITOR, flush=True)
            if args.serve:
                print(f"http://{HOST}:{server.server_port}/  Ctrl+C to stop", flush=True)
                thread.join()
        finally:
            server.shutdown()
            thread.join()
    print("LOOPBACK_CLOSED")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="fetch only the four pinned commits from origin")
    parser.add_argument("--serve", action="store_true", help="keep local editor running after preflight")
    parser.add_argument("--port", type=int, default=0, help="0 picks an available loopback port")
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        fail(18, "PORT_INVALID expected 0..65535")
    try:
        import numpy
    except Exception:
        fail(11, "NUMPY_UNAVAILABLE install NumPy in this Python environment")
    print("Python", sys.version.split()[0], "NumPy", numpy.__version__)
    os.environ.update(LC_ALL="C", GIT_NO_REPLACE_OBJECTS="1", GIT_NO_LAZY_FETCH="1",
                      GIT_TERMINAL_PROMPT="0")
    repo = git("rev-parse", "--absolute-git-dir")
    if repo.returncode:
        fail(12, "CLONE_UNAVAILABLE check local repository and permissions")
    if args.fetch:
        fetch()
    # The unchanged editor reads its three inputs from Git in this same clone.
    os.environ["GIT_DIR"] = os.fsdecode(repo.stdout.strip())
    with tempfile.TemporaryDirectory(prefix="sol-review-") as tmp:
        stage(Path(tmp))
        run(Path(tmp), args)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("STOPPED")
    except OSError as exc:
        fail(20, "LOCAL_IO_ERROR errno=" + str(exc.errno))
