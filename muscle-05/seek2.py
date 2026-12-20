"""Private seek2 B only. Identity, physical clock and the patella parent guard.

No alternate input mode. Only a source ZIP that matches all pins reaches ZipFile.
All mesh arrays stay in memory. +X anterior, +Y superior, +Z right, metres.
"""
from __future__ import annotations

import base64
import binascii
from typing import NamedTuple
import hashlib
import io
import json
from pathlib import Path
import re
from zipfile import ZipFile

import numpy as np


SOURCE = "6cce7c4bc7c740054083758b78b2b685918fd142"
SEEK2 = "989b902c38ae54068daf6f3a9fe6e9b2b6b770f5a2c3c47391a8ef7b12086222"
SOURCE_BYTES = 56_131_164
B_REPLAY = "69deacda28a168d7d07e015e8d9882bb394ceaee33ac492a90e56aadc2840cae"
B_GENERATOR = "52660aa992b9c9d488b968d9b26e6b4e219cdadf"
PINS = {
    "par-viewer.js": "5a86150e68f74caf137b5a5c2fca9bb5d6a75c8df5e91bcb35b7a9e0d8dc23ba",
    "shoulder-report.json": "52b970d9212739e87e02a54e42792eada081f17965f41443abfd50bf5726b2e7",
    "replay-data.js": "d7bbda7e7f5c13cee52cf670ec9ba0e657feba956e6c377d794a8bc01c08d662",
    "shoulder-replay.js": B_REPLAY,
    "three-offline.js": "1e71e71b8384bdd161d29b0ccb2663b81535612d55df393ed01a344a8aa9218b",
}
TABLE = "41d7784059b522a1b600914099927cf0fe3c15ab2918a87b6e7cfd73451c01c8"
SHARDS = tuple(f"ct-geometry-{k:02d}.js" for k in range(13))
TIBIA, FIBULA, FEMUR, PATELLA = 0, 1, 19, 20
# Source-order identity from Anatomy #7882403374. Never reindex by proximity.
RIGHT = {
    TIBIA: ("tibia", 153136, "cd6de060469c62fd8e71b2f5a04a543f43a6f2bb9a2c3af929a96e0d2bee2d4d"),
    FIBULA: ("fibula", 57344, "83e466dbcfb060e70f2fa7f182e6b109fb5ed6f6113a1cca22327b7109e82946"),
    FEMUR: ("femur", 217404, "8b9067fa2cc5728c3d445601e8a4db446d5841a1259ff97976b9d086e60b9593"),
    PATELLA: ("patella", 14984, "eb9b4244bbf1b7f82ad7a4a9cf44fe1661a030bdaa920ec3bc2ca94b180ca1ee"),
}
CAP_THIRDS = (
    (818, 12209, "8def09a8c7e31fc5d172b5a1cca6155d184654dcf1b2dbb6e1be630034a2595d"),
    (1106, 13647, "4ce8c003a846be8b1b0a7dcbc08b3410ddc38870f9930f293894f08a40691b84"),
    (822, 13055, "94d08b58e5806519728e6c41f4a5dc117543724eb41019aafee40370770e7b71"),
)


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


class InputError(ValueError):
    """Fixed diagnostic only, never raw input or a private path."""


def require(condition, reason):
    if not condition:
        raise InputError(reason)


def encode(item):
    return json.dumps(item, allow_nan=False, separators=(",", ":"), sort_keys=True).encode()


def source_bytes(path):
    path = Path(path)
    require(path.is_file() and path.stat().st_size == SOURCE_BYTES, "exact seek2 size required")
    raw = path.read_bytes()
    require(sha(raw) == SEEK2, "exact seek2 SHA-256 required")
    return raw


