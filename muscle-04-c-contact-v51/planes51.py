"""Two registered sets of 12 levels, fixed within each pose. Never pool their areas."""
import numpy as np
from shapely import box, union_all

from v51_io import ci, require
from geometry import mm
from planes import frame, measures
from profiles import LEVELS, cut

SECTORS = ("AM", "AL", "PM", "PL")


def unit(vector):
    return vector / np.linalg.norm(vector)


def anatomy(ach):
    origin = 1000*ach.C[0]
    n = unit(ach.C[0] - ach.C[2])
    anterior = unit(np.array([1., 0., 0.])-n[0]*n)
    right = np.cross(anterior, n)
    require(right[2] > 0, "anatomy-frame")
    return origin, np.column_stack((anterior, n, right))


def regions(base):
    """World right is lateral on this right-leg export. Split through raw union centroid."""
    x, y = base.centroid.coords[0]
    return dict(AM=box(x-1000, y, x, y+1000),
                AL=box(x, y, x+1000, y+1000),
                PM=box(x-1000, y-1000, x, y),
                PL=box(x, y-1000, x+1000, y))


def budget(base, u):
    gain, loss = u.difference(base), base.difference(u)
    split = regions(base)
    parts = {label: {k: shape.intersection(mask).area for k, mask in split.items()}
             for label, shape in (("gain", gain), ("loss", loss))}
    errors = [abs(sum(parts[label].values())-shape.area)
              for label, shape in (("gain", gain), ("loss", loss))]
    delta = u.area-base.area
    errors.append(abs(delta-(gain.area-loss.area)))
    require(max(errors) < 1e-7, "area-identity")
    return dict(area_mm2=u.area, gain_mm2=gain.area, loss_mm2=loss.area, net_mm2=delta,
                sectors_mm2=parts, balance_error_mm2=max(errors))


def sections(states, reference, pictures=False):
    ctr, basis = reference
    values = {mode: {k: (mm(row[k])-ctr) @ basis for k in ci.BELLIES}
              for mode, row in states.items()}
    output, plots = {}, {}
    for h in LEVELS:
        row = output[str(h)] = {}
        for mode, meshes in states.items():
            polygons, metrics = {}, {}
            for k in ci.BELLIES:
                m, p, _ = cut(values[mode][k], meshes[k], h)
                require(m["valid"] and p is not None, "invalid-section")
                m["delta_rel"] = 0. if mode == "C" else p.area/row["C"]["muscles"][k]["area_mm2"]-1
                polygons[k], metrics[k] = p, m
            u = union_all(list(polygons.values()))
            if mode == "C":
                base = u
            rec = row[mode] = dict(muscles=metrics, overlap=measures(polygons), union=budget(base, u))
            require(abs(sum(p.area for p in polygons.values()) - u.area - rec["overlap"]["excess_mm2"]) < 1e-7,
                    "sum-union")
            if pictures:
                plots.setdefault(h, {})[mode] = (polygons, u)
    return output, plots


def both(states, prior):
    ach = states["C"][ci.ACH]
    fixed = sections(states, frame(ach))[0]
    # Exact area control in the original author planes, not the separate Anatomy frame.
    for h, row in fixed.items():
        for name, key in (("C", "C"), ("v4", "v4"), ("v5", "F64")):
            for k in ci.BELLIES:
                require(row[name]["muscles"][k]["area_mm2"] == prior[key][h]["muscles"][k]["area_mm2"],
                        "archived-section")
    return dict(author=fixed, anatomy=sections(states, anatomy(ach))[0])
