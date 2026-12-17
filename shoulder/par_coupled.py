"""Build and verify the private 571-key par comparison. See PAR_COUPLED.md."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import zipfile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent/"bs3soft")]
import par_base as base
import par_player as ui
from par_preflight import ig, need, sha, src
from par_base import gate

BIND = HERE/"par_binding.json"
BIND_SHA = "897820ba198dac3e96e984b623cc9ff719bbdbe1b5c2e9329745bb4f10acc4e9"
BINDING = src.parse(gate.pinned(BIND, BIND_SHA, "binding"))
PAYLOAD_SIZE = 2191786
COMPARISON = "b299cf2aba10c4fe4657d0c5df3a1f7fa82026c2eedfa4c204f16dc3d4367d40"
SECOND = "69deacda28a168d7d07e015e8d9882bb394ceaee33ac492a90e56aadc2840cae"
KEYS, HOLD = 571, 285
PARTS = {"par-viewer.js", "shoulder-switch.js", "shoulder-replay.js", "shoulder-report.json",
         "START-RU.txt", "base.html"}
BASE_FILES = {*src.SCRIPT_NAMES, "index.html", "mvp-report.json", "THREE-MIT-LICENSE.txt"}


def inputs(archive, row):
    os.environ["GIT_NO_LAZY_FETCH"] = "1"
    for name, expected in (("shoulder/par_preflight.py", base.HELPERS["shoulder/par_preflight.py"]),
                           ("shoulder/integrate.py", base.HELPERS["shoulder/integrate.py"]),
                           ("bs3soft/par_base.py", "a028a237c642a19f777e7a51729c940e5618dee4")):
        raw = (HERE.parent/name).read_bytes()
        need(hashlib.sha1(b"blob %d\0" % len(raw)+raw).hexdigest() == expected, "helper-pin/"+name)
    raw = gate.pinned(archive, base.ZIP, "base-zip")
    payload = gate.pinned(row, BINDING["coupledSha256"], "coupled")
    need(len(raw) == 50742614 and len(payload) == PAYLOAD_SIZE, "size")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        need(set(z.namelist()) == BASE_FILES and len(z.namelist()) == len(BASE_FILES)
             and z.testzip() is None, "base-entries")
        js = z.read("replay-data.js")
        need(sha(js) == base.REPLAY == BINDING["replaySha256"], "base-replay")
    # Check the exact in-memory snapshots. No second read of a caller-controlled path.
    with tempfile.TemporaryDirectory(prefix="par-gate-") as d:
        replay, coupled = Path(d)/"replay-data.js", Path(d)/"row.json"
        ig.save(replay, js)
        ig.save(coupled, payload)
        receipt = gate.check(SimpleNamespace(stage="bundle", manifest=base.MANIFEST, sha256=base.SHA,
                             binding=BIND, binding_sha256=BIND_SHA, replay=replay, coupled=coupled))
    need(receipt["status"] == "BUNDLE_INPUTS_VERIFIED" and receipt["keys"] == KEYS
         and receipt["holdKey"] == HOLD and receipt["clockSha256"] == base.CLOCK, "preflight")
    return SimpleNamespace(raw=raw, replay=src.unpack(js), doc=src.parse(payload), receipt=receipt)


def deltas(doc):
    """The existing partition maps 18 world deltas to 115 slots. No additional reflection."""
    groups = np.empty((KEYS, len(ig.GROUPS), 16))
    for i, f in enumerate(doc["frames"]):
        d = f["delta"]
        for j, (path, _) in enumerate(ig.GROUPS):
            groups[i, j] = d[path[0]] if len(path) == 1 else d[path[0]][path[1]]
    result = np.broadcast_to(np.eye(4).reshape(16), (KEYS,160,16)).copy()
    for j, (_, slots) in enumerate(ig.GROUPS):
        result[:,slots] = groups[:,j,None,:]
    D = src.matrices(result)
    need(np.array_equal(D[0], D[-1]) and np.allclose(D[0], np.eye(4), atol=1e-9, rtol=0), "delta-closure")
    for side in ig.SIDES.values():
        for key in ("C", "S", "H"):
            need(not np.array_equal(D[:,side[key][0]], D[:,src.T]), "missing-relative-"+key)
    return D


def companion(v):
    a = v.replay
    fs = a["frames"]
    before = src.matrices([f["matrices"] for f in fs])
    after = deltas(v.doc) @ before
    rows = []
    for i, (f, g) in enumerate(zip(fs, v.doc["frames"], strict=True)):
        matrices = [m if j in ig.FROZEN else after[i,j].T.ravel().tolist()
                    for j,m in enumerate(f["matrices"])]
        rows.append({**f, **{k:g[k] for k in ig.AXES}, "matrices":matrices})
    provenance = dict(a["inputProvenance"], shoulder=BINDING)
    return ig.PREFIX + ig.encode(dict(a, frames=rows, sourceCommit=BINDING["generator"],
                                      inputProvenance=provenance)) + b";\n"


def audit(v, alternate):
    """Read back by group and slot from the serialized companion, independently of expansion."""
    a, b = v.replay, src.unpack(alternate)
    expected = dict(a, frames=b["frames"], sourceCommit=BINDING["generator"],
                    inputProvenance=dict(a["inputProvenance"], shoulder=BINDING))
    need(b == expected, "companion-provenance")
    af, bf = a["frames"], b["frames"]
    gate.match_clock(bf, [ig.timing(f) for f in af])
    for f, g, row in zip(af, bf, v.doc["frames"], strict=True):
        need(g == {**f, **{k:row[k] for k in ig.AXES}, "matrices":g["matrices"]}, "channel-mismatch")
    x, y = (src.matrices([f["matrices"] for f in fs]) for fs in (af, bf))
    need(np.array_equal(x[:,ig.FROZEN], y[:,ig.FROZEN]), "protected-change")
    need(np.array_equal(x[0], x[-1]) and np.array_equal(y[0], y[-1]), "cycle-open")
    seen, changed = list(ig.FROZEN), {}
    for path, slots in ig.GROUPS:
        entries = [f["delta"][path[0]] for f in v.doc["frames"]]
        if len(path) == 2:
            entries = [t[path[1]] for t in entries]
        D = np.array(entries).reshape(KEYS,4,4).transpose(0,2,1)
        seen.extend(slots)
        for j in slots:
            need(np.array_equal(D @ x[:,j], y[:,j]), "world-composition/"+"/".join(path))
        changed["/".join(path)] = int(np.any(x[:,slots] != y[:,slots], axis=(1,2,3)).sum())
    need(sorted(seen) == list(range(160)) and all(changed.values()), "slot-coverage")
    return dict(matrixPairs=KEYS*160, protectedPairs=KEYS*len(ig.FROZEN),
                changedPairs=int(np.any(x != y, axis=(2,3)).sum()), changedKeysByGroup=changed,
                stanceMaxAbs=float(np.abs(x[0]-y[0]).max()))


def assets(v, alternate):
    proof = audit(v, alternate)
    with zipfile.ZipFile(io.BytesIO(v.raw)) as z:
        original = z.read("index.html")
        html = ui.index(original, base.TITLE)
        viewer = ui.viewer(z.read("viewer.js"), base.soft.VIEWER)
    switch = ui.switch()
    manifest = dict(schema="motion01.par-shoulder/1", kind="sensitivity", binding=BINDING,
                    preflight=v.receipt, baseZipSha256=base.ZIP, baseReplaySha256=base.REPLAY,
                    companionReplaySha256=sha(alternate), baseViewerSha256=base.soft.VIEWER,
                    viewer="par-viewer.js", viewerSha256=sha(viewer), entrySha256=sha(html),
                    switchSha256=sha(switch), originalIndex="base.html", checks=proof,
                    status="Diagnostic sensitivity. No registration, contact, balance or release approval.")
    return {"index.html":html}, {"base.html":original, "par-viewer.js":viewer,
            "shoulder-replay.js":alternate, "shoulder-switch.js":switch,
            "shoulder-report.json":ig.encode(manifest), "START-RU.txt":ui.START}, manifest


def verify(v, raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as out, zipfile.ZipFile(io.BytesIO(v.raw)) as original:
        need(len(out.namelist()) == len(BASE_FILES|PARTS) and set(out.namelist()) == BASE_FILES|PARTS
             and out.testzip() is None, "comparison-entries")
        for name in original.namelist():
            need(out.read("base.html" if name == "index.html" else name) == original.read(name),
                 "base-member-changed")
        replace, add, meta = assets(v, out.read("shoulder-replay.js"))
        need(all(out.read(k) == content for k,content in {**replace,**add}.items()), "assets")
    need(meta["companionReplaySha256"] == SECOND, "companion-replay-pin")
    need(len(raw) == 56131062 and sha(raw) == COMPARISON, "comparison-zip-pin")
    return dict(zipSha256=COMPARISON, zipBytes=len(raw), replaySha256=SECOND,
                viewerSha256=meta["viewerSha256"], baseMembers=len(BASE_FILES),
                status=v.receipt["status"], **meta["checks"])


def run(archive, row, out=None, existing=None):
    if out is not None:
        ig.private(out.absolute())
        need(out.suffix == ".zip", "private-zip-required")
    v = inputs(archive, row)
    if existing is not None:
        return verify(v, existing.read_bytes())
    replace, add, _ = assets(v, companion(v))
    raw = ig.archive(v.raw, replace, add)
    result = verify(v, raw)
    if out is not None:
        with tempfile.TemporaryDirectory(dir=out.absolute().parent) as d:
            tmp = Path(d)/"verified.zip"
            ig.save(tmp, raw)
            os.link(tmp, out)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("base_zip", type=Path)
    parser.add_argument("coupled_json", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--out", type=Path)
    mode.add_argument("--verify", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(run(args.base_zip, args.coupled_json, args.out, args.verify), sort_keys=True))
    except (OSError, ValueError, KeyError, IndexError, TypeError, src.Unknown,
            subprocess.CalledProcessError, zipfile.BadZipFile) as exc:
        parser.error(str(exc) if isinstance(exc, src.Unknown) else type(exc).__name__)
