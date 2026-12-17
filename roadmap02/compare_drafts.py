"""Offline exact-ID comparison of two original ROADMAP-02 inspector exports."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import stat


# inspect.html, blob ff8d12eba196eee9c32ffe457d058318337e1d74
INSPECTOR = "0e3e670e6f036d0cfbd5d301101d96512f978c36"
HEADER = {
    "schema": "roadmap02.right-acetabulum/1",
    "toolVersion": "1.0.0",
    "status": "manual-candidate",
}
PELVIS = {
    "side": "right",
    "slot": 128,
    "bone": "HIP_RIGHT.stl",
    "indexBase": 0,
    "faceCount": 201832,
}
SOURCE = {
    "build": "56f095c74a9af70a5d6ab3796c7ba8d635734cc8",
    "adapter": "db4d44f232530da61d390a6ef22261e0165674df",
    "sourceCommit": "049a2611b435b381e3facdc54cf79068f8ba36cd",
    "zipSha256": "5af02516d1e3a4566272c5bb545b92b227893de697d6c4c78bb4b1b2f9495f56",
    "replaySha256": "bd0ed3a9191d32a681f2f06d1601d30298e33baa5cd34bdc0d8ae79f27dd25d0",
    "pelvisSha256": "b632ad973beca89142a3a8e30589db5d8567957cc973ec36d719368911ca3cc4",
    "femurSha256": "8b9067fa2cc5728c3d445601e8a4db446d5841a1259ff97976b9d086e60b9593",
}
LABELS = ("inner", "outer", "UNKNOWN")
ABSENT = "unmarked"  # Comparison only. Never an input label.
STATES = LABELS + (ABSENT,)
# Even a full export has at most 201832 lines with 6 spaces, 6 digits, comma and LF.
MAX_BYTES = PELVIS["faceCount"] * 14 + 4096


class Invalid(ValueError):
    """Only fixed diagnostics, without private paths, supplied keys or face IDs."""


def require(condition, message):
    if not condition:
        raise Invalid(message)


def unique_object(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "duplicate JSON member")
    return result


def local_path(name):
    require(not name.startswith(("//", "\\\\")) and "://" not in name,
            "use a private local path")
    return Path(name)


def read_document(name):
    path = local_path(name)
    try:
        info = path.stat()
        require(stat.S_ISREG(info.st_mode), "expected a regular file")
        require(info.st_size <= MAX_BYTES, "too large for an inspector export")
        with path.open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
    except OSError:
        raise Invalid("cannot read local file") from None
    require(len(raw) <= MAX_BYTES, "too large for an inspector export")
    try:
        doc = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
    except Invalid:
        raise
    except (ValueError, RecursionError):
        raise Invalid("malformed UTF-8 JSON") from None
    return raw, doc


def check_fields(obj, expected):
    for key, value in expected.items():
        # False == 0 and 128.0 == 128 in Python. Neither is an original integer.
        require(type(obj[key]) is type(value) and obj[key] == value,
                "wrong " + key)


def load_export(name):
    raw, doc = read_document(name)
    expected = HEADER.keys() | PELVIS.keys() | {"reviewer", "source", "labels"}
    require(isinstance(doc, dict) and doc.keys() == expected, "wrong export fields")
    check_fields(doc, HEADER)
    check_fields(doc, PELVIS)
    reviewer = doc["reviewer"]
    require(reviewer in ("1", "2"), "reviewer must be the string 1 or 2")
    source = doc["source"]
    require(isinstance(source, dict) and source.keys() == SOURCE.keys(),
            "wrong source fields")
    check_fields(source, SOURCE)
    labels = doc["labels"]
    require(isinstance(labels, dict) and labels.keys() == set(LABELS),
            "expected exactly inner, outer and UNKNOWN")
    by_id = {}
    for label in LABELS:
        ids = labels[label]
        require(isinstance(ids, list), "expected an array for " + label)
        previous = -1
        for face in ids:
            require(type(face) is int and 0 <= face < PELVIS["faceCount"],
                    "invalid original P128 face ID")
            if face in by_id:
                raise Invalid("duplicate face ID" if by_id[face] == label
                              else "conflicting labels for one face")
            require(face > previous, "unsorted face IDs")
            by_id[face] = label
            previous = face

    # This particular exporter has only ASCII strings and small integer numbers.
    # Check its exact JSON.stringify(..., null, 2) + LF layout, without repairing
    # or normalizing either input. This is a format check, not a signature.
    original = {**HEADER, "reviewer": reviewer, **PELVIS, "source": SOURCE,
                "labels": {k: labels[k] for k in LABELS}}
    require(raw == (json.dumps(original, indent=2) + "\n").encode("ascii"),
            "not the original inspector serialization")
    return reviewer, by_id, hashlib.sha256(raw).hexdigest()


def compare(first, second, include_ids):
    cells = {r: dict.fromkeys(STATES, 0) for r in STATES}
    details = {} if include_ids else None
    # Only visit observed IDs. No nearest neighbours, outlines or inferred picks.
    for face in sorted(first.keys() | second.keys()):
        r = first.get(face, ABSENT)
        c = second.get(face, ABSENT)
        cells[r][c] += 1
        if include_ids:
            details.setdefault(r, {}).setdefault(c, []).append(face)

    inner, outer, unknown = (cells[k] for k in LABELS)
    same = inner["inner"] + outer["outer"]
    opposite = inner["outer"] + outer["inner"]
    uncertain = (inner["UNKNOWN"] + outer["UNKNOWN"]
                 + unknown["inner"] + unknown["outer"])
    both_unknown = unknown["UNKNOWN"]
    edge_pairs = same + opposite
    common = edge_pairs + uncertain + both_unknown
    either = len(first) + len(second) - common
    cells[ABSENT][ABSENT] = PELVIS["faceCount"] - either

    report = {
        "schema": "roadmap02.right-acetabulum.comparison/1",
        "inspectorCommit": INSPECTOR,
        "unit": "original right P128 face ID, zero-based",
        "scope": ("Exact picks only. Source declarations match. Authorship and "
                  "independence are unverified. No anatomical or clinical inference."),
        "coverage": {
            "markedBy1": len(first), "markedBy2": len(second),
            "only1": len(first) - common, "only2": len(second) - common,
            "bothMarked": common, "eitherMarked": either,
            "neitherMarked": cells[ABSENT][ABSENT],
        },
        "onSharedIDs": {
            "sameLabelIncludingBothUnknown": same + both_unknown,
            "differentLabels": opposite + uncertain,
            "bothUnknown": both_unknown, "unknownVsEdge": uncertain,
            "bothEdge": edge_pairs, "sameEdge": same, "oppositeEdges": opposite,
            "sameEdgeFraction": same / edge_pairs if edge_pairs else None,
        },
        "rowsReviewer1ColumnsReviewer2": cells,
    }
    return report, details


def save_details(name, report, pairs, hashes):
    # Exclusive creation also protects both original drafts and existing reports.
    path = local_path(name)
    data = {**report, "privateExportSha256": hashes,
            "privateIDsByRowAndColumn": pairs}
    payload = (json.dumps(data, indent=2) + "\n").encode("ascii")
    try:
        with open(path, "xb", opener=lambda p, flags: os.open(p, flags, 0o600)) as out:
            out.write(payload)
    except FileExistsError:
        raise Invalid("private output exists, choose a new file") from None
    except OSError:
        raise Invalid("private output failed, discard any partial file") from None


def run(args):
    drafts, hashes = {}, {}
    for i, path in enumerate(args.exports, 1):
        try:
            reviewer, picks, digest = load_export(path)
        except Invalid as exc:
            raise Invalid(f"input {i}: {exc}") from None
        require(reviewer not in drafts, "two distinct reviewer IDs required")
        drafts[reviewer], hashes[reviewer] = picks, digest
    report, pairs = compare(drafts["1"], drafts["2"], args.private_ids is not None)
    if args.private_ids is not None:
        save_details(args.private_ids, report, pairs, {k: hashes[k] for k in ("1", "2")})
    return report


def main():
    parser = argparse.ArgumentParser(
        allow_abbrev=False,
        description="Check two original P128 inspector exports offline. Print counts only.")
    parser.add_argument("exports", nargs=2, metavar="EXPORT",
                        help="local JSON from reviewer 1 or 2, in either order")
    parser.add_argument("--private-ids", metavar="NEW_FILE",
                        help="also save private IDs by label pair in a new local file")
    args = parser.parse_args()
    try:
        report = run(args)
    except Invalid as exc:
        parser.exit(2, f"comparison refused: {exc}\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
