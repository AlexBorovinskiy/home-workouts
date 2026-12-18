"""Assemble or reproduce measurements from saved states only. Does not run a solver."""
import argparse
from io import BytesIO
import json
import os
from pathlib import Path
from zipfile import ZipFile

from v51_io import (CONTRACT, GEOMETRY_SHA, HEADS, HERE, QA, check_qa, ci, controls,
                    pack, private_path, publish, read_geometry, require, sha, unpack)
import cuts51
from measure51 import diagnostics, screen
from metrics5 import offsets_csv, probes_csv, table
from planes51 import SECTORS, both
import plates51
from profiles import LEVELS
from shape51 import STATES, shape, states_for
from visibility51 import ATTRIBUTION_MM, compare

AUDIT = "b6d342dce9e76a64405261e6bb80d2b02acb05ed7fa10a9908ea4454706ebd2f"
ADJACENT = "e50a244352a546d38d36875ba14b88e2230637d1bf3dcf16d7cd2311324c929d"


def cached(path, expected, member):
    doc, files = unpack(path.read_bytes(), expected)
    require(doc == dict(geometry_sha256=GEOMETRY_SHA, contract=CONTRACT)
            and files.keys() == {member}, "cache-binding")
    return json.loads(files[member])


def plane_table(data):
    rows = []
    for sid in ci.POSES:
        for ref in ("author", "anatomy"):
            for h in LEVELS:
                for mode in STATES:
                    p = data[sid]["planes"][ref][str(h)][mode]
                    u = p["union"]
                    row = dict(sample=sid, frame=ref, level_mm=h, mode=mode)
                    for k in ci.BELLIES:
                        for key in ("area_mm2", "delta_rel", "valid"):
                            row[k+"_"+key] = p["muscles"][k][key]
                    row["excess_mm2"] = p["overlap"]["excess_mm2"]
                    for key in ("area_mm2", "gain_mm2", "loss_mm2", "net_mm2"):
                        row["union_"+key] = u[key]
                    for label in ("gain", "loss"):
                        for zone in SECTORS:
                            row[label+"_"+zone+"_mm2"] = u["sectors_mm2"][label][zone]
                    rows.append(row)
    return table(rows)


def shape_tables(data):
    rings, faces, views = [], [], []
    for sid in ci.POSES:
        for k in HEADS:
            states = data[sid]["shape"][k]["stages"]
            for i in range(len(states["C"]["ring_area_mm2"])):
                row = dict(sample=sid, mesh=k, ring=i+1)
                for mode in STATES:
                    row[mode+"_area_mm2"] = states[mode]["ring_area_mm2"][i]
                    row[mode+"_delta_rel"] = states[mode]["ring_delta_rel"][i]
                rings.append(row)
            for mode in STATES:
                stage = states[mode]
                d = stage["distortion"]
                for which in ("target", "minimum", "maximum", "min_area", "max_area"):
                    f = d[which]
                    faces.append(dict(sample=sid, mesh=k, mode=mode, selection=which, face=f["face"],
                                      large=f["large"], small=f["small"], area_ratio=f["area_ratio"],
                                      p99_large=d["p99_large"], tested=d["count"]))
                for name, w in stage["windows"].items():
                    one, two = w.get("row71_mm", (None, None))
                    r, j = stage["radial_peak_label"]
                    views.append(dict(sample=sid, mesh=k, mode=mode, window=name,
                                      min_mm=w["min_mm"], max_mm=w["max_mm"],
                                      angle_max_deg=w["angle_deg"], newly_sharp=w["newly_sharp"],
                                      edge_70_71_2_deg=w.get("edge_deg"), used_71_1_mm=one,
                                      used_71_2_mm=two, head_min_mm=stage["radial_mm"][0],
                                      head_max_mm=stage["radial_mm"][1], peak_ring=r, peak_slot=j))
    return {"rings.csv": table(rings), "faces.csv": table(faces), "windows.csv": table(views)}


