"""A local trend on the two adjoining half steps. No interpolation of final poses."""
import numpy as np

from base52 import HEADS, require
from motion52 import lengths, touch
from timeline import HALVES
from switches import affected


def trend(a, b, before, after, times, signal):
    """Expected increment from adjacent measured slopes, excluding the tested interval."""
    dt = times[b] - times[a]
    middle = (times[a]+times[b])/2
    if before is not None:
        left = (signal[a]-signal[before])/(times[a]-times[before])
        dl = middle-(times[a]+times[before])/2
    if after is not None:
        right = (signal[after]-signal[b])/(times[after]-times[b])
        dr = (times[after]+times[b])/2-middle
    if before is None:
        return dt*right
    if after is None:
        return dt*left
    return dt*(dr*left+dl*right)/(dl+dr)


def deviations(q, motion, exposures, triplet, normal, earlier, complete=False):
    times = {s: p["time"] for s, p in q.poses.items()}
    for phase, group in HALVES:
        if complete:
            sequence = [s.id for s in q.initial if (s.time <= 2. if phase == "down" else s.time >= 2.5)]
        else:
            sequence = [s for i in group for s in triplet(i)[:2]]+[triplet(group[-1])[-1]]
        for k in HEADS:
            local = {s: q.local[s][k] for s in sequence}
            tilt = {s: normal(q, s, k) for s in sequence}
            for j, (a, b) in enumerate(zip(sequence, sequence[1:])):
                p = sequence[j-1] if j else None
                s = sequence[j+2] if j+2 < len(sequence) else None
                keys = a, b, p, s, times
                observed = local[b]-local[a]
                expected = trend(*keys, local)
                diff = observed-expected
                angular = tilt[b]-tilt[a]-trend(*keys, tilt)
                info = motion[a+">"+b]["decisions"][k]
                changed, shared = affected(q.source[a][k].F, info["reverse"] if info else [])
                x, y = (exposures[t]["visible"][k] for t in (a, b))
                fixed = touch(q, a, k) == touch(q, b, k)
                either = x | y
                ranks = {}
                for name, metrics in (("local", diff), ("normal", angular)):
                    v = lengths(metrics)
                    items = ranks[name] = {}
                    for tag, mask in dict(all=np.ones_like(fixed), stable=fixed, direct=changed,
                                          adjacent=changed | shared, exposed=either != 0,
                                          exposed_both=(x & y) != 0, trainer=(either & 3) != 0,
                                          direct_exposed=changed & (either != 0),
                                          direct_trainer=changed & ((either & 3) != 0)).items():
                        if not mask.any():
                            continue
                        idx = int(np.where(mask, v, -1).argmax())
                        items[tag] = dict(value=float(v[idx]), id=idx,
                                          slot=q.source[a][k].ids[idx, 1:].tolist(),
                                          step=float(np.linalg.norm(observed[idx])),
                                          expected=expected[idx].tolist(),
                                          changed=bool(changed[idx]), shared=bool(shared[idx]),
                                          stable=bool(fixed[idx]), visible=[int(x[idx]), int(y[idx])])
                i = q.poses[a]["index"]
                require(i in group and (complete or i == group[j//2]), "phase")
                side = int(times[a] >= times[triplet(i)[1]]) if complete else j % 2
                yield dict(head=k, index=i, phase=phase, half=side, pair=[a, b],
                           previous=p, after=s, original_window=i in earlier, covered=info is not None,
                           ranks=ranks)


def rank(adjusted, metric, domain, phase, head, outside=True):
    rows = []
    for r in adjusted:
        if r["head"] != head or r["phase"] != phase or (outside and r["original_window"]):
            continue
        top = r["ranks"][metric].get(domain)
        if top:
            rows.append(dict(index=r["index"], half=r["half"], pair=r["pair"], **top))
    return sorted(rows, key=lambda x: (-x["value"], x["index"], x["half"]))
