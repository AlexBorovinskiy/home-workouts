"""Reproduce the isolated par A/B automatic-seek render change from the private seek1 ZIP."""
import argparse
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import par_seek_camera as prev
from par_seek_camera import JS, REPORT, gate, ig, need, sha

CANDIDATE = "989b902c38ae54068daf6f3a9fe6e9b2b6b770f5a2c3c47391a8ef7b12086222"
VIEWER = "5a86150e68f74caf137b5a5c2fca9bb5d6a75c8df5e91bcb35b7a9e0d8dc23ba"
REPORT_SHA = "52b970d9212739e87e02a54e42792eada081f17965f41443abfd50bf5726b2e7"


def edits(z):
    js, report = z.read(JS), z.read(REPORT)
    need(sha(js) == prev.VIEWER and json.loads(report)["viewerSha256"] == prev.VIEWER, "seek1-viewer")
    js = ig.once(js, b"    const render = () => renderer.render(scene, camera);", b"""    let deferPresetSeek = false;
    const render = () => {
      if (!deferPresetSeek) renderer.render(scene, camera);
    };""")
    js = ig.once(js, b"""      applySample(0);
      if (activeView) setView(activeView);""", b"""      if (!activeView) return applySample(0);
      // Only this synchronous jump combines show, orbit change and setView.
      deferPresetSeek = true;
      try {
        applySample(0);
        setView(activeView);
      } finally {
        deferPresetSeek = false;
      }
      render();""")
    return {JS: js, REPORT: ig.once(report, prev.VIEWER.encode(), sha(js).encode())}


def verify(source, candidate):
    need(sha(source) == prev.CANDIDATE and sha(candidate) == CANDIDATE, "seek1-seek2")
    with zipfile.ZipFile(io.BytesIO(source)) as a, zipfile.ZipFile(io.BytesIO(candidate)) as b:
        need(len(set(a.namelist())) == len(a.namelist()) == 25 and a.namelist() == b.namelist()
             and a.testzip() is None and b.testzip() is None, "members")
        delta = edits(a)
        for name in a.namelist():
            need(b.read(name) == (delta[name] if name in delta else a.read(name)), "member/" + name)
        for name, pin in ((JS, VIEWER), (REPORT, REPORT_SHA), ("replay-data.js", prev.base.REPLAY),
                          ("shoulder-replay.js", prev.SECOND)):
            need(sha(b.read(name)) == pin, "pin/" + name)
        need(json.loads(b.read(REPORT)) == dict(json.loads(a.read(REPORT)), viewerSha256=VIEWER),
             "unexpected-report-change")
    return dict(seek1=prev.CANDIDATE, seek2=CANDIDATE, bytes=len(candidate), unchanged=23,
                changed={JS: VIEWER, REPORT: REPORT_SHA}, replayA=prev.base.REPLAY, replayB=prev.SECOND)


def create(source, dest):
    need(sha(source) == prev.CANDIDATE, "seek1")
    dest = dest.absolute()
    ig.private(dest)
    need(dest.suffix == ".zip", "zip-output")
    with zipfile.ZipFile(io.BytesIO(source)) as z:
        raw = ig.archive(source, edits(z))
    verify(source, raw)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        checked = Path(tmp) / "checked.zip"
        ig.save(checked, raw)
        os.link(checked, dest)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    cli.add_argument("seek1", type=Path)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--verify", type=Path)
    args = cli.parse_args()
    source = gate.pinned(args.seek1, prev.CANDIDATE, "seek1")
    if args.out:
        create(source, args.out)
    candidate = gate.pinned(args.out or args.verify, CANDIDATE, "seek2")
    print(json.dumps(verify(source, candidate), sort_keys=True))
