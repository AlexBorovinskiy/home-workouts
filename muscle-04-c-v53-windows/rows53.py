"""Durable output receipts and read-only reconstruction of the observed stages."""
from io import BytesIO
import json
from zipfile import ZipFile

import numpy as np

from grid53 import CONTRACT, HEADS, ci, m, require, sha
from rows52 import check_row, states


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


def verify(source, row):
    check_row(source, row)
    fields = {(t["mesh"],t["iteration"]): f for t,f in row[1]}
    passes = row[2]["passes"]
    data = {}
    for p in passes:
        k, j = p["mesh"], p["iteration"]
        surface = source[k]
        allowed = m.contact_mask(surface)
        previous = data.get((k, j), np.zeros(len(surface.V)))
        need = np.zeros(len(surface.V))
        ids, values = p["before_reverse"]
        need[ids] = values
        require((need <= previous).all() and not need[~allowed].any(), "forward-requests")
        seen = [x for x in p["reverse"]["inside"] if x[3]]
        for hit, (face, a, b, c, t) in zip(seen, p["bary"], strict=True):
            require(face == hit[1] and np.isfinite([a,b,c,t]).all() and 0 < t <= .999,
                    "probe-weight")
            for v, weight in zip(surface.F[face], (a,b,c), strict=True):
                if allowed[v] and weight > 0:
                    need[v] = min(need[v], np.log(1-t*min(1., weight/max(a,b,c,1.e-12))))
        data[k,j] = need
    require(set(fields) <= set(data), "stage-keys")
    for key, need in data.items():
        require(ci.identical(need, fields[key][0]) if key in fields else not need.any(), "reverse-field")
    return row
