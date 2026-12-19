"""Clock-matched comparisons, old brackets, all slots and post-selection refinements."""
from collections import Counter
from itertools import pairwise

import numpy as np

from grid53 import WINDOWS, BORDERS, HEADS, ci, key, require
from select53 import edge, sequences, point
from effect53 import parts, index_switches, describe_switch
from events_full import at_id
from motion52 import precision, touch, history
from switches import validate_probes
from forward53 import observe as forward_observations

MODES = ("F64", "F32")
PRIMARY = ("down_GL_peak", "up_GL_peak", "down_GL_outer", "up_GL_outer")
BOTTOM = ("k153", "x153_001", "x153_032", "x153_064", "m153", "x153_192", "x153_224",
          "x153_255", "k154", "h0", "h1", "h2", "h3", "h4", "h5", "x154_001",
          "x154_032", "x154_064", "m154", "x154_192", "x154_224", "x154_255", "k155")


def triplet(level):
    """Chronological order, independent of the side chosen for the event."""
    a, b = level["pair"]
    c, d = level["sibling"]
    require((b == c) != (d == a), "adjacent-control")
    return [a, b, d] if b == c else [c, d, b]


def bounds(i):
    return ["h5" if i == 154 else key(i), f"m{i:03d}", key(i+1)]


def interp(q, subset):
    """Diagnostic errors on fixed instants only. Predicted vectors never become inputs/outputs."""
    count = Counter()
    results = {}
    for s in subset:
        p = q.poses[s]
        if p["kind"] != "interpolated":
            continue
        i, now = p["index"], p["time"]
        a, mid, b = bounds(i)
        groups = ["common"]
        if i in BORDERS:
            groups.append("hold_edges")
        if s != mid:
            groups.append("nonanchors")
        else:
            groups.append("midpoints")
        count.update(groups)
        candidates = {"keys": (a, b)}
        if s != mid:
            candidates["keys_mid"] = (a, mid) if now < q.poses[mid]["time"] else (mid, b)
        for label, (x, y) in candidates.items():
            start, end = q.poses[x]["time"], q.poses[y]["time"]
            require(start < now < end and p["index"] in WINDOWS+BORDERS, "interpolation-clock")
            u = (now-start)/(end-start)
            for k in HEADS:
                for mode in MODES:
                    v0, direct, v1 = [point(q, r, k, mode) for r in (x, s, y)]
                    residual = np.linalg.norm(direct-((1-u)*v0+u*v1), axis=1)
                    j = int(residual.argmax())
                    for group in groups:
                        if group != "nonanchors" and label == "keys_mid":
                            continue
                        dst = results.setdefault(group, {}).setdefault(label, {}).setdefault(k, {})
                        if mode not in dst or residual[j] > dst[mode]["mm"]:
                            dst[mode] = dict(id=j, sid=s, mm=residual[j], anchors=[x, y], alpha=u)
    require(count["midpoints"] == 12 and count["hold_edges"] == 14 and
            count["common"] == count["nonanchors"]+count["midpoints"], "anchor-count")
    return dict(count=count, worst=results)


def add_edge(cache, q, a, b):
    name = a+">"+b
    if name not in cache:
        cache[name] = {k: edge(q, a, b, k) for k in HEADS}
    return cache[name]


def same_pair(q, a, b, t, cache, detailed):
    k, j = t["head"], t["id"]
    row = add_edge(cache, q, a, b)[k]
    values = {mode: at_id(q, a, b, k, j, mode) for mode in MODES}
    term = parts(q, a, b, k, j, verbose=detailed)
    require(abs(values["F64"]["local"]["delta_mm"]-term["total_mm"]) < 1.e-10, "vector-balance")
    item = dict(pair=[a, b], dt_us=1.e6*row["dt_s"], values=values, parts=term,
                same_mask=(row["left"] == row["entered"] == 0),
                same_bit=bool(touch(q, a, k)[j] == touch(q, b, k)[j]),
                rounds=row["decisions"]["rounds"], switches=row["decisions"]["reverse"],
                test_counts=row["decisions"]["tallies"])
    if detailed:
        item["roundoff"] = precision(q, a, b, k, j)
    return item


def compare_path(q, t, cache):
    out = dict(index=t["index"], head=t["head"], id=t["id"], levels=[])
    for n, step in enumerate(t["levels"]):
        terminal = n == len(t["levels"])-1
        level = {label: same_pair(q, *step[label], t, cache, terminal)
                 for label in ("pair", "sibling") if label in step}
        if n:
            u, v, w = triplet(step)
            require([u, w] == t["levels"][n-1]["pair"]
                    and abs(level["pair"]["dt_us"]-level["sibling"]["dt_us"]) < 1.e-8,
                    "matched-control")
        out["levels"].append(level)
    return out


