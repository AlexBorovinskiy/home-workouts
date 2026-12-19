"""Actual C clocks for checking the assembled viewer. No deformation or synthetic clocks."""
from bisect import bisect_right
import json
from zipfile import ZipFile

from pop53_pins import HEADS, PIN, W_ZIP, canonical, put
from prepare import Capture, Path, at, ci, key, os, private, require, sha
from timeline import HOLD, interval


def samples(cap):
    registry = {}
    def add(t, label):
        index = bisect_right([p[0] for p in cap.clock], t)-1
        if t not in registry:
            registry[t] = at(cap.clock,index,t,label)
    for i, pair in enumerate(cap.clock):
        add(pair[0],key(i))
        if i<308:
            mid = interval(cap.clock,i,128)
            add(mid.time,mid.id)
    for i, t in enumerate(HOLD):
        add(t, f"h{i}")
    w = Path(os.environ["W53"])
    require(sha(w.read_bytes()) == W_ZIP, "window reference")
    with ZipFile(w) as z:
        doc = json.loads(z.read("manifest.json"))
        poses = {p["id"]:p for p in doc["poses"]}
        old = json.loads(z.read("views.json"))
        for view in old.values():
            for s in view["times"]:
                add(poses[s]["time"],s)
    for j,t in enumerate((1.234567,1.999999,2.500001,3.265433)):
        add(t, f"manual{j}")
    seq = [registry[t] for t in sorted(registry)]
    require(sum(s.kind=="key" for s in seq)==309 and sum(s.id.startswith("m") and not
        s.id.startswith("manual") for s in seq)==308 and len(seq)==639, "sweep")
    return seq


def capture_source():
    return Capture(Path(os.environ["M04_C"]),ci.load_bytes(Path(os.environ["C_BASE"]).read_bytes()))


def effective(cap, seq, numbers):
    """Use the input's actual decimal conversion, including for the independent C export."""
    rows = []
    for s,t in zip(seq,numbers,strict=True):
        if s.kind in ("key","hold"):
            require(t==s.time,"key or hold rounded")
            # Playwright can return -0.0 for JS number 0. pose() clamps it to positive zero.
            t=s.time
        require(abs(s.time-t)<1.e-14,"slider changed sample")
        sid = s.id+".slider" if s.id=="m120" and s.time!=t else s.id
        item = at(cap.clock,s.index,t,sid)
        require(item.kind==s.kind and (not rows or rows[-1].time<t), "slider crossed boundary")
        rows.append(item)
    return rows


if __name__=="__main__":
    seq = samples(capture_source())
    print(len(seq), [x.id for x in seq if x.kind=="interpolated" and not x.id.startswith("m")])
