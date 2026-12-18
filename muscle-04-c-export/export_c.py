"""Capture the five C examples into a new private ZIP outside Git, or verify it."""
import argparse
from base64 import b64decode
from io import BytesIO
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo

import numpy as np

from c_input import (ACH, BELLIES, C_ZIP, DYNAMIC, NAMES, POSES, REV, SCHEMA, SPACE,
                     STATIC, Rejected, Surface, canonical, check_junction,
                     load_bytes, require, sha)

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "muscle-04-contact-preflight"))
import pins
import preflight


def read_c(raw):
    # This gate precedes decompression and all execution. No alternative source.
    require(sha(raw) == C_ZIP == pins.C_ZIP, "c-zip")
    ref = pins.pinned_c(raw)
    with ZipFile(BytesIO(raw)) as z:
        html = z.read("index.html")
        meta = json.loads(z.read("manifest.json"))
        credits = z.read("CREDITS.txt")
    scripts = re.findall(rb"<script[^>]*>(.*?)</script>", html, re.S)
    status = {name: {field: meta["structures"][name][field]
                     for field in ("shape", "attachments", "force")} for name in NAMES}
    source = dict(commit=REV, archive_sha256=C_ZIP, html_sha256=sha(html),
                  ab_commit=meta["ab"]["commit"], ab_zip_sha256=pins.AB_ZIP,
                  ab_html_sha256=ref.sources.index, model_sha256=ref.sources.model,
                  deformation_sha256=ref.sources.deform, motion_sha256=ref.sources.motion,
                  motion_blob=pins.BLOB, clock_sha256=pins.CLOCK, renderer_sha256=pins.THREE,
                  geometry_sha256=pins.GEOMETRY, display_sha256=pins.DISPLAY,
                  viewer_sha256=sha(scripts[-1]), motion_commit=meta["display"]["rawFrames"]["commit"],
                  deformation_producer=meta["display"]["producer"], status=status)
    return ref, source, html, credits


