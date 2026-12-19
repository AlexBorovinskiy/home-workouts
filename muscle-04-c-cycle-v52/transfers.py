"""Observed change of the saved minimum request at corners lost or gained by a reverse probe."""
import numpy as np

from base52 import HEADS, require, m
from motion52 import history, touch, lengths
from timeline import mid


def request_size(q, sid, k, n):
    """Magnitude in mm along the actual ray at entry to this pass, before spatial spreading."""
    h = history(q, sid, k)
    require(n >= 1 and len(h) >= n, "retained-test-without-stage")
    previous = h[n-2][1][3] if n > 1 else np.zeros_like(h[0][1][0])
    s = q.source[sid][k]
    v = m.coords(s, previous)
    r = lengths(v-s.C[s.ids[:, 1]])*1000
    return -r*np.expm1(h[n-1][1][0])


def transfer(q, motion, view, earlier):
    for row in motion.values():
        if not ("baseline" in row["labels"] or "halves" in row["labels"]) or "hold" in row["labels"]:
            continue
        a, b = row["pair"]
        i = row["index"]
        for k in HEADS:
            candidates = row["decisions"][k]
            if candidates is None or not candidates["reverse"]:
                continue
            seen = [view[s]["visible"][k] for s in (a, b)]
            steps = lengths(q.local[b][k]-q.local[a][k])
            stable = touch(q, a, k) == touch(q, b, k)
            F = q.source[a][k].F
            sizes, peaks = {}, {}
            for n, master, idx, x, y, dx, dy in candidates["reverse"]:
                if n not in sizes:
                    sizes[n] = [request_size(q, s, k, n) for s in (a, b)]
                for j in sorted(set(F[x]) ^ set(F[y])):
                    left, right = (float(v[j]) for v in sizes[n])
                    delta = abs(right-left)
                    flags = [int(v[j]) for v in seen]
                    visible = flags[0] | flags[1]
                    for label, ok in (("all", True), ("exposed", visible), ("trainer", visible & 3)):
                        if ok and (label not in peaks or peaks[label]["value"] < delta):
                            peaks[label] = dict(value=delta, id=int(j), requests=[left, right],
                                                step=float(steps[j]), stable=bool(stable[j]), visible=flags,
                                                slot=q.source[a][k].ids[j, 1:].tolist(),
                                                probe=[n, master, idx], faces=[x, y], depths=[dx, dy])
            if peaks:
                yield dict(head=k, index=i, phase="down" if i < 154 else "up", pair=[a, b],
                           half=int(q.poses[a]["time"] >= q.poses[mid(i)]["time"]), original_window=i in earlier,
                           ranks=dict(request=peaks))