def clock(frames):
    """Check all paired poses. An unchanged first/last frame is insufficient."""
    require(len(frames) == 571, "571 B keys required")
    holds = [(k, f["t"], f["holdUntil"]) for k, f in enumerate(frames) if "holdUntil" in f]
    require(holds == [(285, 2, 2.5)] and frames[286]["t"] > 2.5, "unexpected hold")
    times = np.asarray([f["t"] for f in frames], dtype=float)
    depths = np.asarray([f["pelvisDropMm"] for f in frames], dtype=float)
    require(times[0] == 0 and times[-1] == 4.5 and np.all(np.diff(times) > 0),
            "unexpected clock")
    require(depths[0] == depths[-1] == 0 and np.all(np.diff(depths[:286]) > 0)
            and np.all(np.diff(depths[285:]) < 0), "unexpected descent or ascent")
    require(all(f["phase"] == ("descent" if k <= 285 else "ascent")
                and np.isfinite(f["kneeFlexDeg"]) for k, f in enumerate(frames)), "phase or knee")
    for k in range(285):
        a, b = frames[k], frames[-1-k]
        require(a["t"] + b["t"] == 4.5 and dict(a, t=b["t"], phase=b["phase"]) == b,
                "unexpected B return")
    return times


def load_replay(blob):
    prefix = b"window.CT_REPLAY = "
    require(sha(blob) == B_REPLAY and blob.startswith(prefix) and blob.rstrip().endswith(b";"),
            "seek2 B script required")
    data = json.loads(blob.rstrip()[len(prefix):-1])
    require(data["schema"] == "claude-v5d-ct-replay-v1" and data["sourceCommit"] == B_GENERATOR
            and not data["geometry"] and len(data["meshes"]) == 160
            and sha(encode(data["meshes"])) == TABLE, "B provenance or bone table")
    frames = data["frames"]
    clock(frames)
    mats = np.asarray([f["matrices"] for f in frames], dtype=float)
    require(mats.shape == (571, 160, 16) and np.isfinite(mats).all(), "B matrix table")
    poses = mats.reshape(571, 160, 4, 4).swapaxes(-1, -2)
    require(np.all(poses[..., 3, :] == [0, 0, 0, 1]), "matrix convention")
    return data, poses


def pieces(blob):
    """Decode inert JSON argument lists, also for multi-argument push calls."""
    decoder = json.JSONDecoder()
    src = blob.decode()
    calls = re.compile(r"(?:window\.)?CT_REPLAY\.geometry\.push\s*\(")
    pos = 0
    while hit := calls.search(src, pos):
        pos = hit.end()
        while True:
            while src[pos].isspace():
                pos += 1
            g, pos = decoder.raw_decode(src, pos)
            require(isinstance(g, dict), "mesh argument")
            yield g
            while src[pos].isspace():
                pos += 1
            if src[pos] == ")":
                break
            require(src[pos] == ",", "geometry separator")
            pos += 1


class Buffers(NamedTuple):
    """Read-only views of both raw buffers. Expansion never renumbers source faces."""
    positions: np.ndarray
    indices: np.ndarray | None
    vertex_sha256: str
    index_sha256: str | None

    def triangles(self):
        if self.indices is None:
            return self.positions.reshape(-1, 3, 3)
        out = self.positions[self.indices.reshape(-1, 3)]
        out.setflags(write=False)
        return out


def _bytes(g, field):
    encoded = g.get(field)
    require(isinstance(encoded, str) and encoded, "missing or empty geometry buffer")
    try:
        return base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error):
        raise InputError("invalid base64 geometry buffer") from None


def buffers(g):
    """Decode seek2's unindexed triangles and indexed uint16LE faces (#7883276096)."""
    count = g.get("positionCount")
    require(type(count) is int and count >= 3, "invalid position count")
    raw = _bytes(g,"positionsF32LE")
    require(len(raw) == count * 12, "invalid F32LE position size")
    points = np.frombuffer(raw, dtype="<f4").reshape(count,3)
    require(np.isfinite(points).all(), "non-finite mesh")
    n, bits = g.get("indexCount"), g.get("indexBits")
    if g.get("indicesLE") in (None, ""):
        require(all(v is None or (type(v) is int and v == 0) for v in (n,bits)),
                "declared index buffer missing")
        require(count % 3 == 0, "incomplete unindexed triangles")
        return Buffers(points,None,sha(raw),None)
    require(type(bits) is int and bits == 16, "seek2 requires uint16LE indices")
    require(type(n) is int and n >= 3 and n % 3 == 0, "invalid index count")
    raw_ix = _bytes(g,"indicesLE")
    require(len(raw_ix) == n * 2, "invalid uint16LE index size")
    indices = np.frombuffer(raw_ix, dtype="<u2")
    require(indices.max().item() < count, "index outside position buffer")
    return Buffers(points,indices,sha(raw),sha(raw_ix))


