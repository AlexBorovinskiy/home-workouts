"""Post-delivery Achilles junction screen on the same 32 samples. No new solve.

The counts below are triangle-pair observations, with multiplicity in time.
The segment-only subset uses the length convention of issue 3 / 7858208481.
All point, edge and coplanar records are retained in the witness digest.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from read_cycle import Cycle, NAMES, canonical, check, digest
from timeline import MATCH
from cycle_io import ci
from inclusive import POSITIVE, summary


def measured(belly, tendon):
    hits = summary(belly, tendon)
    check(not hits["strict_only"], "strict-without-inclusive")
    lines, support, positive, outer = set(), set(), set(), set()
    stats = Counter(tests=1, strict=hits["strictly_inside"], **hits["kinds"])
    for i, j, kind, length, fixed, strict in hits["pairs"]:
        pair = i, j
        left = belly.cap[belly.F[i]]
        right = tendon.cap[tendon.F[j]]
        if not left.any() and not right.any():
            outer.add(pair)
        if kind not in POSITIVE:
            continue
        positive.add(pair)
        if fixed:
            support.add(pair)
        if kind == "segment" and length > 1e-6:
            lines.add(pair)
        if not fixed and (left.all() or right.all()):
            stats["other_full_cap"] += 1
        elif not fixed and pair not in outer:
            stats["other_touches_cap"] += 1
    stats.update(positive=len(positive), fixed=len(support), lines=len(lines),
                 away_all=len(outer), away_lines=len(outer & lines),
                 away_positive=len(outer & positive))
    check(stats["fixed"] + stats["other_full_cap"] + stats["other_touches_cap"]
          + stats["away_positive"] == stats["positive"], "partition")
    return stats, dict(lines=lines, positive=positive, fixed=support, away=outer), digest(canonical(hits["pairs"]))


def screen(data):
    check(data.verify() == len(data.ids) and set(MATCH) <= set(data.selected), "grid")
    modes = ("C", "F64", "F32")
    totals, controls = ({k: Counter() for k in modes} for _ in range(2))
    receipts = []
    for sid in data.selected:
        tendon = SimpleNamespace(**data.surface(sid, ci.ACH, "C"))
        for name in NAMES[:-1]:
            for mode in modes:
                mesh = SimpleNamespace(**data.surface(sid, name, mode))
                stats, ids, trace = measured(mesh, tendon)
                if mode == "C":
                    base, original = ids, trace
                if name == ci.BELLIES[0]:
                    check(original == trace, "SOL-ACH-control")
                for k, entries in ids.items():
                    stats[k+"_new"] = len(entries - base[k])
                    stats[k+"_lost"] = len(base[k] - entries)
                receipts.append([sid, name, mode, trace])
                totals[mode].update(stats)
                if sid in MATCH:
                    controls[mode].update(stats)
    return dict(samples=len(data.selected), witness_sha256=digest(canonical(receipts)),
                totals=totals, anchor_subset=controls)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("sha256")
    args = parser.parse_args()
    print(json.dumps(screen(Cycle(args.file, args.sha256)), sort_keys=True, indent=2))
