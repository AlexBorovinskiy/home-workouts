"""Recompute all reported per-ID peaks and the bracket/sibling choices without a solver."""
import argparse
from collections import Counter
import json
from itertools import pairwise

import numpy as np

from read_full import FullCycle, HEADS, check
from review_windows import verify_motion


def signal(w, s, track):
    k, j = track["head"], track["id"]
    src, out = (w.surface(s, k, mode) for mode in ("C", "F64"))
    r = np.reshape(w.poses[s]["body_to_world"]["tibia"], (4, 4), order="F")[:3, :3]
    if track["signal"] == "local":
        return (((out["V"].astype(float)-src["V"])*1000) @ r)[j]

    def smooth(obj):
        v = obj["V"].astype(float)*1000
        a, b, c = v[obj["F"]].transpose(1, 0, 2)
        area = np.cross(b-a, c-a)
        normals = np.zeros_like(v)
        for ids in obj["F"].T:
            np.add.at(normals, ids, area)
        return normals/np.linalg.norm(normals, axis=1)[:, None]
    return ((smooth(out)-smooth(src)) @ r)[j]


def recorded(w, s, track):
    if track.get("probe") is None:
        return None
    n, other, i = track["probe"]
    for row in w.probes(s):
        if (row["mesh"], row["master"], row["iteration"]) != (track["head"], other, n):
            continue
        values = row["reverse"]["inside"]
        matched = values[(values[:, 0] == i) & (values[:, 3] == 1)]
        return int(matched[0, 1]) if len(matched) else None
    return None


def tracks(w):
    choices = Counter()
    evidence = json.loads(w.files["events.json"])
    for name, track in w.events.items():
        i = track["index"]
        check(i not in (91, 100, 207, 216), "old-window-split")
        path = w.cycle["paths"][name]
        check(len(path) == 1+w.selection["splits"] and path[0]["pair"] == track["pair"], "track-start")
        for level, (old, item) in enumerate(pairwise(path), 1):
            left, middle, right = times = item["triplet"]
            check([left, right] == old["pair"], "bracket")
            t1, t2, t3 = [w.poses[s]["time"] for s in times]
            check(t1 < t2 < t3 and abs(t1/2+t3/2-t2) <= 8*np.spacing(t3), "bisection-time")
            faces = [recorded(w, s, track) for s in times]
            check(faces == item["faces"], "probe-log")
            x, y, z = faces
            a, b, c = [signal(w, s, track) for s in times]
            if None not in faces and x != z and y in (x, z):
                choice = int(y == x)
                why = "reverse"
            else:
                choice = int(np.linalg.norm(c-b) > np.linalg.norm(b-a))
                why = "fixed-id"
            check(item["reason"] == why and choice == item["index"] and
                  item["pair"] == times[choice:choice+2] and
                  item["sibling"] == times[1-choice:3-choice], "midpoint-choice")
            choices[why] += 1
            for role in ("pair", "sibling"):
                rec = evidence[name]["progression"][level][role]
                check(rec["pair"] == item[role], "bracket-label")
                for v in ("F64", "F32"):
                    for mode in ("local", "world"):
                        obs = rec["metrics"][v][mode]
                        calc = w.step(*item[role], track["head"], v, mode == "local")
                        check(obs["peak_mm"] == calc.max() and obs["peak_id"] == calc.argmax()
                              and obs["delta_mm"] == calc[track["id"]], "track-step")
    return dict(choices)


def all_edges(w):
    motion = json.loads(w.files["motion.json"])
    w.report["motion"] = motion
    checks = verify_motion(w)
    used = Counter(label for r in motion.values() for label in r["labels"])
    for label, times in (("keys", w.keys), ("baseline", w.grid["baseline"]),
                         ("old", w.grid["original"]), ("final", w.ids)):
        check(used[label] == len(times)-1 and all(label in motion[a+">"+b]["labels"]
              for a, b in pairwise(times)), "intervals")
    for i in range(308):
        a = "h5" if i == 154 else f"k{i:03d}"
        for left, right in pairwise((a, f"m{i:03d}", f"k{i+1:03d}")):
            check("halves" in motion[left+">"+right]["labels"], "missing-half")
    check(used["halves"] == 616 and used["hold"] == 6, "midpoints")
    del w.report["motion"]
    return checks


def verify_logged_weights(ids, values):
    """Evaluate only the algebraic consistency of recorded fields, without any surface query."""
    def blur(grid):
        angular = sum(np.roll(grid, j, axis=1) for j in (-2, -1, 0, 1, 2))/5
        a = np.pad(angular, ((2, 2), (0, 0)), mode="edge")
        return sum(a[j:j+len(angular)] for j in range(5))/5
    c = np.clip(-values[1, 1:-1]/.05, 0, 1).reshape(-1, 32)
    expected = np.zeros(len(ids))
    expected[1:-1] = ((1-c)*(1-np.clip(2*blur(blur(c)), 0, 1))).ravel()
    global_mask = (ids[:, 1] >= 1) & (ids[:, 1] <= 72)
    volume = (1-np.clip(-values[2]/.05, 0, 1))*global_mask
    check(np.array_equal(expected, values[4]) and np.array_equal(volume, values[5]), "recorded-weights")


def reconstruct(w):
    maximum, count, stages = 0., 0, 0
    for s in set(w.run["representatives"].values()):
        for k in HEADS:
            src, out = [w.surface(s, k, t) for t in ("C", "F64")]
            v, ids = src["V"].astype(float), src["ids"]
            center = np.zeros_like(v)
            center[1:-1] = src["C"][ids[1:-1, 1]]
            log = np.zeros(len(v))
            for meta, values in w.stages(s, k):
                verify_logged_weights(ids, values)
                stages += 1
                log = values[3]
            predicted = center+(v-center)*np.exp(log)[:, None]
            difference = np.abs(predicted-out["V"])
            check(np.isfinite(difference).all(), "stage-values")
            maximum = max(maximum, float(difference.max()*1000))
            count += len(v)
    return dict(vertices=count, verified_passes=stages, max_component_error_mm=maximum)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("archive")
    parser.add_argument("sha256")
    args = parser.parse_args()
    w = FullCycle(args.archive, args.sha256)
    print("rows", w.verify(), flush=True)
    print("peak checks", all_edges(w), flush=True)
    print("adaptive decisions", tracks(w), flush=True)
    print("log-field reconstruction", reconstruct(w), flush=True)
