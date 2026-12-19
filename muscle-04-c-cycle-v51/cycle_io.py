"""Core types and byte checks shared by the off-line run and private reader (NumPy only)."""
from dataclasses import dataclass, replace
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "muscle-04-c-contact-v51"))
import v51_io as m
from v51_io import HEADS, SOL, GM, GL, ci, require, sha
from timeline import MATCH, Sample

ADAPTER = "7fa4a9efa13da5e8772acf5454bc08a6cc5a5a6e"
PLAN = "19f2542cb86ad721bed79f95ed97ec394415a71b"
REF_SHA = "e3982a46f4485d9f4e50a5dac548dcfe9158f54a3aa4f116b992ffd0c863f78e"
METHOD = "cf56ccc54e95c306f9ffb8e3a835a5b145cae406"
CONTRACT = dict(schema="muscle-04/c-exact-v51-cycle-1", method=METHOD, adapter=ADAPTER,
                plan=PLAN, reference=REF_SHA, source_sha256=ci.C_ZIP, scene=ci.REV,
                order=list(ci.BELLIES), space=ci.SPACE, playback=False, force=None,
                registration=None, correction="smooth", emulation=False)


@dataclass
class Batch:
    manifest: dict
    surfaces: dict

    def check_input(self, sid, values):
        require(sid in self.surfaces and tuple(values) == ci.NAMES, "sample-or-order")
        for k in ci.NAMES:
            self.surfaces[sid][k].check_input(values[k])


def immutable(raw, dtype, n):
    require(len(raw) == 3*n*np.dtype(dtype).itemsize, "size")
    a = np.frombuffer(raw, dtype).reshape(n, 3)
    require(np.isfinite(a).all(), "nonfinite")
    return a


def signature(p, source):
    """All varying solver inputs plus the full pose witness; time and row name excluded."""
    h = sha256(ci.canonical([CONTRACT, p["profile"], p["body_to_world"]]))
    for name in ci.NAMES:
        s = source[name]
        for field in (*ci.STATIC, *ci.DYNAMIC):
            h.update(getattr(s, field).tobytes())
    return h.hexdigest()


def same_input(p, a, q, b):
    require(ci.canonical(p["profile"]) == ci.canonical(q["profile"])
            and ci.canonical(p["body_to_world"]) == ci.canonical(q["body_to_world"]), "aliased-pose")
    for mesh in ci.NAMES:
        for f in (*ci.STATIC, *ci.DYNAMIC):
            require(ci.identical(getattr(a[mesh], f), getattr(b[mesh], f)), "aliased-"+f)


def same_reference(ref, old, pose, surfaces):
    expected = next(p for p in ref.manifest["poses"] if p["id"] == old)
    require(all(expected[f] == pose[f] for f in ("kind", "time", "index", "alpha", "source", "profile")),
            "prior-clock")
    require(all(pose["body_to_world"][k] == a for k, a in expected["body_to_world"].items()),
            "prior-skeleton")
    for k in ci.NAMES:
        s = replace(surfaces[k], sample_id=old)
        ref.surfaces[old][k].check_input(s)
        require(s.binding(expected) == expected["binding_sha256"][k], "prior-binding")


def check_source(batch, p):
    states = batch.surfaces[p["id"]]
    ci.check_junction(batch.manifest["topology"], p, states)
    for k in ci.NAMES:
        s = states[k]
        require(s.mesh == k and s.binding(p) == p["binding_sha256"][k]
                and sha(s.V.tobytes()) == p["source_float32_sha256"][k], "source-binding")
    require(p["input_sha256"] == signature(p, states), "whole-input")


def read_frozen(raw, digest):
    require(sha(raw) == digest, "receipt")
    with ZipFile(BytesIO(raw)) as z:
        doc = json.loads(z.read("manifest.json"))
        require(doc["contract"] == CONTRACT, "contract")
        hashes = doc.pop("files_sha256")
        require(z.namelist() == sorted([*hashes, "manifest.json"]), "members")
        files = {k: z.read(k) for k in hashes}
    require(all(sha(files[k]) == v for k, v in hashes.items()), "member-hash")
    return doc, files


def confirm_reference(path):
    require(m.METHOD == METHOD, "method")
    return m.read_qa(path, REF_SHA)


def old_layout(batch):
    base = batch.surfaces["standing"]
    return {k: {field: getattr(base[k], field) for field in ci.STATIC} for k in ci.NAMES}


def freeze_inputs(batch, path):
    files = {f'{sid}/{k}/{field}': getattr(s, field).tobytes()
             for sid, row in batch.surfaces.items() for k, s in row.items() for field in ci.DYNAMIC}
    doc = dict(contract=CONTRACT, **batch.manifest)
    raw = m.pack(files, doc)
    m.publish(raw, path)
    return sha(raw)


def restore_batch(raw, digest, ref):
    doc, files = read_frozen(raw, digest)
    static = old_layout(ref)
    for field in ("source", "topology", "rim_radii_m"):
        require(doc[field] == ref.manifest[field], "source-"+field)
    batch = Batch(doc, {})
    for p in doc["poses"]:
        sid = p["id"]
        require(sid not in batch.surfaces, "duplicate-id")
        row = batch.surfaces[sid] = {}
        for k in ci.NAMES:
            fmt = doc["topology"][k]
            row[k] = ci.Surface(sid, k, **static[k],
                V=immutable(files.pop(f"{sid}/{k}/V"), "<f4", fmt["vertices"]),
                C=immutable(files.pop(f"{sid}/{k}/C"), "<f8", fmt["count"]+1))
        check_source(batch, p)
        if sid in MATCH:
            same_reference(ref, MATCH[sid], p, row)
    require(not files, "input-members")
    return batch


def recode(pose, row):
    return m.encode_row(pose, row[1], row[3], row[2])


def read_row(batch, pose, raw, digest):
    return m.read_row(raw, digest, batch, pose)


def displacement(source, row, k):
    return (row[1][k].V64 - source[k].V)*1000
