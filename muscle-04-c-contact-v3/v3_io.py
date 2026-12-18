"""Pinned C source and read-only five-pose v3 records. No method imports or runs."""
from dataclasses import replace
from io import BytesIO
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "muscle-04-c-contact-pilot"))
from adapter import EXPORT, GL, GM, HEADS, SOL, ci, contact_mask, require, sha
from pilot_data import Result, validate
from export_c import npy, pack, private_path

METHOD = "0c389ab3b567868916a339364048960c83962b74"
BLOBS = {
    "pair_contact.py": "85f28b1c6e3285a5d0bf056d6b8b6fd22870c10007df1e0a96a405b0bac2db3d",
    "triceps_contact.py": "d7f61062ce114fa4778871b9e10a037b89e45370822149ea4246d93db44f8f0d",
    "winding.c": "53bd81f90ad792413d68a82ff93c46f90d6fa482ae0e75ea2ea48b6a878fbb1b",
    "crossings.py": "5e3d956b91411ac8d31e171dd5919a6ad5a2782436ca6cf167965e65655ba051",
}
BASELINE = "76ee454f64eee882a958f28f659daee508551af6"
PRIOR_SHA = "11c886f55be2c70e7c12331090379ccbe67c87daa4ea0b0cf49d4280bb2b01ad"
PRIOR_REPORT = "71eb586bd1133f9ea9a3bf0a39cab6f20124c1f2afe23af663e85b87c1df88fc"
SCHEMA = "muscle-04/exact-c-0c389ab-5poses-v1"
CONTRACT = dict(schema=SCHEMA, method=METHOD, method_sha256=BLOBS, export=EXPORT,
                source_sha256=ci.SAMPLE_SHA256, archive_sha256=ci.C_ZIP,
                order=list(ci.BELLIES), poses=list(ci.POSES), space=ci.SPACE,
                correction="GM/GL contact through count-2. Radial only outside junction on untouched slots.",
                inherited="SOL, ACH, F, C and masks from the verified C sample. Original IDs carried.",
                emulated_rim=False, force=None, registration=None, player=False)


def prior_bytes(path):
    """Read only the hash-pinned archived comparison report. No v2 geometry."""
    raw = Path(path).read_bytes()
    require(sha(raw) == PRIOR_SHA, "prior-archive")
    with ZipFile(BytesIO(raw)) as z:
        report = z.read("report.json")
    require(sha(report) == PRIOR_REPORT, "prior-report")
    return report


def publish(raw, destination):
    private_path(destination)
    with TemporaryDirectory(dir=destination.parent) as tmp:
        staged = Path(tmp) / "checked.zip"
        with staged.open("xb") as f:
            os.fchmod(f.fileno(), 0o600)
            f.write(raw)
        require(staged.read_bytes() == raw, "write-readback")
        os.link(staged, destination)
    print(destination.name, len(raw), sha(raw), flush=True)


def unpack(raw, digest):
    require(sha(raw) == digest, "receipt")
    with ZipFile(BytesIO(raw)) as z:
        doc = json.loads(z.read("manifest.json"))
        require(doc["contract"] == CONTRACT, "contract")
        hashes = doc.pop("files_sha256")
        require(z.namelist() == sorted([*hashes, "manifest.json"]), "members")
        files = {name: z.read(name) for name in hashes}
    require(all(sha(files[k]) == d for k, d in hashes.items()), "member-digest")
    return doc, files


def binding(out, pose):
    s = out.surface
    preamble = [SCHEMA, METHOD, pose["binding_sha256"][s.mesh], s.binding(pose)]
    return sha(ci.canonical(preamble) + out.V64.tobytes() + out.contact.tobytes())


def save_row(pose, heads, stats, trace):
    """Keep a sparse journal of actual changed slots and their new binary64 positions."""
    files, bindings = {}, {}
    for name, out in heads.items():
        for key, arr in out.fields().items():
            files[f"{name}/{key}.npy"] = npy(arr)
        bindings[name] = binding(out, pose)
    events = []
    for step, ids, positions in trace:
        events.append(dict(step, count=len(ids)))
    files["updates/slots.npy"] = npy(np.concatenate([x[1] for x in trace])
                                     if trace else np.empty(0, "<i4"))
    files["updates/positions.npy"] = npy(np.concatenate([x[2] for x in trace])
                                         if trace else np.empty((0, 3), "<f8"))
    return pack(files, dict(contract=CONTRACT, id=pose["id"], time=pose["time"],
                            stats=stats, bindings=bindings, events=events))


def array(files, path):
    data = np.load(BytesIO(files.pop(path + ".npy")), allow_pickle=False)
    return np.frombuffer(data.tobytes(), data.dtype).reshape(data.shape)


