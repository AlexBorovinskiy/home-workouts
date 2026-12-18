"""Original drawing controls. Never donor coordinates, registered points or MTU inputs."""
import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.optimize import linprog

# Depth below the standing knee, tint (belly -> tendon), then 8 clockwise
# control handles in the lateral/anterior plane (+Z right, +X up).
# The unit is 1/100 of the standing knee-to-floor height, as in MUSCLE-03.
# The ends are display limits. No claim of an insertion, origin or branching.
PL = "fibularis_longus"
PB = "fibularis_brevis"
EDL = "extensor_digitorum_longus"
EHL = "extensor_hallucis_longus"
NAMES = {PL: "PL", PB: "PB", EDL: "EDL", EHL: "EHL"}
GROUPS = {
    "anterior": ["tibialis_ant", EDL, EHL],
    "lateral": [PL, PB],
    "posterior_superficial": ["soleus", "gastroc_med", "gastroc_lat"],
    "posterior_deep": ["tibialis_post"],
    "common": ["achilles"],
}
# A common break in the outlines along the anterior/lateral interface. Both
# margins of this schematic divider are visible in the comparison sections.
# Each row: depth, inner z/x and outer z/x.
SEPTUM = [
    [13, 9.55,-2.6, 11.95,-1.0],
    [17, 8.46,-3.22, 12.52,-.26],
    [23, 7.73,-3.79, 12.82,.1],
    [31, 7.53,-4.27, 12.82,-.35],
    [43, 7.31,-4.92, 12.1,-1.72],
    [51, 7.16,-5.05, 10.88,-2.57],
    [58, 6.95,-5.42, 10.1,-3.4],
    [63, 6.58,-5.93, 9.67,-4.5],
    [69, 6.41,-6.25, 8.95,-5.6],
]

