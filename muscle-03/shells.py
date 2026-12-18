"""Display-only shaping in standing knee-height units. No clinical points or MTU lengths."""
import numpy as np

IDS = ("gastroc_med", "gastroc_lat", "soleus", "tibialis_ant", "tibialis_post")
EDGE = {"members": list(IDS[:3]), "path": ["join", "heel"]}
# Control sections in percent of standing knee height, in the standing world basis.
# Each row is body, x/y/z offsets, depth and width radii, tendon-like tint [0..1].
# These are original illustration parameters. Never substitute them for measurements.
T, F, C, B, P = "tibia", "femur", "calcaneus", "fibula", "forefoot"
JOIN = (T, -14.1, -69, 1.35, 0, 0, 1)
PROFILES = {
    "gastroc_med": [
        (F, 0, 5.8, -5.8, 0, 0, 1),
        (T, -7.95, -2.95, -6.85, .9, 1.4, .87),
        (T, -9.5, -8, -5.1, 1.9, 3.0, .23),
        (T, -13.1, -16, -4.4, 3.1, 4.1, .05),
        (T, -15.55, -27, -3.8, 3.6, 4.7, .0),
        (T, -16.4, -36, -3.2, 3.05, 4.35, .04),
        (T, -16.25, -44, -2.3, 1.9, 3.25, .25),
        (T, -15.65, -52, -1.25, .85, 2.0, .85),
        (T, -14.95, -62, -.1, .54, 1.15, 1), JOIN],
    "gastroc_lat": [
        (F, 0, 5.55, 5.2, 0, 0, 1),
        (T, -7.75, -2.95, 6.5, .83, 1.36, .87),
        (T, -9.1, -8, 6.95, 1.85, 2.55, .3),
        (T, -12.85, -15, 6.45, 2.7, 3.65, .08),
        (T, -15.5, -24, 5.65, 3.12, 4.05, .0),
        (T, -16.2, -32, 5.25, 2.55, 3.67, .11),
        (T, -16.3, -40, 4.85, 1.4, 2.95, .46),
        (T, -15.8, -49, 4.25, .76, 2.1, .9),
        (T, -14.9, -62, 2.95, .52, 1.12, 1), JOIN],
    "soleus": [
        (B, 0, -11.4, 7.5, 0, 0, .82),
        (B, -7.55, -15.5, 5.1, 1.1, 4.4, .27),
        (T, -8.95, -22.5, 2.65, 1.93, 7.65, .09),
        (T, -10.5, -32, 1.85, 2.28, 9.05, .0),
        (T, -11.25, -41, 1.65, 2.53, 8.63, .0),
        (T, -11.92, -50, 1.35, 2.44, 6.8, .09),
        (T, -12.55, -57, 1.2, 1.68, 4.45, .27),
        (T, -13.05, -63, 1.25, 1.05, 2.75, .63), JOIN],
    "tibialis_ant": [
        (T, 4.6, -10.9, 0, 0, 0, .68),
        (T, 4.55, -16, 7.12, 1.85, 1.5, .1),
        (T, 4.13, -25.5, 6.92, 2.9, 2.28, .0),
        (T, 3.68, -35, 6.95, 2.97, 2.28, .0),
        (T, 3.3, -47, 6.32, 2.41, 1.86, .12),
        (T, 2.28, -57, 4.95, 1.65, 1.32, .38),
        (T, 1.15, -66, 3, .81, .74, .87),
        (T, 1.48, -74, 1.05, .55, .65, 1),
        (P, 2.48, -81.4, -.05, .49, .62, 1),
        (P, 4.8, -85.3, -.71, .52, .68, 1),
        (P, 7.85, -88.9, 0, 0, 0, 1)],
    "tibialis_post": [
        (T, 0, -19.5, 3.2, 0, 0, .74),
        (T, -3.96, -25.9, 3.72, .97, 1.24, .07),
        (T, -5.41, -36, 3.15, 1.56, 1.82, .0),
        (T, -6.17, -46, 2.33, 1.76, 1.83, .08),
        (T, -7.2, -55, 1.07, 1.39, 1.48, .19),
        (T, -7.95, -64, -.59, .97, .89, .62),
        (T, -8.48, -71, -2.18, .57, .55, .95),
        (T, -8.85, -77, -4.5, .54, .49, 1),
        (T, -7.52, -82, -5.14, .51, .5, 1),
        (P, -4.34, -86.8, -4.1, .55, .5, 1),
        (P, -.65, -87.3, -3, .56, .49, 1),
        (P, 2.11, -86.8, 0, 0, 0, 1)],
    "achilles": [
        (T, *JOIN[1:4], 0, 0, 1),
        (C, 0, -90.7, .52, 0, 0, 1)]
}
# Only a graphical tangent plane along a stated standing axis, not a marked face.
# Support bands are purposely independent of all review masks.
SUPPORT = {
    ("gastroc_med", 0): ("femur", 0, -1),
    ("gastroc_lat", 0): ("femur", 0, -1),
    ("soleus", 0): ("fibula", 0, -1),
    ("tibialis_ant", 0): ("tibia", 2, +1),
    ("tibialis_post", 0): ("tibia", 0, -1),
    ("tibialis_ant", -1): ("medial_cuneiform", 2, -1),
    ("tibialis_post", -1): ("navicular", 2, -1),
    ("achilles", -1): ("calcaneus", 0, -1),
}


