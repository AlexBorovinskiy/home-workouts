"""Sampling and ranking frozen before the single cf56ccc run. Durations in seconds."""
from dataclasses import dataclass

FIXED = (0, 38, 76, 119, 120, 153, 154, 187, 188, 231, 269, 307)
EXTRA = (1, 32, 64, 192, 224, 255)
HOLD = (2.000001, 2.125, 2.25, 2.375, 2.499999, 2.5)
HALVES = (("down", range(154)), ("up", range(154, 308)))
MATCH = {"k000": "standing", "k120": "key120", "m120": "mid120_121",
         "k154": "key154", "h2": "hold154"}
PRESET = ("k000", "k077", "k120", "m120", "m153", "k154", "h2", "h5", "m154",
          "k188", "k231", "k308")
BISECTIONS = 8


@dataclass(frozen=True)
class Sample:
    id: str
    time: float
    index: int
    alpha: float
    kind: str


def at(clock, i, t, sid):
    start = clock[i][1] or clock[i][0]
    if t == clock[i][0]:
        return Sample(sid, t, i, 0, "key")
    if i == 154 and clock[i][0] < t <= start:
        return Sample(sid, t, i, 0, "hold")
    if not (0 <= i < 308 and start < t < clock[i+1][0]):
        raise ValueError("off-clock")
    return Sample(sid, t, i, (t-start)/(clock[i+1][0]-start), "interpolated")


def key(i):
    return f"k{i:03d}"


def mid(i):
    return f"m{i:03d}"


def interval(clock, i, part):
    start, stop = clock[i][1] or clock[i][0], clock[i+1][0]
    t = (start+stop)/2 if part == 128 else start+(stop-start)*(part/256)
    sid = mid(i) if part == 128 else f"x{i:03d}_{part:03d}"
    return at(clock, i, t, sid)


def base(clock):
    if len(clock) != 309 or tuple(clock[154]) != (2., 2.5):
        raise ValueError("clock")
    keys = [at(clock, i, clock[i][0], key(i)) for i in range(309)]
    hold = [at(clock, 154, t, f"h{j}") for j, t in enumerate(HOLD)]
    halves = [interval(clock, i, 128) for i in range(308)]
    extra = [interval(clock, i, j) for i in FIXED for j in EXTRA]
    return sorted(keys+hold+halves+extra, key=lambda p: p.time)


def interval_rows(samples):
    groups = [[] for _ in range(308)]
    for sample in sorted(samples, key=lambda p: p.time):
        i = sample.index
        if sample.kind == "key":
            if i > 0:
                groups[i-1].append(sample)
            if i < 308 and i != 154:
                groups[i].append(sample)
        elif sample.kind == "interpolated" or sample.id == "h5":
            groups[i].append(sample)
    return groups


def transitions(samples, active):
    """Cover every observed off/on or on/off in base, separately for each of GM and GL."""
    return [i for i, group in enumerate(interval_rows(samples))
            if any(active(a.id) != active(b.id) for a, b in zip(group, group[1:]))]


def extras(clock, samples, changed):
    used = {s.id for s in samples}
    return [p for i in sorted(changed) for part in EXTRA
            if (p := interval(clock, i, part)).id not in used]


def refine(clock, samples, delta, heads, iteration):
    """Largest per-ID change of (corrected - raw), once per head and limb of motion."""
    groups = interval_rows(samples)
    result, selected = {}, {}
    for phase, indices in HALVES:
        for k in heads:
            candidates = [(delta(a.id, b.id, k), i, a, b) for i in indices
                          for a, b in zip(groups[i], groups[i][1:])]
            peak, i, a, b = max(candidates, key=lambda t: t[0])
            t = (a.time+b.time)/2
            sid = f"b{iteration}_{i:03d}_"+format(t, ".17g").replace(".", "_")
            result[sid] = at(clock, i, t, sid)
            selected[phase+"_"+k] = [a.id, b.id, sid, peak]
    return sorted(result.values(), key=lambda p: p.time), selected
