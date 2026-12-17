"""Build or verify the private MOTION-01 par base. See PAR_BASE.md."""
import argparse
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import zipfile

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"shoulder"), str(ROOT)]
import par_preflight as gate
from par_preflight import guard, ig, need, pf, sha, soft, src

PREFLIGHT = "05d5619511cbf27a8008c6d590c4223ab6509aea"
EXPORTER = "56f095c74a9af70a5d6ab3796c7ba8d635734cc8"
SHA = "6f190670abebb3924b45c50bcdf80c65ddd3209066cdfa3336ca18351cf028aa"
CLOCK = "3bcaf59fc7f451f3f619cc6b0ae63206cbe5a7e70a118cc2fa94815bbc6b6fa9"
ZIP = "4a25a76b1dd1a9041fe0bbbb09167f35e4e90eb3b11d8499b96698e2dcb4e7ff"
REPLAY = "d7bbda7e7f5c13cee52cf670ec9ba0e657feba956e6c377d794a8bc01c08d662"
TITLE = "B-s3soft-par + LP2 · база ramp без coupled · диагностика"
MANIFEST = ROOT/"shoulder/par_sources.json"
HELPERS = {
    "bs3soft/build.py": "57a7fc1d1da3f1d39c068ff41d776dc4264cee30",
    "c07s/build.py": "57a85e6f76ebe2c05604f8e9fc08a3c0182d13a8",
    "c07/build.py": "9a1cdedae75e81605f4aa693a321f2a4ea0748ad",
    "c07s/lp_input_guard.py": "56dbde4298e94a54c7ef7037ea98c202af21ddd7",
    "c07s/lp2_preflight.py": "3ca25b74f610536a0caf952a5d870987965b494f",
    "shoulder/integrate.py": "fc15fcccc63257aaf2b82cb14f935a4ac4388fcd",
    "shoulder/par_preflight.py": "7689dc52ce9347356d2d7cc1a512c6acf6ca7f15",
}


def select():
    need(__debug__, "assertions-required")
    os.environ["GIT_NO_LAZY_FETCH"] = "1"
    for name, oid in HELPERS.items():
        raw = (ROOT/name).read_bytes()
        need(hashlib.sha1(b"blob %d\0" % len(raw)+raw).hexdigest() == oid, "changed-helper/"+name)
    receipt = gate.check(SimpleNamespace(stage="sources", manifest=MANIFEST, sha256=SHA))
    need(receipt["status"] == "SOURCES_ONLY" and receipt["sourcesSha256"] == SHA
         and receipt["keys"] == 571 and receipt["clockSha256"] == CLOCK, "unexpected-sources")
    m = src.parse(gate.pinned(MANIFEST, SHA, "manifest"))
    meta, clock, tracks = gate.inputs(m, False)
    raw = [pf.blob(m[k]["commit"], m[k]["path"], m[k]["blob"])
           for k in soft.ROLES]
    selected = guard.VerifiedInputs(ig.encode(meta).decode(), *raw)
    legs, ramp, rows, geometry = selected.tables()
    need((legs["frames"], ramp, rows) == tracks and sha(ig.encode(clock)) == CLOCK, "handoff")
    return SimpleNamespace(m=m, meta=meta, clock=clock, tracks=tracks, selection=selected,
                           receipt=receipt, geometry=geometry, floor=legs["floor"]["y_m"])


