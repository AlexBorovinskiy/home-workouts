"""Make a compact source delta, or prepare its exact offline checkout for QA."""
import argparse
from hashlib import sha1, sha256
import json
from pathlib import Path
import re
from stat import S_IFREG
import subprocess
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
BASE = "668e580521a627cbe2868c0498fb06f442399cb1"
OLD = "01cf3875609ca724ed15fc444e7b2a57da5eb6ea"
PATH = "experiments/engine-01-a-right-proximal/"
LOCAL = (
    *(PATH + name + ".mjs" for name in ("inputs", "chain", "controls", "compare", "check", "test")),
    "experiments/engine-01-a-buffer-binding/identity.json",
    "experiments/engine-01-a-left-chain/timeline.mjs",
    "experiments/engine-01-a-left-hip/input.mjs",
    "experiments/engine-01-a-left-hip/basis.mjs",
)
EXTERNAL = (
    "experiments/engine-01-a-pelvis-femur/body.mjs",
    "motion-core/kinematics.mjs",
    "opensim-lab/vendor/three-anatomy.mjs",
    "opensim-lab/vendor/THREE-MIT-LICENSE.txt",
    "unified-rig/topology.json", "unified-rig/pelvis-block.json", "unified-rig/sequences-head-neck.json",
    *("experiments/engine-01-a-offline-player/" + name + ".mjs"
      for name in ("archive", "importer", "rigfiles", "sacrum", "weld")),
)
DOCS = ("START-RU.txt", "transfer.py")


def need(ok, message):
    if not ok:
        raise ValueError(message)


def read(root, name, limit):
    path = root / name
    need(path.resolve().is_relative_to(root.resolve()) and path.is_file()
         and not path.is_symlink() and path.stat().st_size <= limit, "missing-or-unsafe " + name)
    return path.read_bytes()


def record(data):
    header = f"blob {len(data)}\0".encode()
    return {"blob": sha1(header + data).hexdigest(), "sha256": sha256(data).hexdigest(), "bytes": len(data)}


def bundle(target):
    root = HERE.parents[1]

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=root, text=True).strip()

    need(target.suffix == ".zip" and not target.resolve().is_relative_to(root), "new-external-zip")
    head = git("rev-parse", "HEAD")
    tree = git("rev-parse", "HEAD^{tree}")
    need(git("rev-parse", "HEAD^") == BASE, "wrong-base")
    payload, records = {}, {}
    for name in LOCAL + EXTERNAL + tuple(PATH + doc for doc in DOCS):
        local = name not in EXTERNAL
        data = read(root, name, 16000 if local else 6000000)
        rec = record(data)
        need(rec["blob"] == git("rev-parse", head + ":" + name), "modified " + name)
        if local:
            text = data.decode("utf-8")
            need(not re.search(r"\x00|https?://\S|libfile[_-]\w+|data:application/\w+|[a-zA-Z0-9+/]{80,}",
                               text), "non-source " + name)
            member = Path(name).name if name in tuple(PATH + doc for doc in DOCS) else "delta/" + name
            payload[member] = data
        if name in LOCAL + EXTERNAL:
            records[name] = rec
    manifest = {"base": BASE, "commit": head, "tree": tree, "fromRun": OLD, "files": records}
    payload["MANIFEST.json"] = (json.dumps(manifest, indent=2) + "\n").encode()
    payload["SHA256SUMS"] = "".join(f"{sha256(b).hexdigest()}  {n}\n" for n, b in payload.items()).encode()
    with ZipFile(target, "x", allowZip64=False) as z:
        for name, data in payload.items():
            item = ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            item.create_system = 3
            item.external_attr = (S_IFREG | 0o600) << 16
            z.writestr(item, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    with ZipFile(target) as z:
        need(z.namelist() == list(payload) and z.testzip() is None
             and all(z.read(n) == b for n, b in payload.items()), "round-trip")
    print(json.dumps({"commit": head, "members": len(payload), "bytes": target.stat().st_size,
                      "sha256": sha256(target.read_bytes()).hexdigest(),
                      "manifest": sha256(payload["MANIFEST.json"]).hexdigest()}))


def prepare(run, out):
    need(run.is_dir() and not run.is_symlink() and not out.exists() and not out.is_symlink()
         and not out.resolve().is_relative_to(run.resolve()), "use-separate-new-output")
    plan = json.loads(read(HERE, "MANIFEST.json", 16000))
    need(plan["base"] == BASE and plan["fromRun"] == OLD and
         list(plan["files"]) == list(LOCAL + EXTERNAL), "manifest")
    payload = {}
    for name in LOCAL + EXTERNAL:
        data = read(HERE / "delta" if name in LOCAL else run, name, 16000 if name in LOCAL else 6000000)
        need(record(data) == plan["files"][name], "identity " + name)
        payload[name] = data
    # No output directory is created until every path, size and digest is checked.
    out.mkdir(mode=0o700)
    for name, data in payload.items():
        path = out / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as f:
            f.write(data)
        need(path.read_bytes() == data, "readback " + name)
    print(json.dumps({"commit": plan["commit"], "delta": len(LOCAL), "external": len(EXTERNAL),
                      "verified": len(payload)}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--bundle", type=Path)
    mode.add_argument("--from-run", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if bool(args.out) != bool(args.from_run):
        parser.error("--out required only for --from-run")
    try:
        if args.bundle:
            bundle(args.bundle)
        else:
            prepare(args.from_run, args.out)
    except (ValueError, KeyError, OSError, TypeError) as exc:
        reason = str(exc) if type(exc) is ValueError else "input-or-output"
        raise SystemExit("blocked " + reason) from None
