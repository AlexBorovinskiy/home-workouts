"""Read-only sample checks on original and final triangles. No solver calls."""
from collections import Counter
from itertools import permutations

import numpy as np

from cycle_io import HEADS, SOL, GM, GL, ci, require
from geometry import PAIRS, distance_to_surface, mm, pair_diagnostics, transition
from inclusive import POSITIVE, mixed, summary, zones
from rings import frame, ring_state
from samples import probes
from shape5 import edge_map, observe
from shape51 import ratios


def volume(tri):
    a, b, c = (tri-tri.mean(axis=(0, 1))).transpose(1, 0, 2)
    return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum()/6000)


class Enclosure:
    """Conservatively reject exterior probes using three axis-aligned projections.

    A point inside a closed surface must lie in its bounding box and project
    within at least one triangle on every coordinate plane. Cover each projected
    triangle by ALL cells of its closed projected box. Grid width affects the
    work count only. Use the published winding kernel for all remaining points.
    """
    def __init__(self, v, faces, cell=.5):
        self.lo, self.hi = v.min(0), v.max(0)
        self.origin = np.floor(self.lo/cell).astype(int)
        self.cell = cell
        p = self.position(v)[faces]
        lo, hi = p.min(1), p.max(1)+1
        self.tables = {}
        for i, j in ((0, 1), (0, 2), (1, 2)):
            z = np.zeros((hi[:, i].max()+1, hi[:, j].max()+1), dtype=np.int32)
            for a, b, sign in ((lo, lo, 1), (lo, hi, -1), (hi, lo, -1), (hi, hi, 1)):
                np.add.at(z, (a[:, i], b[:, j]), sign)
            self.tables[i, j] = z.cumsum(0).cumsum(1) > 0

    def position(self, p):
        return np.floor(p/self.cell).astype(int)-self.origin

    def candidates(self, p):
        ids = np.flatnonzero(((p >= self.lo) & (p <= self.hi)).all(1))
        bins = self.position(p[ids])
        mask = np.ones(len(ids), bool)
        for (i, j), z in self.tables.items():
            mask &= z[bins[:, i], bins[:, j]]
        return ids[mask]


def point_sets(s):
    tri = mm(s)[s.F[np.flatnonzero(mixed(s))]]
    slots = s.F[np.flatnonzero(mixed(s))]
    require(len(slots) == 64, "mixed-count")
    p = np.concatenate(((tri+np.roll(tri, -1, axis=1))/2, tri.mean(1, keepdims=True)), axis=1)
    return dict(vertices=(mm(s), np.arange(len(s.V))[:, None]), **probes(s),
                mixed=(p.reshape(-1, 3), np.repeat(slots, 4, axis=0)))


def directions(current, expanded, tc):
    require(tc.ON_SURFACE == 1e-6, "surface-band")
    sets = {k: point_sets(current[k]) for k in ci.BELLIES}
    boxes = {k: Enclosure(mm(current[k]), current[k].F) for k in ci.BELLIES}
    out = {}
    for k, target in permutations(ci.BELLIES, 2):
        s, master = current[k], current[target]
        v, f = mm(master), master.F
        tri = v[f]
        row = out[k+"_in_"+target] = {}
        for label, (p, ids) in sets[k].items():
            candidates = boxes[target].candidates(p)
            w = tc.winding(p[candidates], v, f)
            require(np.isfinite(w).all(), "finite-winding")
            keep = candidates[w > .5]
            depths = np.zeros(len(p))
            depths[keep] = distance_to_surface(p[keep], tri)
            require(np.isfinite(depths).all(), "finite-distance")
            i = int(depths.argmax())
            incident = s.cap[ids].any(1)
            region = expanded[k][ids].any(1)
            row[label] = dict(tested=len(p), candidates=len(candidates),
                              above_band=int((depths > tc.ON_SURFACE*1000).sum()),
                              max_mm=float(depths[i]), unmasked_mm=float(depths[~incident].max(initial=0)),
                              outward_mm=float(depths[region].max(initial=0)),
                              peak_ids=ids[i].tolist() if depths[i] else [],
                              peak_index=i if depths[i] else None)
    return out


