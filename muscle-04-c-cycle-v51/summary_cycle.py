"""Aggregate recorded measurements, always keeping sample and key denominators separate."""
from collections import Counter

from cycle_io import HEADS, MATCH, ci, require
from motion_cycle import peak_step
from neighbours_cycle import SAMPLED
from timeline import HALVES, PRESET


def extreme(values, score, choose=max):
    best = choose(values, key=lambda sid: score(values[sid]))
    return [score(values[best]), best]


def shape_limits(states, k):
    shapes = {sid: st["shape"][k] for sid, st in states.items()}
    def face(name, attr, choose):
        value, sid = extreme(shapes, lambda x: x["map"][name][attr], choose)
        return [value, sid, shapes[sid]["map"][name]["face"]]

    return dict(
        new_away=extreme(shapes, lambda s: s["newly_sharp"]-s["newly_at_terminal"]),
        new_terminal=extreme(shapes, lambda s: s["newly_at_terminal"]),
        turned=sum(len(s["turned"]) for s in shapes.values()),
        disordered=sum(any(s["order"][x] for x in ("center_outside", "non_simple",
            "nonpositive_projection_slots", "nonpositive_steps", "undefined_angles", "zero_slots"))
            for s in shapes.values()),
        min_angle=extreme(shapes, lambda s: s["order"]["min_degrees"], min),
        min_radius=extreme(shapes, lambda s: s["order"]["min_radius_mm"], min),
        min_area=face("min_area", "area_ratio", min),
        max_area=face("max_area", "area_ratio", max),
        min_stretch=face("minimum", "small", min), max_stretch=face("maximum", "large", max),
        max_turn=extreme(shapes, lambda s: s["max_turn"]["turn_deg"]),
        peak_motion=extreme(shapes, lambda s: s["max_motion_mm"]),
        radial_in=extreme(shapes, lambda s: s["radial_mm"][0], min),
        radial_out=extreme(shapes, lambda s: s["radial_mm"][1]),
        loss_or_gain=extreme(shapes, lambda s: s["fan_abs_delta_rel"]),
        max_volume=extreme(states, lambda s: abs(s["delta_volume_rel"][k])),
        checked_faces=sum(s["map"]["count"] for s in shapes.values()))


def surfaces(records, mode):
    states = {sid: r["states"][mode] for sid, r in records.items()}
    def totals(group):
        return {sid: sum(obj["groups"].get(group, 0) for obj in s["inter"].values())
                for sid, s in states.items()}

    categories = {}
    for which in ("fixed", "mixed", "other_cap", "outside"):
        group = totals(which)
        categories[which] = dict(poses=sum(v > 0 for v in group.values()), total=sum(group.values()),
                                  peak=extreme(group, lambda n: n), least=extreme(group, lambda n: n, min))
    pairs, directed = {}, {}
    first = next(iter(states.values()))
    for name in first["inter"]:
        cases = {sid: x["inter"][name] for sid, x in states.items()}
        away = [(r[3], sid, r[0], r[1]) for sid, x in cases.items()
                for r in x["witnesses"] if not r[6] and r[2] == "segment"]
        pairs[name] = dict(
            strict=extreme(cases, lambda r: r["strict_count"]),
            off_poses=sum(x["positive_nonterminal"] > 0 for x in cases.values()),
            line_poses=sum(x["nonterminal_segments"] > 0 for x in cases.values()),
            longest_off=list(max(away, key=lambda r: r[0])) if away else None,
            off_count=extreme(cases, lambda r: r["positive_nonterminal"]),
            off_lines=extreme(cases, lambda r: r["nonterminal_segments"]),
            off_strict=extreme(cases, lambda r: r["strict"].get("outside", 0)),
            area=extreme(cases, lambda r: r["area_mm2"]),
            points=extreme(cases, lambda r: r["counts"]["point"]+r["counts"]["coplanar_point"]))
    for name in first["directions"]:
        by_type = directed[name] = {}
        for kind in first["directions"][name]:
            cases = {sid: x["directions"][name][kind] for sid, x in states.items()}
            by_type[kind] = dict(tested=sum(x["tested"] for x in cases.values()),
                                 above=sum(x["above_band"] for x in cases.values()),
                                 maximum=extreme(cases, lambda r: r["max_mm"]),
                                 off=extreme(cases, lambda r: r["unmasked_mm"]),
                                 outward=extreme(cases, lambda r: r["outward_mm"]))
    return dict(n=len(states), directions=directed, pairs=pairs, categories=categories,
                self_pairs={k: sum(s["self"][k]["count"] for s in states.values()) for k in ci.BELLIES},
                shape={k: shape_limits(states, k) for k in HEADS},
                strict=extreme(states, lambda s: s["strict_count"]),
                strict_transition=extreme(states, lambda s: s["strict_transition"]),
                strict_with_off=sum(any(v["strict"].get("outside", 0) for v in s["inter"].values())
                                    for s in states.values()),
                with_off_line=sum(any(v["nonterminal_segments"] for v in s["inter"].values())
                                  for s in states.values()),
                above_poses=sum(any(p["above_band"] for d in s["directions"].values() for p in d.values())
                                for s in states.values()),
                max_depth=extreme(states, lambda s: s["max_depth_mm"]))


