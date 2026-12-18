"""Lossless exact-C radial records. Reading needs only NumPy and the adjacent adapters."""
from dataclasses import replace
from io import BytesIO
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "muscle-04-c-contact-v3"))
from v3_io import (EXPORT, GL, GM, HEADS, SOL, Result, array, ci, contact_mask, npy, pack,
                   private_path, publish, require, sha, validate, validate_hold)

METHOD = "f1d8d8334e1aa8b6d33ad460159bb2e161bb2216"
BLOBS = {
    "pair_contact.py": "85f28b1c6e3285a5d0bf056d6b8b6fd22870c10007df1e0a96a405b0bac2db3d",
    "triceps_contact.py": "adeae053748aa7557f250e4e32453d4e48fd318cd0d6a1c94f4e1ed2dfc1bacd",
    "winding.c": "53bd81f90ad792413d68a82ff93c46f90d6fa482ae0e75ea2ea48b6a878fbb1b",
    "crossings.py": "7e1d49bc070542b807049ee9fe7eaed21fa77bf7b4d4570483f1a3a391977f3d",
}
CONTRACT = dict(schema="muscle-04/exact-c-radial-v4-5poses-v1", method=METHOD,
                method_sha256=BLOBS, export=EXPORT, source_sha256=ci.SAMPLE_SHA256,
                archive_sha256=ci.C_ZIP, order=list(ci.BELLIES), samples=list(ci.POSES),
                space=ci.SPACE, mode="radial", emulated_rim=False, force=None,
                registration=None, player=False, inherited="SOL ACH F C masks")
BASELINE = "032c28c2e871dfa540bf1e8f4a87d99d080592aa"
V3_ARCHIVE = "a4e63b6090f328150d03cfffec041f49ee78da4a38307ae7fd8fdc78d57936e3"
V3_REPORT = "995090aaaefe33aabc631d91968466a3975ca296eb5163afd8babffe23d654d3"


def reference(path):
    """Only the preceding report, no earlier surfaces or solver."""
    raw = Path(path).read_bytes()
    require(sha(raw) == V3_ARCHIVE, "v3-archive")
    with ZipFile(BytesIO(raw)) as z:
        record = z.read("report.json")
    require(sha(record) == V3_REPORT, "v3-report")
    return {sid: {k: row["compare"][k] for k in ("input", "v3")}
            for sid, row in json.loads(record)["poses"].items()}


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
    files["slots.npy"] = npy(np.concatenate([e[1] for e in events]) if events else np.empty(0, "<i4"))
    files["positions.npy"] = npy(np.concatenate([e[2] for e in events]) if events else np.empty((0, 3), "<f8"))
    meta = [dict(e, count=len(idx)) for e, idx, _ in events]
    bindings = {k: binding(out, pose) for k, out in heads.items()}
    return pack(files, dict(contract=CONTRACT, id=pose["id"], time=pose["time"],
                            events=meta, bindings=bindings, stats=stats))


def replay(source, heads, events):
    """Reapply captured assignments. Check the actual free set at each volume update."""
    current = {k: source[k].V.astype("<f8") for k in HEADS}
    seen = {k: np.zeros_like(heads[k].contact) for k in HEADS}
    last = None
    for step, idx, values in events:
        name, master, phase = step["mesh"], step["master"], step["phase"]
        require(name in HEADS and 1 <= step["iteration"] <= 40, "trace-key")
        s = source[name]
        require(0 < len(idx) <= len(s.V) and idx.min() >= 0 and idx.max() < len(s.V)
                and np.all(np.diff(idx) > 0), "trace-slots")
        require(contact_mask(s)[idx].all(), "trace-fixed")
        first = current[name]
        center = s.C[s.ids[idx, 1]]
        if phase == "volume":
            allowed = contact_mask(s) & ~s.junction & ~seen[name]
            require(master is None and np.array_equal(np.flatnonzero(allowed), idx), "volume-mask")
            factor, order = step["factor"], 4
        else:
            require(master in ((SOL,) if name == GM else (SOL, GM))
                    and phase in ("fallback", "shrink"), "trace-master")
            seen[name][idx] = True
            order = (0 if master == SOL else 2) + int(phase == "shrink")
            if phase == "shrink":
                t = np.array(step["fractions"])
                require(t.shape == idx.shape and np.all((t > 0) & (t <= 1)), "shrink")
                factor = (1.-t)[:, None]
        key = (HEADS.index(name), step["iteration"], order)
        require(last is None or last < key, "trace-order")
        last = key
        if phase != "fallback":
            expected = center + (first[idx]-center)*factor
            require(ci.identical(values, expected), "trace-displacement")
        after = first.copy()
        after[idx] = values
        current[name] = after
        yield step, idx, first, after
    for name in HEADS:
        require(ci.identical(current[name], heads[name].V64), "trace-end")
        require(ci.identical(seen[name], heads[name].contact), "trace-contact")


