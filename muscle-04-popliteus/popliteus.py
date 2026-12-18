"""A schematic proximal muscle belly in the right tibia frame. No path or enthesis."""
import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import gaussian_filter1d

from build import require

POP = "popliteus"
BODY = "tibia"

# Original drawing controls, in hundredths of the standing tibial Y span.
# Down from the highest tibia vertex, medial/lateral limits relative to the
# knee (+Z lateral), full AP thickness. The outline fans out inferomedially
# from the lateral upper edge and stops before the deep flexor display.
# No measured footprints, segmented tissue or donor correspondences.
FAN = (
    (4.4,   5.9,  5.9,  0.0),
    (4.8,   1.0,  6.6,  0.96),
    (5.7,  -2.7,  6.25, 1.50),
    (7.3,  -5.2,  5.35, 2.00),
    (9.6,  -5.05, 3.75, 1.90),
    (12.7, -4.1,  1.6,  1.45),
    (16.2, -3.55,-1.15, 0.94),
    (18.2, -3.05,-2.42, 0.38),
    (18.6, -2.78,-2.78, 0.0),
)


def standing_tibia(model):
    row = model["meshes"][0]
    require(row["mesh"] == row["body"] == BODY and row["side"] == "R", "right tibia")
    m = np.reshape(model["frames"][0]["matrices"][model["bodies"].index(BODY)], (4, 4), order="F")
    return m


def posterior_guide(tibia, knee, levels, lo, hi):
    """Smooth support lines behind the tibia, solely to place an illustration.

    Project the back of narrow transverse bands onto nine strips, fit a slope
    and shift it behind their posterior extrema. No mask, soleal-line detection,
    attachment assignment, fitting to soft-tissue gaps or pose-dependent edits.
    """
    x, y, z = tibia.T
    unit = np.ptp(y)/100
    depth = (y.max()-y)/unit
    z = (z-knee[2])/unit
    x = (x-knee[0])/unit
    raw = []
    for level, left, right in zip(levels, lo, hi, strict=True):
        band = np.abs(depth-level) < .40
        zb, xb = z[band], x[band]
        mid = (left+right)/2
        radius = max(1., (right-left)/2)
        sample = np.linspace(mid-radius, mid+radius, 9)
        back = [xb[np.abs(zb-s) < .67].min() for s in sample]
        slope = np.dot(sample-mid, back) / np.sum((sample-mid)**2)
        intercept = np.min(back-slope*sample)
        raw.append((slope, intercept))
    return gaussian_filter1d(raw, 3, axis=0, mode="nearest")


def extension(model, tibia):
    knee = np.asarray(model["knee0"])
    inv = np.linalg.inv(standing_tibia(model))
    unit = np.ptp(tibia[:, 1])/100
    top = tibia[:, 1].max()
    controls = np.array(FAN)
    levels = np.linspace(controls[0, 0], controls[-1, 0], 81)
    lo, hi, thickness = PchipInterpolator(controls[:, 0], controls[:, 1:])(levels).T
    lines = posterior_guide(tibia, knee, levels, lo, hi)
    angle = np.arange(32)*np.pi/16
    rows = []
    for i, (slope, intercept) in enumerate(lines):
        mid, radius = (lo[i]+hi[i])/2, (hi[i]-lo[i])/2
        half = thickness[i]/2

        def local(z, offset):
            # +X is anterior. A small graphic offset separates the drawing
            # from the bone. Even the ends are closures, never attachments.
            x = intercept + slope*z - .36 - half + offset
            world = (knee[0]+unit*x, top-unit*levels[i], knee[2]+unit*z)
            return (inv[:3, :3] @ world + inv[:3, 3]).tolist()

        row = dict(body=BODY, tint=0., local=local(mid, 0.))
        if 0 < i < len(levels)-1:
            row["ring"] = [local(mid+radius*np.cos(a), -half*np.sin(a)) for a in angle]
        rows.append(row)
    status = dict(code="POP", body=BODY, shape="conditional_hull", attachments="synthetic",
                  registration=None, force="none", activation=None, pathIds=None, tendon=None,
                  display="proximal belly only, no insertion patch or femoral continuation",
                  motion="rigid in right tibia frame, no length, strain or tension estimate",
                  source="schematic posterior fan, no clinical or donor registration")
    return dict(schema="muscle-04/popliteus-belly-1", units="m", side="R",
                profiles={POP: rows}, status={POP: status})


def validate(extra):
    require(extra["schema"] == "muscle-04/popliteus-belly-1" and
            extra["side"] == "R" and extra["units"] == "m", "POP frame")
    require(list(extra["profiles"]) == list(extra["status"]) == [POP], "only POP")
    status = extra["status"][POP]
    require(status["body"] == BODY and status["force"] == "none" and
            status["shape"] == "conditional_hull" and status["attachments"] == "synthetic" and
            all(status[k] is None for k in ("registration", "pathIds", "tendon", "activation")),
            "POP status")
    rows = extra["profiles"][POP]
    require(len(rows) == 81, "POP stations")
    for i, row in enumerate(rows):
        require(row["body"] == BODY and row["tint"] == 0 and np.shape(row["local"]) == (3,) and
                np.isfinite(row["local"]).all(), "POP guide")
        if 0 < i < len(rows)-1:
            require(np.shape(row["ring"]) == (32, 3) and np.isfinite(row["ring"]).all(), "POP ring")
        else:
            require("ring" not in row, "POP closure")
