"""Lossless exact-C smooth v5.1 records. Reading needs only NumPy and the adjacent adapters."""
from dataclasses import replace
from io import BytesIO
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "muscle-04-c-contact-v5"))
import v5_io as v5
from v5_io import (EXPORT, GL, GM, HEADS, SOL, Result, array, ci, contact_mask, npy, pack,
                   private_path, publish, require, sha, validate_hold, validate, coords, spread)

METHOD = "cf56ccc54e95c306f9ffb8e3a835a5b145cae406"
BLOBS = dict(v5.BLOBS)
BLOBS["triceps_contact.py"] = "06c3ad45b2ab6488837b24ce793f3c60790d67e96cfa6d4685ca7abc922bdb76"
BASELINE = "dadd604e278c30b82a90a530492103a91848b301"
V5_ARCHIVE = "bdb25eb056ebb793ae8350306406035359f0dbd5ca22a69a4d8d8e6170e8465e"
CONTRACT = dict(v5.CONTRACT, schema="muscle-04/exact-c-smooth-v5.1-5poses-v1",
                method=METHOD, method_sha256=BLOBS, bulge_w=2.5)


def unpack(raw, digest):
    require(sha(raw) == digest, "receipt")
    with ZipFile(BytesIO(raw)) as z:
        doc = json.loads(z.read("manifest.json"))
        require(doc["contract"] == CONTRACT, "contract")
        hashes = doc.pop("files_sha256")
        require(z.namelist() == sorted([*hashes, "manifest.json"]), "members")
        files = {k: z.read(k) for k in hashes}
    require(all(sha(files[k]) == v for k, v in hashes.items()), "member-digest")
    return doc, files


def binding(out, pose):
    src = pose["binding_sha256"][out.surface.mesh]
    return sha(ci.canonical([CONTRACT, src, out.surface.binding(pose)]) +
               out.V64.tobytes() + out.contact.tobytes())


def encode_row(pose, heads, stats, events):
    files = {f"{k}/{name}.npy": npy(a) for k, out in heads.items() for name, a in out.fields().items()}
    for i, (_, need, logs) in enumerate(events):
        files[f"{i}/need.npy"] = npy(need)
        files[f"{i}/logs.npy"] = npy(logs)
    bindings = {k: binding(out, pose) for k, out in heads.items()}
    return pack(files, dict(contract=CONTRACT, id=pose["id"], time=pose["time"],
                            events=[e[0] for e in events], bindings=bindings, stats=stats))


def weights(lu):
    """Reconstruct the v5.1 angular taper and 3×3 filter on stored signed log radii."""
    shrunk = (lu[1:-1] < 0).reshape(-1, 32)
    w = np.ones(shrunk.shape)
    idx = np.arange(32)
    distances = np.abs(idx[:, None]-idx[None])
    circular = np.minimum(distances, 32-distances)
    for i, mask in enumerate(shrunk):
        if mask.any():
            w[i] = 1-np.exp(-circular[:, mask].min(1)/2.5)
            w[i, mask] = 0.
    around = sum(np.roll(w, j, 1) for j in (-1, 0, 1))/3
    pad = np.pad(around, ((1, 1), (0, 0)), mode="edge")
    return (pad[:-2]+pad[1:-1]+pad[2:])/3 * ~shrunk


def replay(source, heads, events):
    """Verify the recorded log fields, including the two distinct compensation masks."""
    current = {k: np.zeros(len(source[k].V)) for k in HEADS}
    seen = {k: np.zeros(len(source[k].V), bool) for k in HEADS}
    counter = dict.fromkeys(HEADS, 0)
    last = 0
    for step, need, logs in events:
        name = step["mesh"]
        require(name in HEADS and HEADS.index(name) >= last, "trace-order")
        last = HEADS.index(name)
        counter[name] += 1
        require(step["iteration"] == counter[name] <= 60, "trace-iteration")
        s = source[name]
        allowed, touched = contact_mask(s), seen[name]
        require(need.shape == (len(s.V),) and logs.shape == (3, len(s.V))
                and logs.dtype == need.dtype == "<f8" and np.isfinite(need).all()
                and np.isfinite(logs).all() and (need <= 0).all() and (need < 0).any()
                and not need[~allowed].any(), "trace-fields")
        add = spread(need, allowed)
        require(ci.identical(current[name] + add, logs[0]), "trace-shrink")
        touched |= add < 0
        trial = logs[0].copy()
        w = weights(trial)
        require(sha(w.tobytes()) == step["weights_sha256"], "weight-field")
        prev = 0
        for i, amplitude in step["rings"]:
            require(prev < i <= s.count-2, "area-row")
            prev = i
            row = s.ids[:, 1] == i
            weight = w[i-1]
            require(allowed[row].all() and weight.sum() >= 1 and not weight[trial[row] < 0].any(),
                    "area-mask")
            require(0 <= amplitude <= np.log(1.8)/max(weight.max(), 1e-9), "area-cap")
            trial[row] = trial[row] + amplitude * weight
        require(ci.identical(trial, logs[1]), "trace-area")
        require(.8 <= step["global"] <= 1.6, "global-factor")
        free = allowed & ~s.junction & ~touched
        trial[free] += np.log(step["global"])
        require(ci.identical(trial, logs[2]), "trace-global")
        current[name] = trial
    for name in HEADS:
        require(ci.identical(coords(source[name], current[name]), heads[name].V64), "trace-end")
        require(ci.identical(seen[name], heads[name].contact), "trace-contact")
    return current