def read_row(raw, digest, batch, pose):
    doc, files = unpack(raw, digest)
    sid = pose["id"]
    require(doc["id"] == sid and doc["time"] == pose["time"], "sample")
    source = batch.surfaces[sid]
    current, heads = dict(source), {}
    for k in HEADS:
        s = replace(source[k], V=array(files, k+"/V"), ids=array(files, k+"/ids"))
        out = Result(s, array(files, k+"/V64"), array(files, k+"/contact"))
        validate(source[k], out, "transition")
        require(binding(out, pose) == doc["bindings"][k], "binding")
        heads[k], current[k] = out, s
    ci.check_junction(batch.manifest["topology"], pose, current)
    for k in (SOL, ci.ACH):
        source[k].check_input(current[k])
    slots, v = array(files, "slots"), array(files, "positions")
    require(not files and slots.dtype == "<i4" and slots.ndim == 1 and v.dtype == "<f8"
            and v.shape == (len(slots), 3) and np.isfinite(v).all(), "event-arrays")
    events, pos = [], 0
    for e in doc["events"]:
        end = pos + e["count"]
        require(pos < end <= len(slots), "event-length")
        events.append((e, slots[pos:end], v[pos:end]))
        pos = end
    require(pos == len(slots), "event-end")
    for _ in replay(source, heads, events):
        pass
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


GEOMETRY_SHA = "61e3cabfc89d48351d00af0a4a090a415f1d1717b1b92bbdd53cd884e0edff51"
CONTROL_SHA = "44f830cfe3cc58b819e4213116b59acfd5cc412cc6a5edb75f0fd561833e299b"
QA = dict(contract=CONTRACT, purpose="Five-record author handoff for independent QA and Anatomy",
          geometry_sha256=GEOMETRY_SHA, control_sha256=CONTROL_SHA, baseline=BASELINE,
          baseline_report_sha256=V3_REPORT)
MEMBERS = {"geometry.zip", "report.json", "control.json", "profiles.csv", "matched.png",
           "overview.png", "close.png", "README.txt", "CREDITS.txt"}


def check_qa(raw, digest):
    """Check the separate receipt before parsing the ZIP or any NPY member."""
    doc, files = unpack(raw, digest)
    require(doc == QA and files.keys() == MEMBERS, "qa-contents")
    require(sha(files["control.json"]) == CONTROL_SHA, "reference")
    for name in ("matched.png", "overview.png", "close.png"):
        require(files[name].startswith(b"\x89PNG\r\n\x1a\n"), "qa-png")
    batch, rows = read_geometry(files["geometry.zip"], GEOMETRY_SHA)
    report = json.loads(files["report.json"])
    require(report["binding"] == QA, "report-binding")
    for key in ("poses", "shape", "distribution"):
        records = report[key]
        require(set(records) == set(ci.POSES) and records["key154"] == records["hold154"],
                "report-records")
    return batch, rows, report, files


def read_qa(path, digest):
    return check_qa(Path(path).read_bytes(), digest)[:3]
