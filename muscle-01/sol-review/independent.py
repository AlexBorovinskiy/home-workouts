"""Independent, strictly unapproved SOL reviewer drafts on read-only search components."""
import math
import os
from pathlib import Path

import numpy as np

from geometry import BONES, ROOT, require
from masks import HTML_SHA
from review import check_mark, check_text, decode_json, fields, fixed, pack

LABELS = {
    "calcaneus": ["superior", "middle", "inferior", "medial", "lateral", "exclude_bursal",
                  "exclude_plantar", "common_achilles", "sol_specific"],
    "tibia": ["soleal_line", "medial_border", "exclude_articular"],
    "fibula": ["fibular_head", "fibular_neck", "exclude_articular"],
}
# Only conflicting interpretations on a given face. A facet and a side may coexist.
CONFLICTS = [
    ["superior", "middle", "inferior"], ["medial", "lateral"],
    ["common_achilles", "sol_specific", "exclude_bursal"],
    ["common_achilles", "sol_specific", "exclude_plantar"],
    ["soleal_line", "exclude_articular"], ["medial_border", "exclude_articular"],
    ["fibular_head", "exclude_articular"], ["fibular_neck", "exclude_articular"],
]
POINT = ("label", "face", "weights", "localM", "view")
EXTRA = ("role", "bone", "mesh_sha256", "component", "mask", "category",
         "uncertaintyM", "uncertaintyMethod", "heldOutResidualM")


class Independent:
    def __init__(self, source, reviewer):
        meta, self.tri, self.search = source
        require(reviewer in ("A", "B"), "reviewer A or B required")
        require(meta["units"] == "m" and meta["side"] == "R", "right local metres")
        self.meta = dict(meta, schema="SOL-independent/1", status="UNKNOWN", reviewer=reviewer,
                         htmlSha256=HTML_SHA, labels=LABELS, conflicts=CONFLICTS,
                         scope="SEARCH_ONLY", registration=None, anatomicalAcceptance=None,
                         contactPermission=None, routeCheck=None)
        self.allowed = {c: set(p["faces"]) for c, p in self.search.items()}
        self.default = self.validate(dict(
            meta=self.meta, search=self.search,
            labels={c: {label: [] for label in LABELS[p["bone"]]} for c, p in self.search.items()},
            notes={c: "" for c in self.search}, landmarks={b: [] for b in BONES}))

    def check_points(self, bone, marks):
        require(type(marks) is list and len(marks) <= 100, "landmark list")
        names, controls = set(), {}
        for mark in marks:
            fields(mark, POINT + EXTRA, "landmark")
            key = mark["component"]
            require(type(key) is str and key in self.search, "landmark component")
            part = self.search[key]
            require(mark["bone"] == part["bone"] == bone and mark["mask"] == part["mask"] and
                    mark["mesh_sha256"] == part["mesh_sha256"], "landmark bone / mask / mesh hash")
            check_mark({k: mark[k] for k in POINT}, self.tri[bone])
            require(mark["face"] in self.allowed[key], "landmark face outside component")
            name, role = mark["label"].strip(), mark["role"]
            require(name not in names, "duplicate landmark name")
            names.add(name)
            require(role in ("boundary", "fit", "heldOut") and mark["heldOutResidualM"] is None,
                    "point role / no registration residual")
            if role == "boundary":
                require(mark["category"] in LABELS[bone], "point category")
            else:
                require(mark["category"] is None, "control is separate from boundary")
                # Reject a second use of the same source face or coincident point as a hold-out.
                face = mark["face"]
                require(face not in controls and all(np.linalg.norm(np.subtract(mark["localM"], q))
                        > 1e-10 for q in controls.values()), "fit / held-out reuse")
                controls[face] = mark["localM"]
            value, method = mark["uncertaintyM"], mark["uncertaintyMethod"]
            if value is not None:
                require(type(value) in (int, float) and math.isfinite(value) and value >= 0,
                        "uncertainty in metres")
                check_text(method, 160)
                require(method.strip(), "uncertainty method")
            else:
                require(method is None, "missing uncertainty value")
        marks.sort(key=lambda p: p["label"])

    def validate(self, doc):
        fields(doc, ("meta", "search", "labels", "notes", "landmarks"), "draft")
        fixed(doc["meta"], self.meta)
        # No JS float coercion, missing lists, dropped islands, reordering or hash substitution.
        require(pack(doc["search"]) == pack(self.search), "immutable search masks / components")
        fields(doc["labels"], self.search, "component")
        fields(doc["notes"], self.search, "component notes")
        for key, part in self.search.items():
            groups = doc["labels"][key]
            fields(groups, LABELS[part["bone"]], "label")
            for label, ids in groups.items():
                require(type(ids) is list and all(type(f) is int and f in self.allowed[key] for f in ids)
                        and len(ids) == len(set(ids)), "label face / component")
                ids.sort()
            for rule in CONFLICTS:
                ids = [f for label in rule for f in groups.get(label, [])]
                require(len(ids) == len(set(ids)), "conflicting labels")
            check_text(doc["notes"][key], 500)
        fields(doc["landmarks"], BONES, "landmarks")
        for bone in BONES:
            self.check_points(bone, doc["landmarks"][bone])
        doc["meta"] = self.meta
        return pack(doc)

    def unknown(self, raw):
        # Completeness inventory only. Never infer a registration or require guessing labels.
        doc = decode_json(raw)
        missing = []
        for bone in BONES:
            parts = [c for c, p in self.search.items() if p["bone"] == bone]
            for c in parts:
                if not any(doc["labels"][c].values()):
                    missing.append(c)
            for label in LABELS[bone]:
                if not any(doc["labels"][c][label] for c in parts):
                    missing.append(bone + "." + label)
            marks = doc["landmarks"][bone]
            fit = np.array([m["localM"] for m in marks if m["role"] == "fit"])
            if len(fit) < 3 or np.linalg.matrix_rank(fit - fit[0], tol=1e-10) < 2:
                missing.append(bone + ".fit")
            held = [m for m in marks if m["role"] == "heldOut"]
            if not held:
                missing.append(bone + ".heldOut")
            if not held or any(m["uncertaintyM"] is None for m in held):
                missing.append(bone + ".heldOutUncertainty")
        return missing


def write_kit(parent, source):
    """Two new local directories. Never overwrite an earlier kit or write to a checkout."""
    parent = Path(parent).resolve()
    require(not any((p / ".git").is_file() or (p / ".git" / "HEAD").is_file() for p in (parent, *parent.parents))
            and ROOT not in parent.parents, "place kit outside Git")
    drafts = {r: Independent(source, r).default for r in ("A", "B")}
    parent.mkdir(mode=0o700)
    for r, raw in drafts.items():
        directory = parent / r
        directory.mkdir(mode=0o700)
        path = directory / ("SOL-" + r + ".draft.json")
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
            f.write(raw)