def surface(g):
    """Preserve the two-value QA interface. buffers(g) also exposes the raw index hash."""
    decoded = buffers(g)
    return decoded.triangles(), decoded.vertex_sha256


def format_inventory(records, meshes):
    """Storage and mounted instances are distinct, as measured by QA #7884108594.

    load_replay checks the exact ordered table digest (including each mirror bit).
    Here check references and aggregate formats without mounting any unused record.
    """
    require(len(meshes) == 160 and len(records) == 139, "seek2 geometry counts")
    require(len({m.get("id") for m in meshes}) == len(meshes) and
            all(isinstance(m.get("id"),str) and m["id"] for m in meshes),
            "missing or duplicate instance ID")
    require(all(m.get("geometry") in records for m in meshes), "missing geometry reference")
    require(all(type(m.get("mirrorZ",False)) is bool for m in meshes), "invalid mirror bit")
    referenced = {m["geometry"] for m in meshes}
    indexed = {key for key, g in records.items() if g.indices is not None}
    unused = set(records)-referenced
    require(len(indexed)==60 and len(referenced)==107 and len(unused)==32 and
            len(indexed & referenced)==30 and len(indexed & unused)==30,
            "seek2 stored or referenced formats")
    uses = [m for m in meshes if m["geometry"] in indexed]
    mirrors = sum(bool(m.get("mirrorZ")) for m in meshes)
    indexed_mirrors = sum(bool(m.get("mirrorZ")) for m in uses)
    require(len(uses)==60 and indexed_mirrors==30 and mirrors==53, "seek2 instance formats")
    # Reflections reuse the selected source. Never replace them with unused native-left records.
    return dict(records=len(records), unindexed=len(records)-len(indexed),
                indexedU16=len(indexed), referenced=len(referenced), unused=len(unused),
                indexedReferenced=len(indexed & referenced), indexedUnused=len(indexed & unused),
                indexedInstances=len(uses), indexedMirrors=indexed_mirrors,
                unindexedInstances=len(meshes)-len(uses), unindexedMirrors=mirrors-indexed_mirrors,
                instances=len(meshes))


def instance_faces(faces, mirror):
    """Reverse winding once for reflected faces, including expanded indexed triangles."""
    if mirror:
        return faces[:, [0,2,1], :] * [1.,1.,-1.]
    return faces.astype(float)


def xform(matrix, points):
    """Apply one column-major source pose (decoded as a numpy matrix) to many rows."""
    return points @ matrix[:3, :3].T + matrix[:3, 3]


