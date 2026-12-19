"""Recheck all archived per-ID changes from the two endpoint arrays. Requires NumPy only."""
import argparse
import json
from itertools import pairwise

import numpy as np

from read_windows import HEADS, TARGETS, Windows, check


def verify_motion(w):
    checks = 0
    for record in w.report["motion"].values():
        a, b = record["pair"]
        check(w.poses[b]["time"]-w.poses[a]["time"] == record["dt_s"] > 0, "dt")
        prior = all(s in w.grid["original"] for s in (a, b))
        modes = {"F64", "F32"} | ({"v51_64", "v51_32"} if prior else set())
        check(set(record["by_version"]) == modes, "precision-coverage")
        for mode in modes:
            for k in HEADS:
                current = record["by_version"][mode][k]
                x, y = [w.surface(s, k, mode)["touched"] for s in (a, b)]
                check(current["entered"] == int((~x & y).sum())
                      and current["left"] == int((x & ~y).sum()), "touched")
                for label in ("local", "world"):
                    delta = w.step(a, b, k, mode, label == "local")
                    obs = current[label]
                    stable = np.where(x == y, delta, -1)
                    check(int(delta.argmax()) == obs["id"] and float(delta.max()) == obs["peak"]
                          and float(delta[TARGETS[k][0]]) == obs["target"]
                          and int(stable.argmax()) == obs["stable_id"]
                          and float(stable.max()) == obs["stable_peak"], "motion")
                    checks += 1
    return checks


def verify_schedule(w):
    by_tick = w.grid["by_tick"]
    for label, path in w.grid["paths"].items():
        check(len(path) == 7, "depth")
        choices = w.grid["tracks"][path[0]["track"]]
        for i, entry in enumerate(path):
            k = entry["head"]
            key, start, stop = entry["ticks"]
            times = by_tick[str(key)]
            pair = [times[str(start)], times[str(stop)]]
            pick = max(choices, key=lambda edge: w.step(*edge, k).max())
            check(pair == entry["pair"] == pick and i == entry["level"], "choice")
            if i:
                check([e for e in choices if e != pick] == [entry["sibling"]], "control")
            if i < 6:
                pivot = times[str((start+stop)//2)]
                check(pivot == entry["split"], "bisection")
                choices = [[pair[0], pivot], [pivot, pair[1]]]
    for i, times in by_tick.items():
        ids = [times[str(t)] for t in sorted(map(int, times))]
        for a, b in pairwise(ids):
            check(a+">"+b in w.report["motion"], "adjacent")
    return len(w.grid["paths"])


def verify_observations(w):
    count = 0
    recorded = json.loads(w.files["probes.json"])
    expected = set()
    for case in w.events.values():
        for kind in ("event", "control"):
            expected.update(case["levels"][-1][kind])
    for path in w.grid["paths"].values():
        for kind in ("pair", "sibling"):
            expected.update(path[-1][kind])
    check({w.run["representatives"][s] for s in expected} == set(recorded), "probe-coverage")
    for passes in recorded.values():
        for row in passes:
            for k in ("vertex", "facet", "reverse"):
                data = row[k]
                check(data["retained"] == sum(int(v[3]) for v in data["inside"]), "probe-count")
                for i, j, dist, retained, excluded in data["inside"]:
                    check(retained == (not excluded and dist > .001), "probe-decision")
                count += len(data["inside"])
    return count


def verify(w):
    return dict(rows=w.verify(), changes=verify_motion(w), paths=verify_schedule(w),
                probes=verify_observations(w))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("archive")
    parser.add_argument("sha256")
    args = parser.parse_args()
    print(verify(Windows(args.archive, args.sha256)))
