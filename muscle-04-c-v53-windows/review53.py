"""Portable arithmetic, clock and optional raster checks on the handoff. No operator calls."""
from io import BytesIO
import argparse
import json

import numpy as np

from read53 import Windows53, HEADS, check, digest


def close(a, b, tol=2.e-10):
    # Numerical reproduction precision for arithmetic in mm, never a geometric acceptance threshold.
    return bool(np.allclose(a, b, rtol=1.e-11, atol=tol))


def validate_screen(w):
    """Find peaks directly on the arrays. Use stored probe choices only for the corner search."""
    screen = json.loads(w.files["screen.json"])["windows"]
    frozen = json.loads(w.files["selection.json"])["tracks"]
    check(frozen == w.run["tracks"] and len(screen) == 10, "selection")
    seen = set()
    edges = 0
    for label, ids in w.grid["uniform"].items():
        i = int(label)
        dt = np.diff([w.poses[s]["time"] for s in ids])
        check(len(dt) == (64 if i in (91, 216) else 32) and dt.min() > 0
              and np.ptp(dt) < 2.e-14, "uniform-steps")
        candidates = []
        for k in HEADS:
            frames = np.stack([w.delta(s, k) for s in ids])
            d = frames[1:]-frames[:-1]
            pred = .5*(np.roll(d, 1, axis=0)+np.roll(d, -1, axis=0))
            pred[0], pred[-1] = d[1], d[-2]
            dev = np.linalg.norm(d-pred, axis=2)
            name = f"{i:03d}_{k}"
            seen.add(name)
            spec = frozen[name]
            pos = ids.index(spec["pair"][0])
            check(spec["pair"] == ids[pos:pos+2] and spec["head"] == k and spec["probe"] is None
                  and close(dev[pos, spec["id"]], dev.max()) and close(dev.max(), spec["criterion_mm"]),
                  "deviation-rank")
            faces = w.surface(ids[0], k, "C")["F"]
            for n, (a, b) in enumerate(zip(ids, ids[1:])):
                row = screen[label][k]["edges"][a+">"+b]
                length = np.linalg.norm(d[n], axis=1)
                check(close(row["F64"]["local"]["step_mm"], length.max()), "uniform-rank")
                edges += 1
                for record in row["decisions"]["reverse"]:
                    vertices = np.union1d(*faces[record[3:5]])
                    v = int(vertices[length[vertices].argmax()])
                    candidates.append((length[v], n, k, v, record[:3]))
        if candidates:
            best, n, k, v, probe = min(candidates, key=lambda r: (-r[0], r[1]))
            name = f"{i:03d}_reverse"
            seen.add(name)
            spec = frozen[name]
            check(spec["pair"] == ids[n:n+2] and (spec["head"], spec["id"], spec["probe"]) == (k, v, probe)
                  and close(spec["criterion_mm"], best), "reverse-rank")
    check(seen == frozen.keys(), "selected-paths")
    return edges, len(seen)


def validate_motion(w, motion):
    count = 0
    for block, tag in (("current", "v53"), ("previous", "v52")):
        for pair, rows in motion[block].items():
            a, b = pair.split(">")
            dt = w.poses[b]["time"]-w.poses[a]["time"]
            check(dt > 0 and sorted(rows) == sorted(HEADS), "pair")
            for k, item in rows.items():
                check(item["pair"] == [a, b] and dt == item["dt_s"], "clock-step")
                x, y = [w.surface(s, k, "F64", tag)["touched"].astype(bool) for s in (a, b)]
                check(int((x & ~y).sum()) == item["left"] and
                      int((~x & y).sum()) == item["entered"], "mask-transition")
                for mode in ("F64", "F32"):
                    for frame in ("world", "local"):
                        values = w.step(a, b, k, mode, tag, frame == "local")
                        peak = item[mode][frame]
                        check(close(values.max(), peak["step_mm"]) and close(values[peak["id"]], values.max())
                              and close(values[x == y].max(), peak["stable_mm"]), "all-ID-peak")
                        count += 1
    return count


