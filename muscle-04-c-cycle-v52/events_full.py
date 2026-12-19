"""Describe the locked tracks and signed local stage contributions from saved rows only."""
from dataclasses import replace
import numpy as np

from base52 import HEADS, SOL, m, require
from motion52 import body, changes, frame, history, stage_record
from attribution52 import projection
from switches import affected, observations
from separation import signed, patch


def stencil(source, pivot, fields, previous):
    """Read the 5 by 5 contribution at the actual slot. Keep repeated boundary rows with multiplicity."""
    ring, slot = map(int, source.ids[pivot, 1:])
    if slot < 0 or not m.contact_mask(source)[pivot]:
        return None
    slots = np.arange(1, len(source.ids)-1).reshape(-1, 32)
    require(slots[ring-1, slot] == pivot, "stencil-id")
    rr = np.clip(np.arange(ring-3, ring+2), 0, len(slots)-1)
    cc = (slot-np.arange(-2, 3)) % 32
    ij = slots[rr[:, None], cc]
    values = fields[0][ij]
    blur = 1.5*(sum(sum(values.T)/5)/5)
    direct = fields[0][pivot]
    selected = min(direct, blur)
    require(previous+selected == fields[1][pivot], "observable-spread")
    return dict(ids=ij.ravel().tolist(), need=values.ravel().tolist(),
                direct=float(direct), blurred=float(blur), selected=float(selected),
                winner="tie" if direct == blur else ("direct" if direct < blur else "blur"))


def contribution(q, s, k, idx, old=False):
    source = q.source[s][k]
    ring = int(source.ids[idx, 1])
    d = source.V[idx].astype(float)-source.C[ring]
    state = stage_record(q, s, k, [idx], old)
    radial = np.linalg.norm(d)
    require(radial > 0 or not np.any(state["signed"]), "nonzero-motion-at-center")
    u = (d/(radial if radial else 1.)) @ frame(q.poses[s])[0]
    state["vectors"] = (np.asarray(state["signed"][0])[:, None]*u).tolist()
    if not old:
        previous = 0.
        for row, (meta, f) in zip(state["passes"], history(q, s, k), strict=True):
            row["stencil"] = stencil(source, idx, f, previous)
            row["area_multiplier_log"] = float(dict(meta["rings"]).get(ring, 0.))
            row["W"] = float(f[4, idx])
            row["wg"] = float(f[5, idx])
            previous = f[3, idx]
    return state


def stages_at(q, a, b, head, idx, old=False):
    x, y = (contribution(q, s, head, idx, old) for s in (a, b))
    vectors = np.subtract(y["vectors"], x["vectors"])
    stencils = []
    for l, r in zip(x["passes"], y["passes"]):
        u, v = l.get("stencil"), r.get("stencil")
        if u is None or v is None:
            continue
        require(u["ids"] == v["ids"], "common-stencil")
        delta = np.subtract(v["need"], u["need"])
        i = int(np.argmax(np.abs(delta)))
        # Symmetric algebraic split of the two recorded products. No alternative operator runs.
        alpha, beta, wl, wr = l["area_multiplier_log"], r["area_multiplier_log"], l["W"], r["W"]
        stencils.append(dict(iteration=l["iteration"], largest_id=u["ids"][i],
                             area_log_from_weight=(alpha+beta)/2*(wr-wl),
                             area_log_from_multiplier=(wl+wr)/2*(beta-alpha),
                             largest_request_delta=float(delta[i]),
                             selected_delta=v["selected"]-u["selected"], blurred_delta=v["blurred"]-u["blurred"],
                             direct_delta=v["direct"]-u["direct"], winner=[u["winner"], v["winner"]]))
    return dict(left=x, right=y, stencils=stencils, vector_steps_mm=np.linalg.norm(vectors, axis=1).tolist(),
                signed_steps_mm=np.subtract(y["signed"], x["signed"])[0].tolist(),
                total_mm=float(np.linalg.norm(vectors.sum(0))))


def at_id(q, a, b, head, idx, version):
    p, r = q.poses[a], q.poses[b]
    x, y = [q.states[s][version][head].V for s in (a, b)]
    u, v = [q.source[s][head].V for s in (a, b)]
    out = {}
    for name in ("local", "world"):
        d, raw, corrected = changes(p, r, x, y, u, v, local=name == "local")
        out[name] = dict(delta_mm=float(d[idx]), raw_mm=float(raw[idx]), final_mm=float(corrected[idx]),
                         peak_mm=float(d.max()), peak_id=int(d.argmax()), l2_mm=float(np.linalg.norm(d)))
    return out


def step(q, pair, track, motion):
    head, idx = track["head"], track["id"]
    a, b = pair
    r = motion[a+">"+b]
    metrics = {mode: at_id(q, a, b, head, idx, mode) for mode in r["by_version"]}
    x = r["by_version"]["F64"][head]
    mask_same = x["entered"] == 0 and x["left"] == 0
    bit_same = q.data[q.reps[a]][0][head]["touched"][idx] == q.data[q.reps[b]][0][head]["touched"][idx]
    return dict(pair=pair, dt_s=r["dt_s"], metrics=metrics, mask_same=mask_same, target_same=bool(bit_same),
                rounds=r["decisions"][head]["rounds"], stages=stages_at(q, a, b, head, idx))


def pre_state(q, sid, head, it):
    """Actual input of one logged pass. No contact search, fit or time interpolation."""
    source = q.source[sid][head]
    if it == 1:
        return replace(source, V=source.V.astype(float))
    rec = history(q, sid, head)
    require(len(rec) >= it-1, "unrecorded-stage")
    return replace(source, V=m.coords(source, rec[it-2][1][3]))


