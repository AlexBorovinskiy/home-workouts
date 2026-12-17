"""Offline, read-only audit of one right shoulder draft before any fitting.

Requires the exact sibling review_pack.py at 18e3beaf678e2b59c00f57806cd328102b6d6264.
Use the original private A/B ZIP and the exporter dependencies (NumPy, Pillow).
No browser, transfer or editing of drafts. The operator controls access and freeze.

Use audit alone for historical drafts. Never reconstruct old receipts.
  python3 -I -B shoulder/draft_audit.py "$ZIP" audit "$DRAFT" --private-report "$NEW"

For new picks, create a fresh private directory for the JSON records for one
reviewer and draft, separate from the PNG folder. Choose your own category
and integer column X, row Y in the full PNG (zero-based). Repeat with a new
record filename. Copy the emitted point to that category in your own draft.
  python3 -I -B shoulder/draft_audit.py "$ZIP" capture 2 rim "$VIEWS/S132-face.png" X Y "$RECORDS/a.json"
  python3 -I -B shoulder/draft_audit.py "$ZIP" audit "$DRAFT" --provenance "$VIEWS" "$RECORDS"

Each record binds the reviewer, category, point, exact native PNG and pixel.
Keep the original pack and rendering environment. Encoder or renderer changes
can also cause byte mismatches. Replay cannot authenticate the reviewer.
No comparison is made between bones or reviewers. The optional private report
points to zero-based entries within each draft category and binds the original
file SHA-256. Grouping uses exact resolver equality and never edits the input.
Add --private-report NEW_FILE to either audit invocation. All .json records in
RECORDS are checked, including extras. Store reports outside that directory.
Keep materials outside Git. Do not substitute a log from a different renderer.

Exit 0 = all points replayed, no exact conflict. 2 = refused input or mismatch.
3 = exact conflict for human review. 4 = unverified, including missing or partial
evidence or empty draft. Mismatch takes precedence over conflict, then missing.
None of these codes means anatomical approval. Keep receipts and reports private.
"""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path
import sys
from types import ModuleType


# QA case 7805777025. No conversion or assumptions about the private work in 7805484422.
EXPORTER_BLOB = "26f4109d80f5af0b655816196096c609b530d9eb"
EXPORTER_SHA256 = "caf8e106057eb5b3d89b90fc06b79f7b27ee905477d5b4e640127f7c992374c1"
SCHEMA = "shoulder01.native-pick/1"


def load_exporter():
    # Execute only the exact verified source bytes, including under python -I.
    path = Path(__file__).with_name("review_pack.py")
    try:
        raw = path.read_bytes()
    except OSError:
        print("Missing review_pack.py. Restore the pinned exporter.", file=sys.stderr)
        raise SystemExit(2) from None
    if hashlib.sha256(raw).hexdigest() != EXPORTER_SHA256:
        print("Wrong review_pack.py. Restore the pinned exporter.", file=sys.stderr)
        raise SystemExit(2)
    module = ModuleType("pinned_review_pack")
    exec(compile(raw, str(path), "exec"), module.__dict__)
    return module


rp = load_exporter()


def write_private(path, doc):
    rp.require(not any((p / ".git").is_file() or (p / ".git" / "HEAD").is_file()
                       for p in path.resolve().parents), "output inside Git")
    data = rp.pretty(doc)
    with open(path, "xb", opener=lambda p, flags: os.open(p, flags, 0o600)) as out:
        out.write(data)


def local_point(meshes, item):
    bone = item["bone"]
    # The original resolver's three float64 results, without quantization,
    # distance comparison, registration, or lookup across coordinate frames.
    xyz = rp.resolve(meshes[bone], item["face"], item["barycentric"])
    return (bone, *xyz.tolist())


def point_key(item):
    return item["bone"], item["face"], *item["barycentric"]


def inspect_draft(meshes, doc):
    rp.check_draft(meshes, doc)
    points, locations = {}, {}
    for category in rp.CATEGORIES:
        for i, item in enumerate(doc["labels"][category]):
            ref = {"category": category, "index": i}
            key = point_key(item)
            points[key] = ref
            locations.setdefault(local_point(meshes, item), []).append(ref)
    conflicts = []
    for location, refs in locations.items():
        if len({ref["category"] for ref in refs}) > 1:
            conflicts.append({"bone": location[0], "items": refs})
    return points, conflicts


class Mismatch(ValueError):
    """Controlled private diagnostic. Do not include raw data from the record."""


def match(condition, reason):
    if not condition:
        raise Mismatch(reason)


def native_pick(meshes, path, pixel, cache):
    match(path.name in rp.PANELS and type(pixel) is list and len(pixel) == 2
          and all(type(c) is int for c in pixel), "invalid image or pixel")
    bone, view = rp.PANELS[path.name]
    if path.name not in cache:
        # A modified PNG with a correspondingly rewritten manifest is not native.
        cache[path.name] = rp.digest(rp.render(meshes[bone], bone, view))
    fingerprint = rp.digest(path.read_bytes())
    match(fingerprint == cache[path.name], "native render differs")
    try:
        point = rp.select_pixel(meshes, path, pixel)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise Mismatch("manifest or visible pick refused") from exc
    return point, fingerprint