# Round D-shaped or wedge-shaped neighbours rather than independent
# ellipsoids. Positions are design parameters, unrelated to hull coverage.
OUTLINES = {
    PL: [
        [11.6,.73, 11.15,-3.42],
        [14,.35, 12.27,-3.7, 12.16,-4.96, 10.76,-5.7, 9.84,-5.1,
         9.5,-4, 9.84,-2.72, 11.15,-1.96, 12.11,-2.18],
        [17,.1, 12.78,-3.57, 12.33,-5.8, 10.6,-6.71, 9.24,-6.13,
         8.95,-4.6, 8.65,-3.39, 11.44,-1.24, 12.58,-.77],
        [23,0, 13.2,-3.37, 12.72,-6.09, 11.21,-7.68, 9.2,-7.28,
         8.7,-5.14, 7.9,-3.99, 11.68,-.93, 12.94,-.46],
        [31,0, 13.42,-3.82, 12.51,-6.70, 11.52,-7.98, 9.32,-7.22,
         8.75,-5.53, 7.69,-4.51, 11.37,-1.59, 12.85,-.84],
        [43,.10, 12.72,-4.84, 12.17,-7.48, 10.89,-8.81, 10.54,-6.85,
         9.69,-4.96, 7.58,-5.03, 11.35,-2.39, 12.12,-2.22],
        [51,.29, 11.72,-6.1, 11.25,-8.64, 10.1,-9.38, 9.93,-7.17,
         9.17,-5.32, 7.47,-5.13, 10.41,-3.03, 11.24,-3.54],
        [58,.6, 10.64,-7.6, 10.51,-9.72, 9.64,-10.26, 9.41,-8.65,
         9.12,-6.62, 8.35,-5.08, 9.87,-4.82, 10.51,-5.9],
        [63,.83, 10.15,-8.73, 10.05,-10.16, 9.1,-10.62, 8.92,-9.62,
         9.04,-8.4, 9.04,-7.12, 9.62,-7.06, 10.14,-7.52],
        [69,1, 9,-10.05,.54,.98],
        [74,1, 8.38,-10.78,.57,.78],
        [78,1, 7.96,-11.57,.53,.72],
        [82,1, 7.72,-12.1,.49,.6],
        [83,1, 7.69,-12.13],
    ],
    PB: [
        [30,.67, 8.47,-6.24],
        [33,.25, 9.14,-6.72, 9.4,-7.32, 9.16,-8.1, 8.4,-8.25,
         8.25,-7.28, 8.19,-6.14, 8.52,-5.63, 8.9,-6.01],
        [43,0, 10.2,-6.93, 10.44,-8.34, 9.32,-9.07, 7.92,-8.9,
         8.11,-7.41, 7.76,-5.13, 9.06,-5.41, 9.84,-5.76],
        [51,0, 9.53,-7.47, 9.8,-9.52, 8.67,-10.17, 7.35,-9.7,
         7.79,-7.53, 7.41,-5.5, 8.36,-5.49, 9.18,-6.19],
        [58,.1, 8.8,-7.63, 9.28,-9.99, 8.24,-10.65, 6.9,-10.08,
         7.44,-8.41, 7.19,-5.66, 8.04,-5.29, 8.71,-6.29],
        [63,.28, 8.72,-8.32, 8.66,-10.06, 7.58,-10.71, 6.62,-10.58,
         7.32,-8.61, 7.19,-6.67, 7.92,-6.04, 8.69,-6.75],
        [69,.65, 8.25,-9.21, 8.26,-10.38, 7.22,-10.69, 6.52,-10.35,
         7.16,-9.20, 7.03,-7.63, 7.86,-7.30, 8.3,-8.21],
        [74,.94, 7.08,-9.91,.64,1.06],
        [78,1, 6.73,-11.02,.55,.65],
        [80,1, 6.49,-11.67,.52,.58],
        [82,1, 6.4,-11.98,.51,.54],
        [83,1, 6.4,-12.07],
    ],
    EDL: [
        [10.6,.69, 8.12,1.37],
        [13,.3, 10.92,.47, 10.68,-1.56, 9.66,-2.22, 8.45,-2.04,
         7.13,.45, 7.23,2.35, 8.89,3.14, 10.6,2.04],
        [17,.07, 12.05,1.17, 12.09,-.18, 8.85,-2.68, 7.95,-2.51,
         6.52,-.93, 6.31,1.8, 9.04,2.43, 11.14,4.39],
        [23,0, 12.17,2.59, 12.18,.02, 8.48,-3.06, 8.02,-2.48,
         6.95,-.98, 5.94,.95, 9.35,1.44, 10.08,5.96],
        [31,0, 12.58,2.31, 12.46,-.21, 8.77,-3.2, 8.81,-1.99,
         8.12,-.42, 7.01,.54, 9.37,.98, 10.35,5.62],
        [43,0, 11.78,1.81, 11.88,-1.53, 8.34,-4.01, 8.58,-2.12,
         8.01,-.21, 6.91,.58, 8.55,.94, 9.48,5.31],
        [51,.09, 10.85,1.37, 10.93,-2.19, 7.78,-4.34, 7.87,-2.18,
         7.54,.1, 6.97,.78, 7.91,1.36, 8.67,4.58],
        [58,.2, 9.82,.25, 9.88,-3.09, 7.79,-4.5, 7.44,-2.11,
         7.26,.24, 6.68,1.76, 7.85,3.26, 9.55,2.41],
        [63,.43, 8.85,.02, 8.76,-2.6, 7.42,-3.31, 6.99,-1.71,
         6.82,-.12, 6.2,1.83, 7.18,2.94, 8.76,2.01],
        [69,.76, 6.22,.96,.96,1.28],
        [74,.97, 5.27,1.49,.87,.66],
        [78,1, 4.84,1.93,.91,.57],
        [80,1, 4.65,2.36,.84,.49],
        [81,1, 4.55,2.57],
    ],
    EHL: [
        [26,.72, 7.4,-3.73],
        [31,.21, 8.49,-2.98, 7.93,-3.67, 7.38,-4.05, 6.41,-3.26,
         6.27,-1.57, 6.42,.03, 7.39,-.42, 8.28,-1.81],
        [43,0, 8.23,-2.76, 7.7,-4.41, 6.74,-4.65, 5.89,-3.76,
         5.86,-1.61, 5.75,.41, 6.87,.24, 7.85,-.51],
        [51,0, 7.4,-2.82, 7.39,-5.07, 6.52,-4.9, 5.64,-4.15,
         5.47,-1.84, 5.38,.74, 6.44,.62, 7.16,.25],
        [58,.12, 7.11,-2.33, 7.02,-4.82, 5.71,-5.0, 4.9,-4.31,
         4.8,-1.86, 4.69,.38, 6.23,.58, 6.65,2.21],
        [63,.34, 6.42,-.55, 6.62,-2.59, 5.62,-3.31, 4.86,-2.72,
         4.79,-1.35, 4.56,.26, 5.09,2.25, 6.11,2.18],
        [69,.8, 4.04,1.16,.84,1.17],
        [74,1, 3.05,1.71,.61,.59],
        [78,1, 2.98,2.36,.54,.5],
        [80,1, 2.99,2.97,.49,.48],
        [81,1, 3.03,3.29],
    ]
}


