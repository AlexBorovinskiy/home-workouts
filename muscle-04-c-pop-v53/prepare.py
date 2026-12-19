"""Produce only the exact key corrections consumed by this build. Never run an old method."""
from base64 import b64encode
from concurrent.futures import ProcessPoolExecutor
from io import BytesIO
import json
import multiprocessing as mp
import os
from pathlib import Path
import sys
from time import monotonic

import numpy as np

from pop53_pins import HERE, METHOD, PIN, SCOPE, W_ZIP, private, put, require, sha, canonical, parents
sys.path.insert(0, str(HERE.parent/"muscle-04-c-v53-windows"))
from grid53 import METHOD as UPSTREAM, ci, HEADS, SOL, key, at
from capture_cycle import Capture
from cycle_io import same_input
from read53 import Windows53
from producer53 import producer, preflight


def compatible(w, p, surfaces):
    """Both the signed record and every field consumed by the operator have to match."""
    sid = p["id"]
    require(sid in w.poses and p == {k: w.poses[sid][k] for k in p}, "archived pose not identical")
    for k in ci.NAMES:
        a = w.surface(sid, k, "C")
        obj = surfaces[k]
        require(a["count"] == obj.count and all(ci.identical(a[f], getattr(obj, f))
                for f in (*ci.STATIC, *ci.DYNAMIC)), "archived arrays not identical")


def check_output(surfaces, values):
    require(values.shape == (2, 2562, 3) and values.dtype == np.dtype("<f8")
            and np.isfinite(values).all(), "result format")
    for k, row in zip(HEADS, values, strict=True):
        obj = surfaces[k]
        lock = obj.fixed_rim | obj.cap | (obj.ids[:, 2] < 0)
        require(ci.identical(row[lock], obj.V[lock].astype(float)), "protected point")


def fresh(tc, surfaces, p):
    result = tc.run_key(surfaces, p, None, order_control=False)
    require(tuple(result["fin"]) == ci.BELLIES, "order")
    for k, row in result["fin"].items():
        obj = surfaces[k]
        require(obj.count == row["count"] and all(ci.identical(row[f], getattr(obj, f))
                for f in (*ci.STATIC, "C")), "topology")
        if k == SOL:
            require(ci.identical(row["V"], obj.V.astype(float)), "SOL")
    return np.stack([result["fin"][k]["V"] for k in HEADS])


def one(i):
    root, batch, tc, prior = _ctx
    p = batch.manifest["poses"][i]
    sid, digest = p["id"], p["input_sha256"]
    surfaces = batch.surfaces[sid]
    token = root/(sid+".begun")
    entry = root/(sid+".json")
    path = root/(sid+".npy")
    identity = dict(input=digest, pins=PIN, id=sid, reused=sid in prior)
    start = monotonic()
    if not entry.exists():
        put_new = canonical(identity)
        with token.open("xb") as stream:
            stream.write(put_new)
        values = prior[sid] if sid in prior else fresh(tc, surfaces, p)
        check_output(surfaces, values)
        buf = BytesIO()
        np.save(buf, values, allow_pickle=False)
        out = put(path, buf.getvalue())
        put(entry, canonical(dict(identity, output=out)))
    row = json.loads(entry.read_bytes())
    require(token.read_bytes() == canonical(identity) and
            row == dict(identity, output=sha(path.read_bytes())), "existing receipt")
    print(sid, "archived" if sid in prior else "computed", round(monotonic()-start, 1), flush=True)
    return row


def precheck(w):
    """Actual times between keys in the existing v5.3 record. Never synthesize mid-pose geometry."""
    motion = json.loads(w.files["motion.json"])["interpolation"]["v53"]
    require(motion["count"]["nonanchors"] == 288, "control grid")
    worst = {}
    for k in HEADS:
        peak = 0.
        for s in w.common:
            p = w.poses[s]
            if p["kind"] != "interpolated" or s.startswith("m"):
                continue
            i, u = p["index"], p["alpha"]
            a, b, ref = (w.delta(t, k) for t in (key(i), key(i+1), s))
            peak = max(peak, float(np.linalg.norm(ref-((1-u)*a+u*b), axis=1).max()))
        require(abs(peak-motion["worst"]["nonanchors"]["keys"][k]["F64"]["mm"]) < 1.e-10, "window replay")
        worst[k] = peak
    print("matched held-out v5.3 positions, peak mm", worst, flush=True)
    return worst


def capture():
    parents()
    require(UPSTREAM == METHOD, "operator")
    source = Path(os.environ["C_BASE"]).read_bytes()
    require(sha(source) == ci.SAMPLE_SHA256, "reference")
    cap = Capture(Path(os.environ["M04_C"]), ci.load_bytes(source))
    samples = [at(cap.clock, i, cap.clock[i][0], key(i)) for i in range(309)]
    batch, _ = cap.run(samples)
    return cap, batch


