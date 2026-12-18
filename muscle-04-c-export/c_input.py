"""Read the five *uncorrected* C samples. Standalone: Python 3.11+ and NumPy."""
from collections.abc import Mapping
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from types import MappingProxyType
from zipfile import ZipFile

import numpy as np


SCHEMA = "muscle-04/c-display-base-v1"
REV = "fabc8abd140aec7fc0086b4e71e38db05b26c540"
C_ZIP = "7a68a329ecfe36fa97ba96e456d1bc366f0dd8c5a5954c5b49dfd9d4b687bc59"
# Independent transport receipt. Never obtain this from the supplied file.
SAMPLE_SHA256 = "237d744ca6498bfaef368c76687aa38c51a9a83755ae1c824247ddfed81eb1cf"
BELLIES = ("soleus", "gastroc_med", "gastroc_lat")
ACH = "achilles"
NAMES = (*BELLIES, ACH)
POSES = ("standing", "key120", "mid120_121", "key154", "hold154")
SPACE = dict(side="R", frame="world", units="m", time="s",
             axes={"+X": "anterior", "+Y": "up", "+Z": "right"},
             matrices="4x4 local to world, column-major, column vectors")
STATIC = ("ids", "F", "fixed_rim", "cap", "junction")
DYNAMIC = ("V", "C")


class Rejected(ValueError):
    """Stable failure reason, without file contents or coordinates."""


def require(ok, reason):
    if not ok:
        raise Rejected(reason)


def sha(data):
    return sha256(data).hexdigest()


def canonical(obj):
    return json.dumps(obj, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()


def identical(a, b):
    # Signed zero counts. Never round a candidate back to float32 for comparison.
    return (isinstance(b, np.ndarray) and a.dtype == b.dtype and a.shape == b.shape
            and a.tobytes() == b.tobytes())


@dataclass(frozen=True)
class Surface:
    """IDs are (slot, ring, j) in this named C mesh. j=-1 for either pole."""
    sample_id: str
    mesh: str
    ids: np.ndarray
    F: np.ndarray
    fixed_rim: np.ndarray
    cap: np.ndarray
    junction: np.ndarray
    V: np.ndarray
    C: np.ndarray

    @property
    def count(self):
        return len(self.C) - 1

    def binding(self, pose):
        require(pose["id"] == self.sample_id, "sample-id")
        h = sha256(canonical([SCHEMA, C_ZIP, self.sample_id, pose["time"], pose["index"],
                              pose["alpha"], self.mesh]))
        for field in (*STATIC, *DYNAMIC):
            h.update(getattr(self, field).tobytes())
        return h.hexdigest()

    def check_input(self, candidate):
        """Check a solver's input copy before edits, against this trusted snapshot."""
        require(isinstance(candidate, Surface) and candidate.sample_id == self.sample_id
                and candidate.mesh == self.mesh, "sample-or-mesh")
        for field in (*STATIC, *DYNAMIC):
            require(identical(getattr(self, field), getattr(candidate, field)), "changed-" + field)


def check_junction(topology, pose, surfaces):
    """Check all declared correspondences in the actual buffers of this pose."""
    ach = surfaces[ACH]
    join = np.asarray(pose["profile"]["join"], dtype="<f4")
    for name in NAMES:
        s, layout = surfaces[name], topology[name]
        require(identical(s.V[layout["join_slot"]], join), "shared-join")
        pole = layout["cap_center_slot"]
        require(identical(s.V[pole], s.C[0 if name == ACH else -1].astype("<f4")), "cap-center")
        pairs = np.asarray(layout["rim_to_achilles"], dtype="<i4")
        a, b = pairs.T
        require(np.array_equal(a, np.flatnonzero(s.fixed_rim)), "rim-mask")
        require(identical(s.V[a], ach.V[b]), "rim-displaced")


@dataclass(frozen=True)
class Examples:
    manifest: dict
    surfaces: Mapping[str, Mapping[str, Surface]]

    def check_input(self, sample_id, candidate):
        """No nearest sample selection. This is not a validator for corrected output."""
        require(sample_id in POSES and tuple(candidate) == NAMES, "sample-or-mesh-order")
        for name in NAMES:
            self.surfaces[sample_id][name].check_input(candidate[name])


def load_bytes(raw):
    """Check the out-of-band digest BEFORE opening any ZIP or NPY member."""
    require(sha(raw) == SAMPLE_SHA256, "example-sha256")
    with ZipFile(BytesIO(raw)) as z:
        doc = json.loads(z.read("manifest.json"))
        require(doc["schema"] == SCHEMA and doc["source"]["commit"] == REV
                and doc["source"]["archive_sha256"] == C_ZIP, "source")
        require(doc["space"] == SPACE and tuple(doc["order"]) == NAMES
                and tuple(p["id"] for p in doc["poses"]) == POSES, "sampling")
        hashes = doc["files_sha256"]
        require(z.namelist() == sorted([*hashes, "manifest.json"]), "members")
        files = {path: z.read(path) for path in hashes}
        require(all(sha(files[path]) == digest for path, digest in hashes.items()), "member-digest")

    def read(directory, name, fields):
        arrays = {}
        for field in fields:
            file = files[f"{directory}/{name}/{field}.npy"]
            a = np.load(BytesIO(file), allow_pickle=False)
            # Back the returned arrays with immutable bytes, including shared topology.
            arrays[field] = np.frombuffer(a.tobytes(), a.dtype).reshape(a.shape)
        return arrays

    common = {name: read("topology", name, STATIC) for name in NAMES}
    result = {}
    for pose in doc["poses"]:
        sid = pose["id"]
        surfaces = {}
        for name in NAMES:
            s = Surface(sid, name, **common[name], **read(sid, name, DYNAMIC))
            require(sha(s.F.tobytes()) == doc["topology"][name]["faces_int32_sha256"]
                    and sha(s.V.tobytes()) == pose["source_float32_sha256"][name]
                    and s.binding(pose) == pose["binding_sha256"][name], "source-binding")
            surfaces[name] = s
        check_junction(doc["topology"], pose, surfaces)
        result[sid] = MappingProxyType(surfaces)
    return Examples(doc, MappingProxyType(result))


def load(path):
    return load_bytes(Path(path).read_bytes())
