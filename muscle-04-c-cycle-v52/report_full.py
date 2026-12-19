"""Read-only cycle summary and tables, with common-time and unequal-grid populations separated."""
from collections import Counter
from copy import copy
import json
from types import SimpleNamespace

from base52 import HEADS, location, require, sha, fixed
from study import restored, inspect_all
from audit_full import get_evidence
from report52 import overview, transpose, csv_data, seam
from screen_cycle import edges, measures, write, EARLIER
from refine_cycle import selection
from events_full import details
from shape_effect import study as shape
from producer52 import producer
from switches import validate_probes
from timeline import HALVES
from summary_cycle import surfaces
import numpy as np


def combine(q, stage, cycle):
    motion = stage["motion"]
    for (a, b), labels in edges(q, True).items():
        name = a+">"+b
        if name not in motion:
            motion[name] = measures(q, a, b, labels)
        else:
            item = motion[name]
            require(item["labels"] == [x for x in labels if x != "final"], "edge-overlap")
            item["labels"] = labels
    for name, records in cycle["paths"].items():
        for i, r in enumerate(records):
            for tag in ("pair", "sibling"):
                if tag not in r:
                    continue
                a, b = r[tag]
                label = f"{name}/{tag}/{i}"
                if a+">"+b not in motion:
                    motion[a+">"+b] = measures(q, a, b, [])
                motion[a+">"+b]["labels"].append(label)
    require(sum("final" in rec["labels"] for rec in motion.values()) == len(q.poses)-1, "final-edges")
    return motion


def check_windows(q):
    """Compare with the saved diagnostic packet, including its nested and sibling edges."""
    count = 0
    for record in q.w.report["motion"].values():
        a, b = record["pair"]
        for k in HEADS:
            x = record["by_version"]["F64"][k]["local"]
            d = np.linalg.norm(q.local[b][k]-q.local[a][k], axis=1)
            require(d.max() == x["peak"] and d.argmax() == x["id"], "window-motion")
            count += 1
    return count


def temporal_summary(motion):
    out = {}
    for name in ("keys", "halves", "old", "baseline", "final"):
        series = [r for r in motion.values() if name in r["labels"]]
        for phase, indices in HALVES:
            cases = [s for s in series if s["index"] in indices and "hold" not in s["labels"]]
            for k in HEADS:
                output = out.setdefault(name, {}).setdefault(phase, {})[k] = {}
                for version in ("F64", "F32", "v51_64", "v51_32"):
                    rows = [s for s in cases if version in s["by_version"]]
                    if len(rows) != len(cases):
                        continue
                    for scope in ("all", "outside", "short", "outside_short"):
                        subset = [s for s in rows if ("outside" not in scope or s["index"] not in EARLIER)
                                  and ("short" not in scope or s["dt_s"] <= 23e-6)]
                        if not subset:
                            continue
                        target = output.setdefault(version, {})[scope] = dict(n=len(subset))
                        for space in ("local", "world"):
                            record = max(subset, key=lambda s: s["by_version"][version][k][space]["peak"])
                            item = record["by_version"][version][k][space]
                            same = max(subset, key=lambda s: s["by_version"][version][k][space]["stable_peak"])
                            old = record["by_version"].get("v51_64", {}).get(k, {}).get(space)
                            target[space] = dict(pair=record["pair"], dt_s=record["dt_s"], **item,
                                                stable_max=same["by_version"][version][k][space]["stable_peak"],
                                                stable_pair=same["pair"], v51_64_at_pair=old)
    return out


def movements(q, motion, probes):
    rows, totals = {}, Counter()
    for s in q.unique.values():
        data = probes[s]
        require(data is not None, "incomplete-probe-log")
        totals.update(data["tallies"])
    for group in ("keys", "halves", "baseline", "final"):
        for k in HEADS:
            acc = Counter()
            hits = []
            for item in motion.values():
                if group not in item["labels"]:
                    continue
                d = item["decisions"][k]
                if d is None:
                    acc.update(unknown=1)
                    continue
                same = d["rounds"][0] == d["rounds"][1]
                x = item["by_version"]["F64"][k]
                mask = x["left"] == x["entered"] == 0
                acc.update(edges=1, unchanged_mask=int(mask), rounds_changed=int(not same),
                           unpaired_tests=len(d["unpaired"]), any_reverse=int(bool(d["reverse"])),
                           reverse_same_mask=int(mask and bool(d["reverse"])),
                           reverse_same_mask_rounds=int(mask and same and bool(d["reverse"])))
                for kind, vals in d["tallies"].items():
                    for key, n in vals.items():
                        acc[kind+"_"+key] += n
                if d["reverse"]:
                    hits.append([x["local"]["peak"], item["pair"]])
            rows.setdefault(group, {})[k] = dict(counts=acc, largest_whole_step_on_reverse_edge=max(hits, default=None))
    return dict(tests_on_distinct_inputs=totals, by_grid=rows)