def validate_paths(w, motion):
    cases, values = 0, 0
    for group, version in (("old_paths", "v52"), ("new_paths", "v53"), ("extras", "v53")):
        for name, track in motion[group].items():
            steps = w.run["paths"][name] if group == "extras" else w.grid["tracks"][name]["levels"]
            k, j = track["head"], track["id"]
            prev = None
            for record, expected in zip(track["levels"], steps, strict=True):
                for kind, item in record.items():
                    a, b = item["pair"]
                    check(expected[kind] == [a, b] and close(item["dt_us"], 1.e6*(
                        w.poses[b]["time"]-w.poses[a]["time"])), "bracket")
                    for mode in ("F64", "F32"):
                        for axes in ("local", "world"):
                            d = w.step(a, b, k, mode, version, axes == "local")
                            target = item["values"][mode][axes]
                            check(close(d[j], target["delta_mm"]) and close(d.max(), target["peak_mm"]),
                                  "matched")
                            values += 1
                    check(close(np.sum(item["parts"]["vectors_mm"], axis=0),
                                w.delta(b, k, version=version)[j]-w.delta(a, k, version=version)[j]), "balance")
                if prev:
                    xy = [record[z]["pair"] for z in ("pair", "sibling")]
                    left, right = sorted(xy, key=lambda x: w.poses[x[0]]["time"])
                    check([left[0], right[1]] == prev and left[1] == right[0]
                          and abs(record["pair"]["dt_us"]-record["sibling"]["dt_us"]) < 1.e-8,
                          "equal-sibling")
                    if group == "extras":
                        check(expected["triplet"] == [left[0], left[1], right[1]], "split")
                        a, m, b = expected["faces"]
                        changed = None not in (a, m, b) and a != b and m in (a, b)
                        scores = [w.step(x, y, k)[j] for x, y in (left, right)]
                        side = int(a == m) if changed else int(scores[1] > scores[0])
                        check(close(scores, expected["magnitudes"]) and side == expected["index"]
                              and expected["pair"] == (left, right)[side], "direction")
                        cases += 1
                prev = record["pair"]["pair"]
    return values, cases


def validate_interpolation(w, motion, tag):
    """Use actual clock with h5 as outgoing hold anchor and exclude all midpoints on both sides."""
    worst = {}
    count = 0
    for s in w.ids:
        p = w.poses[s]
        if p["kind"] != "interpolated" or s not in w.common or s.startswith("m"):
            continue
        count += 1
        i = p["index"]
        a, mid, b = ("h5" if i == 154 else f"k{i:03d}"), f"m{i:03d}", f"k{i+1:03d}"
        half = [a, mid] if w.poses[mid]["time"] > p["time"] else [mid, b]
        for label, (x, y) in (("keys", [a, b]), ("keys_mid", half)):
            u = (p["time"]-w.poses[x]["time"])/(w.poses[y]["time"]-w.poses[x]["time"])
            for k in HEADS:
                for mode in ("F64", "F32"):
                    left, actual, right = [w.delta(t, k, mode, tag) for t in (x, s, y)]
                    value = np.linalg.norm(actual-left-u*(right-left), axis=1).max()
                    key = label, k, mode
                    worst[key] = max(worst.get(key, 0.), value)
    truth = motion["interpolation"][tag]
    check(count == truth["count"]["nonanchors"] == 288, "common-interior")
    for (label, k, mode), value in worst.items():
        check(close(value, truth["worst"]["nonanchors"][label][k][mode]["mm"]), "interpolation")
    return count


