"""Matched measurements on frozen rows, with no access to a solver entry point."""
import argparse
import json
import os
from pathlib import Path

from cycle_io import CONTRACT, ci, m, require, sha
from audit_cycle import checkpoint
from containment_cycle import check as containment
from focus_cycle import diagnose, matched_rays, rounds
from markers_cycle import check_peaks, labels_on_keys
from neighbours_cycle import screen
from run51 import producer
from scene_cycle import describe, snapshot, verify_hold
from shapes_cycle import slices
from stars_cycle import all_stars
from study_cycle import frozen


def binding(study):
    return dict(contract=CONTRACT, trace_sha256=sha(ci.canonical(study.trace)),
                audit_sha256=sha(ci.canonical({s: sha(ci.canonical(study.audit[s])) for s in study.history})),
                selected=study.selected)


def saved(root, common, label, calculate=None):
    path = root/(label+".json")
    if not path.exists():
        require(calculate is not None, "missing-"+label)
        print("measuring", label, flush=True)
        result = calculate()
        obj = dict(binding=common, name=label, result=result, sha256=sha(ci.canonical(result)))
        checkpoint(root, label, ci.canonical(obj))
    obj = json.loads(path.read_bytes())
    require(obj["binding"] == common and obj["name"] == label and
            sha(ci.canonical(obj["result"])) == obj["sha256"], "evidence-binding")
    print("verified", label, obj["sha256"], flush=True)
    return obj["result"]


def scene_for(study):
    bones = study.capture.bones()
    skins = snapshot(study.capture, study.batch, study.selected, study.prior, bones)
    verify_hold(study.batch.manifest["poses"], bones, skins)
    return bones, skins


def label_measure(study):
    with producer(study.batch) as tc:
        require(tc.KNN == 48, "label-knn")
        result = labels_on_keys(study.batch, study.heads, tc)
        check_peaks(study, result, tc)
        return result


def all_evidence(root, study, bones, skins, workers, create=False):
    common = binding(study)
    folder = root/"evidence"
    if create:
        folder.mkdir(mode=0o700, exist_ok=True)
    report = {}

    def record(label, measurement):
        report[label] = saved(folder, common, label, measurement if create else None)

    record("focus", lambda: diagnose(study))
    record("brackets", lambda: rounds(study))
    record("labels", lambda: label_measure(study))
    record("neighbours", lambda: screen(study.poses, study.states, skins, bones, workers))
    record("scene", lambda: describe(bones, skins))
    record("containment", lambda: containment(study, bones, skins, report))
    record("rays", lambda: matched_rays(study, report["focus"], bones, skins))
    record("sections", lambda: slices(study))
    record("stars", lambda: all_stars(study))
    require(report["neighbours"].keys() == study.selected.keys() == report["sections"].keys(),
            "selection")
    require(set(report["labels"]) == {f"k{i:03d}" for i in range(309)}, "label-count")
    for left, right in (("k000", "k308"), ("k154", "h2"), ("k154", "h5")):
        for part in ("neighbours", "sections"):
            require(report[part][left] == report[part][right], "matched-freeze-"+part)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("reference", type=Path)
    parser.add_argument("scene", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    os.umask(0o077)
    m.private_path(args.root/"matched-private.zip")
    study = frozen(args.root, args.reference, args.scene)
    print("matched", len(study.selected), "of", len(study.poses), list(study.selected), flush=True)
    bones, skins = scene_for(study)
    all_evidence(args.root, study, bones, skins, args.workers, True)
