"""Private C05 placement projection. No target, viewer execution or geometry export."""
import argparse
import base64
import io
import json
import os
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "engine-01-a-c05-witness"))
try:
    import witness as w
finally:
    sys.path.pop(0)

CHAIN = {108: "thoracic1", **{119+i: f"cerv{i}" for i in range(7, 0, -1)},
         134: "skull", 133: "jaw"}
PROJECTION_SHA = "06e10081dc83f8872110dc84c7006d61727544174d5438342e1dfdf442d5f303"


def positions(raw, selected):
    result = {}
    prefix = b"window.CT_REPLAY.geometry.push("
    with ZipFile(io.BytesIO(raw)) as z:
        for n in range(13):
            name = f"ct-geometry-{n:02}.js"
            js = z.read(name)
            w.need(js.startswith(prefix) and js.endswith(b");\n"), "geometry-container")
            for item in json.loads(b"[" + js[len(prefix):-3] + b"]"):
                ident = item["id"]
                if ident not in selected:
                    continue
                w.need(ident not in result and set(item) ==
                       {"id", "positionsF32LE", "positionCount", "positionsSha256"}, "nonindexed")
                xyz = base64.b64decode(item["positionsF32LE"], validate=True)
                count = item["positionCount"]
                w.need(type(count) is int and count > 0 and count % 3 == 0 and
                       len(xyz) == count * 12 and w.sha(xyz) == item["positionsSha256"] and
                       np.isfinite(np.frombuffer(xyz, dtype="<f4")).all(), "position-buffer")
                result[ident] = dict(member=name, memberSha256=w.sha(js), positionCount=count,
                                     positionsSha256=item["positionsSha256"], index=None)
    w.need(result.keys() == selected and len({r["positionsSha256"] for r in result.values()})
           == len(CHAIN), "geometry-identity")
    return result


def project(folder=None):
    w.need(folder is None or (folder.is_dir() and not folder.is_symlink()), "source-dir")
    e = w.evidence()
    raw = w.source(e, folder, "c05ShellBlob")
    data = w.member(raw, w.C05_ZIP, 19, "replay-data.js", w.C05_JS)
    w.table(data, e)
    # 368d3b45 c07s/build.py:44–50 explicitly names this independent C05 placement.
    ref = data["frames"][0]
    w.need(data["modelRevision"] == 5 and len(data["frames"]) == 337 and
           ref["t"] == ref["pelvisDropMm"] == 0 and len(ref["matrices"]) == 160, "c05-stance")
    buffers = positions(raw, {data["meshes"][slot]["id"] for slot in CHAIN})
    rows = []
    for slot, role in CHAIN.items():
        mesh = data["meshes"][slot]
        w.need(mesh["group"] == ("skull" if slot in (133, 134) else "spine") and
               mesh["id"] == mesh["geometry"] and mesh["mirrorZ"] is False and
               json.loads(mesh["id"])[2:4] == [role, None], "c05-role")
        world = ref["matrices"][slot]
        w.need(len(world) == 16 and np.isfinite(world).all(), "c05-matrix")
        rows.append(dict(slot=slot, role=role, mesh=mesh, buffer=buffers[mesh["geometry"]], world=world))
    return w.canonical(dict(schema="engine01.c05-t1/1", builder=e["builderCommit"],
                            c05=e["c05Commit"], blob=e["c05ShellBlob"], archive=w.C05_ZIP,
                            replay=w.C05_JS, table=e["meshTableSha256"], revision=data["modelRevision"],
                            origin=data["sourceCommit"], layout=e["matrixLayout"], axes=e["axes"],
                            units=e["units"], rows=rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--source-dir", type=Path, help="directory containing the pinned C05 ZIP")
    parser.add_argument("--out", required=True, type=Path, help="new private file outside checkout")
    args = parser.parse_args()
    try:
        w.need(not args.out.resolve().is_relative_to(HERE.parents[1]), "private-output")
        payload = project(args.source_dir)
        w.need(len(payload) == 6550 and w.sha(payload) == PROJECTION_SHA, "projection-identity")
        with os.fdopen(os.open(args.out, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0),
                               0o600), "wb") as output:
            output.write(payload)
        print(json.dumps(dict(bytes=len(payload), sha256=w.sha(payload), roles=len(CHAIN))))
    except w.Reject as exc:
        raise SystemExit(str(exc)) from None
    except (OSError, ValueError):
        raise SystemExit("source-or-output") from None
