"""Screen measured UI-PRMD surface-marker repetitions; no joint-center inference."""
import argparse
import csv
import hashlib
import io
import json
import math
import re
import zipfile
from pathlib import Path

MD5 = "7626dfdd0ceb3a7cebf9e1e0d0cb173f"
HZ = 100
PELVIS = (24, 25, 26, 27)
FEET = (32, 33, 38, 39)

def proxy(raw):
    out = []
    rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
    blank = [i for i, row in enumerate(rows) if not row or not any(v.strip() for v in row)]
    if blank:
        raise ValueError(f"blank rows={len(blank)}; first zero-based row={blank[0]}; timing not inferred")
    for row in rows:
        if len(row) == 118 and not row[-1].strip():
            row.pop()
        if len(row) != 117:
            raise ValueError("expected 117 coordinates")
        vals = list(map(float, row))
        if not all(map(math.isfinite, vals)):
            raise ValueError("nonfinite coordinate")
        if any(vals[3*(m-1):3*m] == [0,0,0] for m in PELVIS+FEET):
            raise ValueError("zero marker triplet; inspect missingness")
        out.append(sum(vals[3*m-1] for m in PELVIS)/4 -
                   sum(vals[3*m-1] for m in FEET)/4)
    return out

def summarize(z):
    if len(z) < 11:
        raise ValueError("need 11 frames for endpoint velocity")
    b = min(range(len(z)), key=z.__getitem__)
    return dict(frames=len(z), durationS=(len(z)-1)/HZ,
                startMM=z[0], endMM=z[-1], bottomMM=z[b],
                bottomIndex=b, bottomTimeS=b/HZ,
                endpointDeltaMM=z[-1]-z[0],
                startVelocityMMs=(z[10]-z[0])*HZ/10,
                endVelocityMMs=(z[-1]-z[-11])*HZ/10)

def screen(path):
    h = hashlib.md5()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1048576), b""):
            h.update(chunk)
    if h.hexdigest() != MD5:
        raise ValueError("archive MD5 mismatch")
    results = []
    with zipfile.ZipFile(path) as z:
        for name in sorted(z.namelist()):
            parts = name.replace(chr(92), "/").lower().split("/")
            if not ("vicon" in parts and "positions" in parts and
                    re.fullmatch(r"m01_s02_e\d+_positions\.txt", parts[-1])):
                continue
            raw = z.read(name)
            item = dict(member=name, sha256=hashlib.sha256(raw).hexdigest())
            try:
                item.update(summarize(proxy(raw)))
            except ValueError as e:
                item["error"] = str(e)
            results.append(item)
    if not results:
        raise ValueError("no matching trials")
    return dict(sourceVersion="1.0", archiveMD5=MD5, sampleRateHz=HZ,
                provenance="measured optical surface markers",
                verticalAxis="candidate +Z; calibration unverified",
                endpointVelocityWindowS=0.1, trials=results,
                acceptance="NOT TESTED; no joint centers or contact inference")

def selftest():
    z = [100-i for i in range(11)] + [91+i for i in range(10)]
    s = summarize(z)
    assert s["bottomIndex"] == 10 and s["endpointDeltaMM"] == 0
    assert s["startVelocityMMs"] == -100 and s["endVelocityMMs"] == 100
    row = [1.0]*117
    for m in PELVIS:
        row[3*m-1] = 101
    assert proxy((",".join(map(str,row))+"\n").encode()) == [100]
    line = ",".join(map(str, row))
    try:
        proxy((line + "\n\n" + line + "\n").encode())
    except ValueError as e:
        assert "blank rows=1; first zero-based row=1" in str(e)
    else:
        raise AssertionError("missing frame silently compressed")
    print("synthetic arithmetic and gap rejection tests PASS")

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive", type=Path)
    p.add_argument("--selftest", action="store_true")
    a = p.parse_args()
    if a.selftest:
        selftest()
    if a.archive:
        print(json.dumps(screen(a.archive), indent=2))
    elif not a.selftest:
        p.error("provide --archive or --selftest")
