"""Private, tabular views of the authenticated cycle."""
from cycle_io import HEADS, ci
from metrics5 import table
from shapes_cycle import LEVELS


def core(study):
    sample_rows, direction_rows, pair_rows, shape_rows = [], [], [], []
    for sid, pose in study.poses.items():
        report = study.audit[sid]
        common = dict(id=sid, time=pose["time"], key=pose["index"], alpha=pose["alpha"], kind=pose["kind"])
        raw = report["raw_strict"]
        p = report["passes"]
        sample_rows.append(dict(**common, representative=study.principal[sid],
                                 origin=study.trace["receipts"][sid]["origin"],
                                 input_sha256=pose["input_sha256"], passes=p["passes"],
                                 need_gm=report["touched"][HEADS[0]], need_gl=report["touched"][HEADS[1]],
                                 no_exit_v=p["vertex_no_exit"], no_exit_f=p["facet_no_exit"],
                                 reverse=p["reverse"], reverse_clamps=p["reverse_clamps"],
                                 raw_strict=sum(x["total"] for x in raw.values()),
                                 **{prec+"_"+k: report["states"][prec][k] for prec in ("F64", "F32")
                                    for k in ("strict_count", "strict_transition", "nonterminal", "max_depth_mm")}))
        for prec in ("F64", "F32"):
            state = report["states"][prec]
            for pair, v in sorted(state["inter"].items()):
                pair_rows.append(dict(**common, precision=prec, pair=pair,
                                       raw_strict=raw[pair]["total"], proper=v["strict_count"],
                                       strict_transition=v["strict_transition"],
                                       **{g: v["groups"].get(g, 0)
                                          for g in ("fixed", "mixed", "other_cap", "outside")},
                                       **{g+"_strict": v["strict"].get(g, 0)
                                          for g in ("fixed", "mixed", "other_cap", "outside")},
                                       nonterminal=v["positive_nonterminal"],
                                       segments_gt_1e_minus6_mm=v["segments_gt_1e_minus6_mm"],
                                       nonterminal_segments=v["nonterminal_segments"],
                                       max_segment_mm=v["max_mm"], coplanar_mm2=v["area_mm2"],
                                       points=v["counts"]["point"]+v["counts"]["coplanar_point"]))
            for pair, direction in sorted(state["directions"].items()):
                row = dict(**common, precision=prec, direction=pair)
                for label in ("vertices", "edges", "faces", "mixed"):
                    for name in ("tested", "candidates", "above_band", "max_mm", "unmasked_mm", "outward_mm"):
                        row[label+"_"+name] = direction[label][name]
                direction_rows.append(row)
            for k in HEADS:
                s = state["shape"][k]
                d = s["map"]
                shape_rows.append(dict(**common, precision=prec, head=k,
                    self_pairs=state["self"][k]["count"], turned=len(s["turned"]),
                    new_dihedral=s["newly_sharp"], new_terminal=s["newly_at_terminal"],
                    new_away=s["newly_sharp"]-s["newly_at_terminal"],
                    max_normal_deg=s["max_turn"]["turn_deg"], max_dihedral_deg=s["max_angle"]["angle_deg"],
                    min_area=d["min_area"]["area_ratio"], min_area_face=d["min_area"]["face"],
                    max_area=d["max_area"]["area_ratio"], max_area_face=d["max_area"]["face"],
                    min_stretch=d["minimum"]["small"], min_stretch_face=d["minimum"]["face"],
                    max_stretch=d["maximum"]["large"], max_stretch_face=d["maximum"]["face"],
                    p99_stretch=d["p99_large"], fan_abs_delta_rel=s["fan_abs_delta_rel"],
                    min_radius_mm=s["order"]["min_radius_mm"], min_step_deg=s["order"]["min_degrees"],
                    min_radial_mm=s["radial_mm"][0], max_radial_mm=s["radial_mm"][1],
                    peak_ring=s["radial_peak"][0], peak_slot=s["radial_peak"][1],
                    volume_cm3=state["oriented_cm3"][k], delta_volume_rel=state["delta_volume_rel"][k]))
    return {"samples.csv": table(sample_rows), "directions.csv": table(direction_rows),
            "pairs.csv": table(pair_rows), "shape.csv": table(shape_rows)}


def movement(study, labels):
    sequence, markers = [], []
    for precision in ("F64", "F32"):
        for group in ("keys", "samples"):
            for r in study.temporal[precision][group]:
                a, b = r["left"], r["right"]
                sequence.append(dict(precision=precision, sequence=group, t0=study.poses[a]["time"],
                                     t1=study.poses[b]["time"], **{k: r[k] for k in sorted(r) if k != "label"},
                                     ring=r["label"][0], slot=r["label"][1]))
    for sid in (p["id"] for p in study.poses.values() if p["kind"] == "key"):
        for pair in sorted(labels[sid]):
            r = labels[sid][pair]
            markers.append(dict(sample=sid, time=study.poses[sid]["time"], pair=pair,
                                **{k: r[k] for k in sorted(r)}))
    return {"steps.csv": table(sequence), "labels.csv": table(markers)}


def neighbours(study, scene):
    rows = []
    for sid in study.selected:
        for target, item in sorted(scene[sid].items()):
            for k in HEADS:
                for mode in ("C", "F64", "F32"):
                    r = item["heads"][k][mode]
                    patch = r.get("patch", {})
                    rows.append(dict(sample=sid, time=study.poses[sid]["time"], target=target,
                        head=k, mode=mode, candidates=r["candidates"], all_hits=r["total"],
                        positive=r["positive"], proper=r["strict"], new_pairs=r["new_pairs"],
                        lost_pairs=r["lost_pairs"], retained=r["retained_pairs"], outward=r["outward_pairs"],
                        box_lower_mm=r["box_lower_mm"], patch_faces=patch.get("faces"),
                        samples=patch.get("samples"), min_sample_mm=patch.get("min_sample_mm")))
    return table(rows)


def sections(study, areas):
    rows = []
    for sid in study.selected:
        for ref in ("author", "anatomy"):
            for h in LEVELS:
                for mode in ("C", "F64"):
                    p = areas[sid][ref][str(h)][mode]
                    line = dict(sample=sid, frame=ref, level_mm=h, mode=mode,
                                union_mm2=p["union"]["area_mm2"], gain_mm2=p["union"]["gain_mm2"],
                                loss_mm2=p["union"]["loss_mm2"], excess_mm2=p["overlap"]["excess_mm2"])
                    for k in ci.BELLIES:
                        line[k+"_mm2"] = p["muscles"][k]["area_mm2"]
                        line[k+"_rel"] = p["muscles"][k]["delta_rel"]
                    for label in ("AM", "AL", "PM", "PL"):
                        line[label+"_gain_mm2"] = p["union"]["sectors_mm2"]["gain"][label]
                    for label in ("posterior", "anterior", "medial", "lateral"):
                        line[label+"_change_mm"] = p["support_mm"][label]
                    rows.append(line)
    return table(rows)
