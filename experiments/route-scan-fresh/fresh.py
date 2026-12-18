"""Read one report from the pinned route_scan CLI using generated inputs only."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import uuid

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))  # also support python -I
import toy_fixture

COMMIT = "356f33270ee646327e3c2dae00fa37d53245dd78"
SCANNER = "muscle-functional/route_scan.py"
BLOB = "0debe136a708a603dbacea0ffdcf77ec80d535ba"
MANIFEST_SHA256 = "c23d7d0882bd3606799cf61ad15624c309c94c2c3f66f496eb84384e1a5a9b52"
EVENTS = ("excluded_declared_contact", "undeclared_crossings")
OCCUPANCY = ("occupancy_status", "interior_intervals", "interior_known_mm",
             "interior_unknown_entries", "classified_pairs", "interior_total_mm")


class Refused(Exception):
    def __init__(self, status, code=None, detail=None):
        super().__init__(status)
        self.status, self.code, self.detail = status, code, detail


def stage(work):
    """Run the exact bytes checked here, without loading neighbouring data or .pyc files."""
    manifest = (HERE / "sources.txt").read_bytes()
    if hashlib.sha256(manifest).hexdigest() != MANIFEST_SHA256:
        raise Refused("SOURCE_MISMATCH", detail="sources.txt")
    for line in manifest.decode("ascii").splitlines():
        expected, name = line.split()
        data = (HERE.parent / name).read_bytes()
        actual = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
        if actual != expected or (name == SCANNER and actual != BLOB):
            raise Refused("SOURCE_MISMATCH", detail=name)
        target = work / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return work / SCANNER


def require(condition):
    if not condition:
        raise ValueError("invalid report")


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs))
    return obj


def finite(token):
    value = float(token)
    require(math.isfinite(value))
    return value


def number(x):
    return type(x) in (int, float) and x >= 0


def counter(x):
    return type(x) is int and x >= 0


def faces(ids):
    return isinstance(ids, list) and ids and all(counter(i) for i in ids)


def validate(report, env, hashes):
    """Transport and consistency checks for this one-row, straight toy fixture."""
    require(report["registry"] == Path(env["REGISTRY"]).name and report["registry_status"] == toy_fixture.STATUS)
    require(report["frames"] == env["FRAMES"] and report["mid"] is None)
    coverage = report["coverage"]
    require(coverage["mesh_positions_f32le_sha256"] == hashes)
    require(coverage["scanned_meshes"].keys() == coverage["closed_meshes"].keys() == hashes.keys())
    require(all(type(v) is bool for v in coverage["closed_meshes"].values()))
    require(number(report["terminal_mm"]) and isinstance(report["declared_contact_rule"], str))
    tests = report["selftest"]
    require(len(tests) == 26 and all(t["ok"] is True for t in tests.values()))
    row, = report["rows"]
    require(row["source"] == "keys" and number(row["t"]) and row["t"] == 0)
    require(set(row["muscles"]) == set(report["summary"]) == {"toy"})
    item, summary = row["muscles"]["toy"], report["summary"]["toy"]
    require(number(item["length_m"]) and item["wraps_engaged"] == {})
    for key in ("poses", "poses_with_undeclared_crossing", "poses_with_unknown", "poses_with_known_interior"):
        require(counter(summary[key]))
    require(summary["poses"] == 1 and summary["length_range_m"] == [item["length_m"]] * 2)
    for key in EVENTS + ("interior_intervals",):
        require(isinstance(item[key], list))
        for entry in item[key]:
            require(entry["mesh"] in hashes and counter(entry["segment"]) and entry["segment"] == 0)
    hits = item["undeclared_crossings"]
    for h in hits:
        require(h["body"] == coverage["scanned_meshes"][h["mesh"]] and number(h["nearest_to_endpoint_mm"]))
        require(faces(h["faces"]) and counter(h["triangle_hits"]) and h["triangle_hits"] == len(h["faces"]))
        require(h["events"] and counter(h["crossings"]) and h["crossings"] == len(h["events"]))
        require(all(number(e["t"]) and faces(e["faces"]) for e in h["events"]))
    for h in item["excluded_declared_contact"]:
        require(h["endpoint"] in ("origin", "insertion") and h["reason"] == "declared")
        require(counter(h["face"]) and number(h["dist_mm"]))
    require(summary["poses_with_undeclared_crossing"] == int(bool(hits)))
    require(summary["first"] == (["keys", row["t"], hits[0]] if hits else None))

    # Account for known intervals independently, including when all events were excluded.
    values = [entry["interior_mm"] for entry in item["interior_intervals"]]
    known = [x for x in values if number(x)]
    unknown = sum(isinstance(x, str) and x.startswith("UNKNOWN") for x in values)
    classified = item["classified_pairs"]
    require(len(known) + unknown == len(values) and counter(item["interior_unknown_entries"]))
    require(item["interior_unknown_entries"] == unknown and counter(classified) and classified >= len(known))
    require(number(item["interior_known_mm"]) and item["interior_known_mm"] == sum(known))
    status = "complete" if not unknown else ("partial" if classified else "unknown")
    require(item["occupancy_status"] == status)
    total = item["interior_total_mm"]
    require(total is None if unknown else number(total) and total == item["interior_known_mm"])
    require(summary["occupancy_complete_all"] is (not unknown))
    require(summary["poses_with_unknown"] == int(bool(unknown)))
    require(summary["poses_with_known_interior"] == int(item["interior_known_mm"] > 0))
    require(summary["max_known_interior_mm"] == item["interior_known_mm"])


def _receive(proc, env, hashes):
    if proc.returncode != 0:
        reason = "RegistryError: invalid face id(s)"
        raise Refused("PRODUCER_FAILED", proc.returncode, reason if reason in proc.stderr else None)
    out = Path(env["OUT"])
    try:
        info = out.lstat()
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
        report = json.loads(out.read_text(encoding="utf-8"), object_pairs_hook=unique,
                            parse_constant=finite, parse_float=finite)
        validate(report, env, hashes)
    except FileNotFoundError as exc:
        raise Refused("MISSING_REPORT", 0) from exc
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError) as exc:
        raise Refused("INVALID_REPORT", 0) from exc
    return report


def scan(case):
    """Return the original decoded report or raise Refused. No external OUT is read or written."""
    with tempfile.TemporaryDirectory(prefix="route-scan-") as tmp:
        work = Path(tmp).resolve()
        script = stage(work)
        registry = work / f"toy-{uuid.uuid4().hex}.json"
        frames = work / "frames.json"
        hashes = toy_fixture.generate(work, script, case, registry, frames)
        env = dict(ANKLE_DATA=str(work), REGISTRY=str(registry), FRAMES=str(frames),
                   MUSCLES="toy", OUT=str(work / "out.json"), OPENBLAS_NUM_THREADS="1")
        proc = subprocess.run([sys.executable, "-IB", str(script)], cwd=work, env=env,
                              capture_output=True, text=True, errors="replace")
        return _receive(proc, env, hashes)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True, choices=toy_fixture.CASES)
    case = parser.parse_args(argv).case
    result = dict(synthetic_only=True, case=case, commit=COMMIT, route_scan_blob=BLOB, report=None)
    try:
        raw = scan(case)
        row = raw["rows"][0]
        item = row["muscles"]["toy"]
        result.update(status="FRESH_REPORT", producer_exit=0, registry=raw["registry"],
                      report=dict(source=row["source"], t=row["t"], muscle="toy",
                                  length_m=item["length_m"], wraps_engaged=item["wraps_engaged"],
                                  events={k: item[k] for k in EVENTS},
                                  occupancy={k: item[k] for k in OCCUPANCY}))
    except Refused as exc:
        result.update(status=exc.status, producer_exit=exc.code, detail=exc.detail)
    except OSError as exc:
        result.update(status="IO_ERROR", producer_exit=None, detail=type(exc).__name__)
    print(json.dumps(result, allow_nan=False, sort_keys=True))
    return int(result["report"] is None)


if __name__ == "__main__":
    sys.exit(main())
