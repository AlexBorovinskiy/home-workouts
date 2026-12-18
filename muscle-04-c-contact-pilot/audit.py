"""Audit a frozen five-pose result. Never calls resolve or changes any output coordinates."""
import numpy as np

from adapter import HEADS, STAGES, ci, method, require
from geometry import directions, mm, pair_diagnostics, surface_diagnostics
from pilot_data import surfaces, validate_batch


SERIES = ("input", *STAGES)
INTERVALS = (("key120", "mid120_121"), ("key120", "key154"), ("key154", "hold154"))


def motion(batch, results):
    """Difference of added displacements in the tibial frame, following Trainer #7850440248."""
    rotations = {p["id"]: np.array(p["body_to_world"]["tibia"]).reshape(4, 4, order="F")[:3, :3]
                 for p in batch.manifest["poses"]}
    comparisons = {}
    for first, last in INTERVALS:
        interval = comparisons[f"{first}_to_{last}"] = {}
        require(ci.identical(rotations[first], rotations[last]), "phase-reference")
        for stage in STAGES:
            heads = interval[stage] = {}
            for name in ci.NAMES:
                changes = []
                for sid in (first, last):
                    source = batch.surfaces[sid][name]
                    corrected = surfaces(batch, results, stage, sid)[name]
                    changes.append((mm(corrected) - mm(source)) @ rotations[sid])
                d = np.linalg.norm(changes[1] - changes[0], axis=1)
                heads[name] = dict(max_mm=float(d.max()), rms_mm=float(np.sqrt((d*d).mean())),
                                   transition_max_mm=float(d[source.junction].max()))
    return comparisons


def summarize(batch, results):
    validate_batch(batch, results)
    out = dict(schema="muscle-04/c-contact-pilot-audit-v1", source_sha256=ci.SAMPLE_SHA256,
               phase_delta=motion(batch, results), poses={})
    with method("exact") as tc:
        out["surface_band_mm"] = tc.ON_SURFACE * 1000
        for sid in ci.POSES:
            row = out["poses"][sid] = {}
            for stage in SERIES:
                current = surfaces(batch, results, stage, sid)
                source = batch.surfaces[sid]
                measures = {name: surface_diagnostics(source[name], s)
                            for name, s in current.items()}
                if stage != "input":
                    for name in HEADS:
                        res = results[stage][sid][name]
                        measures[name]["contact_slots"] = int(res.contact.sum())
                        measures[name]["touched_transition"] = int(
                            (res.contact & res.surface.junction).sum())
                row[stage] = dict(directed=directions(current, tc.winding, tc.ON_SURFACE),
                                  face_pairs=pair_diagnostics(current), mesh=measures)
                print(sid, stage,
                      "peak_mm", max(x["max_mm"] for x in row[stage]["directed"].values()),
                      "transition", [x["both_transition"] for x in row[stage]["face_pairs"].values()],
                      "self", [x["self_crossings"] for x in measures.values()],
                      "turn", [x["normal_turn_over_90"] for x in measures.values()], flush=True)
    require(out["poses"]["key154"] == out["poses"]["hold154"], "hold-audit")
    return out