def capture(html):
    result = subprocess.run(["node", str(HERE / "capture.cjs")], input=html,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
    require(result.returncode == 0, "capture")
    return json.loads(result.stdout)


def schedule(clock):
    t, u = clock[120][0], clock[121][0]
    start, end = clock[154]
    middle = (t + u) / 2
    return [
        (clock[0][0], 0, 0, "key"),
        (t, 120, 0, "key"),
        (middle, 120, (middle - t)/(u - t), "interpolated"),
        (start, 154, 0, "key"),
        ((start + end)/2, 154, 0, "hold"),
    ]


def array(encoded, dtype, n):
    raw = b64decode(encoded, validate=True)
    require(len(raw) == 3*n*np.dtype(dtype).itemsize, "array-size")
    a = np.frombuffer(raw, dtype).reshape(n, 3)
    require(np.isfinite(a).all(), "nonfinite")
    return a


def topology(data, guides):
    """Match original capPoints parameters exactly. No spatial search or welding."""
    require(tuple(data) == NAMES, "mesh-order")
    ach_uv = {tuple(p): j+1 for j, p in enumerate(data[ACH]["capPoints"])}
    require(len(ach_uv) == 32, "achilles-rim")
    layout, static, covered = {}, {}, []
    counts = [9*(g-1) for g in guides] + [32]
    for name, count, pairs in zip(NAMES, counts, (17, 9, 9, 32), strict=True):
        row, tendon = data[name], name == ACH
        n = 2 + 32*(count-1)
        ring = 1 if tendon else count-1
        require(row["count"] == count and row["capRing"] == ring, "cap-ring")
        ids = array(row["ids"], "<i4", n)
        require(np.array_equal(ids[:, 0], np.arange(n)) and list(ids[0, 1:]) == [0, -1]
                and list(ids[-1, 1:]) == [count, -1]
                and np.array_equal(ids[1:-1, 1], np.repeat(np.arange(1, count), 32))
                and np.array_equal(ids[1:-1, 2], np.tile(np.arange(32), count-1)), "display-ids")
        faces = array(row["faces"], "<i4", 2*(n-2))
        require(faces.min() >= 0 and faces.max() < n, "face-bounds")
        if not tendon:
            _, ordered = preflight.topology(guides[BELLIES.index(name)])
            require(faces.tobytes() == np.asarray(ordered, "<i4").tobytes(), "face-order")

        uv = list(map(tuple, row["capPoints"]))
        require(len(uv) == len(set(uv)) == 32 and np.isfinite(uv).all(), "cap-parameters")
        start = 1 + (ring-1)*32
        links = [[start+j, ach_uv[p]] for j, p in enumerate(uv) if p in ach_uv]
        require(len(links) == pairs, "rim-link-count")
        pole = 0 if tendon else n-1
        join = 0 if tendon else start + uv.index((0, 0))
        if not tendon:
            covered.extend(target for _, target in links)

        rim = np.zeros(n, dtype=bool)
        rim[[slot for slot, _ in links]] = True
        cap = ids[:, 1] == ring
        cap[pole] = True
        # Exact rings overwritten in withJunction, excluding its reference ring.
        junction = ids[:, 1] < 7 if tendon else ids[:, 1] > count-9
        require(np.all(~rim | cap) and np.all(~cap | junction), "mask-nesting")
        static[name] = dict(ids=ids, F=faces, fixed_rim=rim, cap=cap, junction=junction)
        control = 0 if tendon else guides[BELLIES.index(name)] - 1
        layout[name] = dict(count=count, vertices=n, triangles=len(faces), cap_ring=ring,
                            cap_center_slot=pole, join_slot=join, join_control=control,
                            cap_points=uv, rim_to_achilles=links, fibre_sha256=row["fibreSha256"],
                            faces_int32_sha256=sha(faces.tobytes()))
    # Three sector ends are shared by two bellies. All 32 ACH slots are covered.
    require(sorted(covered) == sorted([*range(1, 33), 1, 9, 17]), "rim-coverage")
    return layout, static


def npy(a):
    stream = BytesIO()
    np.lib.format.write_array(stream, a, version=(1, 0), allow_pickle=False)
    return stream.getvalue()


def store_arrays(files, prefix, name, obj, fields):
    for field in fields:
        files[f"{prefix}/{name}/{field}.npy"] = npy(getattr(obj, field))


def pack(files, doc):
    raw = BytesIO()
    manifest = canonical(dict(doc, files_sha256={k: sha(v) for k, v in files.items()})) + b"\n"
    with ZipFile(raw, "w") as z:
        # Fixed timestamp, order, permissions and STORE (independent of zlib).
        for name, content in sorted({**files, "manifest.json": manifest}.items()):
            info = ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100600 << 16
            z.writestr(info, content)
    return raw.getvalue()


def build(raw):
    ref, source, html, credits = read_c(raw)
    result = capture(html)
    layout, static = topology(result["topology"], ref.guides)
    files = {"CREDITS.txt": credits, "README.txt": (HERE / "SAMPLES.txt").read_text("utf-8").encode()}
    poses = []
    for sid, spec, row in zip(POSES, schedule(ref.clock), result["poses"], strict=True):
        t, index, alpha, kind = spec
        require((row["time"], row["index"], row["alpha"]) == (t, index, alpha), "sample-clock")
        require(row["source"] == ("interpolated-pose" if alpha else "python-key"), "sample-source")
        require(tuple(row["surfaces"]) == NAMES, "surface-order")
        pose = dict(id=sid, kind=kind, time=t, index=index, key=None if alpha else index,
                    alpha=alpha, source=row["source"], hold_until=ref.clock[index][1],
                    bracket=None if not alpha else [[i, ref.clock[i][0]] for i in (index, index+1)],
                    profile=row["profile"], body_to_world=row["bodyToWorld"],
                    source_float32_sha256={}, binding_sha256={})
        surfaces = {}
        for name in NAMES:
            snap = row["surfaces"][name]
            s = Surface(sid, name, **static[name], V=array(snap["V"], "<f4", layout[name]["vertices"]),
                        C=array(snap["C"], "<f8", layout[name]["count"]+1))
            if sid == "standing":
                store_arrays(files, "topology", name, s, STATIC)
            store_arrays(files, sid, name, s, DYNAMIC)
            pose["source_float32_sha256"][name] = sha(s.V.tobytes())
            pose["binding_sha256"][name] = s.binding(pose)
            surfaces[name] = s
        check_junction(layout, pose, surfaces)
        if kind == "hold":
            require(pose["profile"] == poses[-1]["profile"]
                    and pose["body_to_world"] == poses[-1]["body_to_world"], "hold-controls")
            for name in NAMES:
                for field in DYNAMIC:
                    require(files[f"{sid}/{name}/{field}.npy"] == files[f"key154/{name}/{field}.npy"],
                            "hold-geometry")
        poses.append(pose)
    doc = dict(schema=SCHEMA, source=source, space=SPACE, order=NAMES, belly_order=BELLIES,
               profile_order=preflight.MEMBERS, topology=layout, poses=poses,
               rim_radii_m=result["rimRadiiM"], corrected=False,
               purpose="Private unmodified C display samples only. No output or solver result.",
               identity="(C ZIP SHA256, side, mesh, slot). ids columns: slot, ring, j (-1 at poles).",
               registration=None, force=None, contact=None, slip=None,
               arrays=dict(V="world m Float32 LE", C="display centers in world m Float64 LE",
                           F="ordered zero-based triangles Int32 LE", ids="Int32 LE",
                           fixed_rim="bool: exterior ring slots fixed within each pose",
                           cap="bool: entire terminal ring and its cap center",
                           junction="bool: all slots written by withJunction"),
               links="rim_to_achilles pairs are [mesh slot, ACH slot]. join_slot is separate.")
    sample = pack(files, doc)
    # Also fail closed for in-memory consumers if a runtime or serialization
    # change moves even a non-rim slot or silently regenerates local hashes.
    load_bytes(sample)
    return sample


def private_path(path):
    parent = path.parent.resolve(strict=True)
    require(parent.is_dir() and path.suffix.lower() == ".zip", "output-path")
    require(not parent.is_relative_to(HERE.parent)
            and not any((p/".git").is_file() or (p/".git"/"HEAD").is_file()
                        or p.name == ".git" for p in (parent, *parent.parents)), "private-outside-git")
    require(not path.exists() and not path.is_symlink(), "output-exists")


def export(source, destination):
    private_path(destination)
    raw = build(source.read_bytes())
    # Publish only a fully read-back file. link() refuses an existing target,
    # including a symlink introduced after the path check.
    with TemporaryDirectory(dir=destination.parent) as tmp:
        staged = Path(tmp) / "staged.zip"
        with os.fdopen(os.open(staged, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as f:
            f.write(raw)
        require(staged.read_bytes() == raw, "write-readback")
        os.link(staged, destination)
    return raw


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    make = sub.add_parser("export")
    make.add_argument("source", type=Path)
    make.add_argument("destination", type=Path)
    check = sub.add_parser("verify")
    check.add_argument("examples", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        if args.action == "export":
            raw = export(args.source, args.destination)
        else:
            raw = args.examples.read_bytes()
            load_bytes(raw)
        print(f"Verified C input only, 5 poses, 20 surfaces, {len(raw)} bytes, SHA-256 {sha(raw)}")
    except (Rejected, preflight.Blocked) as exc:
        print("BLOCK", str(exc), file=sys.stderr)
        return 2
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        print("BLOCK input, environment or capture unavailable", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
