"""Pinned donor volumes, registered meshes and plane intersections for ankle CT reviews."""

import base64
from hashlib import file_digest, sha256
import json
import re
from zipfile import ZipFile

import numpy as np

ATLAS_PREVIEW = "89238d8e1c87b0c94fe23db3c7b277b44e0b4265"
ATLAS_SHA = "f14ab3a97cd7adf035d8177727397bee6e1907ad86f68e03a3699db92f3fd2ba"
DONOR_PREVIEW = "98ad7a6740a0426716cf8b7e65f95a59229377c3"
DONOR_SHA = "95e7aff2adfc56e753519a0dda68d05146a0bbca1767001408633c5ae8728408"
CROP_PREVIEW = "4061442825c69106b69de1cbaa0cf63d07c8511c"
CROP_SHA = "061a61e818818ee1df5f13540a1cf79b1ead6f55ad693972a6935aa5d99e2091"


def checksum(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def atlas_inputs(path):
    assert checksum(path) == ATLAS_SHA
    with ZipFile(path) as archive:
        source = json.loads(archive.read("source.json"))
        html = archive.read("ct-ankle-atlas.html")
        assert sha256(html).hexdigest() == source["htmlSha256"]
        pattern = rb'<script type="application/json" id="atlas-data">(.*?)</script>'
        atlas = json.loads(re.search(pattern, html, re.S)[1])
    return atlas, source


def donor_registration(path):
    assert checksum(path) == DONOR_SHA
    with ZipFile(path) as archive:
        source = json.loads(archive.read("source.json"))
        report = archive.read("soft-contact-stance.json")
        assert sha256(report).hexdigest() == source["reportSha256"]
    result = json.loads(report)["registration"]["donorToReferenceM"]
    rotation = np.array(result["axes"]).reshape(4, 4, order="F")[:3, :3]
    assert np.allclose(rotation @ rotation.T, np.eye(3), atol=1e-10)
    translation = np.array(result["commonTranslationM"])
    return rotation, translation, source


def donor_geometry(side):
    frame = next(row for row in side["motions"]["ankle"]["frames"] if row["angle"] == 0)
    other_zero = next(row for row in side["motions"]["subtalar"]["frames"] if row["angle"] == 0)
    assert frame["matrices"] == other_zero["matrices"]
    meshes = {}
    for geometry, declared in zip(side["meshes"], frame["matrices"], strict=True):
        raw = base64.b64decode(geometry["positionsF32LE"], validate=True)
        assert sha256(raw).hexdigest() == geometry["positionsSha256"]
        assert len(raw) == geometry["triangles"] * 36
        points = np.frombuffer(raw, dtype="<f4").reshape(-1, 3)
        transform = np.array(declared).reshape(4, 4, order="F")
        meshes[geometry["name"]] = (points @ transform[:3, :3].T + transform[:3, 3]).reshape(-1, 3, 3)
    return meshes


def intersect_triangles(triangles, signed_distance):
    """Return all two-point intersections of the selected triangle plane."""
    signs = signed_distance < 0
    hits = np.any(signs, axis=1) & ~np.all(signs, axis=1)
    tris = triangles[hits]
    ds = signed_distance[hits]
    sides = signs[hits]
    points = np.empty((len(tris), 2, 3))
    written = np.zeros(len(tris), dtype=int)
    for a, b in ((0, 1), (1, 2), (2, 0)):
        rows, = np.nonzero(sides[:, a] != sides[:, b])
        alpha = (ds[rows, a] / (ds[rows, a] - ds[rows, b]))[:, None]
        points[rows, written[rows]] = tris[rows, a] + alpha * (tris[rows, b] - tris[rows, a])
        written[rows] += 1
    assert np.all(written == 2)
    return points
