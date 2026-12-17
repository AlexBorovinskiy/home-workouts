"""SHOULDER-01. Local coverage of two already specified geometric support groups.

Run from the repo root with the original private B-s3soft + LP2 A/B ZIP.
Use Python 3.10+, NumPy and Pillow as for review_pack.py. Keep JSON outside Git.

  python3 -I -B shoulder/holdout_support.py "$ZIP" --fit "$FIT" --holdout "$HOLDOUT"
  python3 -I -B shoulder/test_holdout_support.py -v

The two JSON objects each require exactly these fields.
  schema        "shoulder01.support-group/1"
  group         "fit" or "holdout", matching the explicit option
  exporterBlob  "26f4109d80f5af0b655816196096c609b530d9eb"
  source        the complete unchanged source object from the pack manifest
  samples       a nonempty array of {bone, face, barycentric} point objects

Each point uses right H72 or S132, a zero-based original face and three weights
in original corner order. An optional fourth field, region, is a nonnegative
integer from a common caller-defined codebook per bone. Omit unknown tags.
Region counts cover only supplied tags. Missing tags leave coverage unknown.
This tool never assigns roles, selects a split, reads reviewer labels or fits
a model. Group roles have no relation to reviewer numbers. Do not pass drafts.

Counts use the complete containing triangles, including zero-weight corners.
Positive-weight support is shown separately. Repeating a sample increases the
sample count only, without multiplying its geometric support. The relation
summarizes the first observed overlap by checking the original face, indexed
vertex, exact corner position, resolved point and point on the other group's
corner. All counts remain available. Disjointness applies only to observed
support on the same bone. Source vertex identity stays unknown for S132.
Coordinates are compared exactly without welding or distance tolerance.
Spans and projected overlaps are descriptive lengths along local X,Y,Z in mm.
They cannot establish surface intersection or anatomical independence.
Exit 0 reports observations, including overlap. Exit 2 refuses invalid input.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
from types import ModuleType

import numpy as np


# Issue 3, comment 7808788762. Reuse the verified exporter and exact local resolver.
# draft_audit.py at a8e14f5ede2ac832f6f32118260d6e41793756a6 pins review_pack.py at
# 18e3beaf678e2b59c00f57806cd328102b6d6264.
AUDIT_SHA256 = "6323d077117130d4ac31b56eb4785348451e4123d5772886322926c5df2be392"
SCHEMA = "shoulder01.support-group/1"


def load_audit():
    path = Path(__file__).with_name("draft_audit.py")
    try:
        raw = path.read_bytes()
    except OSError:
        raw = b""
    if hashlib.sha256(raw).hexdigest() != AUDIT_SHA256:
        print("Restore the pinned draft_audit.py from a8e14f5.", file=sys.stderr)
        raise SystemExit(2)
    module = ModuleType("pinned_draft_audit")
    module.__file__ = str(path)
    exec(compile(raw, str(path), "exec"), module.__dict__)
    return module


audit = load_audit()
rp = audit.rp


class Refused(ValueError):
    """Only fixed messages are safe for the terminal."""


def read_group(path, role, meshes):
    data = rp.read_json(path)
    keys = {"schema", "group", "exporterBlob", "source", "samples"}
    if (type(data) is not dict or data.keys() != keys or data["schema"] != SCHEMA
            or data["group"] != role or data["exporterBlob"] != audit.EXPORTER_BLOB
            or not rp.same(data["source"], rp.PIN)):
        raise Refused(f"Invalid {role} contract, role, source or side.")
    if type(data["samples"]) is not list or not data["samples"]:
        raise Refused(f"Supply a nonempty {role} sample array.")
    groups = {bone: [] for bone in rp.BONES}
    point = {"bone", "face", "barycentric"}
    for item in data["samples"]:
        if (type(item) is not dict or item.keys() not in (point, point | {"region"})
                or item["bone"] not in groups):
            raise Refused(f"Invalid {role} point fields or bone.")
        if "region" in item and (type(item["region"]) is not int or item["region"] < 0):
            raise Refused(f"Invalid {role} region tag.")
        try:
            # rp.resolve checks the face ID and all weights before indexing.
            bone, *xyz = audit.local_point(meshes, item)
        except ValueError as exc:
            raise Refused(f"Invalid {role} face or barycentric triple.") from exc
        groups[bone].append((item, tuple(xyz)))
    return groups


def counts(a, b):
    common = len(a & b)
    return dict(fit=len(a), holdout=len(b), shared=common, fitOnly=len(a)-common,
                holdoutOnly=len(b)-common, union=len(a)+len(b)-common)


def spatial(a, b):
    """Translation-free box dimensions. Never compare coordinates across bones."""
    def bounds(points):
        if points:
            xyz = np.asarray(list(points), dtype=float)
            return xyz.min(0), xyz.max(0)

    def span(box):
        return None if box is None else ((box[1]-box[0])*1000).tolist()

    x, y = bounds(a), bounds(b)
    result = dict(fitSpan=span(x), holdoutSpan=span(y), overlap=None, gap=None)
    if x is not None and y is not None:
        lengths = (np.minimum(x[1], y[1])-np.maximum(x[0], y[0]))*1000
        result.update(overlap=np.maximum(lengths, 0).tolist(), gap=np.maximum(-lengths, 0).tolist())
    return result


class Support:
    def __init__(self, mesh, rows):
        v, triangles = mesh
        self.samples = len(rows)
        self.faces = {item["face"] for item, _ in rows}
        self.picks = {audit.point_key(item) for item, _ in rows}
        self.points = {xyz for _, xyz in rows}
        self.regions = {item["region"] for item, _ in rows if "region" in item}
        self.untagged = sum("region" not in item for item, _ in rows)

        # S132 triangle entries index consecutive corner rows, not source vertex IDs.
        self.rows = {int(i) for f in self.faces for i in triangles[f]}
        self.xyz = {tuple(v[i]) for i in self.rows}
        self.active = {(item["face"], j) for item, _ in rows
                       for j, weight in enumerate(item["barycentric"]) if weight > 0}
        self.active_rows = {int(triangles[f, j]) for f, j in self.active}
        self.active_xyz = {tuple(v[i]) for i in self.active_rows}


def relation(a, b, indexed):
    if not a.samples:
        return "HOLDOUT_ONLY" if b.samples else "NOT_OBSERVED"
    if not b.samples:
        return "FIT_ONLY"
    if not a.faces.isdisjoint(b.faces):
        return "SHARED_FACES"
    if indexed and not a.rows.isdisjoint(b.rows):
        return "DISJOINT_FACES_SHARED_VERTICES"
    if not a.xyz.isdisjoint(b.xyz):
        return "DISJOINT_FACES_SHARED_CORNER_COORDINATES"
    if not a.points.isdisjoint(b.points):
        return "DISJOINT_FACES_SHARED_RESOLVED_POINTS"
    if not a.points.isdisjoint(b.xyz) or not b.points.isdisjoint(a.xyz):
        return "DISJOINT_FACES_SAMPLE_AT_OTHER_CORNER"
    return "DISJOINT_OBSERVED_SUPPORT"


def compare_bone(bone, mesh, fit, holdout):
    indexed = rp.BONES[bone]["indexBits"] is not None
    a, b = Support(mesh, fit), Support(mesh, holdout)
    faces = counts(a.faces, b.faces)
    regions = dict(untaggedSamples=dict(fit=a.untagged, holdout=b.untagged),
                   bothGroupsFullyTagged=bool(a.samples and b.samples and not (a.untagged or b.untagged)),
                   observedTags=counts(a.regions, b.regions) if a.regions or b.regions else None)
    return dict(
        relation=relation(a, b, indexed),
        vertexIdentity="INDEXED" if indexed else "UNKNOWN_NONINDEXED",
        samples=dict(fit=a.samples, holdout=b.samples),
        distinctFaceWeightTuples=counts(a.picks, b.picks),
        exactResolvedPoints=counts(a.points, b.points),
        exactPointsAtOtherCorners=dict(fit=len(a.points & b.xyz), holdout=len(b.points & a.xyz)),
        originalFaces=faces,
        originalCornerSlots={k: 3*n for k, n in faces.items()},
        sourceVertexIds=counts(a.rows, b.rows) if indexed else None,
        exactCornerCoordinates=counts(a.xyz, b.xyz),
        positiveWeightSupport=dict(
            originalCornerSlots=counts(a.active, b.active),
            sourceVertexIds=counts(a.active_rows, b.active_rows) if indexed else None,
            exactCornerCoordinates=counts(a.active_xyz, b.active_xyz)),
        localAxisLengthsMm=dict(faceCorners=spatial(a.xyz, b.xyz),
                                resolvedSamples=spatial(a.points, b.points)),
        callerRegions=regions)


def report(meshes, fit, holdout):
    bones = {k: compare_bone(k, meshes[k], fit[k], holdout[k]) for k in rp.BONES}
    return dict(schema="shoulder01.support-coverage/1", side=rp.PIN["side"],
                exporterBlob=audit.EXPORTER_BLOB, zipSha256=rp.ARCHIVE, replaySha256=rp.REPLAY,
                comparableBones=[k for k in bones if fit[k] and holdout[k]],
                basis="All corners of original faces. No source vertex IDs for nonindexed triangles.",
                spatial="XYZ projection lengths in each bone's local frame. Tags are caller-defined.",
                scope="Observed support only. No intersection, anatomical independence or fitting test.",
                bones=bones)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("archive", type=Path, help="exact private B-s3soft + LP2 A/B ZIP")
    for role in ("fit", "holdout"):
        parser.add_argument("--"+role, required=True, type=Path, action="append", metavar="GROUP.json")
    args = parser.parse_args(argv)
    if len(args.fit) != 1 or len(args.holdout) != 1:
        parser.error("Supply exactly one fit and one holdout file.")
    try:
        meshes = rp.load_archive(args.archive)
    except (OSError, ValueError, KeyError, TypeError, rp.BadZipFile):
        parser.exit(2, "Refused. Check the exact pinned private A/B ZIP.\n")
    try:
        fit = read_group(args.fit[0], "fit", meshes)
        holdout = read_group(args.holdout[0], "holdout", meshes)
        data = report(meshes, fit, holdout)
        print(json.dumps(data, allow_nan=False, separators=(",", ":")))
    except Refused as exc:
        parser.exit(2, f"Refused. {exc}\n")
    except (OSError, ValueError, KeyError, TypeError, RecursionError, OverflowError):
        parser.exit(2, "Refused. Check local group files and their JSON fields.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
