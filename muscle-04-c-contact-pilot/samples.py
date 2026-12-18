"""Extra diagnostic of facet interiors on frozen geometry. No contact response."""
from itertools import permutations
import numpy as np

from adapter import ci, method, require
from audit import SERIES
from geometry import distance_to_surface, mm
from pilot_data import surfaces


def probes(surface):
    """Undirected edges once each, then original face order. Keep the defining slot IDs."""
    f = surface.F
    edges = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    edges = np.unique(np.sort(edges, axis=1), axis=0)
    v = mm(surface)
    return {k: (v[slots].mean(axis=1), slots) for k, slots in (("edges", edges), ("faces", f))}


def probe_directions(current, winding, on_surface_m):
    groups = {name: probes(current[name]) for name in ci.BELLIES}
    records = {}
    for source, target in permutations(ci.BELLIES, 2):
        s, master = current[source], current[target]
        v, f = mm(master), master.F
        lo, hi = v.min(axis=0), v.max(axis=0)
        record = records[f"{source}_in_{target}"] = {}
        for kind, (p, ids) in groups[source].items():
            # A point outside the master's box cannot be inside the closed mesh.
            candidates = np.flatnonzero(((p >= lo) & (p <= hi)).all(axis=1))
            wn = winding(p[candidates], v, f)
            require(np.isfinite(wn).all(), "probe-winding")
            idx = candidates[wn > .5]
            d = distance_to_surface(p[idx], v[f])
            require(np.isfinite(d).all(), "probe-distance")
            j = s.junction[ids[idx]]
            cap = s.cap[ids[idx]].all(axis=1)
            row = record[kind] = dict(tested=len(p), above_surface_band=int((d > on_surface_m*1000).sum()),
                                      max_mm=float(d.max(initial=0)),
                                      transition_mm=float(d[j.all(1) & ~cap].max(initial=0)),
                                      outside_mm=float(d[~j.any(1)].max(initial=0)),
                                      cap_mm=float(d[cap].max(initial=0)))
            if row["max_mm"] > on_surface_m * 1000:
                row["peak_slots"] = ids[idx[d.argmax()]].tolist()
    return records


def sample_all(batch, results):
    report = {}
    with method("exact") as tc:
        for sid in ci.POSES:
            rows = report[sid] = {}
            for stage in SERIES:
                current = surfaces(batch, results, stage, sid)
                rows[stage] = probe_directions(current, tc.winding, tc.ON_SURFACE)
                values = [(m["max_mm"], d, k) for d, r in rows[stage].items() for k, m in r.items()]
                print(sid, stage, "edge/face peak", max(values), flush=True)
    require(report["key154"] == report["hold154"], "hold-probes")
    return report
