"""Read-only aggregation and private review tables. All motions in mm, times in seconds."""
from collections import Counter
import csv
from io import StringIO
from itertools import chain

import numpy as np

from inputs52 import CONTRACT, HEADS, require, sha, location
from study52 import open_study, check_repeat
from audit52 import read, canonical
from summary_cycle import surfaces
from motion52 import temporal, focus, frame
from regions52 import study as regions
from attribution52 import summarize as attribute


def neighbours(rows):
    tally, hits = {}, []
    for sid, audit in rows.items():
        for name, item in audit["other"].items():
            for k, versions in item["heads"].items():
                for v, pair in versions.items():
                    acc = tally.setdefault(v, Counter())
                    inside = sum(abs(x) > .5 for x in pair["winding"])
                    acc.update(tests=1, narrow=pair["candidates"], winding=len(pair["winding"]),
                               inside=inside, inclusive=pair["inclusive"], strict=pair["strict"])
                    if inside or pair["strict"] or pair["inclusive"]:
                        hits.append([sid, k, v, name, pair["inclusive"], pair["strict"], inside])
    return dict(tallies=tally, hits=hits)


def seam(rows):
    table = {}
    for audit in rows.values():
        for k, versions in audit["achilles"].items():
            for v, pair in versions.items():
                counter = table.setdefault(k, {}).setdefault(v, Counter())
                counter.update(pair["counts"])
                counter.update(gained=pair["gained"], lost=pair["lost"])
    return table


def stars(rows):
    return {v: {k: [s for s, audit in rows.items() if any(audit["stars"][v][k][field]
                  for field in ("nonpositive", "not_once"))] for k in HEADS} for v in ("F64", "F32")}


def extrema(items):
    return dict(low=min(items), high=max(items), absolute=max(items, key=lambda x: abs(x[0])))


def slices(audit):
    result = {}
    for convention in ("author", "anatomy"):
        values = {}
        for s, row in audit.items():
            for height, states in row["planes"][convention].items():
                if "v51_64" not in states:
                    continue
                a, b = states["v51_64"], states["F64"]
                diff = {k: b["head_delta"][k]-a["head_delta"][k] for k in HEADS}
                for key in ("area_mm2", "gain_mm2", "loss_mm2"):
                    diff[key] = b["union"][key]-a["union"][key]
                for key in ("PM", "PL"):
                    diff[key] = (b["union"]["sectors_mm2"]["gain"][key]
                                 -a["union"]["sectors_mm2"]["gain"][key])
                for key in b["support"]:
                    diff[key] = b["support"][key]-a["support"][key]
                for key, value in diff.items():
                    values.setdefault(key, []).append([value, s, int(height)])
        result[convention] = {key: extrema(series) for key, series in values.items()}
    return result


def transpose(q, motions):
    for item in motions.values():
        a, b = item["pair"]
        for version, heads in item["by_version"].items():
            for k, data in heads.items():
                for space in ("world", "local"):
                    peak = data[space]
                    ring, slot = q.source[a][k].ids[peak["id"], 1:].tolist()
                    yield dict(labels=" ".join(item["labels"]), a=a, b=b, time_a=q.poses[a]["time"],
                               time_b=q.poses[b]["time"], dt_s=item["dt_s"], version=version, head=k,
                               space=space, ring=ring, slot=slot, entered=data["entered"], left=data["left"],
                               **peak)


def csv_data(iterator):
    first = next(iterator)
    out = StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=list(first), lineterminator="\n")
    writer.writeheader()
    writer.writerows(chain([first], iterator))
    return out.getvalue().encode()


def overview(q, rows):
    ordered = [p.id for p in q.grid.ordered()]
    controls = [s for s in ordered if s in q.grid.original]
    comparisons = {"all": rows, "common": {s: rows[s] for s in controls},
                   "old": {s: q.old.audit(s) for s in controls}}
    modes = {name: {m: surfaces(items, m) for m in ("F64", "F32")} for name, items in comparisons.items()}
    rotations = [frame(q.poses[s])[0] for s in ordered]
    locks = rows["k000"]["locks"]
    require(all(x["locks"] == locks for x in rows.values()), "boundary-changes")
    return dict(n=len(rows), calls=len(q.jobs), distinct=len(q.unique), shared=len(controls),
                kinds=Counter(q.poses[s]["kind"] for s in ordered),
                repeat=check_repeat(q), locks=locks, tests=modes, stars=stars(rows),
                achilles=seam(rows), other=neighbours(rows), sections=slices(rows),
                max_orthogonality_error=max(float(np.abs(r.T @ r-np.eye(3)).max()) for r in rotations),
                max_determinant_error=max(abs(float(np.linalg.det(r))-1.) for r in rotations))


def collect(root, q):
    rows = {p.id: read(q, root, p.id) for p in q.grid.ordered()}
    report = dict(contract=CONTRACT, production=sha((root/"run.json").read_bytes()),
                  audit=rows, summary=overview(q, rows))
    print("geometry", len(rows), flush=True)
    motion = report["motion"] = temporal(q)
    print("edges", len(motion), flush=True)
    report.update(stages=focus(q, motion), attribution=attribute(q, motion), regions=regions(q, motion))
    return report


def write(root, q):
    result = collect(root, q)
    for name, raw in (("report.json", canonical(result)), ("steps.csv", csv_data(transpose(q, result["motion"])))):
        out = root/name
        if not out.exists():
            with out.open("xb") as stream:
                stream.write(raw)
        require(out.read_bytes() == raw, "diagnostic-agreement")
        print(name, len(raw), sha(raw))


if __name__ == "__main__":
    folder = location()
    write(folder, open_study(folder))
