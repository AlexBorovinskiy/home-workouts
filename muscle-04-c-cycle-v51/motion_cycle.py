"""Temporal diagnostics for corresponding IDs. No time interpolation of corrected vertices."""
import numpy as np

from cycle_io import HEADS, SOL, GM, GL, ci, require
from timeline import HALVES, MATCH, PRESET, key


def steps(a, b, head, va, vb, xa, xb, ma, mb):
    """The correction increment is measured on a common vertex, never between maxima."""
    dt = b["time"]-a["time"]
    require(dt > 0, "positive-time")
    raw_move = (vb.astype(float)-va)*1000
    move = (xb.astype(float)-xa)*1000
    corr = (xb.astype(float)-vb)*1000 - (xa.astype(float)-va)*1000
    before, after, jump = (np.linalg.norm(x, axis=1) for x in (raw_move, move, corr))
    i, j = int(jump.argmax()), int(after.argmax())
    return dict(left=a["id"], right=b["id"], head=head, dt_s=dt,
                peak_raw_mm=float(before.max()), peak_final_mm=float(after[j]),
                peak_final_id=j, raw_at_peak_final_mm=float(before[j]),
                peak_change_mm=float(jump[i]), peak_change_id=i,
                raw_at_change_mm=float(before[i]), final_at_change_mm=float(after[i]),
                peak_excess_mm=float((after-before).max()),
                change_per_s=float(jump[i]/dt), raw_per_s=float(before[i]/dt),
                final_per_s=float(after[i]/dt), p99_change_mm=float(np.percentile(jump, 99)),
                entered=int((mb & ~ma).sum()), left_mask=int((ma & ~mb).sum()))


def all_steps(batch, records, precision, keys=False):
    poses = sorted(batch.manifest["poses"], key=lambda p: p["time"])
    if keys:
        poses = [p for p in poses if p["kind"] == "key"]
        require([p["id"] for p in poses] == [key(i) for i in range(309)], "all-keys")
    result = []
    for a, b in zip(poses, poses[1:]):
        s, t = a["id"], b["id"]
        for k in HEADS:
            source, target = batch.surfaces[s][k], batch.surfaces[t][k]
            fa, fb = records[s][k], records[t][k]
            xa = fa.V64 if precision == "F64" else fa.surface.V
            xb = fb.V64 if precision == "F64" else fb.surface.V
            r = steps(a, b, k, source.V, target.V, xa, xb, fa.contact, fb.contact)
            r["phase"] = "up" if b["time"] > 2.5 else "down" if a["time"] < 2. else "hold"
            r["label"] = source.ids[r["peak_change_id"], 1:].tolist()
            result.append(r)
    return result


def peak_step(steps_, phase, k):
    return max((r for r in steps_ if r["phase"] == phase and r["head"] == k),
               key=lambda r: r["peak_change_mm"])


def step_report(batch, records):
    return {prec: {name: all_steps(batch, records, prec, name == "keys")
                   for name in ("keys", "samples")} for prec in ("F64", "F32")}


def matches(batch, records):
    poses = {p["id"]: p for p in batch.manifest["poses"]}

    def check(a, b):
        raw = all(ci.identical(getattr(batch.surfaces[a][k], f), getattr(batch.surfaces[b][k], f))
                  for k in ci.NAMES for f in (*ci.STATIC, *ci.DYNAMIC))
        outputs = all(ci.identical(records[a][k].V64, records[b][k].V64)
                      and ci.identical(records[a][k].surface.V, records[b][k].surface.V)
                      and ci.identical(records[a][k].contact, records[b][k].contact) for k in HEADS)
        return dict(raw=raw, output=outputs,
                    matrices=poses[a]["body_to_world"] == poses[b]["body_to_world"],
                    profile=poses[a]["profile"] == poses[b]["profile"],
                    max_raw_mm=max(float(np.linalg.norm(batch.surfaces[a][k].V.astype(float)
                                                        -batch.surfaces[b][k].V, axis=1).max()*1000)
                                   for k in ci.NAMES),
                    max_final_mm=max(float(np.linalg.norm(records[a][k].V64-records[b][k].V64,
                                                          axis=1).max()*1000) for k in HEADS))

    hold = {p["id"]: check("k154", p["id"]) for p in poses.values() if p["kind"] == "hold"}
    symmetric = [check(key(i), key(308-i)) for i in range(154)]
    return dict(closure=check("k000", "k308"), hold=hold, mirror_keys=symmetric)


def select(poses, temporal, audit):
    """Fixed preregistered poses and extremal observations in each precision."""
    selected = {sid: ["preset"] for sid in PRESET}

    def add(sid, why):
        selected.setdefault(sid, []).append(why)

    ordered = [p["id"] for p in sorted(poses, key=lambda p: p["time"])]
    for prec in ("F64", "F32"):
        for kind in ("keys", "samples"):
            for phase, _ in HALVES:
                for k in HEADS:
                    peak = peak_step(temporal[prec][kind], phase, k)
                    for side in ("left", "right"):
                        add(peak[side], "/".join((prec, kind, phase, k, side)))
        states = {sid: audit[sid]["states"][prec] for sid in ordered}
        for k in HEADS:
            shapes = {sid: state["shape"][k] for sid, state in states.items()}
            add(max(shapes, key=lambda s: shapes[s]["radial_mm"][1]), prec+"/"+k+"/outward")
            add(min(shapes, key=lambda s: shapes[s]["map"]["minimum"]["small"]), prec+"/"+k+"/small")
            add(max(shapes, key=lambda s: shapes[s]["map"]["maximum"]["large"]), prec+"/"+k+"/large")
            add(min(shapes, key=lambda s: shapes[s]["map"]["min_area"]["area_ratio"]), prec+"/"+k+"/min_area")
            add(max(shapes, key=lambda s: shapes[s]["map"]["max_area"]["area_ratio"]), prec+"/"+k+"/max_area")
            for case, test in (("self", lambda s: states[s]["self"][k]["count"] > 0),
                               ("turn", lambda s: bool(shapes[s]["turned"]))):
                first = next((s for s in ordered if test(s)), None)
                if first:
                    add(first, prec+"/"+k+"/"+case)
        for attr in ("max_depth_mm", "nonterminal"):
            add(max(states, key=lambda s: states[s][attr]), prec+"/"+attr)
    return {sid: selected[sid] for sid in ordered if sid in selected}


def boundaries(poses, temporal, audit):
    """Exact adjacent brackets where correction turns on/off, plus the two ends of hold."""
    result = {}
    for precision, data in temporal.items():
        cases = result[precision] = dict(changes=[], hold_edges=[], peak_final={}, peak_excess={})
        for record in data["samples"]:
            left, right, k = (record[name] for name in ("left", "right", "head"))
            before, after = audit[left]["touched"][k], audit[right]["touched"][k]
            if bool(before) != bool(after):
                cases["changes"].append(dict(step=record, left_count=before, right_count=after,
                                            t0=poses[left]["time"], t1=poses[right]["time"]))
            if right == "k154" or left == "h5":
                cases["hold_edges"].append(record)
        for kind, steps_ in data.items():
            for attribute in ("peak_final", "peak_excess"):
                cases[attribute][kind] = {k: max((r for r in steps_ if r["head"] == k),
                                                 key=lambda s: s[attribute+"_mm"]) for k in HEADS}
        require(len(cases["hold_edges"]) == 4, "both-hold-edges")
    return result
