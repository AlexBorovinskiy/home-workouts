"""Two original shank illustrations. No donor vertices or attachment masks."""
from pathlib import Path
import sys

import numpy as np
from scipy.interpolate import PchipInterpolator

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "muscle-04"))
from profiles import handles, inside, local_position

FDL = "flexor_digitorum_longus"
FHL = "flexor_hallucis_longus"
ADDED = (FDL, FHL)
BODIES = {FDL: "tibia", FHL: "fibula"}
CODES = {FDL: "FDL", FHL: "FHL"}

# Artist's design in the same dimensionless frame as MUSCLE-04 profiles.py.
# One unit = 1% of knee height. Depth is measured down from the standing knee,
# not the percentage of tibia world-Y used to cut the comparison plates.
# depth, tendon tint, then either 8 clockwise handles in the (lateral, anterior)
# plane, an ellipse (z, x, half-width, half-depth), or a single closure point.
# Only the shank is illustrated. Neither closure represents an attachment.
OUTLINES = {
    FDL: [
        [20.4, .45,   .02, -2.54],
        [21.5, .15,  -.06, -2.98, 1.05, .57],
        [24,   .04,  1.65,-3.49, 1.44,-4.28,  .28,-4.87, -1.26,-4.79,
                    -2.04,-3.99,-1.69,-2.36, -.71,-2.22,   .36,-2.76],
        [31,   .00,  1.51,-4.51, 1.68,-6.10,  .40,-6.93, -1.45,-6.70,
                    -2.96,-5.24,-2.44,-3.06,-1.11,-2.30,   .36,-3.09],
        [39,   .00,   .99,-5.26,  .82,-7.12, -.46,-8.13, -2.30,-7.53,
                    -3.50,-5.96,-2.71,-3.88,-1.23,-3.15,  -.06,-3.83],
        [46,   .05,   .33,-5.81,  .43,-7.75, -.89,-8.55, -2.65,-7.94,
                    -3.59,-6.39,-2.82,-4.57,-1.54,-3.87,  -.58,-4.53],
        [53,   .20,  -.46,-6.52, -.29,-8.28,-1.47,-8.99, -2.64,-8.29,
                    -3.33,-6.95,-2.77,-5.28,-1.53,-4.74,  -.89,-5.22],
        [58,   .57, -1.08,-7.24,-1.07,-8.70,-1.77,-9.21, -2.51,-8.77,
                    -2.97,-7.76,-2.57,-6.53,-1.90,-6.06, -1.35,-6.53],
        [63,   .94, -2.33,-8.48, .54, .79],
        [66,  1.00, -2.42,-9.05, .46, .57],
        [70,  1.00, -2.67,-9.70, .44, .53],
        [74,  1.00, -3.36,-9.98, .44, .52],
        [78,  1.00, -4.04,-9.88, .43, .49],
        [79,  1.00, -4.14,-9.81, .43, .48],
        [79.16, 1., -4.15,-9.80],
    ],
    FHL: [
        [30.4, .33, 5.40,-6.77],
        [33,   .14, 5.03,-7.12, .70, .83],
        [38,   .04, 5.24,-7.41, 5.63,-8.15, 5.14,-8.40, 4.06,-8.27,
                    3.68,-7.76, 4.55,-7.12, 5.04,-6.07, 5.68,-6.21],
        [43,   .00, 4.97,-7.74, 5.77,-8.77, 4.91,-8.88, 3.35,-8.59,
                    3.24,-8.05, 4.30,-7.50, 4.76,-6.20, 5.33,-6.25],
        [49,   .00, 4.60,-8.10, 5.49,-9.31, 4.54,-9.46, 2.55,-9.01,
                    2.59,-8.49, 3.83,-7.86, 4.07,-6.14, 5.03,-6.45],
        [55,   .04, 4.46,-8.30, 5.27,-10.06,4.14,-10.58,2.19,-10.04,
                    1.61,-9.04, 3.00,-8.05, 2.90,-6.00, 4.68,-6.28],
        [60,   .21, 4.42,-8.71, 5.06,-10.37,3.98,-11.33,1.56,-10.80,
                     .71,-9.50, 1.96,-8.03, 2.00,-6.30, 4.12,-6.73],
        [65,   .45, 4.24,-9.10, 4.47,-10.72,3.21,-11.51,1.07,-11.00,
                     .28,-9.64,  .67,-8.08, 1.49,-7.04, 3.47,-7.21],
        [70,   .65, 3.28,-9.74, 3.28,-11.05,2.17,-11.54, .30,-11.12,
                    -.26,-9.75,  .35,-8.55, 1.24,-7.98, 2.84,-8.47],
        [74,   .91,  .85,-10.17, 1.05, .97],
        [77,  1.00,  .06,-10.56,  .63, .62],
        [79,  1.00, -.39,-10.60,  .60, .56],
        [79.16, 1., -.42,-10.60],
    ],
}


def loft(model, name):
    """Sweep a periodic quadratic spline along a shape-preserving depth curve."""
    body = BODIES[name]
    local = local_position(model, body)
    depths, values = zip(*[(d, [t, *handles(v).ravel()]) for d, t, *v in OUTLINES[name]])
    # End with a small bevel, so an omitted continuation does not look like
    # a tapering thread attaching to a bone or to the common Achilles.
    stations = np.r_[np.linspace(depths[0], depths[-2], 113), depths[-1]]
    curve = PchipInterpolator(depths, values)
    k, sub = np.divmod(np.arange(32), 4)
    t = sub[:, None] / 4
    profiles = []
    for i, (depth, row) in enumerate(zip(stations, curve(stations), strict=True)):
        h = row[1:].reshape(8, 2)
        profile = dict(body=body, tint=float(row[0]), local=local(h.mean(0), depth))
        if 0 < i < len(stations)-1:
            ring = ((1-t)**2*h[k-1] + (1+2*t-2*t*t)*h[k] + t*t*h[(k+1)%8])/2
            profile["ring"] = [local(zx, depth) for zx in ring]
            profile["local"] = local(inside(ring), depth)
        profiles.append(profile)
    return profiles


def extension(model):
    """Separate payload. Leave the entire original B dataset byte-for-byte intact."""
    status = {
        name: dict(code=CODES[name], shape="conditional_hull", attachments="synthetic",
                   registration=None, force="none", pathIds=None, body=BODIES[name],
                   source="original schematic drawing in standing knee-height units",
                   proximal="outside display, no origin patch", distal="outside display, no foot route",
                   motion="rigid display in one bone frame")
        for name in ADDED
    }
    return dict(schema="muscle-04/flexors-1", units="m", side="R",
                profiles={name: loft(model, name) for name in ADDED}, status=status)
