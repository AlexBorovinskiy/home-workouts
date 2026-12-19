"""Author geometry screens for the bounded experiment, on already saved results."""
import numpy as np

from inputs52 import HEADS, ci, require, sha
from scene52 import world
from geometry_cycle import inspect
from measure import invariants, partition
from planes51 import LEVELS, anatomy, frame, sections
from shapes_cycle import support
from neighbours_cycle import candidates, crossings
from neighbours5 import mesh_info, connected
from containment_cycle import envelops
from review.achilles import measured
from stars_cycle import star


def boundaries(q, sid):
    out = q.states[sid]
    lock = invariants(q.topo, q.poses[sid], out["C"], out["F32"])
    lock["common_cap_parameters"] = partition(q.topo, out["F32"])
    for k in HEADS:
        src = out["C"][k]
        fixed = src.cap | src.fixed_rim | (src.ids[:, 2] < 0)
        for version in ("F64", "F32"):
            obj = out[version][k]
            require(ci.identical(obj.V[fixed], src.V[fixed].astype(obj.V.dtype)), "protected")
            if sid in ("k000", "k308"):
                require(ci.identical(obj.V, src.V.astype(obj.V.dtype)), "standing")
    return lock


def neighbour_topology(q):
    sample = world(q, "k000")
    require(len(sample) == 27, "neighbour-list")
    layout = {}
    for name, obj in sample.items():
        info = mesh_info(obj)
        require(not info["unpaired_edges"] and not info["unbalanced_edges"] and connected(obj),
                "neighbour-topology")
        layout[name] = info["F_sha256"]
    for k in HEADS:
        require(connected(q.source["k000"][k]), "head-components")
    return layout


def external(states, scene, layout, tc):
    """Bound all variants together, then classify all candidates, including boundary touches."""
    out = {}
    require(scene.keys() == layout.keys(), "same-neighbours")
    heads = {k: [row[k] for row in states.values()] for k in HEADS}
    bounds = {}
    for k, head in heads.items():
        v = np.vstack([s.V for s in head])
        bounds[k] = v.min(0), v.max(0)
    for name, other in scene.items():
        require(sha(other.F.tobytes()) == layout[name], "neighbour-order")
        row = out[name] = dict(V_sha256=sha(other.V.tobytes()), heads={})
        c, d = other.V.min(0), other.V.max(0)
        for k in HEADS:
            take = candidates(other, *bounds[k])
            bymode = row["heads"][k] = {}
            for mode, surfaces in states.items():
                obj = surfaces[k]
                rec = crossings(obj, other, take)
                a, b = obj.V.min(0), obj.V.max(0)
                w = []
                if not rec["total"] and not rec["strict"]:
                    if envelops(a, b, c, d):
                        w.append(float(tc.winding(other.V[:1], obj.V, obj.F)[0]))
                    if envelops(c, d, a, b):
                        w.append(float(tc.winding(obj.V[:1], other.V, other.F)[0]))
                require(np.isfinite(w).all(), "containment")
                bymode[mode] = dict(candidates=rec["candidates"], inclusive=rec["total"],
                                    strict=rec["strict"], pairs=rec["pairs"], strict_only=rec["strict_only"],
                                    winding=w)
    return out


def achilles(states):
    result = {}
    for k in ci.BELLIES:
        head = result[k] = {}
        for mode, state in states.items():
            stats, pair, digest = measured(state[k], state[ci.ACH])
            if mode == "C":
                base = pair
            head[mode] = dict(counts=dict(stats), digest=digest,
                              gained=len(pair["positive"]-base["positive"]),
                              lost=len(base["positive"]-pair["positive"]))
    return result


def planes(states):
    data = {}
    chosen = {k: r for k, r in states.items() if k in ("C", "F64", "v51_64")}
    ach = chosen["C"][ci.ACH]
    for label, orient in (("author", frame), ("anatomy", anatomy)):
        stats, cuts = sections(chosen, orient(ach), True)
        records = data[label] = {}
        for h in LEVELS:
            records[str(h)] = {}
            for mode in chosen:
                x = stats[str(h)][mode]
                records[str(h)][mode] = dict(
                    head_delta={k: x["muscles"][k]["delta_rel"] for k in HEADS},
                    union=x["union"], support=support(cuts[h]["C"][1], cuts[h][mode][1]))
    return data


def measure(q, sid, tc, layout):
    states = q.states[sid]
    row = q.data[q.reps[sid]]
    result = dict(input_sha256=q.poses[sid]["input_sha256"], locks=boundaries(q, sid),
                  states={}, stars={}, achilles=achilles(states))
    expanded = {k: np.zeros(len(states["C"][k].V), bool) for k in ci.BELLIES}
    for event, values in row[1]:
        expanded[event["mesh"]] = values[3] > 0
    for mode in ("F64", "F32"):
        result["states"][mode] = inspect(states["C"], states[mode], expanded, tc)
        result["stars"][mode] = {k: star(states[mode][k]) for k in HEADS}
    result["planes"] = planes(states)
    result["other"] = external(states, world(q, sid), layout, tc)
    return result