def module(path):
    spec = importlib.util.spec_from_file_location("_private_par", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def assemble(bundle, folder, dst):
    # Run the exact 56f095c assemble()/label() in a private namespace. Only the
    # literal in the historical engine's count assertion changes in staging.
    for name in ("c07/build.py", "c07s/build.py"):
        raw = (ROOT/name).read_bytes()
        if name == "c07s/build.py":
            old = b"assert len(arms)==len(lumbar)==len(legs['frames'])==481"
            need(raw.count(old) == 1, "engine-count-guard")
            raw = raw.replace(old, old.removesuffix(b"481")+str(bundle.m["keys"]).encode())
        (folder/name).parent.mkdir()
        (folder/name).write_bytes(raw)
    adapter = module(ROOT/"bs3soft/build.py")
    adapter.pf = SimpleNamespace(ROOT=folder, blob=pf.blob)
    adapter.UPPER = bundle.m["sourceCommit"]
    adapter.PROFILE = TITLE
    intermediate = folder/"intermediate.zip"
    adapter.assemble(bundle.selection, intermediate)
    adapter.label(intermediate, dst, bundle.meta)


def support(commit, path):
    return pf.blob(commit, path, soft.SUPPORT[(commit, path)])


def verify_routes(bundle, shell, replay):
    """Read back by pinned slot, independently of the exporter's group predicates."""
    engine = module(ROOT/"c07s/build.py")
    ref = src.parse(support(soft.REG, pf.PREFIX+"lumbopelvic_r5.json"))["rows"]["control_95_5"][0]
    hip = engine.base.midhip(src.parse(support(soft.REG, pf.PREFIX+"squat_frames_v5d_r5.json"))["frames"][0])
    links = engine.chain(ref, bundle.geometry)
    old = np.array(shell["frames"][0]["matrices"]).reshape(-1, 4, 4).transpose(0, 2, 1)
    frames = replay["frames"]
    need(len(old) == 160 and shell["meshes"] == replay["meshes"], "registration")
    src.matrices([f["matrices"] for f in frames])
    for leg, arm, lp, frame in zip(*bundle.tracks, frames, strict=True):
        actual = frame["matrices"]
        for i in src.LOWER:
            mesh = shell["meshes"][i]
            table = leg["bones_left" if mesh["mirrorZ"] else "bones_right"]
            need(actual[i] == table.get(mesh["geometry"], table["forefoot"]), "lower-route")
        moving = engine.chain(lp, bundle.geometry)
        routes = [
            (range(42, 102), [*ref["shoulder"], 0.], [*lp["shoulder"], 0.], arm["shoulder_flexion_deg"]),
            (src.PELVIS, hip, engine.base.midhip(leg), ref["pelvis_pitch_deg"]-lp["pelvis_pitch_deg"]),
            ((*ig.ROOT["T"], 129, 130, 131, 132), [*ref["L1"], 0.], [*lp["L1"], 0.],
             ref["trunk_up_deg"]-lp["trunk_up_deg"]),
        ]
        for j, (a, b) in enumerate(zip(links, moving, strict=True)):
            routes.append(((106-j,), a[0], b[0], a[2]-b[2]))
        seen = list(src.LOWER)
        for slots, origin, target, angle in routes:
            for i in slots:
                mapped = engine.base.pose_change(old[i], np.asarray(origin), np.asarray(target), angle)
                need(actual[i] == mapped.T.ravel().tolist(), "upper-or-pelvis-route")
                seen.append(i)
        need(sorted(seen) == list(range(160)), "slot-partition")
    return len(frames)*len(old)


def verify(bundle, path):
    original = support(soft.SHELL, "frontal-chain-c05/squat-r5-frontal-c05.zip")
    raw = path.read_bytes()
    archive_sha = sha(raw)
    with zipfile.ZipFile(io.BytesIO(original)) as base, zipfile.ZipFile(io.BytesIO(raw)) as z:
        names = z.namelist()
        need(names == base.namelist() and len(set(names)) == len(names) == 19
             and z.testzip() is None, "zip-entries-or-crc")
        changed = {name for name in names if z.read(name) != base.read(name)}
        need(changed == {"index.html", "mvp-report.json", "replay-data.js"}, "unexpected-change")
        index = base.read("index.html").replace(b"v5d r5", TITLE.encode())
        need(z.read("index.html") == index and index.count(TITLE.encode()) == 2, "entry")
        need(sha(z.read("viewer.js")) == soft.VIEWER, "viewer")
        shell = src.unpack(base.read("replay-data.js"))
        js = z.read("replay-data.js")
        replay = src.unpack(js)
        report = src.parse(z.read("mvp-report.json"))
    gate.check_replay(bundle.m, bundle.meta, bundle.clock, bundle.tracks, replay)
    need(report["build"] == TITLE and report["inputProvenance"] == bundle.meta
         and report["source"] == bundle.m["sourceCommit"] and report["arm"] == bundle.meta["schedule"]
         and report["lumbar"] == bundle.meta["lp_rows"] and report["registration"] == soft.REG
         and report["base"] == soft.SHELL and report["frames"] == len(bundle.clock)
         and report["meshCount"] == 160 and replay["floorY"] == report["floorY"] == bundle.floor
         and report["blobs"] == {n: bundle.meta[k]["blob"] for n,k in zip(soft.NAMES,soft.ROLES,strict=True)},
         "report-or-floor")
    count = verify_routes(bundle, shell, replay)
    need(sha(js) == REPLAY, "unexpected-replay-sha256/"+sha(js))
    need(archive_sha == ZIP, "unexpected-zip-sha256/"+archive_sha)
    return dict(preflight=bundle.receipt, inputProvenance=bundle.meta, shoulderCoupled=False,
                entries=len(names), unchanged=len(names)-len(changed), exactMatrixRoutes=count,
                holdUntil=bundle.clock[bundle.receipt["holdKey"]]["holdUntil"], endS=bundle.clock[-1]["t"],
                viewerSha256=soft.VIEWER, replaySha256=sha(js), replayBytes=len(js),
                zipSha256=archive_sha, zipBytes=len(raw))


def run(out=None, existing=None):
    if out is not None:
        out = out.absolute()
        need(out.suffix == ".zip" and not out.resolve().is_relative_to(ROOT)
             and not os.path.lexists(out), "new-private-zip-outside-checkout-required")
    bundle = select()
    if existing is not None:
        need(existing.stat().st_size == 50742614, "incorrect-archive-size")
        return verify(bundle, existing)
    with tempfile.TemporaryDirectory(dir=out.parent if out else None) as stage:
        dst = Path(stage)/"base.zip"
        assemble(bundle, Path(stage), dst)
        result = verify(bundle, dst)
        if out is not None:
            dst.chmod(0o600)
            os.link(dst, out)
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    option = parser.add_mutually_exclusive_group(required=True)
    option.add_argument("--check", action="store_true")
    option.add_argument("--out", type=Path)
    option.add_argument("--verify", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(run(args.out, args.verify), sort_keys=True))
    except (OSError, ValueError, KeyError, TypeError, IndexError, AssertionError, src.Unknown,
            subprocess.CalledProcessError, zipfile.BadZipFile) as exc:
        parser.error(str(exc) if isinstance(exc, src.Unknown) else type(exc).__name__)


if __name__ == "__main__":
    main()
