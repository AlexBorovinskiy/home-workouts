"""Fixed-bottom controls and comparisons on exactly the same poses and topology."""
import numpy as np

from grid53 import HEADS, GM, require
from time53 import MODES
from regions52 import bottom, components, describe
from shape5 import normals, degrees
from shape_effect import compare_shape
from summary_cycle import surfaces
from report52 import seam, neighbours, stars, extrema
from appearance53 import witnesses


def overview(rows):
    locks = rows["k000"]["locks"]
    require(all(v["locks"] == locks for v in rows.values())
            and locks["ach_identical"] and locks["sol_identical"]
            and locks["cap_max_change_mm"] == 0 and locks["full_cap_slots"] == 99
            and locks["fixed_rim_unique"] == 32 and locks["ids"] == 8392, "locks")
    result = dict(n=len(rows), locks=locks, neighbours=neighbours(rows), seam=seam(rows),
                  stars=stars(rows), modes={})
    for mode in MODES:
        out = result["modes"][mode] = surfaces(rows, mode)
        require(len(out["directions"]) == 6, "directions")
        out["angles"] = {}
        for k in HEADS:
            angles = [(v["states"][mode]["shape"][k]["max_angle"]["angle_deg"], s)
                      for s, v in rows.items()]
            out["angles"][k] = dict(bottom=dict([x[::-1] for x in angles])["k154"], max=max(angles))
    return result


def matched(previous, current):
    """Aggregate change on the common records only. Do not compare extrema with disjoint clocks."""
    out = {}
    for mode in MODES:
        acc, new, removed = {}, [], []
        for s in previous:
            old, latest = (r[s]["states"][mode] for r in (previous, current))
            for k in HEADS:
                a, b = [z["shape"][k] for z in (old, latest)]
                for attr, value in (
                    ("angle_deg", b["max_angle"]["angle_deg"]-a["max_angle"]["angle_deg"]),
                    ("delta_volume_rel", latest["delta_volume_rel"][k]-old["delta_volume_rel"][k]),
                    ("motion_mm", b["max_motion_mm"]-a["max_motion_mm"]),
                    ("min_area_ratio", b["map"]["min_area"]["area_ratio"]-a["map"]["min_area"]["area_ratio"]),
                    ("max_area_ratio", b["map"]["max_area"]["area_ratio"]-a["map"]["max_area"]["area_ratio"]),
                    ("sharp_away", (b["newly_sharp"]-b["newly_at_terminal"])-
                        (a["newly_sharp"]-a["newly_at_terminal"]))):
                    acc.setdefault(k+"/"+attr, []).append([value, s])
            for pair_name in old["inter"]:
                def off(z):
                    return {(p[0], p[1]) for p in z["inter"][pair_name]["witnesses"]
                            if not p[6] and p[2] == "segment"}
                left, right = off(old), off(latest)
                if right-left:
                    new.append([s, pair_name, sorted(right-left)])
                if left-right:
                    removed.append([s, pair_name, sorted(left-right)])
            acc.setdefault("max_depth_mm", []).append([latest["max_depth_mm"]-old["max_depth_mm"], s])
        out[mode] = dict(changes={k: extrema(v) for k, v in acc.items()}, gained_off=new, lost_off=removed)
    return out


def planes(previous, current):
    out = {}
    for convention in ("anatomy", "author"):
        acc = {}
        for s in previous:
            old, new = (r[s]["planes"][convention] for r in (previous, current))
            require(set(old) == set(new) and len(new) == 12, "plane-set")
            for height in new:
                a, b = (z[height]["F64"] for z in (old, new))
                diff = {k: b["head_delta"][k]-a["head_delta"][k] for k in HEADS}
                for k in ("area_mm2", "gain_mm2", "loss_mm2"):
                    diff[k] = b["union"][k]-a["union"][k]
                for k in ("PM", "PL"):
                    diff[k] = b["union"]["sectors_mm2"]["gain"][k]-a["union"]["sectors_mm2"]["gain"][k]
                for k in b["support"]:
                    diff[k] = b["support"][k]-a["support"][k]
                for k, value in diff.items():
                    acc.setdefault(k, []).append([value, s, int(height)])
        out[convention] = {k: extrema(values) for k, values in acc.items()}
    return out


