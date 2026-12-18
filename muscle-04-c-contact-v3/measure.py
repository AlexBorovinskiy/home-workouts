"""Author diagnostics. Read only C, the stored Float32 result and the preceding report."""
from collections import Counter
from itertools import permutations

import numpy as np

from v3_io import GL, HEADS, ci, require
from geometry import (PAIRS, directions, distance_to_surface, mm, pair_diagnostics,
                      surface_diagnostics)
from inclusive import POSITIVE, candidate_pairs, mixed, summary, zones
from samples import probe_directions


def mixed_probes(current, winding, on_surface_m):
    """Three edge midpoints plus centroid PER mixed face, including shared edges twice."""
    result = {}
    for a, b in permutations(ci.BELLIES, 2):
        s, master = current[a], current[b]
        indices = np.flatnonzero(mixed(s))
        require(len(indices) == 64, "mixed-faces")
        tri = mm(s)[s.F[indices]]
        points = np.concatenate(((tri+np.roll(tri, -1, axis=1))/2,
                                 tri.mean(axis=1, keepdims=True)), axis=1)
        v, f = mm(master), master.F
        p = points.reshape(-1, 3)
        w = winding(p, v, f)
        require(np.isfinite(w).all(), "mixed-winding")
        depth = np.zeros(len(p))
        inside = w > .5
        depth[inside] = distance_to_surface(p[inside], v[f])
        require(np.isfinite(depth).all(), "mixed-distance")
        d = depth.reshape(-1, 4)
        slot = depth.argmax()
        result[f"{a}_in_{b}"] = dict(
            tested=len(p), above_surface_band=int((depth > on_surface_m*1000).sum()),
            edges_mm=float(d[:, :3].max()), faces_mm=float(d[:, 3].max()),
            max_mm=float(depth.max()), peak_face=int(indices[slot//4]) if depth.max() else None,
            peak_sample=int(slot % 4) if depth.max() else None, depths_mm=d.tolist())
    return result


def vtk_check(s, exact):
    """Second implementation on every candidate of the final GL. No solver involvement."""
    import vtk
    tris = s.V.astype(float)[s.F]
    pairs = candidate_pairs(s, s, True)
    got = {}
    for i, j in pairs.tolist():
        coplanar = vtk.reference(0)
        p, q, ids = [0.]*3, [0.]*3, [0.]*2
        if vtk.vtkIntersectionPolyDataFilter.TriangleTriangleIntersection(
                *tris[i], *tris[j], coplanar, p, q, ids, 1e-12):
            if not int(coplanar) and p != q:
                got[i, j] = float(np.linalg.norm(np.subtract(p, q))*1000)
    expected = {(i, j): mm for i, j, kind, mm, *_ in exact["pairs"] if kind == "segment"}
    common = got.keys() & expected.keys()
    return dict(version=vtk.vtkVersion.GetVTKVersion(), candidates=len(pairs),
                segments=len(got), common=len(common),
                max_abs_length_diff_mm=max((abs(got[p]-expected[p]) for p in common), default=0.),
                vtk_only=sorted(map(list, got.keys()-expected.keys())),
                exact_only=sorted(map(list, expected.keys()-got.keys())))


def between(a, b, strict):
    """Distinguish support on the actual fixed cap from merely touching a mixed face."""
    qa = summary(a, b)
    require(qa["strictly_inside"] == strict["total"] and qa["strict_only"] == 0,
            "proper-coverage")
    x, y = zones(a), zones(b)
    selected = []
    for row in qa["pairs"]:
        i, j, kind, _, fixed, proper = row
        if (kind in POSITIVE and "mixed_fixed" in (x[i], y[j])
                and x[i] not in ("cap", "pole") and y[j] not in ("cap", "pole")):
            selected.append((fixed, proper))
    qa["mixed_strict"] = sum(1 for fixed, properly in selected if properly)
    qa["mixed_nonterminal"] = sum(1 for fixed, properly in selected if not fixed)
    qa["nonterminal"] = dict(Counter(kind for i, j, kind, _, fixed, _ in qa["pairs"]
                                     if kind in POSITIVE and not fixed))
    return qa


def old_metrics(audit, probes):
    """Directly comparable fields across the archived report and this audit."""
    directional = audit["directed"]
    return dict(vertex_mm=max(m["max_mm"] for m in directional.values()),
                edge_mm=max(m["edges"]["max_mm"] for m in probes.values()),
                face_mm=max(m["faces"]["max_mm"] for m in probes.values()),
                transition=sum(m["both_transition"] for m in audit["face_pairs"].values()),
                all_strict=sum(m["total"] for m in audit["face_pairs"].values()),
                gl_proper=audit["mesh"][GL]["self_crossings"],
                oriented_volumes_cm3={k: audit["mesh"][k]["volume_cm3"] for k in ci.BELLIES})


def compare(sid, prior, current):
    rows = {k: old_metrics(prior["audit"]["poses"][sid][k], prior["probes"][sid][k])
            for k in ("input", "exact", "transition")}
    rows["v3"] = old_metrics(current, current["probes"])
    return rows


def invariants(topology, pose, source, current):
    ci.check_junction(topology, pose, current)
    for name in ci.NAMES:
        a, b = source[name], current[name]
        for key in (*ci.STATIC, "C"):
            require(ci.identical(getattr(a, key), getattr(b, key)), "invariant-"+key)
        require(ci.identical(a.V[a.cap], b.V[b.cap]), "cap-partition")
        if name not in HEADS or pose["id"] == "standing":
            require(ci.identical(a.V, b.V), "unchanged")
    return dict(full_cap_slots=sum(int(current[k].cap.sum()) for k in ci.BELLIES),
                declared_rim_pairs=sum(len(topology[k]["rim_to_achilles"]) for k in ci.BELLIES),
                fixed_rim_unique=len(set(j for k in ci.BELLIES for i, j in topology[k]["rim_to_achilles"])),
                ids=sum(len(current[k].ids) for k in ci.NAMES), cap_max_change_mm=0.,
                ach_identical=True, sol_identical=True)


def measure(batch, pose, row, tc, prior):
    sid = pose["id"]
    source = batch.surfaces[sid]
    current, heads, events, stats = row
    require(tc.ON_SURFACE == 1e-6, "surface-band")
    r = dict(invariants=invariants(batch.manifest["topology"], pose, source, current),
             stats=stats, writes=len(events),
             directed=directions(current, tc.winding, tc.ON_SURFACE),
             probes=probe_directions(current, tc.winding, tc.ON_SURFACE),
             mixed=mixed_probes(current, tc.winding, tc.ON_SURFACE),
             face_pairs=pair_diagnostics(current),
             mesh={k: surface_diagnostics(source[k], current[k]) for k in ci.BELLIES})
    r["self"] = {k: summary(current[k]) for k in ci.BELLIES}
    for k in ci.BELLIES:
        require(r["self"][k]["strictly_inside"] == r["mesh"][k]["self_crossings"],
                "self-strict")
    r["gl_vtk"] = vtk_check(current[GL], r["self"][GL])
    r["inter"] = {f"{a}_{b}": between(current[a], current[b], r["face_pairs"][f"{a}_{b}"])
                  for a, b in PAIRS}
    r["compare"] = compare(sid, prior, r)
    return r


def partition(topology, current):
    """Only genuinely shared cap parameters. Never match different tessellations by distance."""
    shared = {}
    for name in ci.BELLIES:
        s, spec = current[name], topology[name]
        slots = np.flatnonzero((s.ids[:, 1] == spec["cap_ring"]) & (s.ids[:, 2] >= 0))
        shared[name] = dict(zip(map(tuple, spec["cap_points"]), slots, strict=True))
    counts = []
    for a, b in PAIRS:
        keys = shared[a].keys() & shared[b].keys()
        require(all(ci.identical(current[a].V[shared[a][x]], current[b].V[shared[b][x]])
                    for x in keys), "shared-cap-parameters")
        counts.append(len(keys))
    return counts


def seam_lines(source, report):
    """Separate terminal support and persistent cap-related lines from unclassified hits."""
    def groups(row, a, b):
        ca, cb = a.cap[a.F].all(1), b.cap[b.F].all(1)
        fixed, on_cap, extra, other = set(), set(), set(), set()
        for i, j, kind, length, terminal, proper in row["pairs"]:
            if kind not in POSITIVE:
                continue
            if terminal:
                fixed.add((i, j))
            elif ca[i] or cb[j]:
                on_cap.add((i, j))
            elif not proper:
                extra.add((i, j))
            else:
                other.add((i, j))
        return fixed, on_cap, extra, other

    result = {}
    for a, b in PAIRS:
        name = f"{a}_{b}"
        before = summary(source[a], source[b])
        old = groups(before, source[a], source[b])
        after = groups(report["inter"][name], source[a], source[b])
        result[name] = dict(zip(("fixed", "other_cap", "inclusive_extra", "proper_other"),
                                [dict(raw=len(x), final=len(y), retained=len(x & y))
                                 for x, y in zip(old, after, strict=True)], strict=True))
    return result


def original_predicate(s, crossing):
    """Run 0c389ab's original strict test in metres, filtering by shared slots afterwards."""
    require(crossing.EPS == 1e-6, "crossing-margin")
    mask = np.ones(len(s.F), dtype=bool)
    v = s.V.astype(float)
    pairs = crossing.crossings(v, s.F, mask, v, s.F, mask)
    return {(i, j) for i, j in pairs if i < j and not set(s.F[i]).intersection(s.F[j])}
