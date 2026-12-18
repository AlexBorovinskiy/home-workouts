"""Derived comparisons and tabular cuts. Evaluation consumes recorded fields, never a solver."""
import csv
from dataclasses import replace
from io import StringIO
from itertools import permutations

import numpy as np

from v5_io import HEADS, ci, coords, require
from geometry import PAIRS, mm
from inclusive import scan
from profiles import LEVELS
from shape5 import edge_map, normals


def segment_counts(source, state):
    """Parallel to QA's presentation of noncoplanar segments. No new geometric predicate."""
    out = {}
    for a, b in PAIRS:
        k = a+"_"+b
        records = state["inter"][k]["pairs"]
        visible = [r for r in records if r[2] == "segment" and r[3] > 1e-6]
        exterior, touches_cap = [], 0
        for i, j, _, length, *_ in visible:
            pair = [(source[a], i), (source[b], j)]
            if all(not s.junction[s.F[f]].any() for s, f in pair):
                exterior.append(length)
            if any(s.cap[s.F[f]].any() for s, f in pair):
                touches_cap += 1
        out[k] = dict(segments=len(visible), touches_cap=touches_cap, outside=len(exterior),
                      outside_max_mm=max(exterior, default=0.),
                      max_mm=max((r[3] for r in visible), default=0.))
    return out


def phase_checks(source, row):
    results = []
    for event, need, logs in row[2]:
        k = event["mesh"]
        s = source[k]
        ends, _ = edge_map(s)
        neighbors = ends[s.ids[ends[:, 0], 1] == s.ids[ends[:, 1], 1]]
        i, j = neighbors.T
        base = mm(s)
        old = np.linalg.norm(base[i]-base[j], axis=1)
        initial = normals(s)[1]
        item = dict(mesh=k, iteration=event["iteration"], stages={})
        for label, lu in zip(("spread", "area", "global"), logs, strict=True):
            current = replace(s, V=coords(s, lu))
            delta = mm(current)-base
            diff = np.linalg.norm(delta[i]-delta[j], axis=1)
            t = int(np.argmax(diff/old))
            tri_area = normals(current)[1]
            hits = scan(current)
            item["stages"][label] = dict(
                self_pairs=[[a, b, kind, value] for (a, b), (kind, value, _) in hits.items()],
                max_relative_pair=neighbors[t].tolist(), delta_mm=float(diff[t]),
                max_relative=float(diff[t]/old[t]), min_area_ratio=float((tri_area/initial).min()),
                max_area_ratio=float((tri_area/initial).max()))
        results.append(item)
    return results


def comparison(batch, rows, audit, prior, raw_metrics):
    result = {}
    for sid in ci.POSES:
        source = batch.surfaces[sid]
        controls = prior["poses"][sid]["states"]
        values = audit[sid]["states"]
        result[sid] = dict(C=raw_metrics[sid]["input"],
                           v4={p: controls[p]["metrics"] for p in ("F64", "F32")},
                           v5={p: values[p]["metrics"] for p in ("F64", "F32")},
                           segments={k: segment_counts(source, v)
                                     for k, v in (("v4", controls["F64"]), *values.items())},
                           phases=phase_checks(source, rows[sid]))
    require(result["key154"] == result["hold154"], "hold-comparison")
    return result


def table(records):
    out = StringIO()
    names = list(records[0])
    writer = csv.DictWriter(out, fieldnames=names, lineterminator="\n")
    writer.writeheader()
    writer.writerows(records)
    return out.getvalue().encode("utf-8")


def sections_csv(data):
    records = []
    for sid in ci.POSES:
        for mode in ("C", "v4", "F64", "F32"):
            for h in LEVELS:
                row = data[sid]["planes"][mode][str(h)]
                for k in ci.BELLIES:
                    m = row["muscles"][k]
                    records.append(dict(
                        sample=sid, mode=mode, level_mm=h, mesh=k,
                        valid=m["valid"], area_mm2=m["area_mm2"], delta_rel=m["delta_rel"],
                        centroid_shift_mm=m["centroid_shift_mm"],
                        excess_mm2=row["overlap"]["excess_mm2"],
                        **{"union_"+key: row["union"][key] for key in (
                            "area_mm2", "sum_mm2", "gain_mm2", "loss_mm2", "net_mm2", "net_rel",
                            "balance_error_mm2", "excess_error_mm2")}))
    return table(records)


def rings_csv(data):
    records = []
    for sid in ci.POSES:
        for k in HEADS:
            states = data[sid]["shape"][k]["stages"]
            for i in range(len(states["C"]["ring_area_mm2"])):
                rec = dict(sample=sid, mesh=k, ring=i+1)
                for stage in ("C", "v4", "F64", "F32"):
                    rec[stage+"_area_mm2"] = states[stage]["ring_area_mm2"][i]
                    rec[stage+"_delta_rel"] = states[stage]["ring_delta_rel"][i]
                records.append(rec)
    return table(records)


def probes_csv(audit):
    records = []
    for sid in ci.POSES:
        for precision in ("F64", "F32"):
            state = audit[sid]["states"][precision]
            for src, target in permutations(ci.BELLIES, 2):
                key = f"{src}_in_{target}"
                rec = dict(sample=sid, precision=precision, source=src, target=target)
                out = state["outward"]["directions"].get(key)
                for group, vals in (("vertices", state["directed"][key]),
                                    ("edges", state["probes"][key]["edges"]),
                                    ("faces", state["probes"][key]["faces"]),
                                    ("mixed", state["mixed"][key])):
                    rec[group+"_tested"] = vals.get("tested", vals.get("vertices"))
                    rec[group+"_max_mm"] = vals["max_mm"]
                    rec[group+"_above_band"] = vals["above_surface_band"]
                    if group != "mixed":
                        rec[group+"_outward_tested"] = out[group]["tested"] if out else None
                        rec[group+"_outward_mm"] = out[group]["max_mm"] if out else None
                records.append(rec)
    return table(records)


def offsets_csv(batch, rows):
    """Signed radial change at each committed step for the same late-ring slots."""
    records = []
    for sid in ci.POSES:
        for step, need, logs in rows[sid][2]:
            k = step["mesh"]
            s = batch.surfaces[sid][k]
            selected = np.flatnonzero((s.ids[:, 1] >= 67) & (s.ids[:, 1] < s.count-1))
            radii = 1000*np.linalg.norm(s.V[selected].astype(float)-s.C[s.ids[selected, 1]], axis=1)
            shift = (np.exp(logs[:, selected])-1)*radii[None]
            for j, slot in enumerate(selected):
                records.append(dict(sample=sid, mesh=k, iteration=step["iteration"], slot=int(slot),
                                    ring=int(s.ids[slot, 1]), angle_slot=int(s.ids[slot, 2]),
                                    requested_log=need[slot], after_shrink_mm=shift[0, j],
                                    after_ring_mm=shift[1, j], after_global_mm=shift[2, j]))
    return table(records)


def matched_csv(data):
    """Same edge in all four snapshots, selected by maxima or the descriptive 90° bin."""
    records = []
    for sid in ci.POSES:
        for k in HEADS:
            for e in data[sid]["shape"][k]["matched"]:
                a, b = e["slots"]
                x, y = e["labels"]
                records.append(dict(sample=sid, mesh=k, a=a, b=b, ring_a=x[0], angle_a=x[1],
                                    ring_b=y[0], angle_b=y[1],
                                    **{s+"_deg": e["angles_deg"][s] for s in ("C", "v4", "F64", "F32")}))
    return table(records)