def region(q, s, k, membership):
    obj = q.source[s][k]
    nonterminal = ~obj.cap[obj.F].any(1)
    _, base = normals(obj)
    n, area = normals(q.states[s]["F64"][k])
    groups = components(obj.F, nonterminal & (area/base < .5))
    selected = max(groups, key=lambda g: (len(set(g).intersection(membership)), base[g].sum()), default=[])
    desc = describe(obj, selected, area, base)
    desc.pop("ids")
    desc.update(overlap=len(set(selected).intersection(membership)),
                fixed_ratio=area[membership].sum()/base[membership].sum())
    return desc


def across(q, old, s, k, fixed):
    x = q.source[s][k]
    raw = normals(x)[1]
    row = dict(by_mode={})
    for mode in MODES:
        a, b = (model.states[s][mode][k] for model in (old, q))
        normal1, area1 = normals(a)
        normal2, area2 = normals(b)
        change = np.abs((area2-area1)/raw)
        turn = degrees(normal1, normal2)
        row["by_mode"][mode] = dict(peak_ratio_change=change.max(), face=int(change.argmax()),
                                    peak_turn_deg=turn.max(), turn_face=int(turn.argmax()),
                                    fixed_change=(area2[fixed]-area1[fixed]).sum()/raw[fixed].sum())
    return row


def patch_metric(model, t, pair, fixed):
    k, j = t["head"], t["id"]
    obj = model.source[pair[0]][k]
    allowed = ~obj.cap[obj.F].any(1)
    incident = np.flatnonzero((obj.F == j).any(1))
    base = [normals(model.source[s][k])[1] for s in pair]
    area = [normals(model.states[s]["F64"][k])[1] for s in pair]
    ratio = [v/u for u, v in zip(base, area, strict=True)]
    change = np.abs(ratio[1]-ratio[0])
    marked = (change > .02) & allowed  # previous descriptive screen, not a pass condition
    fixed_ratio = [v[fixed].sum()/u[fixed].sum() for u, v in zip(base, area, strict=True)]
    return dict(pair=pair, incident=incident.tolist(), overlap=int(np.isin(incident, fixed).sum()),
                incident_rel=area[1][incident].sum()/area[0][incident].sum()-1.,
                count=int(marked.sum()), in_strip=int(marked[fixed].sum()),
                fixed_step=fixed_ratio[1]-fixed_ratio[0],
                shape={mode: compare_shape(model, t, pair, mode) for mode in MODES})


def regions(q, old, run):
    results = {}
    for k in HEADS:
        a, b = [bottom(data, k) for data in (old, q)]
        fixed = a["F64"]["ids"]
        require(len(fixed) == (78 if k == GM else 54), "historical-strip")
        shared = {s: across(q, old, s, k, fixed) for s in q.grid.common}
        out = results[k] = dict(bottom52=a, bottom53=b, overlap=len(set(fixed) & set(b["F64"]["ids"])),
                                common=shared, temporal={}, events={}, extras={})
        for tag, data in (("v52", old), ("v53", q)):
            out["temporal"][tag] = {s: region(data, s, k, fixed) for s in data.poses}
            for name, t in q.grid.tracks.items():
                if t["head"] == k:
                    item = out["events"].setdefault(name, {})
                    item[tag] = {kind: patch_metric(data, t, pair, fixed)
                                 for kind, pair in t["levels"][-1].items()}
        for name, t in run["tracks"].items():
            if t["head"] != k:
                continue
            last = run["paths"][name][-1]
            out["extras"][name] = {kind: patch_metric(q, t, last[kind], fixed)
                                   for kind in ("pair", "sibling")}
    return results


def assemble(q, old, run, current, previous):
    require(set(previous) == set(q.grid.common) and set(current) == set(q.poses), "geometry-coverage")
    common = {s: current[s] for s in q.grid.common}
    strip = regions(q, old, run)
    return dict(v52=overview(previous), v53_common=overview(common), v53=overview(current),
                matched=matched(previous, common), planes=planes(previous, common),
                regions=strip, witnesses=witnesses(q, old, strip),
                bottom={tag: {mode: row["states"][mode] for mode in MODES}
                        for tag, row in (("v52", previous["k154"]), ("v53", current["k154"]))})
