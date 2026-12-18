"""Lossless exact-C smooth v5 records. Reading needs only NumPy and the adjacent adapters."""
from dataclasses import replace
from io import BytesIO
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "muscle-04-c-contact-v4"))
import v4_io as v4
from v4_io import (EXPORT, GL, GM, HEADS, SOL, Result, array, ci, contact_mask, npy, pack,
                   private_path, publish, require, sha, validate_hold)

METHOD = "0d93d39eae8fa37b9d6a8d854e76437dbbfd68ba"
BLOBS = {
    "pair_contact.py": "85f28b1c6e3285a5d0bf056d6b8b6fd22870c10007df1e0a96a405b0bac2db3d",
    "triceps_contact.py": "2e07ce7b6773255658585953a515d02734efe745da77bcfc8cc343815a7a597b",
    "winding.c": "53bd81f90ad792413d68a82ff93c46f90d6fa482ae0e75ea2ea48b6a878fbb1b",
    "crossings.py": "7e1d49bc070542b807049ee9fe7eaed21fa77bf7b4d4570483f1a3a391977f3d",
}
CONTRACT = dict(schema="muscle-04/exact-c-smooth-v5-5poses-v1", method=METHOD,
                method_sha256=BLOBS, export=EXPORT, source_sha256=ci.SAMPLE_SHA256,
                archive_sha256=ci.C_ZIP, order=list(ci.BELLIES), samples=list(ci.POSES),
                space=ci.SPACE, mode="smooth", emulated_rim=False, force=None,
                registration=None, player=False, inherited="SOL ACH F C masks")
BASELINE = "3af10a35810f9a345061695da9a9b039d385ee78"
V4_ARCHIVE = "67e5b2a37d04f5a039fff6cfd6233c95fc28b324787ba7e1e92d0de367eb07cd"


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




def validate(source, out):
    s, v, touched = out.surface, out.V64, out.contact
    require(s.mesh == source.mesh and s.sample_id == source.sample_id
            and s.count == source.count, "surface-identity")
    for field in (*ci.STATIC, "C"):
        require(ci.identical(getattr(source, field), getattr(s, field)), "changed-" + field)
    require(v.dtype == "<f8" and v.shape == source.V.shape and np.isfinite(v).all(), "V64")
    require(touched.dtype == np.bool_ and touched.shape == s.cap.shape, "contact")
    require(ci.identical(v.astype("<f4"), s.V) and np.isfinite(s.V).all(), "display-cast")
    fixed = ~contact_mask(s)
    require(not touched[fixed].any(), "protected-contact")
    require(ci.identical(v[fixed], source.V[fixed].astype("<f8")), "fixed-f64")
    require(ci.identical(s.V[fixed], source.V[fixed]), "fixed-f32")


def encode_row(pose, heads, stats, events):
    files = {f"{k}/{name}.npy": npy(a) for k, out in heads.items() for name, a in out.fields().items()}
    for i, (_, need, logs) in enumerate(events):
        files[f"{i}/need.npy"] = npy(need)
        files[f"{i}/logs.npy"] = npy(logs)
    bindings = {k: binding(out, pose) for k, out in heads.items()}
    return pack(files, dict(contract=CONTRACT, id=pose["id"], time=pose["time"],
                            events=[e[0] for e in events], bindings=bindings, stats=stats))


def coords(s, lu):
    center = s.C[s.ids[:, 1]].copy()
    center[[0, -1]] = 0
    return center + (s.V.astype("<f8") - center) * np.exp(lu)[:, None]


def spread(need, allowed):
    """Reconstruct only the published 5 × 5 filter on the recorded requests."""
    grid = need[1:-1].reshape(-1, 32)
    around = sum(np.roll(grid, j, 1) for j in range(-2, 3)) / 5
    pad = np.pad(around, ((2, 2), (0, 0)), mode="edge")
    blur = sum(pad[i:i + len(grid)] for i in range(5)) / 5
    changes = np.zeros_like(need)
    changes[1:-1] = np.minimum(grid, 1.5 * blur).ravel()
    changes[~allowed] = 0.
    return changes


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
        prev = 0
        for i, factor in step["rings"]:
            require(prev < i <= s.count-2 and 1 <= factor <= 1.8, "area-row")
            prev = i
            free = (s.ids[:, 1] == i) & ~touched & (trial >= 0)
            require(free.sum() >= 3 and allowed[free].all(), "area-mask")
            trial[free] += np.log(factor)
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


def control(path):
    return v4.read_qa(path, V4_ARCHIVE)


GEOMETRY_SHA = "74ebe8cd4979ef5ba80de8e2eb388acd35979f57ca523fc19af37b6555d3a8a5"
QA = dict(contract=CONTRACT, purpose="Private independent QA / ANATOMY / TRAINER review",
          status="REVISE", geometry_sha256=GEOMETRY_SHA, baseline=BASELINE,
          baseline_sha256=V4_ARCHIVE, baseline_geometry_sha256=v4.GEOMETRY_SHA)
IMAGES = {"assembly.png", "GL.png", "GM.png", "matched.png", "union.png", "rings.png"}
TABLES = {"planes.csv", "rings.csv", "directions.csv", "offsets.csv", "matched_edges.csv"}
MEMBERS = {"geometry.zip", "report.json", "README.txt", "CREDITS.txt"} | IMAGES | TABLES


def check_qa(raw, digest):
    """Validate the independent receipt, complete member list, fields and hold."""
    doc, files = unpack(raw, digest)
    require(doc == QA and files.keys() == MEMBERS, "delivery")
    batch, rows = read_geometry(files["geometry.zip"], GEOMETRY_SHA)
    report = json.loads(files["report.json"])
    require(report["binding"] == QA and report["neighbours"]["C_sha256"] == ci.C_ZIP, "report-binding")
    for group in (report["poses"], report["sections_and_shape"], report["comparison"],
                  report["neighbours"]["poses"]):
        require(set(group) == set(ci.POSES) and group["key154"] == group["hold154"], "report-hold")
    for name in IMAGES:
        require(files[name].startswith(b"\x89PNG\r\n\x1a\n"), "qa-png")
    return batch, rows, report, files


def read_qa(path, digest):
    return check_qa(Path(path).read_bytes(), digest)[:3]
