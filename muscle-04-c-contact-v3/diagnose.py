"""Package or recheck the single recorded run. No call to run_key, resolve or the v2 solver."""
import argparse
from io import BytesIO
import json
import os
from pathlib import Path
from zipfile import ZipFile

from v3_io import (GEOMETRY_SHA, GL, PRIOR_REPORT, QA, check_qa, ci, pack, prior_bytes,
                   private_path, publish, read_geometry, require, sha)
from figures import detail, overview
from measure import measure, original_predicate, partition, seam_lines
from planes import panels
from run_v3 import module, producer, sources
from trace_gl import track


README = """MUSCLE-04 · exact C · 0c389ab · REVISE
Private author diagnostics for QA, five poses including hold. Keep all files private.
No player input, force, registration, bone or other muscle-group test, or full cycle.

Verify the complete ZIP against the separate receipt before using its contents.
v3_io.read_qa(path, digest) returns batch, rows and report. No compiler needed.
geometry.zip includes exact base.zip, five pose records, F32 and F64 head positions,
original IDs and actual sparse changes. SOL, ACH and topology are inherited unchanged.
Use batch.surfaces[sid] for input and rows[sid][0] for output. Positions in metres.
rows[sid][1:4] = heads, recorded events, original method statistics. Replay with
v3_io.replay(batch.surfaces[sid], events, heads). No solver or old geometry is needed.

report.json contains the final stored display checks, traces, face witnesses, mixed
samples and cap-relative areas. prior-report.json is the hash-pinned 76ee454 report only.
Self and inter pairs = [face A, face B, kind, length mm or area mm², fully supported
on both fixed caps, strict hit]. A pair of faces is not a separate anatomical fold.
Trace witnesses record face indices in unchanged F, not slot indices. One iteration
can contain multiple writes. The first also-in-final pair may disappear and recur.
Mixed depths follow increasing original face index and edge 01/12/20, then centroid.
Volumes are oriented. Depth uses absolute winding > 0.5 on possibly self-intersecting
surfaces. Cross-section excess is omitted for non-simple contours. No surface repair.
sections.png compares all poses. first.png follows the onset of two GL folds.
See CREDITS.txt and base.zip for original source terms and coordinate conventions.
"""


def collect(batch, rows, previous):
    require(sha(previous) == PRIOR_REPORT, "old-report")
    prior = json.loads(previous)
    records = {}
    strict = module(sources(), "crossings")
    with producer(batch) as tc:  # winding only
        for pose in batch.manifest["poses"]:
            sid = pose["id"]
            print("Measuring", sid, flush=True)
            current, heads, events, stats = rows[sid]
            source = batch.surfaces[sid]
            record = records[sid] = measure(batch, pose, rows[sid], tc, prior)
            record["invariants"]["shared_cap_uv"] = partition(batch.manifest["topology"], current)
            record["inter_groups"] = seam_lines(source, record)
            gl = record["self"][GL]
            official = original_predicate(current[GL], strict)
            included = {(i, j) for i, j, kind, *_ in gl["pairs"] if kind == "segment"}
            record["original_strict"] = dict(pairs=len(official),
                                              strict_only=sorted(map(list, official-included)),
                                              segment_only=sorted(map(list, included-official)))
            record["history"] = track(source, current, heads, events, gl)
            print(sid, record["compare"]["v3"], flush=True)
    sections, pictures = panels(batch, rows, records)
    for sid, rec in records.items():
        rec["sections"] = sections[sid]
    require(records["key154"] == records["hold154"], "hold-diagnostics")
    return dict(binding=QA, poses=records, surface_band_mm=0.001, strict_margin=1e-6), pictures


def build(geometry, prior, destination):
    private_path(destination)
    batch, rows = read_geometry(geometry, GEOMETRY_SHA)
    result, pictures = collect(batch, rows, prior)
    sections = {k: v["sections"] for k, v in result["poses"].items()}
    with ZipFile(BytesIO(geometry)) as g, ZipFile(BytesIO(g.read("base.zip"))) as base:
        credits = base.read("CREDITS.txt")
    files = {"geometry.zip": geometry, "prior-report.json": prior,
             "report.json": ci.canonical(result)+b"\n", "CREDITS.txt": credits,
             "README.txt": README.encode(), "sections.png": overview(sections, pictures),
             "first.png": detail(batch, rows, result["poses"])}
    raw = pack(files, QA)
    check_qa(raw, sha(raw))
    publish(raw, destination)


def recheck(path, digest):
    batch, rows, result, files = check_qa(path.read_bytes(), digest)
    current, _ = collect(batch, rows, files["prior-report.json"])
    require(ci.canonical(current) == ci.canonical(result), "report-reproduction")
    print("All five reports reproduced on the stored geometry.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest="mode", required=True)
    new = cmd.add_parser("build")
    new.add_argument("geometry", type=Path)
    new.add_argument("prior", type=Path)
    new.add_argument("destination", type=Path)
    check = cmd.add_parser("recheck")
    check.add_argument("package", type=Path)
    check.add_argument("digest")
    args = parser.parse_args()
    os.umask(0o077)
    if args.mode == "build":
        build(args.geometry.read_bytes(), prior_bytes(args.prior), args.destination)
    else:
        recheck(args.package, args.digest)