def record(meshes, reviewer, category, image, pixel):
    point, fingerprint = native_pick(meshes, image, pixel, {})
    empty = rp.template(reviewer)
    empty["labels"][category].append(point)
    rp.check_draft(meshes, empty)
    return dict(schema=SCHEMA, exporterBlob=EXPORTER_BLOB, zipSha256=rp.ARCHIVE,
                reviewer=reviewer, category=category, png=image.name,
                pngSha256=fingerprint, pixel=pixel, point=point)


def replay(meshes, doc, points, views, receipt, cache):
    required = {"schema", "exporterBlob", "zipSha256", "reviewer", "category",
                "png", "pngSha256", "pixel", "point"}
    match(receipt.keys() == required and receipt["schema"] == SCHEMA
          and receipt["exporterBlob"] == EXPORTER_BLOB and receipt["zipSha256"] == rp.ARCHIVE
          and receipt["reviewer"] == doc["reviewer"], "receipt identity")
    item = receipt["point"]
    key = point_key(item)
    match(key in points, "point absent from draft")
    ref = points[key]
    draft_item = doc["labels"][ref["category"]][ref["index"]]
    match(receipt["category"] == ref["category"] and rp.same(item, draft_item),
          "draft and record differ")
    name = receipt["png"]
    match(name in rp.PANELS and re.fullmatch("[a-f0-9]{64}", receipt["pngSha256"]),
          "unknown image or invalid digest")
    picked, digest = native_pick(meshes, views / name, receipt["pixel"], cache)
    match(receipt["pngSha256"] == digest, "recorded PNG digest differs")
    match(rp.same(picked, draft_item)
          and local_point(meshes, picked) == local_point(meshes, draft_item), "replay differs")
    return key


def audit(meshes, draft, provenance):
    raw = draft.read_bytes()
    doc = json.loads(raw, object_pairs_hook=rp.unique)
    points, conflicts = inspect_draft(meshes, doc)
    matched, cache = set(), {}
    mismatches, unavailable = [], []
    if provenance is not None:
        views, records = provenance
        try:
            paths = sorted(p for p in records.iterdir() if p.suffix == ".json")
        except FileNotFoundError:
            paths = []
            unavailable.append({"reason": "missing record directory"})
        for path in paths:
            try:
                receipt = rp.read_json(path)
                key = replay(meshes, doc, points, views, receipt, cache)
                match(key not in matched, "duplicate record")
                matched.add(key)
            except FileNotFoundError:
                unavailable.append({"record": path.name, "reason": "missing record, image or manifest"})
            except Mismatch as exc:
                mismatches.append({"record": path.name, "reason": str(exc)})
            except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
                mismatches.append({"record": path.name, "reason": "malformed record"})
    outstanding = [ref for k, ref in points.items() if k not in matched]
    status = "REPLAYED"
    if mismatches:
        status = "MISMATCH"
    elif not points or outstanding or unavailable:
        status = "UNVERIFIED"
    summary = dict(legacySchemaValid=True, points=len(points), exactConflictGroups=len(conflicts),
                   provenance=status, replayed=len(matched), notReplayed=len(outstanding),
                   mismatchRecords=len(mismatches), missingEvidenceFiles=len(unavailable))
    private = dict(schema="shoulder01.private-audit/1", exporterBlob=EXPORTER_BLOB,
                   draftSha256=rp.digest(raw), reviewer=doc["reviewer"], summary=summary,
                   indexBase=0, conflicts=conflicts, notReplayed=outstanding,
                   mismatchRecords=mismatches, unavailable=unavailable)
    if mismatches:
        return summary, private, 2
    if conflicts:
        return summary, private, 3
    return summary, private, 0 if status == "REPLAYED" else 4


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("archive", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    capture = commands.add_parser("capture", help="new native pick and exclusive private JSON record")
    capture.add_argument("reviewer", choices=("1", "2"))
    capture.add_argument("category", choices=rp.CATEGORIES)
    capture.add_argument("image", type=Path)
    capture.add_argument("x", type=int)
    capture.add_argument("y", type=int)
    capture.add_argument("record", type=Path)
    check = commands.add_parser("audit", help="inspect a single existing, unchanged draft")
    check.add_argument("draft", type=Path)
    check.add_argument("--provenance", metavar=("VIEWS", "RECORDS"), type=Path, nargs=2,
                       help="exact original pack plus a separate directory of native JSON records")
    check.add_argument("--private-report", type=Path, metavar="NEW_FILE",
                       help="write local group and category/index references, no coordinates")
    args = parser.parse_args(argv)
    try:
        meshes = rp.load_archive(args.archive)
        if args.command == "capture":
            rp.require(args.record.suffix == ".json", "use a .json record")
            receipt = record(meshes, args.reviewer, args.category, args.image, [args.x, args.y])
            write_private(args.record, receipt)
            print(json.dumps(receipt["point"], allow_nan=False))
            return 0
        if args.private_report and args.provenance:
            rp.require(args.private_report.resolve().parent != args.provenance[1].resolve(),
                       "keep report outside record directory")
        summary, private, code = audit(meshes, args.draft, args.provenance)
        if args.private_report:
            write_private(args.private_report, private)
        print(json.dumps(summary))
        return code
    except FileExistsError:
        parser.exit(2, "Refused. Choose a new private filename.\n")
    except (KeyError, ValueError, TypeError, AttributeError, OSError, RecursionError):
        parser.exit(2, "Refused. Check the pinned ZIP, draft, native panel, category and local paths.\n")


if __name__ == "__main__":
    sys.exit(main())