def read_row(raw, digest, batch, pose):
    doc, files = unpack(raw, digest)
    sid = pose["id"]
    require(doc["id"] == sid and doc["time"] == pose["time"], "sample")
    source = batch.surfaces[sid]
    current, heads = dict(source), {}
    for k in HEADS:
        s = replace(source[k], V=array(files, k+"/V"), ids=array(files, k+"/ids"))
        out = Result(s, array(files, k+"/V64"), array(files, k+"/contact"))
        validate(source[k], out)
        require(binding(out, pose) == doc["bindings"][k], "binding")
        heads[k], current[k] = out, s
        if sid == "standing":
            require(ci.identical(out.V64, source[k].V.astype("<f8"))
                    and ci.identical(s.V, source[k].V), "standing")
    ci.check_junction(batch.manifest["topology"], pose, current)
    for k in (SOL, ci.ACH):
        source[k].check_input(current[k])
    events = [(e, array(files, f"{i}/need"), array(files, f"{i}/logs"))
              for i, e in enumerate(doc["events"])]
    require(not files and tuple(doc["stats"]["calls"]) == HEADS, "row-contents")
    replay(source, heads, events)
    return current, heads, events, doc["stats"]


def read_geometry(raw, digest):
    doc, files = unpack(raw, digest)
    batch = ci.load_bytes(files.pop("base.zip"))
    rows = {}
    for pose in batch.manifest["poses"]:
        sid = pose["id"]
        rows[sid] = read_row(files.pop(sid+".zip"), doc["rows"][sid], batch, pose)
    require(not files, "geometry-members")
    validate_hold(rows)
    return batch, rows


def controls(path4, path5):
    """Read only authenticated snapshots and reports. No prior method or source blob."""
    b4, r4, d4 = v5.control(path4)
    b5, r5, d5 = v5.read_qa(path5, V5_ARCHIVE)
    require(ci.canonical(b4.manifest) == ci.canonical(b5.manifest), "prior-base")
    return b5, r4, r5, d4, d5


GEOMETRY_SHA = "d6577c2ce2e168a628b776d616281f18589acac8e42e058e1a57dbb00659f8cd"
QA = dict(contract=CONTRACT, purpose="Private independent QA / ANATOMY / TRAINER review",
          status="REVIEW_ONLY", geometry_sha256=GEOMETRY_SHA,
          v4=dict(commit=v5.BASELINE, sha256=v5.V4_ARCHIVE, geometry_sha256=v5.v4.GEOMETRY_SHA),
          v5=dict(commit=BASELINE, sha256=V5_ARCHIVE, geometry_sha256=v5.GEOMETRY_SHA))
IMAGES = {"assembly.png", "heads.png", "key120.png", "key154.png",
          "matched.png", "sectors.png", "rings.png"}
TABLES = {"planes.csv", "rings.csv", "directions.csv", "offsets.csv", "faces.csv", "windows.csv"}
MEMBERS = {"geometry.zip", "report.json", "README.txt", "CREDITS.txt"} | IMAGES | TABLES


def check_qa(raw, digest):
    """Validate the external receipt before decoding any archive."""
    doc, files = unpack(raw, digest)
    require(doc == QA and files.keys() == MEMBERS, "delivery")
    batch, rows = read_geometry(files["geometry.zip"], GEOMETRY_SHA)
    report = json.loads(files["report.json"])
    require(report["binding"] == QA and report["neighbours"]["C_sha256"] == ci.C_ZIP, "report-binding")
    for group in (report["poses"], report["sections_and_shape"], report["comparison"],
                  report["neighbours"]["poses"]):
        require(set(group) == set(ci.POSES) and group["key154"] == group["hold154"], "report-hold")
    require(set(report["visibility"]) == {"key120", "key154"}, "view-selection")
    for name in IMAGES:
        require(files[name].startswith(b"\x89PNG\r\n\x1a\n"), "qa-png")
    return batch, rows, report, files


def read_qa(path, digest):
    return check_qa(Path(path).read_bytes(), digest)[:3]