def requests(w, s):
    """Evaluate logged weights, excluding any geometry search and all fitting."""
    evidence = {(k, t["iteration"]): a[0] for k in HEADS for t, a in w.stages(s, k)}
    state = {}
    retained = 0
    for p in w.probes(s):
        k, i = p["mesh"], p["iteration"]
        x = w.surface(s, k, "C")
        ring = x["ids"][:, 1]
        allowed = (ring > 0) & (ring <= x["count"]-2)
        need = np.zeros(len(x["V"]))
        ids, values = p["before_reverse"]
        need[ids] = values
        hits = [r for r in p["reverse"]["inside"] if r[3]]
        for r, weight in zip(hits, p["bary"], strict=True):
            check(r[1] == weight[0], "reverse-face")
            triangle, t, bary = x["F"][int(r[1])], weight[4], weight[1:4]
            for v, b in zip(triangle, bary, strict=True):
                if b > 0 and allowed[v]:
                    need[v] = min(need[v], np.log(1-t*min(1., b/max(1.e-12, max(bary)))))
            retained += 1
        state[k, i] = need
    check(set(evidence) <= set(state), "pass-coverage")
    for key, need in state.items():
        check(close(need, evidence.get(key, 0.), 1.e-15), "logged-weights")
    return retained


def verify_traces(w):
    count, probes = 0, 0
    for tag, times in w.manifest["history"].items():
        for s in times:
            if tag == "v53":
                probes += requests(w, s)
            for k in HEADS:
                raw = w.surface(s, k, "C")
                result = w.surface(s, k, "F64", tag)
                center = raw["C"][raw["ids"][:, 1]]
                prev = np.zeros(len(raw["V"]))
                mask = np.zeros(len(prev), bool)
                for meta, x in w.stages(s, k, tag):
                    mask |= x[1] < prev
                    prev = x[3]
                    count += 1
                reconstructed = center+(raw["V"].astype(float)-center)*np.exp(prev)[:, None]
                check(close(reconstructed, result["V"], 1.e-14)
                      and np.array_equal(mask, result["touched"]), "trace-result")
    return count, probes


def components(x):
    mask = set(zip(*np.nonzero(x), strict=True))
    sizes = []
    while mask:
        stack, n = [mask.pop()], 0
        while stack:
            y, z = stack.pop()
            n += 1
            for a in range(y-1, y+2):
                for b in range(z-1, z+2):
                    if (a, b) in mask:
                        mask.remove((a, b))
                        stack.append((a, b))
        sizes.append(n)
    return len(sizes), max(sizes, default=0)


def distance_mm(point, V, F):
    """Exhaust all closed triangles by projecting to the plane and each of the three edges."""
    x, y, z = V.astype(float)[F].transpose(1, 0, 2)
    u, v, diff = y-x, z-x, point-x
    def dot(a, b):
        return np.sum(a*b, axis=1)
    a, b, c = dot(u, u), dot(u, v), dot(v, v)
    g, h = dot(u, diff), dot(v, diff)
    den = a*c-b*b
    check(np.all(den > 0), "degenerate")
    r, s = (g*c-b*h)/den, (a*h-b*g)/den
    inside = (r >= 0.) & (s >= 0.) & (r+s <= 1.)
    feet = x+r[:, None]*u+s[:, None]*v
    best = np.min(np.linalg.norm(point-feet[inside], axis=1), initial=np.inf)
    for p, q in ((x, y), (y, z), (z, x)):
        e = q-p
        t = np.clip(dot(point-p, e)/dot(e, e), 0., 1.)
        best = min(best, np.linalg.norm(point-(p+t[:, None]*e), axis=1).min())
    return best*1000.


