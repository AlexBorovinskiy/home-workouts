"""Reproduce or check the private par A/B seek-framing experiment from the original ZIP."""
import argparse
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from par_coupled import COMPARISON, SECOND, base, gate, ig, need, sha

ORIGINAL_VIEWER = "04e0926fbe400594ea5615123f13c99175dd6a50f53355adac24e9ce1e2c7a5a"
VIEWER = "19e18c51b8bff764eed54692afa6eb6b3a29bcf75e055d3e0fb854e0f947041c"
CANDIDATE = "bdb6374c242e1d602827a236a3959d44253951958b1f2d78dfe0002cda25efe7"
JS, REPORT = "par-viewer.js", "shoulder-report.json"


def edits(z):
    old, report = z.read(JS), z.read(REPORT)
    need(sha(old) == ORIGINAL_VIEWER and json.loads(report)["viewerSha256"] == ORIGINAL_VIEWER,
         "original-viewer")
    # Only the jump callback. Never refit when switching tracks, during tick, or after orbit/zoom.
    line = b"      applySample(0);\n"
    js = ig.once(old, line, line + b"      if (activeView) setView(activeView);\n")
    need(sha(js) == VIEWER, "seek-viewer")
    return {JS: js, REPORT: ig.once(report, ORIGINAL_VIEWER.encode(), VIEWER.encode())}


def verify(original, candidate):
    need(sha(original) == COMPARISON and sha(candidate) == CANDIDATE, "zip-pair")
    with zipfile.ZipFile(io.BytesIO(original)) as a, zipfile.ZipFile(io.BytesIO(candidate)) as b:
        need(len(set(a.namelist())) == len(a.namelist()) == 25 and a.namelist() == b.namelist()
             and a.testzip() is None and b.testzip() is None, "members")
        changes = edits(a)
        for name in a.namelist():
            expected = changes[name] if name in changes else a.read(name)
            need(b.read(name) == expected, "member/" + name)
        for name, pin in (("replay-data.js", base.REPLAY), ("shoulder-replay.js", SECOND)):
            need(sha(b.read(name)) == pin, "replay/" + name)
        need(json.loads(b.read(REPORT)) == dict(json.loads(a.read(REPORT)), viewerSha256=VIEWER),
             "report-drift")
    return dict(original=COMPARISON, candidate=CANDIDATE, bytes=len(candidate), viewer=VIEWER,
                unchanged=23, modified=sorted(changes), replayA=base.REPLAY, replayB=SECOND)


def create(original, path):
    dest = path.absolute()
    ig.private(dest)
    need(dest.suffix == ".zip", "zip-output")
    with zipfile.ZipFile(io.BytesIO(original)) as z:
        changes = edits(z)
    raw = ig.archive(original, changes)
    verify(original, raw)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        checked = Path(tmp)/"checked.zip"
        ig.save(checked, raw)
        os.link(checked, dest)  # Never replace the source or another result.


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("original", type=Path)
    m = p.add_mutually_exclusive_group(required=True)
    m.add_argument("--out", type=Path)
    m.add_argument("--verify", type=Path)
    args = p.parse_args()
    source = gate.pinned(args.original, COMPARISON, "original")
    if args.out:
        create(source, args.out)
    print(json.dumps(verify(source, gate.pinned(args.out or args.verify, CANDIDATE, "candidate")),
                     sort_keys=True))
