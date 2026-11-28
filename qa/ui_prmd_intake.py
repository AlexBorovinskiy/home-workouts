"""UI-PRMD Vicon intake: preserve raw surface markers, never label them joint centres."""
import argparse
import csv
import hashlib
import io
import json
import math
import statistics
import zipfile
from pathlib import Path, PurePosixPath

URL = "https://zenodo.org/records/23104965/files/Segmented%20Movements.zip?download=1"
MD5 = "7626dfdd0ceb3a7cebf9e1e0d0cb173f"
PAPER = "https://doi.org/10.3390/data3010002"
MARKERS = "LFHD RFHD LBHD RBHD C7 T10 CLAV STRN RBAK LSHO LUPA LELB LFRM LWRA LWRB LFIN RSHO RUPA RELB RFRM RWRA RWRB RFIN LASI RASI LPSI RPSI LTHI LKNE LTIB LANK LHEE LTOE RTHI RKNE RTIB RANK RHEE RTOE".split()
TRIAL = "m01_s02_e01"
def digest(path, kind):
    h = hashlib.new(kind)
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024*1024), b""):
            h.update(chunk)
    return h.hexdigest()

def parse(data):
    rows = []
    for line, row in enumerate(csv.reader(io.StringIO(data.decode("utf-8-sig"))), 1):
        if not row or not any(c.strip() for c in row):
            continue
        if len(row) == 118 and not row[-1].strip():
            row.pop()  # explicit final delimiter, not missing coordinates
        if len(row) != 117:
            raise ValueError(f"line {line}: expected 117 values, got {len(row)}")
        vals = [float(c) for c in row]
        if not all(math.isfinite(v) for v in vals):
            raise ValueError(f"line {line}: nonfinite coordinate")
        rows.append(dict(zip(MARKERS, (tuple(vals[i:i+3]) for i in range(0,117,3)))))
    if len(rows) < 2:
        raise ValueError("expected at least two frames")
    return rows

def stats(rows):
    result = {}
    for side in "LR":
        pairs = {}
        for a,b in (("KNE","ANK"),("HEE","TOE")):
            d = [math.dist(row[side+a], row[side+b]) for row in rows]
            pairs[a+"-"+b] = dict(min=min(d), max=max(d), median=statistics.median(d))
        result[side] = pairs
    return dict(frames=len(rows), durationS=(len(rows)-1)/100,
                zeroTriplets=sum(v==(0,0,0) for row in rows for v in row.values()),
                surfaceMarkerDistanceMM=result,
                axisRangesMM={m:[[min(row[m][i] for row in rows),max(row[m][i] for row in rows)] for i in range(3)] for m in MARKERS})

def selftest():
    data = (",".join(str(i+1) for i in range(117))+"\n")*2
    rows = parse(data.encode())
    assert rows[0]["LKNE"] == (85,86,87)
    assert rows[0]["RTOE"] == (115,116,117)
    assert stats(rows)["durationS"] == .01
    for bad in (b"1,2,3\n", data.replace("117","nan").encode()):
        try: parse(bad)
        except ValueError: pass
        else: raise AssertionError("invalid input accepted")
    print("synthetic parser tests PASS")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive",type=Path)
    p.add_argument("--out",type=Path,default=Path("qa-results/ui-prmd"))
    p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    if a.selftest: selftest()
    if a.archive is None:
        if not a.selftest: p.error("provide --archive or --selftest")
        return
    if digest(a.archive,"md5") != MD5:
        raise ValueError("archive checksum differs from published Zenodo MD5")
    with zipfile.ZipFile(a.archive) as z:
        def matches(n):
            parts=[v.lower() for v in PurePosixPath(n.replace(chr(92),"/")).parts]
            return "vicon" in parts and "positions" in parts and parts[-1] == TRIAL+"_positions.txt"
        names=[n for n in z.namelist() if matches(n)]
        if len(names)!=1:
            raise ValueError(f"expected exactly one Vicon positions member; found {names}; first entries: {z.namelist()[:20]}")
        raw=z.read(names[0])
    rows=parse(raw)
    a.out.mkdir(parents=True,exist_ok=True)
    report={"status":"RAW_INTAKE_ONLY","claim":"REF-SHANK-01","trial":TRIAL,
            "source":{"url":URL,"paper":PAPER,"license":"PDDL-1.0","version":"1.0",
                      "archiveMD5":MD5,"archiveSHA256":digest(a.archive,"sha256"),
                      "member":names[0],"memberSHA256":hashlib.sha256(raw).hexdigest(),
                      "sourceHeightM":1.80,"sampleRateHz":100,"positionUnits":"mm",
                      "coordinateAxes":None,"type":"Vicon optical surface markers"},
            "limitations":["No verified global axis mapping or anatomical joint-centre reconstruction",
                           "Marker distances are not bone lengths or true joint angles",
                           "No contact forces or confirmed framewise foot contact",
                           "No CT comparison or retargeting; not an anatomical acceptance test"],
            "markerOrder":MARKERS,"measurements":stats(rows)}
    (a.out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    (a.out/(TRIAL+"_positions.txt")).write_bytes(raw)
    print(json.dumps({k:report["measurements"][k] for k in ("frames","durationS","zeroTriplets","surfaceMarkerDistanceMM")},indent=2))
if __name__ == "__main__": main()