def geometry(q, rows):
    # The archived overview expects a grid object. Only its list of times and its common set matter.
    view = copy(q)
    view.grid = SimpleNamespace(ordered=lambda: [fixed(q.poses[s]) for s in q.ordered()],
                                original=set(q.old.ids))
    result = overview(view, rows)
    require(result["shared"] == 751, "reference-coverage")
    for name, ids in (("baseline", [s.id for s in q.initial]), ("keys", q.old.keys)):
        result["tests"][name] = {v: surfaces({s: rows[s] for s in ids}, v) for v in ("F64", "F32")}
    result["achilles_common"] = seam({s: rows[s] for s in q.old.ids})
    result["achilles_fixed_count_changes"] = {
        k: {mode: [s for s, r in rows.items() if r["achilles"][k]["C"]["counts"]["fixed"]
                   != r["achilles"][k][mode]["counts"]["fixed"]] for mode in ("F64", "F32")}
        for k in rows["k000"]["achilles"]}
    result["coverage"] = {}
    for v in ("F64", "F32"):
        previous = {s: q.old.audit(s)["states"][v] for s in q.old.ids}
        now = {s: rows[s]["states"][v] for s in q.old.ids}
        table = result["coverage"][v] = {}
        for field in ("inter", "self"):
            for pair in next(iter(now.values()))[field]:
                key = "nonterminal_segments" if field == "inter" else "count"
                def active(states):
                    return {s for s, r in states.items() if r[field][pair][key]}
                x, y = active(previous), active(now)
                table[field+"/"+pair] = dict(before=len(x), after=len(y), new=sorted(y-x),
                                             resolved=sorted(x-y), both=sorted(x & y))
        for k in HEADS:
            vol = [(abs(now[s]["delta_volume_rel"][k])-abs(previous[s]["delta_volume_rel"][k]), s)
                   for s in now]
            table["volume/"+k] = dict(least=min(vol), largest=max(vol))
    return result


def output(q):
    root = q.root
    cycle = json.loads((root/"cycle.json").read_bytes())
    plan = selection(root)
    baseline = json.loads((root/"screen.json").read_bytes())
    indices = check_windows(q)
    print("window-head-edges", indices, flush=True)
    motion = combine(q, baseline, cycle)
    for sid in q.unique.values():
        if sid not in baseline["probes"]:
            baseline["probes"][sid] = validate_probes(q, sid)
    print("clock", len(motion), write(root/"motion.json", motion), flush=True)
    table = csv_data(transpose(q, motion))
    f = root/"steps.csv"
    if not f.exists():
        with f.open("xb") as out:
            out.write(table)
    require(f.read_bytes() == table, "table")
    print("table", len(table), sha(table), flush=True)
    with producer(q.cap.rim) as tc:
        observations = details(q, plan, cycle, motion, tc)
    for name, changes in shape(q, plan, cycle).items():
        observations[name]["shape"] = changes
    print("events", write(root/"events.json", observations), flush=True)
    rows = get_evidence(q)
    print("verified-audit", len(rows), flush=True)
    report = dict(geometry=geometry(q, rows), temporal=temporal_summary(motion),
                  checked_previous_window_head_intervals=indices,
                  decisions=movements(q, motion, baseline["probes"]),
                  stages_max_residual_mm={k: max(r["projection_error_mm"][k] for r in baseline["probes"].values())
                                          for k in HEADS},
                  members={n: sha((root/n).read_bytes()) for n in
                           ("steps.csv", "motion.json", "events.json", "cycle.json", "screen.json", "selection.json")})
    print("summary", write(root/"summary.json", report), flush=True)


if __name__ == "__main__":
    output(inspect_all(restored(location())))
