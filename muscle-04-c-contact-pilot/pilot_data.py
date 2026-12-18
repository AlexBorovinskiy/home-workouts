"""Lossless five-pose handoff. No solver or compiler is needed to read the package."""
from dataclasses import dataclass, replace
from io import BytesIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import numpy as np

from adapter import (BLOBS, EXPORT, HEADS, PRODUCER, SOL, STAGES, ci, contact_mask,
                     require, sha)
from c_input import ACH, NAMES, POSES, canonical, identical
from export_c import npy, pack, private_path


SCHEMA = "muscle-04/c-contact-pilot-5poses-v1"
BASE = "base.zip"
FIELDS = ("ids", "V64", "V", "contact")
EXTRAS = {"README.txt", "CREDITS.txt", "report.json", "sections.png", "folds.png"}


@dataclass(frozen=True)
class Result:
    surface: ci.Surface
    V64: np.ndarray
    contact: np.ndarray

    def binding(self, stage, pose):
        s = self.surface
        source = pose["binding_sha256"][s.mesh]
        prefix = canonical([SCHEMA, stage, s.sample_id, s.mesh, source, s.binding(pose)])
        return sha(prefix + self.V64.tobytes() + self.contact.tobytes())

    def fields(self):
        return dict(ids=self.surface.ids, V64=self.V64, V=self.surface.V, contact=self.contact)


def validate(source, out, stage):
    """Check locked slots BEFORE any narrowing and on the stored display bytes."""
    require(stage in STAGES, "stage")
    s, v, touched = out.surface, out.V64, out.contact
    require(s.mesh == source.mesh and s.sample_id == source.sample_id, "surface-identity")
    for field in (*ci.STATIC, "C"):
        require(identical(getattr(source, field), getattr(s, field)), "changed-" + field)
    require(v.dtype == "<f8" and v.shape == source.V.shape and np.isfinite(v).all(), "V64")
    require(touched.dtype == np.bool_ and touched.shape == s.cap.shape, "contact")
    require(identical(v.astype("<f4"), s.V) and np.isfinite(s.V).all(), "display-cast")
    allowed = contact_mask(s)
    if stage == "exact":
        allowed &= ~s.junction
    require(not touched[~allowed].any(), "protected-contact")
    # No free radial shift may occur in ANY transition ring.
    fixed = ~allowed | (s.junction & ~touched)
    require(identical(v[fixed], source.V[fixed].astype("<f8")), "fixed-f64")
    require(identical(s.V[fixed], source.V[fixed]), "fixed-f32")


def surfaces(batch, results, stage, sid):
    """Overlay only the two heads. F, C, masks, SOL and ACH come from exact C."""
    src = batch.surfaces[sid]
    if stage == "input":
        return src
    current = dict(src)
    for name in HEADS:
        out = results[stage][sid][name]
        validate(src[name], out, stage)
        current[name] = out.surface
    return current


def validate_batch(batch, results):
    require(tuple(results) == STAGES, "stage-order")
    for stage, rows in results.items():
        require(tuple(rows) == POSES, "pose-order")
        for p in batch.manifest["poses"]:
            sid = p["id"]
            require(tuple(rows[sid]) == HEADS, "head-order")
            current = surfaces(batch, results, stage, sid)
            for name in (SOL, ACH):
                batch.surfaces[sid][name].check_input(current[name])
            ci.check_junction(batch.manifest["topology"], p, current)
            if sid == "hold154":
                low = surfaces(batch, results, stage, "key154")
                for name in NAMES:
                    for field in (*ci.STATIC, *ci.DYNAMIC):
                        require(identical(getattr(low[name], field), getattr(current[name], field)),
                                "hold-display")
                for name in HEADS:
                    for field in ("V64", "contact"):
                        require(identical(getattr(rows["key154"][name], field),
                                          getattr(rows[sid][name], field)), "hold-solve")


def contract(batch):
    return dict(schema=SCHEMA, export_commit=EXPORT, method_commit=PRODUCER,
                method_sha256=BLOBS, base_sha256=ci.SAMPLE_SHA256, C_sha256=ci.C_ZIP,
                space=ci.SPACE, order=ci.BELLIES, stages=STAGES, poses=POSES, heads=HEADS,
                clock=[{k: p[k] for k in ("id", "time", "key", "alpha", "source", "hold_until")}
                       for p in batch.manifest["poses"]],
                corrected="contact marks touched original slots, radial-only edits excluded",
                geometry="F, C, masks, SOL and ACH inherited from base.zip; V = display Float32 LE",
                force=None, registration=None, slip=None, integration=False)


def encode(base, batch, results, stats):
    validate_batch(batch, results)
    files = {BASE: base}
    bindings = {}
    for stage, rows in results.items():
        for p in batch.manifest["poses"]:
            sid = p["id"]
            for name, result in rows[sid].items():
                key = f"{stage}/{sid}/{name}"
                bindings[key] = result.binding(stage, p)
                for field, a in result.fields().items():
                    files[f"{key}/{field}.npy"] = npy(a)
    return pack(files, dict(contract=contract(batch), bindings=bindings, method_stats=stats))


def unpack(raw, digest):
    require(sha(raw) == digest, "pilot-sha256")
    with ZipFile(BytesIO(raw)) as z:
        doc = json.loads(z.read("manifest.json"))
        hashes = doc["files_sha256"]
        require(z.namelist() == sorted([*hashes, "manifest.json"]), "members")
        files = {name: z.read(name) for name in hashes}
    require(all(sha(files[key]) == val for key, val in hashes.items()), "member-digest")
    return doc, files


def decode(raw, digest):
    doc, files = unpack(raw, digest)
    batch = ci.load_bytes(files.pop(BASE))
    require(canonical(doc["contract"]) == canonical(contract(batch)), "contract")
    results = {}
    bindings = {}
    for stage in STAGES:
        rows = results[stage] = {}
        for p in batch.manifest["poses"]:
            sid = p["id"]
            row = rows[sid] = {}
            for name in HEADS:
                key = f"{stage}/{sid}/{name}"
                arrays = {}
                for field in FIELDS:
                    a = np.load(BytesIO(files.pop(f"{key}/{field}.npy")), allow_pickle=False)
                    arrays[field] = np.frombuffer(a.tobytes(), a.dtype).reshape(a.shape)
                s = replace(batch.surfaces[sid][name], ids=arrays["ids"], V=arrays["V"])
                out = row[name] = Result(s, arrays["V64"], arrays["contact"])
                bindings[key] = out.binding(stage, p)
    require(not files or set(files) == EXTRAS, "unexpected-members")
    validate_batch(batch, results)
    require(bindings == doc["bindings"], "result-binding")
    return batch, results, doc["method_stats"]


def load(path, digest):
    """Use a trusted external SHA-256, never one taken from the package."""
    return decode(Path(path).read_bytes(), digest)


def publish(raw, path):
    private_path(path)
    digest = sha(raw)
    with TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp) / "checked.zip"
        with staged.open("xb") as f:
            os.fchmod(f.fileno(), 0o600)
            f.write(raw)
        load(staged, digest)
        os.link(staged, path)
    print(f"{len(raw)} bytes, SHA-256 {digest}")
