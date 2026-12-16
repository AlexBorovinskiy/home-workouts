"""Offline verifier and launcher for the exact independent SOL editor. No network client."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

EDITOR = "57c44b301b6080ab7413e3b711d533a4f78e5877"
BASE = "muscle-01/sol-review/"
# Git blob ID, byte length, SHA-256. No data files or page content embedded.
CODE = {
    "app.js": ("4fb17c1cc404e54e45388a5f001d28c9c1aef625", 19381,
        "e4e477af83ef446a1677d8e7637eed4b7e35eb0a6a293dd6f46e18f29cebff44"),
    "geometry.py": ("406192028dca5713a5fa7dea8a13ea0285bac204", 5437,
        "89499c4c634e0ac2f69f087d64e8fe116e7b3af6a6e59417e03204be617a2b19"),
    "independent.py": ("da691594bc33269429fcca1263a54fdfd48b057e", 7445,
        "bc7ce5de51ba4570f66bcbf928212c1c8f36aefdd7e7ffa9c1467f12fc83df24"),
    "labels.js": ("f5260c32b77da95b622b4be0f1690c38525153a3", 5631,
        "0095d8dac3ed02c2fb970d63a007d5a6a1f4c8d597eaab9e8459c7e820588dfd"),
    "masks.py": ("d192f4189030035b0a727b6f748d6ad0a221825e", 4793,
        "cdf2b2b8367498e09e3b3cc90f1a4ba53159553accc4bcad3d0b99f73ce48515"),
    "review.py": ("bfa125714cb895a97e746ad5599af888eb8dce53", 9647,
        "7b831558d7cae5bf165a50fb12e4d87648cbcf91f631df5981cbed471a7ad2ad"),
    "seeds.py": ("089cbaca4747ac3028dded640122c1ddf1ec63ab", 5343,
        "e8f6dacfec2a8b5db6881b94ea21e5957968bd0d63fde6c71e0b30ddae8df294"),
    "style.css": ("a00c24a72b88e03e5c33ca495bdf3df59e8f14d2", 5711,
        "5eb778fcc7f43d707632f519e164b78f147576c8cc54fbadb7f09f0e846dac69"),
    "surface.js": ("2ad983567918329124501cc6a5dc62ca584afc6f", 5526,
        "7cf7992019c91592ee3fa8422fd498de123188b02f2e4b2c1667aacf7e13ce54"),
    "test.py": ("ed63129a1fb9b7b288ff0435d5d66a3d0c1965dc", 10450,
        "338a46883d38b06ede245d88860652b90bb60100e95491b4aaddeecf87c937d7"),
    "test_labels.py": ("c876ddd52a597bb05c7717932b88b73f167e4ee2", 17520,
        "86dae40dbd8718474884a0cbf0f30adfd567cfd101a84a47b7cc6b0bee9eb930"),
}
UI = ("385229fa9282e16107eabab1d209a3cc561324b2", 6341,
      "9a8904b99850f394c8d8fda77daaf05b54de551b25e5af6f33b0b9ace1607817")

BINDINGS = "af08353e9637fe28960a8a49901f4639961afc4b"
ATLAS = "89238d8e1c87b0c94fe23db3c7b277b44e0b4265"
TRAJECTORY = "30e58d4082af49b1647e159bde86184be10ba068"
# Verify the path closure, including the exact commits and all intermediate trees.
TREES = (
    (BINDINGS, "", "c0f9e194a824211e0855c9917e1347f45955a363"),
    (BINDINGS, "muscle-01", "94499eb0b2ce7c115c9035438fe175c886450682"),
    (BINDINGS, "muscle-01/bindings", "2437928f33156eea6e7b6f6f788fb95dc38ace4a"),
    (ATLAS, "", "b7fff5da30d83cf5babaa1f5ca42d8764f6ead1d"),
    (TRAJECTORY, "", "678cb3308f9991942371d642940ba31c7e0c5e3b"),
    (TRAJECTORY, "experiments", "95376fe27934c5792b7de33d97aae1bb4df10222"),
    (TRAJECTORY, "experiments/ankle-recalibration", "a09afd1b6494b1b986c08370af43272260e3161b"),
    (TRAJECTORY, "experiments/ankle-recalibration/results", "b1147244d8bc95db801de5818d9bfe3df8e766a3"),
)
BLOBS = (
    (BINDINGS, "muscle-01/bindings/right.json",
     "549b20319684e2c0ab9896b0785566f40f0e5c22", 15579,
     "ed8bd669a8f0bde482d1e216114cf51268e5792a00ca8b708141b56240d17a74"),
    (ATLAS, "CT-SOURCE.txt",
     "4299fde543c3986652bbf3bffcf72d854e27994b", 451,
     "b90ef833c7eae3f50d88fb2da94328b0c1c1143b96cfebb546a8ca6523d8ad0a"),
    (ATLAS, "ct-ankle-atlas.zip",
     "73e188816dc81dd492fbd84921c1bb24338f7727", 6612039,
     "f14ab3a97cd7adf035d8177727397bee6e1907ad86f68e03a3699db92f3fd2ba"),
    (TRAJECTORY, "experiments/ankle-recalibration/results/squat_frames_tripod_sup.json",
     "32fddda70e3eb37564056fca8379eb5fd3e0b125", 1597691,
     "98938fe52a460230e6f09ada831caff6b106e35df592afd58e2ec048948f7e5b"),
)


def fail(code, message):
    print(message, file=sys.stderr, flush=True)
    raise SystemExit(code)


def oid(kind, raw):
    header = ("%s %d\0" % (kind, len(raw))).encode("ascii")
    return hashlib.sha1(header + raw).hexdigest()


def checked_file(path, expected, label):
    blob, length, digest = expected
    try:
        if path.is_symlink() or not path.is_file():
            fail(10, "SOURCE_MISSING_OR_LINK " + label)
        with path.open("rb") as stream:
            data = stream.read(length+1)
    except OSError:
        fail(10, "SOURCE_UNREADABLE " + label)
    if len(data) != length or hashlib.sha256(data).hexdigest() != digest or oid("blob", data) != blob:
        fail(11, "SOURCE_MISMATCH " + label)
    return data


def sources(folder, ui):
    if not folder.is_dir() or folder.is_symlink():
        fail(10, "SOURCE_DIRECTORY_REQUIRED")
    files = {p.name for p in folder.iterdir()}
    if files - CODE.keys():
        fail(10, "UNEXPECTED_SOURCE_ENTRY use an empty directory for the 11 code files")
    data = {name: checked_file(folder / name, spec, name) for name, spec in CODE.items()}
    print("CODE_OK", EDITOR, len(data), "files", sum(map(len, data.values())), "bytes", flush=True)
    if ui:
        data["index.html"] = checked_file(ui, UI, "editor UI")
        print("UI_OK", UI[0], flush=True)
    return data


def offline_env():
    # Changes are confined to child processes. Do not default to an unrelated Git checkout.
    skip = {"GIT_DIR", "GIT_COMMON_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE",
            "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES"}
    env = {k: v for k, v in os.environ.items() if k not in skip}
    env.update(GIT_ALLOW_PROTOCOL="", GIT_NO_LAZY_FETCH="1", GIT_NO_REPLACE_OBJECTS="1",
               GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0", OPENBLAS_NUM_THREADS="1",
               OMP_NUM_THREADS="1", PAGER="cat")
    return env


def git(env, *args):
    return subprocess.run(["git", *args], env=env, capture_output=True, stdin=subprocess.DEVNULL)


def store_env(repo):
    if not shutil.which("git"):
        fail(12, "GIT_REQUIRED")
    env = offline_env()
    path = repo.resolve()
    if (path / ".git").exists():
        found = git(env, "-C", str(path), "rev-parse", "--absolute-git-dir")
        if found.returncode:
            fail(13, "LOCAL_GIT_DIR_UNREADABLE")
        path = Path(os.fsdecode(found.stdout.rstrip(b"\n")))
    if not (path / "HEAD").is_file() or not ((path / "objects").is_dir() or (path / "commondir").is_file()):
        fail(13, "LOCAL_REPO_REQUIRED use a checkout root or bare Git directory")
    env["GIT_DIR"] = str(path)
    if git(env, "rev-parse", "--git-dir").returncode:
        fail(13, "LOCAL_GIT_DIR_UNREADABLE")
    return env


def objects(repo):
    """Check actual Git object bytes, then each commit:path mapping, before the stock loader runs."""
    env = store_env(repo)
    required = [("commit", ref, "", None, None) for ref in (BINDINGS, ATLAS, TRAJECTORY)]
    required += [("tree", key, path or ".", None, None) for _, path, key in TREES]
    required += [("blob", key, path, n, sha) for _, path, key, n, sha in BLOBS]
    absent, bad = [], []
    for kind, key, label, length, digest in required:
        tag = " ".join([kind, key, label]).strip()
        probe = git(env, "cat-file", "-t", key)
        if probe.returncode:
            (bad if b"corrupt" in probe.stderr.lower() else absent).append(tag)
            continue
        if probe.stdout.strip() != kind.encode():
            bad.append(tag)
            continue
        result = git(env, "cat-file", kind, key)
        raw = result.stdout
        if result.returncode or oid(kind, raw) != key or (digest and (
                len(raw) != length or hashlib.sha256(raw).hexdigest() != digest)):
            bad.append(tag)
    for tag in absent:
        print("MISSING_OR_UNREADABLE", tag, file=sys.stderr)
    for tag in bad:
        print("OBJECT_MISMATCH", tag, file=sys.stderr)
    if bad or absent:
        fail(15 if bad else 14, "LOCAL_OBJECTS_BLOCKED")
    for ref, path, key, *_ in TREES + BLOBS:
        resolved = git(env, "rev-parse", "--verify", ref + ":" + path)
        if resolved.returncode or resolved.stdout.strip() != key.encode():
            fail(15, "PATH_MISMATCH " + ref + ":" + path)
    print("OBJECTS_OK 3 commits, 8 trees, 4 blobs (including licence)", flush=True)
    return env


def launch(mode, data, env, html, reviewer):
    browser = mode in ("synthetic", "browser")
    modules = ["numpy"] + (["playwright.sync_api"] if browser else [])
    py = [sys.executable, "-EBs"]
    for module in modules:
        if subprocess.run(py + ["-c", "import " + module], env=env, capture_output=True).returncode:
            fail(12, "MISSING_DEPENDENCY " + module)
    if browser and not shutil.which(env.get("CHROMIUM", "/usr/bin/chromium")):
        fail(12, "CHROMIUM_REQUIRED set CHROMIUM to the local executable")
    # Stage exactly the verified bytes. No path inside a checkout is added to sys.path.
    with tempfile.TemporaryDirectory(prefix="sol-code-") as temporary:
        for name, raw in data.items():
            (Path(temporary) / name).write_bytes(raw)
        if mode == "load":
            command = ["-c", "from geometry import load; load()"]
        elif mode == "synthetic":
            print("SYNTHETIC_ONLY no original HTML or real objects", flush=True)
            command = ["test_labels.py"]
        else:
            if not html.is_file():
                fail(16, "LOCAL_SOLEUS_HTML_REQUIRED")
            command = ["test_labels.py" if browser else "review.py", "--soleus-html", str(html.resolve())]
            if mode == "verify":
                command.append("--verify")
            elif mode == "serve":
                command.extend(["--reviewer", reviewer, "--port", "0"])
        result = subprocess.run(py + command, env=env, cwd=temporary)
        if result.returncode:
            fail(17, "EDITOR_FAILED " + mode + " exit=" + str(result.returncode))
        print({"load": "ORIGINAL_GEOMETRY_LOAD_OK no HTML tested",
               "synthetic": "SYNTHETIC_ONLY_OK", "verify": "ORIGINAL_INPUT_OK",
               "browser": "ORIGINAL_EDITOR_TEST_OK", "serve": "LOOPBACK_CLOSED"}[mode], flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest="mode", required=True)
    for mode in ("plan", "code", "objects", "load", "synthetic", "verify", "browser", "serve"):
        cmd = commands.add_parser(mode)
        if mode not in ("plan", "objects"):
            cmd.add_argument("--src", type=Path, required=True)
        if mode in ("code", "synthetic", "browser", "serve"):
            cmd.add_argument("--ui", type=Path, required=mode != "code", help="original static index.html")
        if mode in ("objects", "load", "verify", "browser", "serve"):
            cmd.add_argument("--repo", type=Path, required=True, help="authorized local Git directory or checkout")
        if mode in ("verify", "browser", "serve"):
            cmd.add_argument("--html", type=Path, required=True, help="private local Soleus-3D.html")
        if mode == "serve":
            cmd.add_argument("--reviewer", choices=["A", "B"], required=True)
    args = p.parse_args()
    if args.mode == "plan":
        print(json.dumps(dict(repo="AlexBorovinskiy/home-workouts", ref=EDITOR, prefix=BASE,
                              sources=CODE, separateUI={"index.html": UI},
                              localOnly=dict(commits=[BINDINGS, ATLAS, TRAJECTORY], trees=TREES,
                                             blobs=BLOBS, htmlSha256=(
                                                 "8bf47f9afdd1caf834e5155823ebf3d6b02fe054c8156dfe59b5f06c978aa614"))),
                         indent=2))
        return
    if args.mode == "objects":
        objects(args.repo)
        return
    data = sources(args.src, getattr(args, "ui", None))
    if args.mode != "code":
        env = objects(args.repo) if hasattr(args, "repo") else offline_env()
        launch(args.mode, data, env, getattr(args, "html", None), getattr(args, "reviewer", None))


if __name__ == "__main__":
    try:
        main()
    except OSError as exc:
        fail(18, "LOCAL_IO_ERROR errno=" + str(exc.errno))
    except KeyboardInterrupt:
        raise SystemExit(130)