def replay(source, events, heads):
    """Replay recorded writes only. This function has no access to a solver."""
    current = {k: source[k].V.astype("<f8") for k in HEADS}
    seen = {k: np.zeros_like(heads[k].contact) for k in HEADS}
    for event, idx, values in events:
        name = event["mesh"]
        src = source[name]
        require(0 < len(idx) <= len(src.V) and idx.min() >= 0 and idx.max() < len(src.V)
                and np.all(np.diff(idx) > 0), "trace-slot")
        phase, master = event["phase"], event["master"]
        require(phase in ("vertex", "facet", "reverse", "radial")
                and 1 <= event["iteration"] <= 16, "trace-phase")
        allowed = contact_mask(src)
        if phase == "radial":
            require(master is None, "radial-master")
            allowed &= ~src.junction & ~seen[name]
        else:
            require(master in ((SOL,) if name == GM else (SOL, GM)), "master")
            require(heads[name].contact[idx].all(), "trace-contact")
            seen[name][idx] = True
        require(allowed[idx].all(), "trace-fixed")
        before = current[name]
        after = before.copy()
        after[idx] = values
        current[name] = after
        yield event, before, after
    for k in HEADS:
        require(ci.identical(current[k], heads[k].V64), "trace-end")
        require(ci.identical(seen[k], heads[k].contact), "trace-contact-end")


def read_row(raw, digest, batch, pose):
    doc, files = unpack(raw, digest)
    sid = pose["id"]
    require(doc["id"] == sid and doc["time"] == pose["time"], "pose")
    source = batch.surfaces[sid]
    current, heads = dict(source), {}
    for name in HEADS:
        s = replace(source[name], V=array(files, name + "/V"), ids=array(files, name + "/ids"))
        r = Result(s, array(files, name + "/V64"), array(files, name + "/contact"))
        # Reuse only the v2 adapter's read-only validation rule for unlocked transition slots.
        validate(source[name], r, "transition")
        require(binding(r, pose) == doc["bindings"][name], "result-binding")
        current[name], heads[name] = s, r
    ci.check_junction(batch.manifest["topology"], pose, current)
    for name in (SOL, ci.ACH):
        source[name].check_input(current[name])
    slots, values = array(files, "updates/slots"), array(files, "updates/positions")
    require(not files and slots.dtype == "<i4" and slots.ndim == 1
            and values.dtype == "<f8" and values.shape == (len(slots), 3)
            and np.isfinite(values).all(), "trace-data")
    events, offset = [], 0
    for event in doc["events"]:
        end = offset + event["count"]
        require(offset < end <= len(slots), "trace-size")
        events.append((event, slots[offset:end], values[offset:end]))
        offset = end
    require(offset == len(slots), "trace-length")
    for _ in replay(source, events, heads):
        pass
    return current, heads, events, doc["stats"]


def validate_hold(rows):
    low, hold = rows["key154"], rows["hold154"]
    for k in ci.NAMES:
        for field in (*ci.STATIC, *ci.DYNAMIC):
            require(ci.identical(getattr(low[0][k], field), getattr(hold[0][k], field)), "hold")
    for k in HEADS:
        for field in ("V64", "contact"):
            require(ci.identical(getattr(low[1][k], field), getattr(hold[1][k], field)), "hold-solve")
    require(low[3] == hold[3] and len(low[2]) == len(hold[2]), "hold-history")
    for a, b in zip(low[2], hold[2], strict=True):
        require(a[0] == b[0] and ci.identical(a[1], b[1]) and ci.identical(a[2], b[2]),
                "hold-history")


def read_geometry(raw, digest):
    doc, files = unpack(raw, digest)
    batch = ci.load_bytes(files.pop("base.zip"))
    rows = {}
    for pose in batch.manifest["poses"]:
        sid = pose["id"]
        rows[sid] = read_row(files.pop(sid+".zip"), doc["rows"][sid], batch, pose)
    require(not files, "geometry-files")
    validate_hold(rows)
    return batch, rows


GEOMETRY_SHA = "8074c95064f901e30f15eda1e3c96a05238254fe801aad65bd56708ac8301915"
QA = dict(contract=CONTRACT, purpose="REVISE/author diagnostics only", geometry_sha256=GEOMETRY_SHA,
          baseline=BASELINE, prior_sha256=PRIOR_SHA, prior_report_sha256=PRIOR_REPORT)
QA_MEMBERS = {"geometry.zip", "report.json", "prior-report.json", "sections.png",
              "first.png", "CREDITS.txt", "README.txt"}


def check_qa(raw, digest):
    """The caller must supply the private file and a separate trusted whole-package digest."""
    doc, files = unpack(raw, digest)
    require(doc == QA and files.keys() == QA_MEMBERS, "qa-contents")
    require(sha(files["prior-report.json"]) == PRIOR_REPORT, "prior-report")
    for name in ("sections.png", "first.png"):
        require(files[name].startswith(b"\x89PNG\r\n\x1a\n"), "qa-png")
    batch, rows = read_geometry(files["geometry.zip"], GEOMETRY_SHA)
    report = json.loads(files["report.json"])
    require(report["binding"] == QA and set(report["poses"]) == set(ci.POSES)
            and report["poses"]["key154"] == report["poses"]["hold154"], "qa-report")
    return batch, rows, report, files


def read_qa(path, digest):
    return check_qa(Path(path).read_bytes(), digest)[:3]