def rank(rows):
    require(rows, "empty-rank")
    result = dict(n=len(rows), rounds_changed=0, mask_changed=0, counts=Counter())
    for r in rows:
        a, b = r["decisions"]["rounds"]
        result["rounds_changed"] += int(a != b)
        result["mask_changed"] += int(bool(r["entered"] or r["left"]))
        for kind, tally in r["decisions"]["tallies"].items():
            for label, number in tally.items():
                result["counts"][kind+"_"+label] += number
    for mode in MODES:
        dst = result[mode] = {}
        for axes in ("local", "world"):
            peak = max(rows, key=lambda r: r[mode][axes]["step_mm"])
            stable = max(rows, key=lambda r: r[mode][axes]["stable_mm"])
            out = dst[axes] = dict(peak[mode][axes], pair=peak["pair"], dt_us=1.e6*peak["dt_s"])
            out.update(overall_stable_mm=stable[mode][axes]["stable_mm"],
                       overall_stable_id=stable[mode][axes]["stable_id"],
                       stable_pair=stable["pair"])
    return result


def adjacency(q, chains, cache):
    results = {}
    for name, ids in chains.items():
        edges = [add_edge(cache, q, a, b) for a, b in pairwise(ids)]
        results[str(name)] = {k: rank([e[k] for e in edges]) for k in HEADS}
    return results


def chord(x, times):
    """Middle-sample deviation on unequal adjacent intervals, without a speed singularity."""
    dt = np.diff(times)
    require(len(dt) >= 2 and dt.min() > 0, "times")
    weight = dt[:-1]/(dt[:-1]+dt[1:])
    return np.linalg.norm((x[1:-1]-x[:-2])-weight[:, None, None]*(x[2:]-x[:-2]), axis=2)


def residuals(q, chains):
    """Post-selection description only. No additional sampling or alternate solver paths."""
    output = {}
    for label, ids in chains.items():
        if len(ids) < 3:
            continue
        stamps = np.array([q.poses[s]["time"] for s in ids])
        group = output[str(label)] = {}
        for k in HEADS:
            by_mode = group[k] = {}
            for mode in MODES:
                values = np.stack([point(q, s, k, mode) for s in ids])
                difference = chord(values, stamps)
                row, idx = [int(x) for x in np.unravel_index(difference.argmax(), difference.shape)]
                focus = values[row:row+3, idx]
                by_mode[mode] = dict(id=idx, mm=difference[row, idx], triplet=ids[row:row+3],
                                     dt_us=(1.e6*np.diff(stamps[row:row+3])).tolist(),
                                     steps_mm=np.linalg.norm(np.diff(focus, axis=0), axis=1).tolist())
    return output


def all_switches(chains, cache):
    return {(i, k): index_switches([cache[a+">"+b][k] for a, b in pairwise(ids)])
            for i, ids in chains.items() for k in HEADS}


def migration(q, old, ref, all_new, cache, previous, tc):
    """Look at every adjacent retained-probe switch, including switches between former brackets."""
    baseline, current = all_switches(ref, previous), all_switches(all_new, cache)
    events, shifts = {}, {}
    for tag, t in q.grid.tracks.items():
        k, j, i = t["head"], t["id"], t["index"]
        pair = t["levels"][-1]["pair"]
        known = previous[">".join(pair)][k]["decisions"]["reverse"]
        items = events[tag] = []
        for change in known:
            cases = []
            for pair2, next_change in current[i, k].get(tuple(change[:3]), []):
                detail = describe_switch(q, pair2, k, j, next_change, tc)
                detail.update(motion=same_pair(q, *pair2, t, cache, True),
                              same_faces=next_change[3:5] == change[3:5])
                cases.append(detail)
            items.append(dict(prior=describe_switch(old, pair, k, j, change, tc),
                              at_prior=cache[">".join(pair)][k]["decisions"]["reverse"], current=cases))
    # All switches in the new series, including previously absent probe identities.
    for (i, k), row in current.items():
        items = shifts.setdefault(str(i), {}).setdefault(k, [])
        for spec, changes in row.items():
            for pair, change in changes:
                j = cache[">".join(pair)][k]["F64"]["local"]["id"]
                observed = describe_switch(q, pair, k, j, change, tc, False)
                observed.update(seen_before=spec in baseline[i, k],
                                dt_us=1.e6*(q.poses[pair[1]]["time"]-q.poses[pair[0]]["time"]))
                items.append(observed)
    return dict(by_old_event=events, all_current=shifts)