def handles(values):
    """A point tip, rounded shaft or asymmetric closed section."""
    if len(values) == 2:
        return np.tile(values, (8, 1))
    if len(values) == 4:
        z, x, width, depth = values
        a = -np.arange(8)*np.pi/4
        return np.column_stack((z+width*np.cos(a), x+depth*np.sin(a)))
    return np.reshape(values, (8, 2))


def local_position(model, body):
    pose = model["frames"][0]["matrices"][model["bodies"].index(body)]
    inv = np.linalg.inv(np.reshape(pose, (4, 4), order="F"))
    knee = np.asarray(model["knee0"])
    unit = model["layer"]["scale"]

    def local(zx, depth):
        world = knee + unit*np.array([zx[1], -depth, zx[0]])
        return (inv[:3, :3]@world + inv[:3, 3]).tolist()
    return local


def inside(ring):
    # Concave sections can have a vertex mean outside the visibility kernel.
    # Pick a radial reference with maximum clearance from every oriented
    # edge's line. If no such interior point exists, fail instead of drawing
    # or testing a reversed section. Used for labels and winding only.
    p = np.asarray(ring)
    dz, dx = (np.roll(p, -1, axis=0) - p).T
    n = np.stack((-dx, dz), axis=1)
    bounds = np.column_stack((n, np.linalg.norm(n, axis=1)))
    res = linprog([0,0,-1], bounds, (p*n).sum(1), bounds=(None, None))
    if not res.success or res.x[2] <= 0:
        raise ValueError("no interior reference for graphic section")
    return res.x[:2]


def interpolate(model, name):
    # Shape-preserving interpolation in depth. A periodic quadratic B-spline
    # across the eight handles keeps seams smooth without polygon clipping.
    rows = OUTLINES[name]
    body = "fibula" if name in (PL, PB, EHL) else "tibia"
    local = local_position(model, body)
    depths, controls = zip(*[(d, [t, *handles(v).ravel()]) for d,t,*v in rows])
    curve = PchipInterpolator(depths, controls)
    sequence = np.linspace(depths[0], depths[-1], 97)
    if name in (EDL,EHL):
        # The free-hand taper would enter the navicular during dorsiflexion.
        # Keep every upstream ring. Stop both drawings on the shank, before
        # the mobile foot. The final two handles shape the tangent only.
        # 79 is a graphic extent in this illustration, not an insertion or
        # a clearance rule for any other path.
        sequence = np.append(sequence[sequence<=78],79.)
    out = []
    for i, (depth, row) in enumerate(zip(sequence, curve(sequence), strict=True)):
        h = row[1:].reshape(8, 2)
        section = dict(body=body, local=local(h.mean(0), depth),
                       tint=float(np.clip(row[0], 0, 1)))
        if 0 < i < len(sequence)-1:
            ring = []
            for j in range(32):
                k, s = divmod(j, 4)
                t = s/4
                p = ((1-t)**2*h[k-1] + (1+2*t-2*t*t)*h[k] + t*t*h[(k+1)%8])/2
                ring.append(p)
            section["local"] = local(inside(ring), depth)
            section["ring"] = [local(p, depth) for p in ring]
        out.append(section)
    return out


def augment(model):
    layer = model["layer"]
    layer["schema"] = "muscle-04/display-only-v1"
    layer["groups"] = GROUPS
    layer["transition"] = "common plane, three graphic patches, no load partition"
    layer["septum"] = {"body":"fibula", "status":"schematic guide only"}
    local = local_position(model, "fibula")
    inner_outer = np.asarray(SEPTUM)
    depths = np.linspace(inner_outer[0, 0], inner_outer[-1, 0], 81)
    pts = PchipInterpolator(inner_outer[:, 0], inner_outer[:, 1:])(depths)
    layer["septum"]["edges"] = [[local(pair[:2], d), local(pair[2:], d)]
                                 for d, pair in zip(depths, pts, strict=True)]
    for name, code in NAMES.items():
        layer["profiles"][name] = interpolate(model, name)
        layer["status"][name] = dict(code=code, shape="conditional_hull",
            attachments="synthetic", registration=None, force="none",
            source="original drawing in the c06 standing knee frame",
            extent="shank only, continuation to foot omitted", pathIds=None)
    return model
