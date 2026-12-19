"""Lossless, deterministic private cycle delivery. No solver or interpolation here."""
from io import BytesIO
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

import numpy as np

from cycle_io import CONTRACT, HEADS, HERE, ci, m, require, sha
from read_cycle import restore


def compress(files, doc):
    require("manifest.json" not in files and "files_sha256" not in doc, "duplicate-manifest")
    manifest = dict(doc, files_sha256={k: sha(v) for k, v in files.items()})
    contents = dict(files, **{"manifest.json": ci.canonical(manifest)+b"\n"})
    data = BytesIO()
    with ZipFile(data, "w") as z:
        for name, raw in sorted(contents.items()):
            member = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            member.create_system = 3
            member.external_attr = 0o100600 << 16
            z.writestr(member, raw, compress_type=ZIP_DEFLATED, compresslevel=6)
    return data.getvalue()


def encode_sequence(items):
    """Per-field byte equality, XOR then byte shuffle, never a numeric delta."""
    where, unique, indices = {}, [], {}
    for sid, x in items.items():
        receipt = sha(x.tobytes())
        if receipt not in where:
            where[receipt] = len(unique)
            unique.append(x)
        index = where[receipt]
        require(ci.identical(unique[index], x), "deduplication")
        indices[sid] = index
    require(all(x.shape == unique[0].shape and x.dtype == unique[0].dtype for x in unique),
            "schema-change")
    a = np.ascontiguousarray(unique)
    lanes = a.view(np.uint8).reshape(len(a), -1, a.itemsize)
    xor = lanes.copy()
    xor[1:] = lanes[1:] ^ lanes[:-1]
    data = np.ascontiguousarray(xor.transpose(2, 0, 1))
    spec = dict(shape=list(a.shape), dtype=a.dtype.str, index=indices)
    require(ci.identical(a, restore(data, a.shape, a.dtype.str)), "xor-round-trip")
    return data, spec


def put_sequence(files, doc, key, items):
    data, spec = encode_sequence(items)
    doc["series"][key] = spec
    files[key+".npy"] = m.npy(data)


def geometry(study, bones, skins):
    files = {"CREDITS.txt": study.capture.credits, "read_cycle.py": (HERE/"read_cycle.py").read_bytes()}
    data = study.batch
    doc = dict(contract=CONTRACT, poses=[], series={}, neighbours={}, selected=study.selected,
               **{k: data.manifest[k] for k in ("source", "topology", "rim_radii_m")})
    for sid, p in study.poses.items():
        final = {k: {mode: sha(study.states[sid][mode][k].V.tobytes()) for mode in ("F64", "F32")}
                 for k in HEADS}
        doc["poses"].append(dict(p, representative=study.principal[sid], final_sha256=final))
    for k in ci.NAMES:
        for field in ci.STATIC:
            first = getattr(data.surfaces["k000"][k], field)
            require(all(ci.identical(first, getattr(data.surfaces[sid][k], field))
                        for sid in study.poses), "changing-layout")
            files[f"topology/{k}/{field}.npy"] = m.npy(first)
        for field in ci.DYNAMIC:
            put_sequence(files, doc, f"original/{k}/{field}",
                         {s: getattr(data.surfaces[s][k], field) for s in study.poses})
    for k in HEADS:
        for field, key in (("V64", "V64"), ("contact", "touched")):
            put_sequence(files, doc, f"corrected/{k}/{key}",
                         {s: getattr(study.heads[s][k], field) for s in study.poses})
    for k, (body, obj) in bones.items():
        doc["neighbours"][k] = dict(body=body)
        for field in ("F", "V"):
            files[f"neighbours/{k}/{field}.npy"] = m.npy(getattr(obj, field))
    for k, obj in skins["k000"].items():
        require(all(ci.identical(skins[s][k].F, obj.F) for s in study.selected), "skin-layout")
        doc["neighbours"][k] = dict(body=None)
        files[f"neighbours/{k}/F.npy"] = m.npy(obj.F)
        put_sequence(files, doc, f"neighbours/{k}/V", {s: skins[s][k].V for s in study.selected})
    return doc, files


def histories(study, files):
    index, arrays = {}, []
    for sid, (events, stats) in study.history.items():
        index[sid] = dict(offset=len(arrays), steps=[step for step, _, _ in events], stats=stats)
        for _, need, logs in events:
            arrays.append(np.vstack((need[None, :], logs)))
    files["trace/fields.npy"] = m.npy(np.stack(arrays))
    return index


def reconstruct(archive, sid):
    item = archive.report["history"][archive.poses[sid]["representative"]]
    data = archive.array("trace/fields")
    start = item["offset"]
    events = [(step, a[0], a[1:]) for step, a in
              zip(item["steps"], data[start:start+len(item["steps"])], strict=True)]
    return events, item["stats"]
