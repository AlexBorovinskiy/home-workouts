"""Read pass logs, nearest triangles and final separation without evaluating any deformation."""
from collections import defaultdict
import numpy as np

from grid53 import m, require
from motion52 import body, frame, history, touch
from events_full import pre_state, local_probes, stages_at
from attribution52 import projection
from separation import signed, patch

PARTS = ("direct", "spread_extra", "ring_area", "volume")


def increments(radius, previous, column):
    """Algebraic split of the actually selected shrink. Direct and spread are not added twice."""
    need, spread, area, final = column[:4]
    # The operator adds the more negative of the raw request and its blur, not their sum.
    # The second interval below attributes only the excess of the selected value over need.
    factors = np.exp([previous, previous+need, spread, area, final])
    return radius*np.diff(factors)


def at_slot(q, s, k, j):
    obj = q.source[s][k]
    vector = obj.V[j].astype(float)-obj.C[obj.ids[j, 1]]
    radius = float(np.linalg.norm(vector))
    local = (vector/(radius or 1.)) @ frame(q.poses[s])[0]
    previous, total, passes = 0., np.zeros(4), []
    for meta, fields in history(q, s, k):
        observed = fields[:, j]
        signed_mm = increments(radius*1000, previous, observed)
        total += signed_mm
        passes.append(dict(iteration=meta["iteration"], mm=signed_mm.tolist(),
                           need=observed[0], W=observed[4], wg=observed[5]))
        previous = observed[3]
    xyz = total[:, None]*local
    error = np.linalg.norm(xyz.sum(0)-q.local[s][k][j])
    require(error < 1.e-10, "stage-decomposition")
    return dict(mm=total.tolist(), xyz_mm=xyz.tolist(), passes=passes,
                roundoff_mm=error, touched=bool(touch(q, s, k)[j]))


def parts(q, a, b, k, j, verbose=False):
    x, y = [at_slot(q, s, k, j) for s in (a, b)]
    vec = np.subtract(y["xyz_mm"], x["xyz_mm"])
    rec = dict(order=list(PARTS), signed_mm=np.subtract(y["mm"], x["mm"]).tolist(),
               vectors_mm=vec.tolist(), total_mm=float(np.linalg.norm(vec.sum(0))))
    if verbose:
        combined = stages_at(q, a, b, k, j)
        require(abs(rec["total_mm"]-combined["total_mm"]) < 1.e-10, "split-shrink")
        rec.update(left=x, right=y, stencil=combined["stencils"],
                   local_probe_changes=local_probes(q, [a, b], k, j))
    return rec


def logged(q, s, k, it, master, probe):
    seen = [r for r in q.data[q.reps[s]][2]["passes"] if
            (r["mesh"], r["iteration"], r["master"]) == (k, it, master)]
    require(len(seen) == 1, "pass-id")
    raw = seen[0]
    hits = raw["reverse"]["inside"]
    hits = hits[hits[:, 3] == 1]
    js = np.flatnonzero(hits[:, 0] == probe)
    require(len(js) == 1, "probe-id")
    j = int(js[0])
    return raw, hits[j], raw["bary"][j] if "bary" in raw else None


def probe_point(q, s, k, pivot, spec, faces, tc, geometry=True):
    """Log barycentric weights as seen. v5.2 request values are estimates from the saved triangle."""
    it, master, probe = spec
    row, hit, bary = logged(q, s, k, *spec)
    face, d = int(hit[1]), hit[2]
    require(face in faces, "hit-face")
    x = pre_state(q, s, k, it)
    corners, allowed = x.F[face], m.contact_mask(x)
    point = q.states[s]["F64"][master].V[probe].astype(float)
    target = projection(point, x.V[corners])
    centres = x.C[x.ids[corners, 1]]
    needs = history(q, s, k)[it-1][1][0]
    before = after = None
    if bary is None:
        alpha = None
        weights = np.ones(3)
        center = centres.mean(0)
        fraction = min(.999, (np.linalg.norm(target-point)+1.e-9)/max(np.linalg.norm(target-center), 1.e-9))
    else:
        require(int(bary[0]) == face, "wrong-bary")
        alpha = bary[1:4]
        center = (centres*alpha[:, None]).sum(0)
        fraction = bary[4]
        weights = np.clip(alpha/max(alpha.max(), 1.e-12), 0., 1.)
        ids, values = row["before_reverse"]
        before = np.zeros(len(x.V))
        before[ids] = values
        before = before[corners].tolist()
    needed = np.where(allowed[corners], np.log(1.-fraction*weights), 0.)
    if before is not None:
        # A later/earlier request may win the min. Only equality to the final need is claimed.
        after = ((needed == needs[corners]) & (needed < 0)).tolist()
    out = dict(face=face, corners=corners.tolist(), observed_mm=d,
               projected_error_mm=np.linalg.norm(point-target)*1000-d,
               radial_mm=np.linalg.norm(target-center)*1000, bary=None if alpha is None else alpha.tolist(),
               normalized=weights.tolist(), logged_fraction=bary is not None,
               fraction=fraction, own_log=needed.tolist(), accumulated_before=before, attains_min=after,
               corner_needs=needs[corners].tolist(), need_at_pivot=needs[pivot],
               pivot_on_face=pivot in corners,
               alternatives_mm=[1000*np.linalg.norm(point-projection(point, x.V[x.F[j]])) for j in faces],
               local_mm=(1000*body(q.poses[s], np.stack([point, target]))).tolist())
    if geometry:
        out["pre"] = signed(tc, point, x)
        modes = out["by_mode"] = {}
        for mode in ("C", "F64", "F32"):
            a, b = [q.states[s][mode][h] for h in (k, master)]
            modes[mode] = dict(master_probe=signed(tc, b.V[probe], a), pivot=signed(tc, a.V[pivot], b),
                               patch=patch(a, faces, b))
    return out


def describe_switch(q, pair, k, j, change, tc, geometry=True):
    it, name, probe, f, g = change[:5]
    spec, faces = [it, name, probe], [f, g]
    mesh = q.source[pair[0]][k]
    data = [probe_point(q, s, k, j, spec, faces, tc, geometry) for s in pair]
    require([r["face"] for r in data] == faces, "probe-direction")
    motion = np.linalg.norm(q.local[pair[1]][k]-q.local[pair[0]][k], axis=1)
    group = np.union1d(mesh.F[f], mesh.F[g])
    xyz = np.diff([r["local_mm"] for r in data], axis=0)[0]
    return dict(pair=pair, head=k, id=j, probe=spec, faces=faces, endpoints=data,
                probe_step_mm=np.linalg.norm(xyz[0]), nearest_step_mm=np.linalg.norm(xyz[1]),
                relative_step_mm=np.linalg.norm(xyz[1]-xyz[0]), corners=group.tolist(),
                shared=np.intersect1d(mesh.F[f], mesh.F[g]).tolist(),
                corner_steps_mm=motion[group].tolist(), target_mm=motion[j],
                peak_mm=motion.max(), peak_id=int(motion.argmax()))


def index_switches(edges):
    """Match on head, iteration, master, master ID. Do not force a changed face to occur at the old time."""
    out = defaultdict(list)
    for item in edges:
        for change in item["decisions"]["reverse"]:
            out[tuple(change[:3])].append((item["pair"], change))
    return out