class Seek2:
    def __init__(self, path):
        self.raw = source_bytes(path)
        with ZipFile(io.BytesIO(self.raw)) as z:
            require(len(z.namelist()) == len(set(z.namelist())) == 25 and z.testzip() is None,
                    "source ZIP CRC or membership")
            require(all(sha(z.read(k)) == v for k, v in PINS.items()), "source member identity")
            self.data, self.poses = load_replay(z.read("shoulder-replay.js"))
            self.meshes = self.data["meshes"]
            self.frames = self.data["frames"]
            self.buffers = {}
            for name in SHARDS:
                for g in pieces(z.read(name)):
                    ident = g["id"]
                    require(ident not in self.buffers, "duplicate mesh")
                    self.buffers[ident] = buffers(g)
            self.inventory = format_inventory(self.buffers, self.meshes)
            self.surfaces = {k:b.triangles() for k,b in self.buffers.items()}
            self.hashes = {k:b.vertex_sha256 for k,b in self.buffers.items()}
            self.index_hashes = {k:b.index_sha256 for k,b in self.buffers.items()}
            for i, (name, count, digest) in RIGHT.items():
                m = self.meshes[i]
                require(m["id"] == name+"-r" and not m.get("mirrorZ") and
                        self.index_hashes[m["geometry"]] is None and
                        self.hashes[m["geometry"]] == digest and len(self.local(i)) == count,
                        "right source identity")
        self.cap = candidate_cap(self.standing(PATELLA))
        self.negative = parent_control(self.poses, self.cap)

    def local(self, i):
        mesh = self.meshes[i]
        return instance_faces(self.surfaces[mesh["geometry"]], mesh.get("mirrorZ"))

    def standing(self, i):
        return xform(self.poses[0, i], self.local(i))


def candidate_cap(faces):
    """Reproduce Anatomy's *search regions* only. No tissue boundary or enthesis."""
    c = faces.mean(axis=1)
    n = np.cross(faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0])
    area2 = np.linalg.norm(n, axis=-1)
    n = n / np.where(area2 > 0, area2, 1)[:, None]
    f = faces.reshape(-1, 3)
    _, y, z = ((c - f.min(axis=0)) / np.ptp(f, axis=0)).T
    cap = (y >= .70) & (n[:, 1] >= .25) & (n[:, 0] >= -.25) & (area2 > 0)
    out = []
    for k, (count, sample, digest) in enumerate(CAP_THIRDS):
        ids = np.flatnonzero(cap & (np.searchsorted([1/3, 2/3], z, side="right") == k))
        require(len(ids) == count and sha(ids.astype("<u4").tobytes()) == digest, "candidate IDs")
        center = np.average(c[ids], axis=0, weights=area2[ids])
        representative = ids[np.argmin(np.linalg.norm(c[ids]-center, axis=-1))]
        require(representative == sample, "candidate centroid")
        out.append(c[representative])
    return np.array(out)


def parent_control(poses, points):
    """Both deliberately wrong bindings coincide at stance and return. Test inside the cycle."""
    def follow(i):
        local = xform(np.linalg.inv(poses[0, i]), points)
        return local @ poses[:, i, :3, :3].swapaxes(-1, -2) + poses[:, i, None, :3, 3]

    ref = follow(PATELLA)
    observed = {}
    for i, minimum in ((FEMUR, .08), (TIBIA, .03)):
        drift = np.linalg.norm(follow(i) - ref, axis=-1)
        require(drift[[0, -1]].max() < 1e-10 and np.all(drift[1:-1].max(axis=0) > minimum),
                "patellar parent control")
        observed[RIGHT[i][0]] = (drift.max(axis=0)*1000).round(1).tolist()
    return observed


def sample_plan(frames, full=True):
    """Emit only [seconds, stored-key flag, lower index, display angle]."""
    times = clock(frames)
    samples = {f["t"]: i for i, f in enumerate(frames)
               if full or i in (0, 143, 284, 285, 286, 427, 570)}
    if full:
        for a,b in zip(frames,frames[1:]):
            samples[(a.get("holdUntil",a["t"])+b["t"])*.5] = None
    for t in (1, 1.999, 2.001, 2.25, 2.499, 2.5, 2.501, 3.5):
        samples.setdefault(t,None)
    out = []
    for t,key in sorted(samples.items()):
        i = int(np.searchsorted(times,t,side="right"))-1
        a, b = frames[i], frames[min(i+1, 570)]
        start = a.get("holdUntil",a["t"])
        u = 0 if t <= start else (t-start)/(b["t"]-start)
        require(0 <= u < 1 and (key is None or i == key), "sample timing")
        out.append([t,key is not None,i,a["kneeFlexDeg"]+(b["kneeFlexDeg"]-a["kneeFlexDeg"])*u])
    return out
