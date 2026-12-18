"""Recalculate diagnostics on the immutable v4 output only. No resolve or run_key calls."""
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace


from v4_io import HEADS, ci, replay, require
from geometry import PAIRS, directions, pair_diagnostics, surface_diagnostics
from inclusive import POSITIVE, positive, scan, summary, zones
from measure import between, invariants, mixed_probes, old_metrics, partition, seam_lines, vtk_check
from profiles import profile
from rings import trace
from run_v4 import module, producer, sources
from samples import probe_directions


def stages(row):
    current, heads, events, stats = row
    f64 = {**current, **{k: replace(v.surface, V=v.V64) for k, v in heads.items()}}
    return {"F64": f64, "F32": current}


def own_pairs(s, method):
    exact = summary(s)
    expected = {(i, j) for i, j, kind, *_ in exact["pairs"] if kind in POSITIVE}
    published = set(method.self_intersections(s.V.astype(float), s.F))
    exact["method"] = dict(count=len(published), extra=sorted(map(list, published-expected)),
                           missing=sorted(map(list, expected-published)))
    exact["vtk"] = vtk_check(s, exact)
    return exact


def neighbours(a, b, proper):
    """Preserve the exact classification and distinguish mixed faces from fixed support."""
    report = between(a, b, proper)
    x, y = zones(a), zones(b)
    groups = {"fixed": [], "other_cap": [], "mixed": [], "interior": []}
    for i, j, kind, length, fixed, strict in report["pairs"]:
        if kind not in POSITIVE:
            continue
        if fixed:
            group = "fixed"
        elif x[i] in ("cap", "pole") or y[j] in ("cap", "pole"):
            group = "other_cap"
        elif "mixed_fixed" in (x[i], y[j]):
            group = "mixed"
        else:
            group = "interior"
        groups[group].append((kind, length, strict))
    report["groups"] = {
        k: dict(count=len(rows), proper=sum(int(t) for _, _, t in rows),
                max_segment_mm=max((l for kind, l, _ in rows if kind == "segment"), default=0.))
        for k, rows in groups.items()}
    return report


def surface(source, current, tc, method):
    require(tc.ON_SURFACE == 1e-6 and method.EPS == 1e-6, "tolerances")
    record = dict(directed=directions(current, tc.winding, tc.ON_SURFACE),
                  probes=probe_directions(current, tc.winding, tc.ON_SURFACE),
                  mixed=mixed_probes(current, tc.winding, tc.ON_SURFACE),
                  face_pairs=pair_diagnostics(current),
                  mesh={k: surface_diagnostics(source[k], current[k]) for k in ci.BELLIES},
                  self={k: own_pairs(current[k], method) for k in HEADS})
    record["inter"] = {f"{a}_{b}": neighbours(current[a], current[b], record["face_pairs"][f"{a}_{b}"])
                       for a, b in PAIRS}
    record["seam"] = seam_lines(source, record)
    record["metrics"] = old_metrics(record, record["probes"])
    return record


def audit_one(batch, rows, sid):
    pose = next(p for p in batch.manifest["poses"] if p["id"] == sid)
    source, row = batch.surfaces[sid], rows[sid]
    current, heads, events, stats = row
    states = stages(row)
    result = dict(locks=invariants(batch.manifest["topology"], pose, source, current),
                  rings=trace(source, row), method=stats)
    result["locks"]["common_cap_parameters"] = partition(batch.manifest["topology"], current)
    result["profiles"], _ = profile(source, states)
    for item, (e, idx, before, after) in zip(result["rings"]["writes"],
                                              replay(source, heads, events), strict=True):
        hits = scan(replace(source[e["mesh"]], V=after))
        item["own_positive"] = len(positive(hits))
        item["own_all"] = len(hits)
    cross = module(sources(), "crossings")
    with producer(batch) as tc:  # Only winding is evaluated in the published contact module.
        result["states"] = {stage: surface(source, value, tc, cross)
                            for stage, value in states.items()}
    print(sid, "F32", result["states"]["F32"]["metrics"], flush=True)
    return result


def collect(batch, rows):
    # Fork independent read-only jobs on Linux. Each compiles its own temporary kernel.
    import multiprocessing as mp
    global _inputs
    _inputs = batch, rows
    try:
        with ProcessPoolExecutor(max_workers=3, mp_context=mp.get_context("fork")) as pool:
            records = dict(zip(ci.POSES, pool.map(_work, ci.POSES), strict=True))
    finally:
        _inputs = None
    require(records["key154"] == records["hold154"], "hold-report")
    return records


def _work(sid):
    return audit_one(*_inputs, sid)
