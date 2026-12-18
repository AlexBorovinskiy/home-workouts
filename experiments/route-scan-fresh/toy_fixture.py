"""One generated segment in the registered-declaration branch of the scanner."""

import ast
import hashlib
import itertools
import json

import numpy as np
from scipy.spatial.transform import Rotation

CASES = ("declared", "absent", "malformed", "partial")
# The literal SYNTHETIC in status would enable the scanner's permissive fallback.
STATUS = "GENERATED TEST ONLY (octahedra)"


def write_json(path, data):
    path.write_text(json.dumps(data, allow_nan=False), encoding="utf-8")


def generate(work, script, case, registry, frames):
    """Write only toy loader inputs. Return the expected F32LE hashes by mesh."""
    if case not in CASES:
        raise ValueError("unknown fixture")
    foot = next(ast.literal_eval(n.value) for n in ast.parse(script.read_bytes()).body
                if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) == "FOOT")
    bodies = ("tibia", "fibula", "talus", "calcaneus", "forefoot")
    for name in ("atlas-data", "plantar"):
        write_json(work / f"{name}.json", {})
    write_json(work / "axial-track.json", {"meshKeys": [], "symmetricFrame": {"transform": np.eye(4).ravel().tolist()}})
    for name in ("ct-knee", "ct-hip"):
        write_json(work / f"{name}.json", {"sides": {"r": {"centerM": [0., 0., 0.], "axis": [1., 0., 0.]}}})

    faces = []
    for signs in itertools.product([1, -1], repeat=3):
        tri = .03 * np.diag(signs)
        if signs[0] < 0:
            tri[0, 1:] = [.006, .009]  # avoid an opposite vertex tie in the built-in chord test
        faces.append(tri if np.prod(signs) > 0 else tri[[0, 2, 1]])
    solid = np.array(faces, dtype="<f4").reshape(-1, 3)
    hashes = {}
    for mesh in (*bodies[:-1], *foot):
        buf = solid[:-3] if case == "partial" and mesh == "fibula" else solid
        np.save(work / f"{mesh}_r.npy", buf, allow_pickle=False)
        hashes[mesh] = hashlib.sha256(buf.tobytes()).hexdigest()

    moved = np.eye(4)
    moved[0, 3] = .25
    pose = {key: moved.T.ravel().tolist() for key in bodies}
    m = np.eye(4)
    m[:3, :3] = Rotation.from_quat([2., 3., 5., 7.]).as_matrix()
    m[:3, 3] = [.014, .015, .017]
    pose["tibia"] = m.T.ravel().tolist()
    write_json(frames, {"frames": [{"t": 0., "bones_right": pose}]})

    def point(distance):
        return dict(body="tibia", xyz=(np.ones(3) * (.01 + distance / np.sqrt(3))).tolist())

    origin = point(-.0004)
    if case != "absent":
        face = .75 if case == "malformed" else 0
        origin["declared_contact"] = {"meshes": {"tibia": {"mesh_sha256": hashes["tibia"], "faces": [face]}}}
    write_json(registry, dict(status=STATUS, synthetic_only=True, units="m",
                              points={"A": origin, "B": point(.0036)}, muscles={"toy": {"path": ["A", "B"]}}))
    return hashes