def request(q, sid, head, pivot, it, master, probe, fid, observed_d, faces, tc):
    """Compare one logged request with true nearest distances before and after the entire correction."""
    x = pre_state(q, sid, head, it)
    point = q.states[sid]["F64"][master].V[probe].astype(float)
    corners = x.F[fid]
    cf = x.C[x.ids[corners, 1]].mean(0)
    target = projection(point, x.V[corners])
    d = float(np.linalg.norm(point-target))
    radial = np.linalg.norm(target-cf)
    fraction = min(.999, (d+1e-9)/max(radial, 1e-9))
    log = float(np.log(1-fraction))
    need = history(q, sid, head)[it-1][1][0]
    item = dict(face=fid, corners=corners.tolist(), observed_mm=observed_d, radial_mm=float(1000*radial),
                projected_error_mm=d*1000-observed_d, log_request=log,
                corner_needs=need[corners].tolist(), pivot_on_face=bool(pivot in corners),
                need_at_pivot=float(need[pivot]), pre=signed(tc, point, x), by_mode={})
    item["alternate_triangle_distances_mm"] = [
        float(1000*np.linalg.norm(point-projection(point, x.V[x.F[j]]))) for j in faces]
    item["local_points_mm"] = (1000*body(q.poses[sid], np.stack([point, target]))).tolist()
    for mode in ("C", "F64", "F32"):
        y, z = (q.states[sid][mode][h] for h in (head, master))
        item["by_mode"][mode] = dict(master_probe=signed(tc, z.V[probe], y), pivot=signed(tc, y.V[pivot], z),
                                     patch=patch(y, faces, z))
    return item


def surface(q, a, b, head, pivot, tc):
    """Also observe the entire incident fan, even for events distant from a logged assignment."""
    src = q.source[a][head]
    faces = np.flatnonzero((src.F == pivot).any(1)).tolist()
    output = dict(faces=faces, by_time={})
    for s in (a, b):
        row = output["by_time"][s] = {}
        for mode in ("C", "F64", "F32"):
            state = q.states[s][mode]
            u = state[head]
            data = {}
            for name in (SOL, *HEADS):
                if name != head:
                    data[name] = dict(pivot=signed(tc, u.V[pivot], state[name]),
                                      fan=patch(u, faces, state[name]))
            row[mode] = data
    return output


def local_probes(q, pair, head, pivot):
    """Identify retained-probe changes on the ID and its 5x5 stencil, including asymmetric passes."""
    a, b = pair
    obj = q.source[a][head]
    ring, slot = obj.ids[pivot, 1:]
    r, j = obj.ids[:, 1:].T
    near = (j >= 0) & (abs(r-ring) <= 2) & (np.minimum((j-slot) % 32, (slot-j) % 32) <= 2)
    near[pivot] = True
    x, y = (observations(q, s, head) for s in (a, b))
    data = []
    for key in sorted(set(x) | set(y)):
        it, master, kind = key
        def subset(raw):
            result = {}
            for probe, f, d, kept, excluded in raw.get(key, ()):
                i, fid = int(probe), int(f)
                if kind == "vertex":
                    ids = np.array([i])
                else:
                    ids = obj.F[fid if kind == "reverse" else i//4]
                if near[ids].any():
                    result[i] = dict(face=fid, depth_mm=float(d), retained=bool(kept),
                                     excluded=bool(excluded), pivot=bool(pivot in ids))
            return result
        left, right = subset(x), subset(y)
        for i in sorted(set(left) | set(right)):
            p, t = left.get(i), right.get(i)
            if p and t and all(p[z] == t[z] for z in ("face", "retained", "excluded")):
                continue
            if not ((p and p["retained"]) or (t and t["retained"])):
                continue
            data.append(dict(iteration=it, master=master, kind=kind, probe=i, left=p, right=t,
                             pass_present=[key in x, key in y]))
    return data


def switches(q, pair, track, motion, tc):
    a, b = pair
    head, idx = track["head"], track["id"]
    steps = motion[a+">"+b]["decisions"][head]
    faces = q.source[a][head].F
    seen = []
    for rec in steps["reverse"]:
        it, master, probe, left, right, dx, dy = rec
        both = sorted(set(faces[left].tolist()) & set(faces[right].tolist()))
        rows = [request(q, s, head, idx, it, master, probe, f, d, [left, right], tc)
                for s, f, d in ((a, left, dx), (b, right, dy))]
        dp, dq = np.linalg.norm(np.subtract(rows[1]["local_points_mm"], rows[0]["local_points_mm"]), axis=1)
        seen.append(dict(master=master, probe=probe, iteration=it, shared=both,
                         direct=bool(affected(faces, [rec])[0, idx]), endpoints=rows,
                         local_master_step_mm=float(dp), local_selected_step_mm=float(dq)))
    return dict(switched=seen, fan=surface(q, a, b, head, idx, tc),
                local_probes=local_probes(q, pair, head, idx))


def details(q, plan, cycle, motion, tc):
    output = {}
    for name, spec in plan["tracks"].items():
        path = cycle["paths"][name]
        report = output[name] = dict(spec=spec, progression=[])
        for r in path:
            entry = {tag: step(q, r[tag], spec, motion) for tag in ("pair", "sibling") if tag in r}
            report["progression"].append(entry)
        report["last"] = switches(q, path[-1]["pair"], spec, motion, tc)
        print(name, path[-1]["pair"], report["progression"][-1]["pair"]["metrics"]["F64"]["local"],
              flush=True)
    return output
