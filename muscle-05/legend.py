"""Consume Claude's immutable right-side registry and support inventory (#7884580390).

The caller passes the IDs of *actual constructed* volumes. The RF display is a
combined belly and cannot satisfy either individual proximal head. No surfaces,
routes or dynamic parameters are inferred from the textbook segment names.
"""
import argparse
import hashlib
import json
from pathlib import Path

from seek2 import require, sha

REGISTRY_COMMIT = "dcb65ecc3cacc18fdd5cf9c906366737d06a12f6"
REGISTRY_PATH = "experiments/muscle-05/structures.right.json"
REGISTRY_BLOB = "8b32337f3705a63758b6608f1a4ed5d553115aab"
REGISTRY_SHA = "706246db7fbc381975ff898ee76f497c79c0ee3f27d0f6b300c4930c7acefbbf"
# Display keys only. Do not fork Claude's registry or create a solver path.
SWATCH = {"RF": "#ef8b67", "VL": "#c95654", "VM": "#e6a14e", "VI": "#bc78a1"}


def registry(path):
    raw = Path(path).read_bytes()
    require(sha(raw) == REGISTRY_SHA and
            hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest() == REGISTRY_BLOB,
            "right registry identity")
    data = json.loads(raw)
    require(data["schema"] == "muscle05.registry.v1" and data["side"] == "right"
            and data["links"]["patellar_ligament"] == ["patella", "leg"],
            "right registry version or ligament")
    links = data["link_constraints"]
    inventory=data["label_inventory"]
    require(inventory["ref"]=="#7884108594" and
            inventory["separate_labels_found"]["sacrum"]=="slot 107" and
            inventory["separate_labels_found"]["pelvis"]=="slots 127/128" and
            {"coccyx","iliotibial_tract","thoracolumbar_fascia","sacrotuberous_ligament",
             "patellar_ligament"}.issubset(inventory["no_separate_label"]),
            "unexpected support inventory")
    require(links["patellar_ligament"]["ref"] == "#7883154190" and
            all(links[k]["status"] == "UNKNOWN" for k in data["links"]),
            "unresolved link constraints required")
    return data


def legend(data, built):
    """Report each of the 14 independent entries once, even with no rendered volumes."""
    chosen = set(built)
    require(chosen <= SWATCH.keys() and len(chosen) == len(built), "unresolved display set")
    rows, heads = [], {}
    for item in data["structures"]:
        k, group, name = item["id"], item["group"], item["name_ru"]
        status = item["status"]
        require(item["side"] == "right" and
                all(status[a] == "UNKNOWN" for a in ("shape_source", "proximal_attachment_donor",
                    "distal_attachment_donor", "path_donor")) and
                status["force_calculation"] == "not_available" and
                status["activation_display"] == "forbidden_from_length", "unexpected donor claim")
        key = None
        if group == "quadriceps":
            key = "RF" if item["muscle"] == "rectus_femoris" else k.upper()
            require(key in SWATCH and [x["segment"] for x in item["route"]][-2:] ==
                    ["patella", "leg"], "unexpected extensor route")
        visible = key in chosen
        if visible:
            if key not in heads:
                heads[key] = dict(id=key, color=SWATCH[key], name=name.split(",")[0],
                                  group=group, registryIds=[], shape="procedural provisional")
            heads[key]["registryIds"].append(k)
        coverage = "deferred"
        if visible:
            coverage = "shared_belly_only" if key == "RF" else "provisional_volume"
        rows.append(dict(id=k, name=name, group=group, coverage=coverage, status=status,
                         joints=item["joints_crossed"], display=key if visible else None))
    require(len(rows) == len({row["id"] for row in rows}) == 14 and chosen == heads.keys(),
            "incomplete registry projection")
    return dict(registryCommit=REGISTRY_COMMIT, registrySha256=REGISTRY_SHA, side="right",
                heads=list(heads.values()), coverage=rows, linkConstraints=data["link_constraints"],
                supportLabels=data["label_inventory"])


def check_projection(path):
    """Check all display subsets without assuming any volume is present on a real model."""
    data = registry(path)
    for bits in range(16):
        keys = [k for i,k in enumerate(SWATCH) if (bits>>i)&1]
        panel = legend(data, keys)
        shown = [r for r in panel["coverage"] if r["coverage"] == "provisional_volume"]
        require(len(shown) == len(set(keys)-{"RF"}), "coverage count")
        for r in panel["coverage"]:
            if r["id"].startswith("rf_"):
                require(r["coverage"] == ("shared_belly_only" if "RF" in keys else "deferred"),
                        "unverified RF head")
            elif r["group"] != "quadriceps":
                require(r["coverage"] == "deferred", "unbuilt structure")
    return {"checkedDisplaySubsets": 16, "registryEntries": len(data["structures"]),
            "sha256": REGISTRY_SHA, "mode": "label projection only"}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    cli.add_argument("registry", type=Path)
    print(json.dumps(check_projection(cli.parse_args().registry)))
