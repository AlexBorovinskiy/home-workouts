"""Reuse the two v5.1 section conventions on the predeclared matched subset."""
from cycle_io import MATCH, ci, require
from planes51 import LEVELS, anatomy, frame, sections


def support(raw, current):
    x0, y0, x1, y1 = raw.bounds
    x, y, u, v = current.bounds
    return dict(posterior=y0-y, anterior=v-y1, medial=x0-x, lateral=u-x1)


def slices(study):
    measured = {}
    for sid in study.selected:
        states = {mode: study.states[sid][mode] for mode in ("C", "F64")}
        ach = states["C"][ci.ACH]
        data = measured[sid] = {}
        for name, pose in (("author", frame), ("anatomy", anatomy)):
            stats, outlines = sections(states, pose(ach), True)
            data[name] = stats
            for h in LEVELS:
                curves = outlines[h]
                for mode in states:
                    rec = stats[str(h)][mode]
                    if sid in MATCH:
                        old = study.prior["sections_and_shape"][MATCH[sid]]["planes"][name]
                        require(ci.canonical(rec) == ci.canonical(old[str(h)][mode]), "plane-control")
                    rec["support_mm"] = support(curves["C"][1], curves[mode][1])
    for a, b in (("k154", "h2"), ("k154", "h5"), ("k000", "k308")):
        require(measured[a] == measured[b], "slices-frozen")
    return measured
