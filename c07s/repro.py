"""Local QA harness for a single immutable c07s delivery. Stdout is scalar JSON."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
BUILD = "e2ff8610f7ae7a05cd8df418d4fe26fcaa8c7ca2"
ZIP = "4ed958ad87af63d93f3b952bd9983042b554972ccf9127e204ef995b795ccc35"
MANIFEST = "797af5b24fbc2a721998a72946dedf3d27822133eebc33c97f35683d3cd4544f"
# Same mesh slots as audit.py: humeri, capitates, L1 through L5.
UPPER = {"shoulder": [42,72], "hand": [45,75], "lumbar": list(range(102,107))}


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def pinned(path, digest):
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == digest, path.name + " SHA-256 mismatch")
    return raw


def summarize(raw, manifest, root):
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        js = archive.read("replay-data.js")
    frames = json.loads(js[js.index(b"{"):js.rindex(b"}")+1])["frames"]
    run = json.loads((root/"browser.json").read_text())
    samples = json.loads((root/"real.json").read_text())
    refs = manifest["browserProbes"]
    require(run["zipSha256"] == ZIP and len(samples) == len(refs), "Probe identity mismatch")
    standing = frames[0]["matrices"]
    bottom = frames[240]["matrices"]
    planted = manifest["plantedMeshes"]
    rows = []
    for s, ref in zip(samples, refs, strict=True):
        t, depth, m = s["playbackTime"], s["depthMm"], s["matrices"]
        require(abs(t-ref["t"]) < 1e-12 and abs(depth-ref["depthMm"]) < 1e-8,
                f"Time or depth mismatch at {t}")
        hold = frames[240]["t"] <= t <= frames[240]["holdUntil"]
        fixed = all(m[i] == standing[i] for i in planted)
        require(fixed and (not hold or m == bottom), f"Plant or hold mismatch at {t}")
        key = 240 if hold else next((i for i,f in enumerate(frames) if f["t"] == t), None)
        row = dict(t=t, depthMm=depth, hold=hold, equalsBottom=m == bottom,
                   forefeetFixed=fixed, equalsStanding=m == standing)
        if key is not None:
            expected = frames[key]["matrices"]
            match = {name: all(m[i] == expected[i] for i in ids) for name,ids in UPPER.items()}
            require(all(match.values()), f"Upper transform mismatch at {t}")
            row.update(key=key, upperMatchesKey=match)
        rows.append(row)
    require(rows[-1]["equalsStanding"] and rows[-1]["t"] == 4.5, "Return mismatch")
    return dict(build=BUILD, zipSha256=ZIP, manifestSha256=MANIFEST,
                browser=run["browser"], renderer=run["renderer"], entry=run["entry"],
                wallClockEnd=run["wallClockEnd"], externalRequests=run["externalRequests"],
                plantedCount=len(planted), samples=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", type=Path)
    args = parser.parse_args()
    manifest = json.loads(pinned(HERE/"manifest.json", MANIFEST))
    require(manifest["browser"]["zipSha256"] == ZIP, "Manifest delivery mismatch")
    raw = pinned(args.zip, ZIP)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        # Only the verified bytes go to the browser, even if the input path changes.
        copy = root/"c07s.zip"
        copy.write_bytes(raw)
        subprocess.run([sys.executable, "-I", str(HERE/"browser.py"), str(copy),
                        str(root), "--exact-only"], check=True, stdout=sys.stderr)
        result = summarize(raw, manifest, root)
    print(json.dumps(result, allow_nan=False, separators=(",",":")))


if __name__ == "__main__":
    main()
