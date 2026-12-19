"""Follow only the sealed reverse-switch and fixed-ID paths, preserving the equal-time control half."""
import json
import os

from grid53 import CONTRACT, HEADS, HERE, LEVELS, WINDOWS, ci, location, require, sha
from saved53 import attach, check_group, read
from producer53 import producer
from run53 import execute
from select53 import selection
from refine_cycle import advance
from screen_cycle import write


def bisect(q, paths, tracks):
    mids = {name: q.grid.half(spec["index"], paths[name][-1]["pair"]) for name, spec in tracks.items()}
    samples = [p for p in q.grid.ordered() if p.id not in q.poses]
    require(len(samples) <= len(tracks) <= 30 and all(p.index in WINDOWS for p in samples), "refinement-size")
    return mids, samples


def next_records(q, paths, tracks, mids):
    for name, track in tracks.items():
        a, b = paths[name][-1]["pair"]
        mid = mids[name]
        x, y, z = [q.poses[s]["time"] for s in (a, mid, b)]
        require(x < y < z and abs((x+z)/2-y) <= 1.e-14, "unequal-halves")
        paths[name].append(advance(q, track, a, mid, b))


def initial(tracks):
    return {name: [dict(index=item["index"], pair=item["pair"])] for name, item in tracks.items()}


def validate(q, run):
    tracks = selection(q.root)["tracks"]
    paths = initial(tracks)
    for _ in range(LEVELS):
        mids, samples = bisect(q, paths, tracks)
        require(not samples, "missing-refinements")
        next_records(q, paths, tracks, mids)
    require(run["paths"] == paths and run["tracks"] == tracks and
            run["selection"] == sha((q.root/"selection.json").read_bytes()), "branch-replay")
    return tracks


def limited(root):
    require(not (root/"run.json").exists(), "complete")
    plan = selection(root)
    q = read(root)
    require(sha(ci.canonical(q.binding())) == plan["binding"], "bound-shortlist")
    tracks = plan["tracks"]
    paths, groups = initial(tracks), []
    with producer(q.cap.rim) as tc:
        for i in range(1, LEVELS+1):
            mids, samples = bisect(q, paths, tracks)
            label = f"level{i:02d}"
            start = len(q.jobs)
            complete = (root/(label+".json")).is_file()
            batch = q.acquire(samples, export=not complete)
            group = q.jobs[start:]
            if complete:
                check_group(q, label, group)
            else:
                execute(q, tc, label, batch, group)
            for p in samples:
                attach(q, p.id)
            next_records(q, paths, tracks, mids)
            groups.append(dict(samples=[p.id for p in samples], jobs=group))
            print("split", i, len(samples), "new frames", len(group), "new results",
                  write(root/(label+".paths"), paths), flush=True)
    doc = dict(binding=q.binding(), groups=groups, tracks=tracks, paths=paths,
               selection=sha((root/"selection.json").read_bytes()))
    validate(q, doc)
    print("limited", len(q.poses), len(q.jobs), write(root/"run.json", doc), flush=True)


if __name__ == "__main__":
    os.umask(0o077)
    limited(location())
