"""Compare logged tests at matching stages. Probe identity and choice of triangle are separate."""
from collections import Counter
import numpy as np

from base52 import HEADS, require
from motion52 import history, stages

KINDS = ("vertex", "facet", "reverse")


def observations(q, s, k):
    raw = q.data[q.reps[s]][2]
    if not raw.get("available"):
        return None
    return {(r["iteration"], r["master"], kind): r[kind]["inside"]
            for r in raw["passes"] if r["mesh"] == k for kind in KINDS}


def validate_probes(q, s):
    """No logged request is treated as a contact on the final surface."""
    info = q.data[q.reps[s]][2]
    if not info.get("available"):
        return None
    c = Counter()
    for row in info["passes"]:
        c["reverse_clamps"] += row["reverse_clamps"]
        for kind in KINDS:
            data = row[kind]
            c[kind+"_missing_exit"] += data["no_exit"]
            c[kind+"_floor"] += data["floor"]
            c[kind+"_retained"] += data["retained"]
            x = data["inside"]
            source = q.source[s]
            slave, master = source[row["mesh"]], source[row["master"]]
            if kind == "reverse":
                slave, master = master, slave
            count = len(slave.V) if kind != "facet" else 4*len(slave.F)
            require(x.ndim == 2 and x.shape[1] == 5 and np.isfinite(x).all()
                    and data["retained"] == x[:, 3].sum()
                    and len(np.unique(x[:, 0])) == len(x)
                    and (x[:, 0] >= 0).all() and (x[:, 0] < count).all()
                    and (x[:, 1] >= 0).all() and (x[:, 1] < len(master.F)).all()
                    and (x[:, :2] == np.floor(x[:, :2])).all() and (x[:, 2] >= 0).all()
                    and ((x[:, 3:] == 1) | (x[:, 3:] == 0)).all(), "probe-indices")
    return dict(tallies=c, applied={k: len(history(q, s, k)) for k in HEADS},
                projection_error_mm={k: stages(q, s, k)[2] for k in HEADS})


def split(before, after):
    """Match kept probes using original indices, independent of logged order."""
    x, y = (r[r[:, 3] == 1] for r in (before, after))
    shared, left, right = np.intersect1d(x[:, 0], y[:, 0], assume_unique=True, return_indices=True)
    different = x[left, 1] != y[right, 1]
    return dict(common=len(shared), lost=len(x)-len(shared), gained=len(y)-len(shared),
                switched=int(different.sum())), x[left[different]], y[right[different]]


def compare_passes(q, a, b, k):
    old, new = (observations(q, s, k) for s in (a, b))
    if old is None or new is None:
        return None
    changes = []
    stats = {kind: Counter() for kind in KINDS}
    missing = []
    for key in sorted(set(old) | set(new)):
        it, master, kind = key
        if key not in old or key not in new:
            group = old if key in old else new
            n = int(group[key][:, 3].sum())
            missing.append([it, master, kind, a if key in old else b, n])
            continue
        numbers, x, y = split(old[key], new[key])
        stats[kind].update(numbers)
        if kind == "reverse" and len(x):
            changes.extend([it, master, int(u[0]), int(u[1]), int(v[1]), float(u[2]), float(v[2])]
                           for u, v in zip(x, y, strict=True))
    return dict(tallies=stats, unpaired=missing, reverse=changes,
                rounds=[len(history(q, s, k)) for s in (a, b)])


def affected(faces, records):
    """Vertices entering or leaving the selected reverse triangle. Shared corners counted separately."""
    flags = np.zeros((2, int(faces.max())+1), bool)
    if not records:
        return flags
    for record in records:
        u, v = map(int, record[3:5])
        left, right = set(faces[u]), set(faces[v])
        flags[0, list(left ^ right)] = True
        flags[1, list(left & right)] = True
    return flags
