"""Package or reproduce the single recorded v5 result. No solver invocation here."""
import argparse
from io import BytesIO
import json
import os
from pathlib import Path
from zipfile import ZipFile

from v5_io import (GEOMETRY_SHA, HERE, QA, V4_ARCHIVE, check_qa, ci, pack, private_path,
                   publish, read_geometry, require, sha, v4)
from diagnose5 import diagnostics
from metrics5 import comparison, matched_csv, offsets_csv, probes_csv, rings_csv, sections_csv
from neighbours5 import screen
from profiles import LEVELS
import sections5
from shape5 import compare
import views5

AUDIT = "687897d3feb566278063a12f742d2ed9b67da270dc17385c6ae6504ce0bb2669"
ADJACENT = "f9aab785ef31210a53feb13f2d751e2488be0d3eabdde0cdb128f23a942ceb70"


def cached(path, expected, member):
    raw = path.read_bytes()
    require(sha(raw) == expected, "cache-receipt")
    with ZipFile(BytesIO(raw)) as z:
        doc = json.loads(z.read("manifest.json"))
        item = z.read(member)
    require(doc == dict(geometry_sha256=GEOMETRY_SHA, files_sha256={member: sha(item)}), "cache-binding")
    return json.loads(item)


def assemble(geometry, prior, audit, adjacent):
    batch, rows = read_geometry(geometry, GEOMETRY_SHA)
    require(audit["geometry_sha256"] == GEOMETRY_SHA, "audit-binding")
    b4, rows4, report4, files4 = v4.check_qa(prior, V4_ARCHIVE)
    measured = compare(batch, rows, (b4, rows4, report4))
    changes = comparison(batch, rows, audit["poses"], report4, json.loads(files4["control.json"]))
    report = dict(binding=QA, poses=audit["poses"], comparison=changes,
                  sections_and_shape=measured, neighbours=adjacent, levels_mm=LEVELS,
                  surface_band_mm=.001, strict_margin=1e-6)
    with ZipFile(BytesIO(geometry)) as z, ZipFile(BytesIO(z.read("base.zip"))) as base:
        credits = base.read("CREDITS.txt")
    low = "key154"
    return {"README.txt": (HERE / "REVIEW.txt").read_bytes(), "CREDITS.txt": credits,
            "geometry.zip": geometry, "report.json": ci.canonical(report)+b"\n",
            "directions.csv": probes_csv(audit["poses"]), "planes.csv": sections_csv(measured),
            "rings.csv": rings_csv(measured), "offsets.csv": offsets_csv(batch, rows),
            "matched_edges.csv": matched_csv(measured),
            **sections5.images(batch, rows4, rows, measured),
            **views5.images(batch.surfaces[low], rows4[low], rows[low])}


def build(args):
    private_path(args.target)
    audit = cached(args.audit, AUDIT, "audit.json")
    adjacent = cached(args.neighbours, ADJACENT, "screen.json")
    files = assemble(args.geometry.read_bytes(), args.v4.read_bytes(), audit, adjacent)
    raw = pack(files, QA)
    check_qa(raw, sha(raw))
    print("report.json", sha(files["report.json"]), flush=True)
    publish(raw, args.target)


def recheck(args):
    batch, rows, report, files = check_qa(args.package.read_bytes(), args.digest)
    geometry = files["geometry.zip"]
    audit = json.loads(diagnostics(geometry, GEOMETRY_SHA))
    require(audit["poses"] == report["poses"], "reproduced-audit")
    adjacent = screen(args.source_c.read_bytes(), batch, rows)
    require(adjacent == report["neighbours"], "reproduced-neighbours")
    again = assemble(geometry, args.v4.read_bytes(), audit, adjacent)
    for name, content in again.items():
        require(content == files[name], "reproduce-"+name)
    require(sha(pack(again, QA)) == args.digest, "reproduced-archive")
    print("All report fields, five CSVs, six images and archive match the recorded SHA-256.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(required=True)
    make = sub.add_parser("build")
    for arg in ("geometry", "v4", "audit", "neighbours", "target"):
        make.add_argument(arg, type=Path)
    make.set_defaults(func=build)
    check = sub.add_parser("recheck")
    check.add_argument("package", type=Path)
    check.add_argument("digest")
    check.add_argument("v4", type=Path)
    check.add_argument("source_c", type=Path)
    check.set_defaults(func=recheck)
    args = parser.parse_args()
    os.umask(0o077)
    args.func(args)
