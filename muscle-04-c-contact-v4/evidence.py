"""Audit and package the exact frozen run or recheck it from a single private ZIP."""
import argparse
from io import BytesIO
import json
import os
from pathlib import Path
from zipfile import ZipFile

from v4_io import (CONTROL_SHA, GEOMETRY_SHA, QA, check_qa, ci, pack, private_path, publish,
                   read_geometry, reference, require, sha)
from assess import collect, stages
from profiles import LEVELS, distribution, shape_notes
from slices import closeup, csv_profile, matched, overview

README = """MUSCLE-04 · radial f1d8d83 on the exact C export · private review only
Five records including hold. No player input, release approval, physical forces,
registration, bone or other muscle checks, or continuous-motion assessment.

Verify the whole-file digest first. From the delivery commit, use
v4_io.read_qa(path, digest) to obtain batch, rows and report. Reading needs NumPy.
geometry.zip contains the original base.zip and five separate pose ZIPs. F, C, masks,
SOL and ACH are inherited unchanged. Each head has V (Float32), V64, ids, contact.
Use batch.surfaces[sid] for C, rows[sid][0] for Float32 and rows[sid][1][name].V64
for full precision. All coordinates in metres, original slot and face order.
rows[sid][2] records actual assignments. replay(source, heads, events) needs no solver.
rows[sid][3].passes stores per-master trials, fallback slots, skipped facet samples
and reverse clamps. A vertex fallback moves to the closest point. A failed facet
trial is set to zero by the pinned method. Only radial volume updates use free slots.

report.json contains both output precisions. Under poses[sid].states[precision],
self and inter pairs contain face indices, type, length mm or area mm², support on
both locked terminal parts and strict hit. Counts refer to face pairs, not folds.
Mixed depths use original mixed face order and edge 01, 12, 20, centroid per face.
Probe depths are directional samples, not bounds over entire facets.
control.json contains only previously measured input/v3 aggregate controls.
profiles.csv has three muscles per section. Union fields repeat for each muscle.
Change values are fractions relative to the overlapping input. Invalid contours
must not be repaired or assigned areas. matched.png and overview.png show oriented
sections. close.png locates a sharp GL corner. The geometric shape notes do not
define clinical or engineering thresholds. Review the actual geometry independently.
Original source conventions and credits are in base.zip and CREDITS.txt.
"""


def report_for(batch, rows, records):
    notes = {sid: shape_notes(batch.surfaces[sid], stages(rows[sid])["F64"]) for sid in ci.POSES}
    return dict(binding=QA, poses=records, levels_mm=list(LEVELS), shape=notes,
                distribution={sid: distribution(r["profiles"]) for sid, r in records.items()},
                surface_band_mm=.001, strict_margin=1e-6)


def build(geometry, prior, target, cached=None):
    private_path(target)
    batch, rows = read_geometry(geometry, GEOMETRY_SHA)
    control = ci.canonical(reference(prior))
    require(sha(control) == CONTROL_SHA, "reference")
    if cached is not None:
        raw = cached.read_bytes()
        require(sha(raw) == "e0e241fb97d39772be4e80c36c5095f082e311b89b5d5ce0a2b5778ccd1296ab",
                "measurement-receipt")
        records = json.loads(raw)
    else:
        records = collect(batch, rows)
    report = report_for(batch, rows, records)
    with ZipFile(BytesIO(geometry)) as g, ZipFile(BytesIO(g.read("base.zip"))) as z:
        credits = z.read("CREDITS.txt")
    files = {"README.txt": README.encode(), "CREDITS.txt": credits, "control.json": control,
             "geometry.zip": geometry, "report.json": ci.canonical(report)+b"\n",
             "profiles.csv": csv_profile(records), "matched.png": matched(batch, rows, records),
             "overview.png": overview(batch, rows, records),
             "close.png": closeup(batch, rows, report["shape"])}
    raw = pack(files, QA)
    check_qa(raw, sha(raw))
    print("report SHA-256", sha(files["report.json"]))
    publish(raw, target)


def recheck(path, digest):
    batch, rows, report, files = check_qa(path.read_bytes(), digest)
    records = collect(batch, rows)
    actual = report_for(batch, rows, records)
    require(ci.canonical(actual) == ci.canonical(report), "report-reproduction")
    require(csv_profile(records) == files["profiles.csv"], "profile-reproduction")
    print("All measurements and CSV reproduced from the recorded five-pose output.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(required=True, dest="mode")
    new = sub.add_parser("build")
    new.add_argument("geometry", type=Path)
    new.add_argument("prior", type=Path)
    new.add_argument("target", type=Path)
    new.add_argument("--cached", type=Path, help="optional hash-pinned first measurements")
    check = sub.add_parser("recheck")
    check.add_argument("package", type=Path)
    check.add_argument("digest")
    args = parser.parse_args()
    os.umask(0o077)
    if args.mode == "build":
        build(args.geometry.read_bytes(), args.prior, args.target, args.cached)
    else:
        recheck(args.package, args.digest)
