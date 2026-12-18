"""Build a diagnostic reproduction for QA from the frozen solve, or inspect a trusted receipt."""
import argparse
from io import BytesIO
import json
import os
from pathlib import Path
from zipfile import ZipFile

from PIL import Image
import numpy as np

from adapter import HERE, STAGES, ci, contact_mask, require, sha
from audit import summarize
from folds import inspect_all
from pilot_data import BASE, EXTRAS, decode, pack, private_path, publish, unpack
from sections import detail, overview
from samples import sample_all


def radial_check(batch, results, stats):
    """Report arithmetic residual of the single cumulative k on never-contacted free slots."""
    worst = 0.
    for stage in STAGES:
        for sid, row in results[stage].items():
            for name, result in row.items():
                s = batch.surfaces[sid][name]
                free = contact_mask(s) & ~s.junction & ~result.contact
                c = s.C[s.ids[free, 1]]
                k = stats[stage][sid]["radial_k"][name]
                expected = c + (s.V[free] - c) * k
                worst = max(worst, float(np.abs(result.V64[free] - expected).max()))
    return worst


def inspect(raw, digest):
    batch, results, stats = decode(raw, digest)
    doc, files = unpack(raw, digest)
    require(EXTRAS <= set(files), "incomplete-review")
    extra = {path: files.pop(path) for path in EXTRAS}
    doc.pop("files_sha256")
    report = json.loads(extra["report.json"])
    require(report["geometry_sha256"] == sha(pack(files, doc)), "report-geometry")
    require(report["radial_residual_m"] == radial_check(batch, results, stats), "radial-report")
    for path in ("sections.png", "folds.png"):
        with Image.open(BytesIO(extra[path])) as im:
            require(im.format == "PNG", "format")
            im.verify()
    return report


def assemble(raw, digest, audit, folds, probes):
    batch, results, stats = decode(raw, digest)
    doc, files = unpack(raw, digest)
    require(not EXTRAS.intersection(files), "expected-frozen-solve")
    doc.pop("files_sha256")
    report = dict(geometry_sha256=digest, audit=audit, gl_folds=folds, probes=probes,
                  radial_residual_m=radial_check(batch, results, stats),
                  purpose="Diagnostic negative control only. GL self-intersections. No integration.")
    files["report.json"] = ci.canonical(report) + b"\n"
    files["sections.png"] = overview(batch, results, audit, folds, probes)
    files["folds.png"] = detail(batch, results, audit, folds)
    files["README.txt"] = (HERE / "QA.txt").read_bytes()
    with ZipFile(BytesIO(files[BASE])) as z:
        files["CREDITS.txt"] = z.read("CREDITS.txt")
    packed = pack(files, doc)
    require(inspect(packed, sha(packed)) == report, "report-roundtrip")
    return packed


def build(raw, digest):
    batch, results, _ = decode(raw, digest)
    audit = summarize(batch, results)
    folds = inspect_all(batch, results, audit)
    probes = sample_all(batch, results)
    return assemble(raw, digest, audit, folds, probes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("sha256")
    parser.add_argument("destination", type=Path, nargs="?",
                        help="Omit to verify the final QA package without running the solver.")
    args = parser.parse_args()
    os.umask(0o077)
    if args.destination is None:
        view = inspect(args.archive.read_bytes(), args.sha256)
        print(view["purpose"], "Frozen geometry SHA-256", view["geometry_sha256"])
    else:
        private_path(args.destination)
        publish(build(args.archive.read_bytes(), args.sha256), args.destination)