def make(motion, surfaces, registry):
    if (tuple(registry["muscles"]) != IDS or registry["side"] != "R" or
            registry["achilles"] != EDGE or registry["status"] != "SYNTHETIC ONLY"):
        raise ValueError("pilot identities / shared edge")
    paths = {k: registry["muscles"][k]["path"] for k in IDS}
    if paths != {
        "gastroc_med": ["gm", "join", "heel"], "gastroc_lat": ["gl", "join", "heel"],
        "soleus": ["sol", "join", "heel"], "tibialis_ant": ["ta", "front", "foot1"],
        "tibialis_post": ["tp", "back", "foot2"],
    }:
        raise ValueError("unexpected topology")
    f = motion["frames"][0]
    pose = {k: np.reshape(v, (4, 4), order="F") for k, v in f["bones_right"].items()}
    knee = np.asarray(f["knee_centre_right"])
    unit = (knee[1]-motion["floor"]["y_m"])/100
    profiles = {}
    for key, sections in PROFILES.items():
        result = []
        for i, (body, x, y, z, depth, width, tint) in enumerate(sections):
            center = np.array([x, y, z], dtype=float)
            guide = SUPPORT.get((key, -1 if i == len(sections)-1 else i))
            if guide:
                mesh, axis, sign = guide
                transform = pose[body]
                sample = (surfaces[mesh]@transform[:3, :3].T+transform[:3, 3]-knee)/unit
                other = np.arange(3) != axis
                band = np.all(np.abs(sample[:, other]-center[other]) < .75, axis=1)
                if not band.any():
                    raise ValueError("empty support band "+mesh)
                center[axis] = sign*(np.max(sign*sample[band, axis])+.18)
            local = np.linalg.solve(pose[body], np.r_[knee+center*unit, 1])[:3]
            result.append(dict(body=body, local=local.tolist(), radii=[depth*unit, width*unit],
                               tint=tint, guide=guide[0] if guide else None))
        profiles[key] = result
    for key in EDGE["members"]:
        if profiles[key][-1] != profiles["achilles"][0]:
            raise ValueError("disconnected Achilles")
    # Only names and incidence come from the legacy grid. This structure deliberately
    # lacks a solver registry, mechanical coordinates and attachment records.
    status = {k: dict(shape="conditional_hull", attachments="synthetic", force="none",
                      source="standing knee, floor and right bone envelopes", registration=None)
              for k in profiles}
    return dict(schema="muscle-03/display-only-v1", units="m", side="R",
                status=status, activation=None, profiles=profiles, pathIds=paths,
                shared={"achilles": registry["achilles"]}, scale=unit,
                posteriorLocal=(-pose['tibia'][0, :3]).tolist(), upLocal=pose['tibia'][1, :3].tolist(),
                lateralLocal=pose["tibia"][2, :3].tolist())
