"""Offline identity checks for three local buffers, independent of motion and FK."""
import argparse
import base64
import binascii
import hashlib
import io
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import sys
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
IDENTITY_SHA = "51ebb59dfc56e5a956ed83b09cf8edb3333aae7c991206d0c2ad80cbb679f1dc"
PENDING_SHA = "394c7f3bfef534fee47b4a90d41e6730553bf491d74523153a4d40e6ac5bd8b2"
MAPPED = "engine01.local-binding-test/1"
PARTS = tuple(f"ct-geometry-{i:02d}.js" for i in range(13))


class Reject(Exception):
    pass


def need(ok, code):
    if not ok:
        raise Reject(code)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(data, sort=False):
    return json.dumps(data, sort_keys=sort, separators=(",", ":"), allow_nan=False).encode()


def unique(fields):
    obj = dict(fields)
    need(len(obj) == len(fields), "duplicate-field")
    return obj


def invalid_number(_):
    raise Reject("nonfinite-json")


def parse(data):
    return json.loads(data, object_pairs_hook=unique, parse_constant=invalid_number)


def pins():
    raw = (HERE / "identity.json").read_bytes()
    prior = (HERE.parent / "engine-01-a-root-pelvis/seek2.pending.json").read_bytes()
    need(sha(raw) == IDENTITY_SHA and sha(prior) == PENDING_SHA, "contract-identity")
    p, e = parse(raw), parse(prior)["evidence"]
    need(p["seek2Commit"] == e["seek2Commit"] and p["publicGeometry"]["blob"] == e["c05ShellBlob"]
         and p["femur19Trace"]["producer"] == e["lowerCommit"], "contract-version")
    return p, e


def check_buffer(record, pin):
    need(type(record) is dict and set(record) == {"id", "positionsF32LE", "positionsSha256", "positionCount"},
         "buffer-fields")
    count = record["positionCount"]  # One vertex is three little-endian binary32 values.
    need(type(count) is int and count == pin["positionCount"] and count > 0 and count % 3 == 0,
         "vertex-count")
    text = record["positionsF32LE"]
    need(type(text) is str and len(text) == count * 16, "buffer-encoding-size")
    try:
        raw = base64.b64decode(text, validate=True)
    except (ValueError, binascii.Error):
        raise Reject("base64") from None
    need(len(raw) == count * 12, "buffer-bytes")
    actual = sha(raw)
    need(actual == pin["positionsSha256"], "position-bytes")
    need(actual == record["positionsSha256"], "declared-hash")
    need(all(math.isfinite(x) for x, in struct.iter_unpack("<f", raw)), "position-nonfinite")
    return actual


def check_links(links, contract):
    need(type(links) is list and len(links) == len(contract["slots"]), "link-count")
    hashes = {}
    for link, pin in zip(links, contract["slots"], strict=True):
        need(type(link) is dict and set(link) == {"slot", "id", "group", "side", "geometry", "mirrorZ",
                                                  "format", "units", "indexed", "buffer"}, "link-fields")
        slot = link["slot"]
        need(type(slot) is int and slot == pin["slot"], "slot-order")
        full = link["id"]
        need(type(full) is str and sha(full.encode("utf-8")) == pin["fullIdSha256"], "full-id")
        fields = parse(full)
        need(len(fields) == 6 and fields[2:4] == [pin["body"], pin["side"]]
             and link["group"] == pin["group"] and link["side"] == pin["side"], "body-side")
        need(contract["geometryEqualsFullId"] and link["geometry"] == full
             and type(link["buffer"]) is dict and link["buffer"].get("id") == full, "geometry-id")
        need(link["mirrorZ"] is pin["mirrorZ"], "mirror")
        need(link["format"] == contract["format"] and link["units"] == contract["units"]
             and link["indexed"] is contract["indexed"], "buffer-layout")
        hashes[slot] = check_buffer(link["buffer"], pin)
    return hashes


def check_clock(rows):
    need(type(rows) is list and len(rows) == 571, "clock-length")
    prev = -1
    for i, k in enumerate(rows):
        fields = {"t", "phase", "pelvisDropMm"}
        if i == 285:
            fields.add("holdUntil")
        need(type(k) is dict and set(k) == fields and type(k["phase"]) is str, "clock-fields")
        need(all(type(k[f]) in (int, float) and math.isfinite(k[f]) for f in fields - {"phase"}),
             "clock-number")
        need(k["t"] > prev, "clock-order")
        prev = k.get("holdUntil", k["t"])
    need(rows[0]["t"] == 0 and rows[285]["t"] == 2 and rows[285]["holdUntil"] == 2.5
         and rows[-1]["t"] == 4.5, "clock-hold")


def check_mapped(snapshot, contract, source_hashes, source_clock):
    """Validate the actual imported bindings before any motion comparison."""
    need(type(snapshot) is dict and set(snapshot) == {"schema", "links", "clock"}
         and snapshot["schema"] == MAPPED, "mapped-schema")
    hashes = check_links(snapshot["links"], contract)
    need(hashes == source_hashes, "binding-change")
    check_clock(snapshot["clock"])
    # JSON writers can encode 2.0 as 2. Types, finiteness and every field are checked.
    need(snapshot["clock"] == source_clock, "clock-change")
    return hashes