def assemble(geometry, prior, audit, adjacent):
    batch, rows = read_geometry(geometry, GEOMETRY_SHA)
    require(audit["geometry_sha256"] == GEOMETRY_SHA, "audit-binding")
    old, rows4, rows5, report4, report5 = prior
    require(ci.canonical(batch.manifest) == ci.canonical(old.manifest), "base-binding")
    require(report5["neighbours"]["capture_sha256"] == adjacent["capture_sha256"], "scene-capture")
    snapshots, metrics, measured, visibility = {}, {}, {}, {}
    for sid in ci.POSES:
        source = batch.surfaces[sid]
        before = report5["comparison"][sid]
        current = audit["poses"][sid]["states"]
        metrics[sid] = {k: before[k] for k in ("C", "v4", "v5")}
        metrics[sid]["v5.1"] = {p: current[p]["metrics"] for p in ("F64", "F32")}
        metrics[sid]["segments"] = {
            "v4": {"F64": before["segments"]["v4"]},
            "v5": {p: before["segments"][p] for p in ("F64", "F32")},
            "v5.1": {p: current[p]["segment_counts"] for p in ("F64", "F32")}}
        require(before["v4"] == {p: report4["poses"][sid]["states"][p]["metrics"]
                                 for p in ("F64", "F32")}, "archived-v4")
        old_scene = report5["neighbours"]["poses"][sid]
        scene = adjacent["poses"][sid]
        require(scene.keys() == old_scene.keys() and
                all(v["geometry"] == old_scene[k]["geometry"] for k, v in scene.items()), "scene-binding")
        states = snapshots[sid] = states_for(source, rows4[sid], rows5[sid], rows[sid])
        planes = both(states, report5["sections_and_shape"][sid]["planes"])
        measured[sid] = dict(shape=shape(source, states, rows[sid]), planes=planes)
        if sid in ("key120", "key154"):
            visibility[sid] = compare(states)
    report = dict(binding=QA, poses=audit["poses"], comparison=metrics,
                  sections_and_shape=measured, neighbours=adjacent, levels_mm=LEVELS,
                  visibility=visibility, attribution_mm=ATTRIBUTION_MM, surface_band_mm=.001,
                  strict_margin=1e-6)
    with ZipFile(BytesIO(geometry)) as z, ZipFile(BytesIO(z.read("base.zip"))) as base:
        credits = base.read("CREDITS.txt")
    return {"README.txt": (HERE / "REVIEW.txt").read_bytes(), "CREDITS.txt": credits,
            "geometry.zip": geometry, "report.json": ci.canonical(report)+b"\n",
            "directions.csv": probes_csv(audit["poses"]), "planes.csv": plane_table(measured),
            "offsets.csv": offsets_csv(batch, rows), **shape_tables(measured),
            **cuts51.images(snapshots, measured), **plates51.images(batch, rows4, rows5, rows)}


def build(args):
    private_path(args.target)
    audit = cached(args.audit, AUDIT, "audit.json")
    adjacent = cached(args.neighbours, ADJACENT, "neighbours.json")
    files = assemble(args.geometry.read_bytes(), controls(args.v4, args.v5), audit, adjacent)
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
    again = assemble(geometry, controls(args.v4, args.v5), audit, adjacent)
    for name, content in again.items():
        require(content == files[name], "reproduce-"+name)
    require(sha(pack(again, QA)) == args.digest, "reproduced-archive")
    print("All fields, six CSVs, seven plates and external archive SHA-256 reproduced.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(required=True)
    make = sub.add_parser("build")
    for arg in ("geometry", "v4", "v5", "audit", "neighbours", "target"):
        make.add_argument(arg, type=Path)
    make.set_defaults(func=build)
    check = sub.add_parser("recheck")
    check.add_argument("package", type=Path)
    check.add_argument("digest")
    check.add_argument("v4", type=Path)
    check.add_argument("v5", type=Path)
    check.add_argument("source_c", type=Path)
    check.set_defaults(func=recheck)
    args = parser.parse_args()
    os.umask(0o077)
    args.func(args)
