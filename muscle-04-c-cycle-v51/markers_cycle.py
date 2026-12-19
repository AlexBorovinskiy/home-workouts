"""Report displacement of conditional display labels, never measured tissue sliding."""
import numpy as np

from cycle_io import GM, GL, HEADS, SOL, ci, require
from adapter import from_c


def matches(tc, slave, masters, states, labels, ids):
    """Use the pinned 48-centroid search, barycentric labels and master precedence."""
    p = states[slave]["V"][ids]
    d, choice = np.full(len(p), np.inf), np.full(len(p), -1)
    r, a = np.zeros(len(p)), np.zeros(len(p))
    for j, k in enumerate(masters):
        obj = states[k]
        q, fi, bc = tc.closest(p, obj["V"], obj["F"])
        if len(p):
            change = np.linalg.norm(p-q, axis=1)
            ring, angle = tc.material_of(labels[k], obj["F"], fi, bc)
            best = change < d
            d[best], choice[best], r[best], a[best] = change[best], j, ring[best], angle[best]
    require(np.isfinite(d).all() and (choice >= 0).all(), "label-projection")
    return d, choice, r, a


def labels_on_keys(batch, heads, tc):
    """Vectorize the stated label rule on 309 keys, with a separate origin per master."""
    first, previous, results = {}, {}, {}
    order = sorted((p for p in batch.manifest["poses"] if p["kind"] == "key"), key=lambda p: p["time"])
    require([p["index"] for p in order] == list(range(309)), "label-keys")
    for p in order:
        sid = p["id"]
        s = from_c(batch.surfaces[sid], p, None)
        for k in HEADS:
            s[k]["V"] = heads[sid][k].V64
        labs = {k: tc.labels(s[k]) for k in ci.BELLIES}
        row = results[sid] = {}
        current = {}
        for k, masters in ((GM, (SOL,)), (GL, (SOL, GM))):
            ids = np.flatnonzero(heads[sid][k].contact)
            d, j, ring, angle = matches(tc, k, masters, s, labs, ids)
            for n, t in enumerate(masters):
                take = j == n
                if not take.any():
                    continue
                sl, r, a = ids[take], ring[take], angle[take]
                original = [first.setdefault((k, int(i), t), (sid, u, v))
                            for i, u, v in zip(sl, r, a, strict=True)]
                x0 = tc.eval_material(s[t]["V"], s[t]["count"],
                                      np.array([v[1] for v in original]), np.array([v[2] for v in original]))
                x = tc.eval_material(s[t]["V"], s[t]["count"], r, a)
                shift = np.linalg.norm(x-x0, axis=1)*1000
                at = int(shift.argmax())
                switches = sum(previous.get((k, int(i)), t) != t for i in sl)
                current.update({(k, int(i)): t for i in sl})
                row[k+"_to_"+t] = dict(
                    count=len(sl), changed_master=int(switches),
                    gap_max_mm=float(d[take].max()*1000), max_mm=float(shift[at]),
                    median_mm=float(np.median(shift)), p95_mm=float(np.percentile(shift, 95)),
                    id=int(sl[at]), original=original[at][0], gap_at_max_mm=float(d[take][at]*1000))
        previous = current
    return results


def check_peaks(study, report, tc):
    """Scalar control at both endpoints of each largest label displacement."""
    for slave, masters in ((GM, (SOL,)), (GL, (SOL, GM))):
        for master in masters:
            pair = slave+"_to_"+master
            cases = [(sid, row[pair]) for sid, row in report.items() if pair in row]
            if not cases:
                continue
            sid, peak = max(cases, key=lambda item: item[1]["max_mm"])
            idx = peak["id"]
            params = []
            for key in (peak["original"], sid):
                require(study.heads[key][slave].contact[idx], "marker-unassigned")
                src = from_c(study.batch.surfaces[key], study.poses[key], None)
                for k in HEADS:
                    src[k]["V"] = study.heads[key][k].V64
                p = src[slave]["V"][idx][None]
                best = None
                for k in masters:
                    q, fi, bc = tc.closest(p, src[k]["V"], src[k]["F"])
                    dist = float(np.linalg.norm(p[0]-q[0]))
                    if best is None or dist < best[0]:
                        best = dist, k, fi, bc
                _, chosen, face, bary = best
                require(chosen == master, "marker-master")
                r, a = tc.material_of(tc.labels(src[master]), src[master]["F"], face, bary)
                params.append((r[0], a[0]))
            current = src[master]
            z = tc.eval_material(current["V"], current["count"], *np.asarray(params).T)
            length = float(np.linalg.norm(z[1:]-z[:1], axis=1)[0]*1000)
            require(length == peak["max_mm"], "marker-displacement")
