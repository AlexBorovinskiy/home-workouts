"""Author-side evidence from fixed bytes. The observer module here supplies the winding kernel only."""
from io import StringIO
import argparse
import csv
import json
import os

from grid53 import CONTRACT, LEVELS, require, sha, location
from saved53 import read, controls
from refine53 import validate
from audit53 import findings
from producer53 import producer
from screen_cycle import write
import time53
import shape53
import extra_views53


def steps(doc):
    dest = StringIO()
    csvfile = csv.writer(dest, lineterminator="\n")
    csvfile.writerow(["series", "name", "head", "index", "ID", "level", "role", "a", "b", "dt_us",
                      "mode", "axes", "step_mm", "raw_mm", "final_mm", "head_peak_mm", "peak_ID",
                      "same_mask", "passes_L", "passes_R", "direct_signed_mm", "extra_signed_mm",
                      "area_signed_mm", "volume_signed_mm"])
    for group in ("old_paths", "new_paths", "extras"):
        for name, spec in sorted(doc[group].items()):
            for level, item in enumerate(spec["levels"]):
                for role, rec in item.items():
                    for mode, spaces in rec["values"].items():
                        for axes, metrics in spaces.items():
                            csvfile.writerow([group, name, spec["head"], spec["index"], spec["id"],
                                              level, role, *rec["pair"], rec["dt_us"], mode, axes,
                                              metrics["delta_mm"], metrics["raw_mm"], metrics["final_mm"],
                                              metrics["peak_mm"], metrics["peak_id"], rec["same_mask"],
                                              *rec["rounds"], *(rec["parts"]["signed_mm"] if mode == "F64"
                                                               else [""]*4)])
    return dest.getvalue().encode()


def save(root, item, data):
    dest = root/item
    if not dest.exists():
        with dest.open("xb") as f:
            f.write(data)
    require(dest.read_bytes() == data, "csv")
    return sha(data)


def observe(root, phase):
    q = read(root, final=True)
    run = json.loads((root/"run.json").read_bytes())
    validate(q, run)
    old = controls(q)
    print("read", len(q.poses), len(q.jobs), len(old.poses), flush=True)
    if phase in ("all", "motion"):
        with producer(q.cap.rim) as tc:
            motion = time53.assemble(q, old, run, tc)
        print("measuring display of sampled terminal peaks", flush=True)
        motion["terminal_views"] = extra_views53.observe(q, run)
        print("motion", write(root/"motion.json", motion), save(root, "steps.csv", steps(motion)), flush=True)
        for part in ("new_paths", "extras"):
            for name, spec in motion[part].items():
                last = spec["levels"][-1]
                out = [last[t]["values"]["F64"]["local"] for t in ("pair", "sibling")]
                print(name, spec["id"], last["pair"]["dt_us"],
                      [w["delta_mm"] for w in out], out[0]["peak_mm"], out[0]["peak_id"], flush=True)
        del motion
    if phase in ("all", "geometry"):
        current, previous = findings(q)
        evidence = shape53.assemble(q, old, run, current, previous)
        print("geometry", write(root/"geometry.json", evidence), flush=True)


def seal(root):
    names = ["base.schedule", "base.json", "screen.json", "selection.json", "run.json", "motion.json",
             "geometry.json", "steps.csv", "views.json", "bottom.json"]+[
                 f"level{i:02d}.json" for i in range(1, LEVELS+1)]
    members = {n: sha((root/n).read_bytes()) for n in names}
    report = dict(contract=CONTRACT, members=members)
    print("report", write(root/"summary.json", report), flush=True)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=["all", "motion", "geometry", "seal"], default="all")
    phase = parser.parse_args().phase
    if phase != "seal":
        observe(location(), phase)
    if phase in ("all", "seal"):
        seal(location())