def classify(a, b):
    """The exact inclusive classifier and original strict predicate, distinct categories."""
    report = summary(a, b)
    left, right = zones(a), zones(b)
    lt, rt = transition(a), transition(b)
    lcap, rcap = a.cap[a.F].any(1), b.cap[b.F].any(1)
    groups, proper, isolated = Counter(), Counter(), Counter()
    spans = []
    nonterminal, proper_transition, unclassified = 0, 0, 0
    for i, j, kind, length, fixed, strict in report["pairs"]:
        touches = bool(lcap[i] or rcap[j])
        if fixed:
            group = "fixed"
        elif "cap" in (left[i], right[j]):
            group = "other_cap"
        elif touches:
            group = "mixed"
        else:
            group = "outside"
        if kind not in POSITIVE:
            isolated[group] += 1
            unclassified += int(strict)
            continue
        if strict:
            proper[group] += 1
            proper_transition += int(lt[i] and rt[j])
        if not touches:
            nonterminal += 1
        groups[group] += 1
        spans.append([i, j, kind, length, group, strict, touches])
    require(not unclassified and report["strict_only"] == 0
            and sum(proper.values()) == report["strictly_inside"], "strict-inclusion")
    visible = [x for x in spans if x[2] == "segment" and x[3] > 1e-6]
    return dict(counts=report["kinds"], groups=dict(groups), strict=dict(proper),
                strict_count=sum(proper.values()), strict_transition=proper_transition,
                point_or_degenerate=dict(isolated), positive_nonterminal=nonterminal,
                segments_gt_1e_minus6_mm=len(visible), nonterminal_segments=sum(not x[6] for x in visible),
                max_mm=report["max_length_mm"], area_mm2=report["total_overlap_area_mm2"],
                witnesses=spans)


def per_head(baseline, now):
    ref = frame(baseline)
    order = ring_state(now.V, ref)
    order.pop("per_ring_min_degrees")
    order.pop("per_ring_min_fraction")
    stats, _ = observe(baseline, now, ref, edge_map(baseline))
    stats["fan_abs_delta_rel"] = max(map(abs, stats.pop("ring_delta_rel")))
    stats.pop("ring_area_mm2")
    stats["radial_peak"] = now.ids[stats["radial_extreme_slots"][1], 1:].tolist()
    stats["map"] = ratios(baseline, now)
    return dict(order=order, **stats)


def self_screen(s):
    r = summary(s)
    return dict(count=len(r["pairs"]), kinds=r["kinds"], strict=r["strictly_inside"],
                witnesses=r["pairs"], area_mm2=r["total_overlap_area_mm2"])


def inspect(source, current, expanded, tc):
    inter = {a+"_"+b: classify(current[a], current[b]) for a, b in PAIRS}
    own = {k: self_screen(current[k]) for k in ci.BELLIES}
    shape = {k: per_head(source[k], current[k]) for k in HEADS}
    v = {k: volume(mm(current[k])[current[k].F]) for k in ci.BELLIES}
    rel = {k: v[k]/volume(mm(source[k])[source[k].F])-1 for k in ci.BELLIES}
    probes_ = directions(current, expanded, tc)
    return dict(inter=inter, self=own, shape=shape, oriented_cm3=v, delta_volume_rel=rel,
                directions=probes_, strict_count=sum(x["strict_count"] for x in inter.values()),
                strict_transition=sum(x["strict_transition"] for x in inter.values()),
                nonterminal=sum(x["positive_nonterminal"] for x in inter.values()),
                max_depth_mm=max(x["max_mm"] for row in probes_.values() for x in row.values()))


def compare_reference(report, old):
    require(report["oriented_cm3"] == old["metrics"]["oriented_volumes_cm3"], "prior-volume")
    require(report["strict_count"] == old["metrics"]["all_strict"]
            and report["strict_transition"] == old["metrics"]["transition"], "prior-pairs")
    for key, pair in report["inter"].items():
        require(pair["counts"] == old["inter"][key]["kinds"]
                and pair["segments_gt_1e_minus6_mm"] == old["segment_counts"][key]["segments"], "prior-lines")
    for key, row in report["directions"].items():
        for label, w in row.items():
            earlier = (old["directed"][key] if label == "vertices" else old["mixed"][key]
                       if label == "mixed" else old["probes"][key][label])
            require(w["max_mm"] == earlier["max_mm"]
                    and w["above_band"] == earlier["above_surface_band"], "prior-depth")