def comparison(q, old):
    cases = {}
    for k in HEADS:
        rows = cases[k] = {}
        for s in q.grid.common:
            diff = np.linalg.norm(q.local[s][k]-old.local[s][k], axis=1)
            j = int(diff.argmax())
            rows[s] = dict(delta_mm=diff[j], id=j,
                           changed=int(np.count_nonzero(touch(q, s, k) != touch(old, s, k))),
                           rounds=[len(history(m, s, k)) for m in (old, q)],
                           same_bytes=ci.identical(old.states[s]["F64"][k].V, q.states[s]["F64"][k].V))
    return cases


def projection_path(model, track, identity, cache, tc):
    """Track a particular retained assignment through actual levels, including missing switches."""
    k, j = track["head"], track["id"]
    observations = []
    for level, node in enumerate(track["levels"]):
        item = {}
        for role in ("pair", "sibling"):
            if role not in node:
                continue
            pair = node[role]
            record = cache[">".join(pair)][k]
            matches = [x for x in record["decisions"]["reverse"] if tuple(x[:3]) == tuple(identity)]
            require(len(matches) <= 1, "one-probe")
            if not matches:
                continue
            r = describe_switch(model, pair, k, j, matches[0], tc, geometry=False)
            data = r["endpoints"]
            item[role] = dict(pair=pair, dt_us=1.e6*record["dt_s"], faces=r["faces"], shared=r["shared"],
                              probe_step_mm=r["probe_step_mm"], projection_step_mm=r["nearest_step_mm"],
                              relative_projection_mm=r["relative_step_mm"], target_mm=r["target_mm"],
                              peak_mm=r["peak_mm"], peak_id=r["peak_id"],
                              maximum_corner_mm=max(r["corner_steps_mm"]),
                              distances_mm=[t["alternatives_mm"] for t in data],
                              bary=[t["bary"] for t in data])
        observations.append(item)
    return dict(probe=identity, levels=observations)


def projection_histories(q, old, run, cache, previous, tc):
    """Geometry of closest-point changes on existing brackets only, separate from output changes."""
    result = {}
    for name, t in q.grid.tracks.items():
        pair = t["levels"][-1]["pair"]
        hits = previous[">".join(pair)][t["head"]]["decisions"]["reverse"]
        if hits:
            result[name] = {ver: [projection_path(model, t, h[:3], edges, tc) for h in hits]
                            for ver, model, edges in (("v52", old, previous), ("v53", q, cache))}
    for name, spec in run["tracks"].items():
        if spec["probe"] is not None:
            track = dict(spec, levels=run["paths"][name])
            result[name] = dict(v53=[projection_path(q, track, spec["probe"], cache, tc)])
    return result


def assemble(q, old, run, tc):
    cache, previous = {}, {}
    common = {i: [s for s in sequences(q, i) if s in old.poses] for i in WINDOWS}
    all_new = {i: sequences(q, i) for i in WINDOWS}
    controls = dict(hold=BOTTOM, closure=["k000", "k308"])
    for ids in [*common.values(), BOTTOM]:
        require(all(s in old.poses for s in ids), "prior-sample")
    require(set(q.poses) == set(s for chain in [*all_new.values(), *controls.values()] for s in chain),
            "unscanned-pose")
    old_stats = adjacency(old, {**common, **controls}, previous)
    new_matched = adjacency(q, {**common, **controls}, cache)
    final_stats = adjacency(q, {**all_new, **controls}, cache)
    old_paths, new_paths, extras = {}, {}, {}
    for name, track in q.grid.tracks.items():
        old_paths[name] = compare_path(old, track, previous)
        new_paths[name] = compare_path(q, track, cache)
    for name, track in run["tracks"].items():
        extras[name] = compare_path(q, dict(track, levels=run["paths"][name]), cache)
    changes = migration(q, old, common, all_new, cache, previous, tc)
    flags = Counter()
    for s in q.jobs:
        flags.update(validate_probes(q, s)["tallies"])
    return dict(common=common, series=all_new, previous=previous, current=cache,
                prior_stats=old_stats, matched_stats=new_matched, final_stats=final_stats,
                projection_histories=projection_histories(q, old, run, cache, previous, tc),
                forward=forward_observations(q, old, common, run, tc),
                adjacent_chords=dict(v52=residuals(old, common), v53_common=residuals(q, common),
                                     v53=residuals(q, all_new)),
                old_paths=old_paths, new_paths=new_paths, extras=extras, migration=changes, tallies=flags,
                by_pose=comparison(q, old),
                interpolation=dict(v52=interp(old, q.grid.common), v53=interp(q, q.grid.common),
                                   v53_all=interp(q, q.ordered())))
