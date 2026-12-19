"""Durable output receipts and read-only reconstruction of the observed stages."""
from dataclasses import replace
from io import BytesIO
import json
from zipfile import ZipFile

import numpy as np

from inputs52 import CONTRACT, HEADS, ci, m, require, sha


def encode(p, results, events, info):
    files = {k+"/"+name: m.npy(x) for k, record in results.items() for name, x in record.items()}
    for i, (_, fields) in enumerate(events):
        files[f"stage/{i}"] = m.npy(fields)
    meta = dict(contract=CONTRACT, sid=p["id"], input_sha256=p["input_sha256"],
                info=info, stages=[t for t, fields in events])
    return m.pack(files, meta)


def decode(raw, sid, input_sha, digest):
    require(sha(raw) == digest, "row-hash")
    with ZipFile(BytesIO(raw)) as arc:
        doc = json.loads(arc.read("manifest.json"))
        require(doc["contract"] == CONTRACT and doc["sid"] == sid
                and doc["input_sha256"] == input_sha, "row-binding")
        hashes = doc["files_sha256"]
        require(arc.namelist() == sorted(["manifest.json", *hashes]), "row-members")
        files = {}
        for name, expected in hashes.items():
            b = arc.read(name)
            require(sha(b) == expected, "array-hash")
            files[name] = np.load(BytesIO(b), allow_pickle=False)
    results = {k: {name: files.pop(k+"/"+name) for name in ("V64", "touched")} for k in HEADS}
    events = [(stage, files.pop(f"stage/{i}")) for i, stage in enumerate(doc["stages"])]
    require(not files, "row-surplus")
    return results, events, doc["info"]


def saved(folder, sid, p):
    receipt = json.loads((folder/(sid+".json")).read_bytes())
    require(receipt["id"] == sid and receipt["input"] == p["input_sha256"], "source-id")
    return decode((folder/(sid+".zip")).read_bytes(), sid, receipt["input"], receipt["output"])


def check_row(source, row):
    """Replay logged arithmetic only. Neither geometric contact search nor volume fitting."""
    results, events, info = row
    for k in HEADS:
        x, s = results[k], source[k]
        v = x["V64"]
        y = replace(s, V=v.astype("<f4"))
        m.validate(s, m.Result(y, v, x["touched"]))
        lu, seen = np.zeros(len(v)), np.zeros(len(v), dtype=bool)
        allowed = m.contact_mask(s)
        history = [(r, a) for r, a in events if r["mesh"] == k]
        for j, (meta, fields) in enumerate(history, 1):
            require(meta["iteration"] == j and fields.shape == (6, len(v)) and
                    fields.dtype == "<f8" and np.isfinite(fields).all(), "stages")
            need, spread, area, final, w, wg = fields
            require(not need[~allowed].any() and (need <= 0).all(), "request-domain")
            add = m.spread(need, allowed)
            require(ci.identical(lu+add, spread), "spread")
            seen |= add < 0
            require((0 <= w).all() and (w <= 1).all(), "weight")
            check = spread.copy()
            for i, scalar in meta["rings"]:
                mask = s.ids[:, 1] == i
                require(allowed[mask].all(), "growth-domain")
                check[mask] = check[mask]+scalar*w[mask]
            require(ci.identical(check, area), "ring-area")
            body = allowed & ~s.junction
            expected = np.zeros_like(wg)
            expected[body] = 1-np.clip(-area[body]/.05, 0, 1)
            require(ci.identical(expected, wg) and
                    ci.identical(area + np.log(meta["factor"])*wg, final), "volume-stage")
            lu = final
        require(ci.identical(seen, x["touched"]) and ci.identical(v, m.coords(s, lu)), "final")
    return results


def states(src, results):
    out = {"C": src}
    for precision in ("F64", "F32"):
        out[precision] = dict(src)
        for k in HEADS:
            v = results[k]["V64"]
            out[precision][k] = replace(src[k], V=v if precision == "F64" else v.astype("<f4"))
    return out