def geometry_parts(z, wanted):
    prefix, suffix = b"window.CT_REPLAY.geometry.push(", b");\n"
    found, seen = {}, set()
    for name in PARTS:
        raw = z.read(name)
        need(raw.startswith(prefix) and raw.endswith(suffix), "geometry-envelope")
        # A shard can contain multiple arguments to push(). Never evaluate the script.
        for record in parse(b"[" + raw[len(prefix):-len(suffix)] + b"]"):
            key = record["id"]
            need(type(key) is str and key not in seen, "geometry-duplicate")
            seen.add(key)
            if key in wanted:
                found[key] = record
    need(len(seen) == 139 and set(found) == wanted, "geometry-missing")
    return found


def source_links(z, data, contract, e):
    table = data["meshes"]
    need(data["schema"] == "claude-v5d-ct-replay-v1" and data["geometry"] == []
         and len(table) == len({m["id"] for m in table}) == e["meshCount"]
         and sha(canonical(table, True)) == e["meshTableSha256"], "mesh-table")
    need(table[19] == contract["femur19Trace"]["mesh"], "femur-metadata")
    slots = [p["slot"] for p in contract["slots"]]
    parts = geometry_parts(z, {table[i]["geometry"] for i in slots})
    links = []
    for i in slots:
        m = table[i]
        links.append(dict(m, slot=i, side=parse(m["id"])[3], format="Float32LE", units="m",
                          indexed=False, buffer=parts[m["geometry"]]))
    return links


def read(path, limit, code):
    need(path.is_file() and not path.is_symlink(), code + "-file")
    with path.open("rb") as f:
        data = f.read(limit + 1)
    need(0 < len(data) <= limit, code + "-size")
    return data


def source(contract, e, seek2):
    # Public c05 is useful for testing only the shared mesh and buffer identities.
    public = seek2 is None
    if public:
        c = contract["publicGeometry"]
        proc = subprocess.run(["git", "--no-lazy-fetch", "--no-replace-objects",
                               "cat-file", "blob", c["blob"]], cwd=HERE,
                              env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
                              stdin=subprocess.DEVNULL, capture_output=True)
        raw = proc.stdout
        need(proc.returncode == 0 and hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest()
             == c["blob"], "public-object")
        size, count, member = 50_581_610, 19, "replay-data.js"
        zip_sha, script_sha = c["zipSha256"], c["scriptSha256"]
    else:
        size, count, member = 56_131_164, 25, "shoulder-replay.js"
        raw = read(seek2, size, "seek2")
        zip_sha, script_sha = e["zipSha256"], e["replaySha256"]
    need(len(raw) == size and sha(raw) == zip_sha, "zip-identity")
    with ZipFile(io.BytesIO(raw)) as z:
        names = z.namelist()
        need(len(names) == len(set(names)) == count and set(PARTS) <= set(names)
             and z.testzip() is None, "zip-members")
        script = z.read(member)
        prefix = b"window.CT_REPLAY = "
        need(sha(script) == script_sha and script.startswith(prefix) and script.endswith(b";\n"),
             "replay-identity")
        data = parse(script[len(prefix):-2])
        hashes = check_links(source_links(z, data, contract, e), contract)
        if public:
            return hashes, None
        need(sha(z.read("par-viewer.js")) == contract["viewerSha256"], "viewer-identity")
        prov = data["inputProvenance"]
        need(data["sourceCommit"] == prov["shoulder"]["generator"] == e["lowerCommit"]
             and prov["shoulder"]["builder"] == e["builderCommit"]
             and prov["lower"]["blob"] == e["lowerBlob"] and prov["lp"]["blob"] == e["lp2Blob"],
             "provenance")
        fields = ("t", "phase", "pelvisDropMm", "holdUntil")
        clock = [{k: row[k] for k in fields if k in row} for row in data["frames"]]
        check_clock(clock)
        need(sha(canonical(clock)) == e["clockSha256"], "source-clock")
        return hashes, clock


def verify(seek2, mapped=None):
    """Pass a local snapshot dict or JSON path. No registered pose is produced."""
    contract, e = pins()
    need(seek2 is not None or mapped is None, "seek2-required")
    hashes, clock = source(contract, e, seek2)
    status = "PUBLIC_GEOMETRY_ONLY" if clock is None else "SEEK2_SOURCE_ONLY"
    if mapped is not None:
        if isinstance(mapped, Path):
            mapped = parse(read(mapped, 64 << 20, "mapped"))
        check_mapped(mapped, contract, hashes, clock)
        status = "BINDING_MATCH"
    return dict(status=status, contractSha256=IDENTITY_SHA, positionsSha256=hashes,
                meshTableSha256=e["meshTableSha256"], sourceClockKeys=len(clock or []),
                clockSha256=e["clockSha256"] if clock is not None else None,
                mappedClockKeys=len(clock) if mapped is not None else 0,
                mappedSlots=len(hashes) if mapped is not None else 0,
                femur19PositionsSha256=contract["femur19Trace"]["positionsSha256"],
                registration=contract["registration"], exactFKKeys=0, motionResiduals=None)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Reject("arguments")


def main():
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--public-c05", action="store_true", help="local public Git geometry only")
    group.add_argument("--seek2", type=Path, help="original archive on the authorized QA host")
    parser.add_argument("--mapped", type=Path, help="local snapshot of actual selected buffers and clock")
    try:
        args = parser.parse_args()
        report = verify(args.seek2, args.mapped)
        print(json.dumps(report, sort_keys=True))
        return 0 if report["status"] == "BINDING_MATCH" else 2
    except Exception as exc:
        reason = str(exc) if isinstance(exc, Reject) else type(exc).__name__
        print(json.dumps(dict(status="REJECTED", reason=reason, exactFKKeys=0, motionResiduals=None)))
        return 1


if __name__ == "__main__":
    sys.exit(main())
