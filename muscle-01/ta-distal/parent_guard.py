"""Check two possible right TA endpoints on the unchanged forefoot proxy.

The original face ID identifies a review token. No coordinates are inferred
from that ID. Both route probes use the same synthetic foot1 from MUSCLE-01.
"""
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OWNERS = {"R.MC": "medial_cuneiform", "R.MT1": "metatarsal_1"}


@dataclass(frozen=True)
class Face:
    bone: str
    mesh: str
    mesh_sha256: str
    patch: str
    face: int


@dataclass(frozen=True)
class Parent:
    side: str
    bone: str
    world: tuple  # one synthetic column-major 4x4 in metres


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def pinned(path, oid):
    raw = (ROOT / path).read_bytes()
    header = f"blob {len(raw)}\0".encode("ascii")
    require(hashlib.sha1(header + raw, usedforsecurity=False).hexdigest() == oid, "source blob")
    return json.loads(raw)


def check_pair(faces, parents):
    # af08353e9637fe28960a8a49901f4639961afc4b and 25d606738983719e36ea29a78a4bb028cf16dab1.
    registry = pinned("bindings/right.json", "549b20319684e2c0ab9896b0785566f40f0e5c22")
    review = pinned("ta-distal/candidates.json", "a68dc4d6db3723e452c6638a3705685b9d62c849")
    require(registry["units"] == "m" and registry["layout"] == "column-major 4x4, column vectors"
            and review["actuator"] == "tibialis_ant" and review["reviewOnly"]
            and review["status"] == "BLOCKED", "review source")
    require(type(faces) is dict and type(parents) is dict and
            set(faces) == set(parents) == set(OWNERS), "right TA roles")
    for role, bone in OWNERS.items():
        src, masks = registry["bones"][bone], review["bones"][bone]
        face, parent = faces[role], parents[role]
        require(isinstance(face, Face) and isinstance(parent, Parent), "typed face and parent")
        require(face.bone == bone == parent.bone and parent.side == src["side"] == "R",
                "bone / pose parent")
        require(src["rigidProxy"] and src["body"] == "forefoot" and src["rigBody"] == "calcn_r",
                "forefoot proxy")
        require(face.mesh == src["mesh"] and
                face.mesh_sha256 == src["positionsF32LESha256"] == masks["positionsSHA256"],
                "mesh identity")
        require(face.patch in (role + ".medial", role + ".plantar") and
                type(face.face) is int and 0 <= face.face < src["vertices"] // 3 and
                face.face in masks["faceIds"][face.patch], "original review face")
        m = np.asarray(parent.world)
        require(m.shape == (16,) and m.dtype.kind in "fiu" and
                np.array_equal(m[3::4], [0, 0, 0, 1]), "column-major world pose")
        # af08353e9637fe28960a8a49901f4639961afc4b muscle-01/bindings/check.py
        # cm() lines 51-55 and layout line 146. Translation in metres, rotation
        # dimensionless. Explicit rtol matches np.testing.assert_allclose.
        with np.errstate(over="ignore", invalid="ignore"):
            world = m.astype(float, copy=False).reshape(4, 4, order="F")
            require(np.isfinite(world).all(), "column-major world pose")
            r = world[:3, :3]
            require(np.allclose(r.T @ r, np.eye(3), atol=1e-7, rtol=1e-7) and
                    abs(np.linalg.det(r) - 1) < 1e-7, role + " nonrigid world pose")
    return dict(candidate="UNKNOWN", binding=False, release=False, force=False)


def probe(faces, parents, evaluate):
    """Exercise build.evaluate successively for the same synthetic TA path."""
    status = check_pair(faces, parents)  # Validate both before consuming either.
    reg = pinned("registry.synthetic.json", "6117e6bbf3eaa24bcc11fa9f9e257f07b121294c")
    muscle = reg["muscles"]["tibialis_ant"]
    path = muscle["path"]
    require(reg["status"] == "SYNTHETIC ONLY" and path == ["ta", "front", "foot1"] and
            reg["points"][path[-1]]["body"] == "forefoot", "TA fixture")
    route = dict(reg, muscles={"tibialis_ant": muscle},
                 points={k: reg["points"][k] for k in path})
    endpoints = {}
    for role in OWNERS:
        world = np.asarray(parents[role].world, dtype=float).reshape(4, 4, order="F")
        points, _ = evaluate(route, {"tibia": np.eye(4)[None], "forefoot": world[None]})
        endpoints[role] = points[path[-1]][0]
    return status, endpoints