def make(root, workers):
    global _ctx
    cap, batch = capture()
    w = Windows53(os.environ["W53"], W_ZIP)
    require(w.verify() == 687 and cap.rim == w.manifest["rim_radii_m"]
            and batch.manifest["topology"] == w.manifest["topology"], "window reference")
    worst = precheck(w)
    poses = batch.manifest["poses"]
    unique, refs, prior = {}, [], {}
    target = root/"knots"
    target.mkdir(mode=0o700, exist_ok=True)
    for i, p in enumerate(poses):
        sid = p["id"]
        src = batch.surfaces[sid]
        require(sid == key(i) and p["index"] == i and p["kind"] == "key", "sequence")
        j = unique.setdefault(p["input_sha256"], i)
        refs.append(j)
        if j != i:
            same_input(poses[j], batch.surfaces[key(j)], p, src)
        if sid in w.poses:
            compatible(w, p, src)
            v = np.stack([w.surface(sid, k)["V"] for k in HEADS])
            require(ci.identical(v, prior.setdefault(key(j), v)), "alias result")
    require(refs[-1] == 0 and len(poses) == 309, "closed cycle")
    binding = dict(pins=PIN, schema=SCOPE, times=[p["time"] for p in poses], ref=refs,
                   inputs=list(unique), heldOutPeakMm=worst, reused=list(prior))
    put(target/"plan.json", canonical(binding))
    print("unique", len(unique), "verified", len(prior), "new", len(unique)-len(prior), flush=True)
    del w
    with producer(cap.rim) as tc:
        preflight(tc, batch)
        _ctx = target, batch, tc, prior
        try:
            with ProcessPoolExecutor(workers, mp_context=mp.get_context("fork")) as pool:
                receipts = list(pool.map(one, unique.values()))
        finally:
            _ctx = None
    require([r["input"] for r in receipts] == list(unique), "receipt order")
    put(target/"done.json", canonical(dict(plan=sha(canonical(binding)), receipts=receipts)))
    pack(root, batch, refs, receipts)


def pack(root, batch, refs, receipts):
    knots = root/"knots"
    out = {k: [] for k in HEADS}
    rows = {}
    expected = {}
    for tag, rec in enumerate(receipts):
        s = rec["id"]
        rows[s] = tag
        path = knots/(s+".npy")
        require(sha(path.read_bytes()) == rec["output"], "knot receipt")
        raw = np.load(path, allow_pickle=False)
        src = batch.surfaces[s]
        check_output(src, raw)
        p = batch.manifest["poses"][int(s[1:])]
        r = np.reshape(p["body_to_world"]["tibia"], (4, 4), order="F")[:3, :3]
        require(np.linalg.norm(r.T @ r-np.eye(3)) < 1.e-10, "tibia basis")
        for k, corrected in zip(HEADS, raw, strict=True):
            # The stored pose basis is rounded. Use its actual inverse, not its transpose.
            # Preserve all double-precision source values until the display buffer conversion.
            local = np.linalg.solve(r, (corrected-src[k].V).T).T
            require(ci.identical((src[k].V+local @ r.T).astype("<f4"), corrected.astype("<f4")),
                    "local F32 round trip")
            out[k].append(local)
        expected[s] = {k:sha(row.astype("<f4").tobytes()) for k,row in zip(HEADS,raw,strict=True)}
    tracks = {}
    for k in HEADS:
        all_rows = np.stack(out[k])
        ids = np.flatnonzero(np.any(all_rows != 0, axis=(0,2)))
        base = batch.surfaces[key(0)][k]
        require(not np.any((base.fixed_rim | base.cap | (base.ids[:,2] < 0))[ids])
                and not np.any(all_rows[0]), "locked union")
        values = all_rows[:,ids,:].astype("<f8").tobytes()
        tracks[k] = dict(ids=ids.tolist(), n=len(base.V), sha256=sha(values),
                         vectors=b64encode(values).decode())
        print(k, "active IDs", len(ids), "local bytes", len(values))
    data = dict(schema=SCOPE, method=METHOD, units="m", basis="tibia", dtype="float64-le",
                ref=[rows[key(i)] for i in refs], count=len(rows), tracks=tracks,
                times=[p["time"] for p in batch.manifest["poses"]], hold=[154, 2., 2.5])
    digest = put(root/"offsets.json", canonical(data))
    info = dict(sha256=digest, knots=sha((knots/"done.json").read_bytes()),
                final=[expected[key(i)] for i in refs],
                C=[p["source_float32_sha256"] for p in batch.manifest["poses"]])
    print("offsets", digest, "receipt", put(root/"offsets-receipt.json", canonical(info)), flush=True)


def pack_only(root):
    """Rebind a completed, immutable set of key receipts. This path has no solver call."""
    _, batch = capture()
    plan = (root/"knots"/"plan.json").read_bytes()
    done = json.loads((root/"knots"/"done.json").read_bytes())
    records = done["receipts"]
    binding = json.loads(plan)
    require(binding["pins"] == PIN and done["plan"] == sha(plan), "pack-only origin")
    poses = batch.manifest["poses"]
    refs = binding["ref"]
    require(len(poses) == len(refs) == 309 and binding["times"] == [p["time"] for p in poses]
            and binding["inputs"] == [r["input"] for r in records], "pack-only clock")
    by_key = {x["id"]:x for x in records}
    for i, p in enumerate(poses):
        s = key(refs[i])
        row = by_key[s]
        require(row["pins"] == PIN and p["input_sha256"] == row["input"] and
                row == json.loads((root/"knots"/(s+".json")).read_bytes()), "pack-only inputs")
        same_input(p,batch.surfaces[key(i)],poses[refs[i]],batch.surfaces[s])
    pack(root, batch, refs, records)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--pack-only", action="store_true")
    args = parser.parse_args()
    if args.pack_only:
        pack_only(private())
    else:
        make(private(), args.workers)