def verify_gates(w, doc):
    """Check measured distances for the forward retention changes from packet fields only."""
    tested = set()
    for obj in doc["forward"].values():
        for item in (obj["target"], *obj["peaks"].values()):
            k = item["head"]
            for gate in item["gates"]:
                observed = gate["observation"]
                i, kind, probe = (observed[field] for field in ("iteration", "kind", "probe"))
                for sid, rec in zip(obj["pair"], gate["endpoints"], strict=True):
                    key = (sid, k, observed["master"], i, kind, probe)
                    if key in tested:
                        continue
                    tested.add(key)
                    raw = w.surface(sid, k, "C")
                    V = raw["V"].astype(float)
                    if i > 1:
                        center = raw["C"][raw["ids"][:, 1]]
                        last = list(w.stages(sid, k))[i-2][1][3]
                        V = center+(V-center)*np.exp(last[:, None])
                    if kind == "facet":
                        f, sub = divmod(probe, 4)
                        corners = raw["F"][f]
                        v = V[corners]
                        point = v.mean(0) if sub == 3 else (v[sub]+v[(sub+1) % 3])/2.
                        check(rec["assigned"] == corners.tolist(), "facet")
                    else:
                        check(kind == "vertex" and rec["assigned"] == [probe], "vertex")
                        point = V[probe]
                    target = w.surface(sid, observed["master"])
                    distance = distance_mm(point, target["V"], target["F"])
                    check(close(distance, rec["all_triangles"]["unsigned_mm"]), "gate-distance")
                    log = [r for r in w.probes(sid) if r["mesh"] == k and r["iteration"] == i
                           and r["master"] == observed["master"]]
                    check(len(log) == 1, "gate-log")
                    match = [v for v in log[0][kind]["inside"] if int(v[0]) == probe]
                    check(len(match) == 1 and int(match[0][1]) == rec["face"]
                          and match[0][2] == rec["logged_mm"] and not bool(match[0][4])
                          and bool(match[0][3]) == rec["retained"] == (rec["logged_mm"] > .001),
                          "gate-classification")
    return len(tested)


def verify_plates(w):
    from PIL import Image
    checked = 0
    bottom = json.loads(w.files["bottom.json"])
    image = w.files["plates/bottom.png"]
    check(digest(image) == bottom["sha256"] and bottom["sid"] == "k154", "bottom-sheet")
    raw, n = np.asarray(Image.open(BytesIO(image))), bottom["size"]
    for view in bottom["views"].values():
        y = view["y"]
        for tag, x in zip(("C", "v52", "v53"), bottom["x"], strict=True):
            check(digest(raw[y:y+n, x:x+n].tobytes()) == view["images"][tag], "bottom-tile")
            checked += 1
    for name, meta in w.views.items():
        n = meta["scale"]
        for field, table in meta["fields"].items():
            data = w.files[f"plates/{name}_{field}.png"]
            check(digest(data) == table["sha256"], "plate")
            img = np.asarray(Image.open(BytesIO(data)), dtype=np.int16)
            for tag, y in zip(("C", "v52", "v53"), table["y"], strict=True):
                tiles = [img[y:y+n, x:x+n] for x in table["x"]]
                for j, role in enumerate(("pair", "sibling")):
                    index = meta["event"] if j == 0 else 1-meta["event"]
                    check(meta[role] == meta["times"][index:index+2], "columns")
                    change = np.abs(tiles[index]-tiles[index+1]).max(2)
                    high = change > 10
                    summary = table["observations"][tag][role]
                    check(np.array_equal(tiles[j+3], np.repeat(np.minimum(255, 16*change)[:, :, None], 3, 2))
                          and int(high.sum()) == summary["rgb_over_10"] and components(high) ==
                          (summary["components8"], summary["largest8"]), "pixels")
                    checked += 1
    return checked


def run(w, images=False):
    print("rows", w.verify(), "common", len(w.common), "complete scenes", len(w.selected))
    data = json.loads(w.files["motion.json"])
    print("uniform head intervals, paths", validate_screen(w))
    print("all-ID extrema", validate_motion(w, data))
    print("matched ID tests, splits", validate_paths(w, data))
    print("interior", [validate_interpolation(w, data, tag) for tag in ("v52", "v53")])
    print("passes, reverse probes", verify_traces(w))
    print("forward endpoints", verify_gates(w, data))
    if images:
        print("raster checks", verify_plates(w))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("packet")
    p.add_argument("sha256")
    p.add_argument("--images", action="store_true")
    args = p.parse_args()
    run(Windows53(args.packet, args.sha256), args.images)
