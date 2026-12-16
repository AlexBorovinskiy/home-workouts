"""Read only the pinned Soleus-3D search lists. Never run HTML or import display XYZ."""
from collections import defaultdict
import json
import re

import numpy as np

from geometry import BONES, load, require, sha

HTML_SHA = "8bf47f9afdd1caf834e5155823ebf3d6b02fe054c8156dfe59b5f06c978aa614"
HTML_SIZE = 8864888
# #7787418198, #7787640133. SHA-256 of ascending original IDs encoded as uint32 LE.
PROOF = (
    ("tibia", "a6389beb6fafd841fc364edaaa071858206147b7d3cbd2e3d010457d4301d412", (5864, 516, 28)),
    ("tibia", "6461aeb411d8ed16170864d02e86dee51028cdddd00d15652b86b3f45ee574c5", (3944, 521)),
    ("fibula", "1de0edd32b371b0142da5577ea94e15e427c5526270a7f171af457cccc427457", (1598,)),
    ("fibula", "9ae10370f1b59efe6adcbb0e46160e627c366bccdd2bec9b580147947c148ff7", (2329,)),
    ("calcaneus", "ac6b371e543b010e5fec63a7a5667aaed7610c12fa02670fb6bd715536b0dc1f", (1893,)),
    ("calcaneus", "dc6763e08c69187cec78560d2e420a516a16c4c234d165117a857920f8917673", (2196,)),
)


def face_hash(ids):
    return sha(np.asarray(ids, dtype="<u4").tobytes())


def partition(tri, ids):
    """Only the selected faces. Weld exact duplicates for adjacency, retain every ID."""
    _, vertex = np.unique(tri[ids].reshape(-1, 3), axis=0, return_inverse=True)
    edges = defaultdict(list)
    for face, (a, b, c) in zip(ids, vertex.reshape(-1, 3)):
        for u, v in ((a, b), (b, c), (c, a)):
            edges[min(u, v), max(u, v)].append(face)
    adj = defaultdict(set)
    for faces in edges.values():
        if len(faces) == 2:
            a, b = faces
            adj[a].add(b)
            adj[b].add(a)
    unseen, parts = set(ids), []
    while unseen:
        start = unseen.pop()
        part, pending = [start], [start]
        while pending:
            for face in adj[pending.pop()]:
                if face in unseen:
                    unseen.remove(face)
                    pending.append(face)
                    part.append(face)
        parts.append(sorted(part))
    return sorted(parts, key=lambda part: (-len(part), part[0]))


def decode_html(path):
    # Bound the read before parsing. The renderer and its standing-mm geometry
    # are not sources of coordinates for the editor.
    with path.open("rb") as f:
        raw = f.read(HTML_SIZE+1)
    require(len(raw) == HTML_SIZE and sha(raw) == HTML_SHA, "Soleus-3D.html SHA-256")
    text = raw.decode("utf-8")
    matches = list(re.finditer(r"\bconst\s+data\s*=\s*(?=\{)", text))
    require(len(matches) == 1, "expected one const data JSON literal")
    data, _ = json.JSONDecoder().raw_decode(text, matches[0].end())
    require(type(data) is dict and type(data.get("g")) is list and
            type(data.get("p")) is list and len(data["p"]) == 6, "HTML g/p layout")
    return data["p"], len(data["g"])


def bind(rows, count, meta, tri):
    """The sorted-ID proof binds each p to its bone independently of g ordering."""
    require(len(rows) == len(PROOF) == 6 and set(tri) == set(BONES), "six masks / three bones")
    out, indices, used = {}, {}, defaultdict(set)
    for bone in BONES:
        source = meta["bones"][bone]
        v = tri[bone]
        require(source["body"] == bone and v.shape == (source["faceCount"], 3, 3)
                and v.dtype == np.dtype("<f4") and sha(v.tobytes()) == source["mesh_sha256"],
                "bone / mesh SHA-256")
    for i, (bone, digest, sizes) in enumerate(PROOF):
        key, row = "p%d" % i, rows[i]
        require(type(row) is list and len(row) == 2, key + " mask layout")
        index, ids = row
        require(type(index) is int and 0 <= index < count and
                indices.setdefault(bone, index) == index and
                len(set(indices.values())) == len(indices), key + " bone index")
        require(type(ids) is list and len(ids) == sum(sizes) and
                all(type(f) is int and 0 <= f < len(tri[bone]) for f in ids), key + " face ID")
        ids = sorted(ids)
        require(len(set(ids)) == len(ids) and used[bone].isdisjoint(ids), key + " duplicate/overlap")
        used[bone].update(ids)
        require(face_hash(ids) == digest, key + " face SHA-256")
        parts = partition(tri[bone], ids)
        require(tuple(map(len, parts)) == sizes and sorted(f for p in parts for f in p) == ids,
                key + " component loss")
        for rank, part in enumerate(parts, 1):
            out[key + ".c%d" % rank] = dict(mask=key, bone=bone, mesh_sha256=meta["bones"][bone]["mesh_sha256"],
                                            maskSha256=digest, faces=part, componentSha256=face_hash(part))
    return out


def read_source(path):
    rows, count = decode_html(path)
    meta, tri = load()  # Original registry, licence, local buffers and editor frame.
    return meta, tri, bind(rows, count, meta, tri)