def neighbours(values):
    targets = next(iter(values.values()))
    output = {}
    for name in targets:
        modes = output[name] = {}
        for mode in ("C", "F64", "F32"):
            measurements = [(sid, k, row[name]["heads"][k][mode]) for sid, row in values.items()
                            for k in HEADS]
            totals = {attr: sum(item[attr] for _, _, item in measurements)
                      for attr in ("candidates", "total", "strict", "positive", "new_pairs",
                                   "lost_pairs", "retained_pairs", "outward_pairs")}
            if name in SAMPLED:
                valid = [(item["patch"]["min_sample_mm"], sid, k) for sid, k, item in measurements
                         if item["patch"]["samples"]]
                totals["min_sample"] = list(min(valid)) if valid else None
                totals["patches"] = len(valid)
            modes[mode] = totals
    return output


def overview(study, evidence):
    ids = list(study.poses)
    keys = [s for s in ids if study.poses[s]["kind"] == "key"]
    sets = {"samples": ids, "keys": keys}
    origins = study.trace["receipts"]
    calls = [s for s in ids if origins[s]["origin"] == "method"]
    locks = study.audit[ids[0]]["locks"]
    require(all(study.audit[s]["locks"] == locks for s in ids), "invariants")
    controls = [study.matches["closure"], *study.matches["hold"].values()]
    require(all(all(x[m] for m in ("raw", "output", "profile", "matrices")) for x in controls),
            "hold-or-return")
    mirror = study.matches["mirror_keys"]
    out = dict(
        locks=locks, counts=dict(Counter(p["kind"] for p in study.poses.values())),
        samples=len(ids), distinct=len({p["input_sha256"] for p in study.poses.values()}),
        calls=len(calls), reused=len(MATCH), aliases=len(ids)-len(calls)-len(MATCH),
        checked=len(study.history), selected=len(study.selected), preset=len(PRESET),
        mirror={k: sum(bool(s[k]) for s in mirror) for k in ("raw", "output", "matrices", "profile")},
        switches=study.trace["switches"], on={}, passes={}, directed={}, motion={}, labels={}, masked={},
        neighbours=neighbours(evidence["neighbours"]), envelope={})
    for kind, samples in sets.items():
        records = {s: study.audit[s] for s in samples}
        out["on"][kind] = {}
        for k in HEADS:
            active = [s for s in samples if records[s]["touched"][k]]
            out["on"][kind][k] = dict(start=active[0], stop=active[-1], count=len(active))
        out["directed"][kind] = {prec: surfaces(records, prec) for prec in ("F64", "F32")}
        out["masked"][kind] = {}
        for stage in ("masked_before", "masked_final"):
            fields = {s: study.history[study.principal[s]][1][stage] for s in samples}
            out["masked"][kind][stage] = {
                name: dict(count=sum(int(x[name][0]) for x in fields.values()),
                           peak_mm=extreme(fields, lambda x: x[name][1]))
                for name in fields[samples[0]]}
        out["motion"][kind] = {}
        for prec in ("F64", "F32"):
            steps = study.temporal[prec][kind]
            out["motion"][kind][prec] = {
                phase+"_"+k: peak_step(steps, phase, k) for phase, _ in HALVES for k in HEADS}
    for kind, samples in {**sets, "calls": calls}.items():
        counter = Counter()
        for s in samples:
            counter.update(study.audit[s]["passes"])
        out["passes"][kind] = dict(counter)
    for sid, labels in evidence["labels"].items():
        for pair, info in labels.items():
            item = out["labels"].setdefault(pair, dict(count=0, changes=0, peak=[-1]))
            item["count"] += info["count"]
            item["changes"] += info["changed_master"]
            if item["peak"][0] < info["max_mm"]:
                item["peak"] = [info["max_mm"], sid, info["id"], info["original"], info["gap_at_max_mm"]]
    for ref in ("anatomy", "author"):
        sections = [(sid, int(level), x["F64"]) for sid in study.selected
                    for level, x in evidence["sections"][sid][ref].items()]
        def peak(score):
            return list(max(((score(row), sid, h) for sid, h, row in sections), key=lambda x: x[0]))
        frame = out["envelope"][ref] = dict(
            planes=len(sections), gain=peak(lambda r: r["union"]["gain_mm2"]),
            loss=peak(lambda r: r["union"]["loss_mm2"]), residual=peak(lambda r: r["overlap"]["excess_mm2"]))
        for key in ("posterior", "anterior", "medial", "lateral"):
            frame[key] = peak(lambda r: r["support_mm"][key])
        for key in ("AM", "AL", "PM", "PL"):
            frame[key] = peak(lambda r: r["union"]["sectors_mm2"]["gain"][key])
    return out
