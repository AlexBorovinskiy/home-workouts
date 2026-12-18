"""Package the deep-flexor comparison offline, outside the checkout."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
BASE = REPO / "muscle-04"
sys.path.insert(0, str(BASE))
import build as base
from build import compact, require, sha
import flexors
import plate

REV = "6d17c9a75ddb0d20eea76424928dade49f7499fa"
ORIGINAL = "2a8ee833a9828f3ef9de6ed84ac560fc574e819322b21364d6f8f299942a8255"
LAYER_IDS = (*base.LAYERS, *flexors.ADDED)
SOURCES = ("package.py", "flexors.py", "plate.py", "standing.js",
           "index.in", "viewer.js", "style.css", "START.txt")


def scripts(html):
    return re.findall(rb"<script[^>]*>(.*?)</script>", html, re.S)


def original(path):
    # Check before unzipping, parsing or executing any part of the archive.
    with path.open("rb") as f:
        require(hashlib.file_digest(f, "sha256").hexdigest() == ORIGINAL,
                "expected exact original MUSCLE-04 AB ZIP")
        f.seek(0)
        with ZipFile(f) as z:
            require(z.testzip() is None, "original ZIP CRC")
            manifest = json.loads(z.read("manifest.json"))
            items = {name: z.read(name) for name in manifest["membersSHA256"]}
    require({k: sha(v) for k, v in items.items()} == manifest["membersSHA256"], "original members")
    for name in ("build.py", "profiles.py", "sections.py"):
        require(sha((BASE / name).read_bytes()) == manifest["sourceFilesSHA256"][name],
                "different original source " + name)
    html = items["index.html"]
    require(sha(html) == manifest["htmlSha256"], "original page")
    three, raw, geo, app = scripts(html)
    require(sha(raw) == manifest["modelJsonSha256"] and sha(geo) == manifest["shapeSha256"]
            and sha(three) == manifest["rendererSha256"] and
            sha(app) == manifest["sourceFilesSHA256"]["viewer.js"], "original scripts")
    model = json.loads(raw)
    base.validate(model, base.LAYERS)
    require(model["layer"]["schema"] == "muscle-04/display-only-v1"
            and model["layer"]["groups"]["posterior_deep"] == ["tibialis_post"],
            "expected original B composition")
    return items, manifest, model


def validate_overlay(extra):
    require(extra["schema"] == "muscle-04/flexors-1" and extra["units"] == "m"
            and extra["side"] == "R", "overlay frame")
    require(tuple(extra["profiles"]) == tuple(extra["status"]) == flexors.ADDED, "only FDL and FHL")
    for name, rows in extra["profiles"].items():
        status = extra["status"][name]
        require(status["body"] == flexors.BODIES[name] and status["pathIds"] is None
                and status["force"] == "none" and status["registration"] is None
                and status["attachments"] == "synthetic", "display status")
        for i, row in enumerate(rows):
            require(row["body"] == status["body"] and 0 <= row["tint"] <= 1
                    and np.shape(row["local"]) == (3,) and np.all(np.isfinite(row["local"])), "guide")
            if i in (0, len(rows)-1):
                require("ring" not in row, "end closure")
            else:
                require(np.shape(row["ring"]) == (32, 3) and np.all(np.isfinite(row["ring"])), "ring")


def sections(model, extra, three, geo, source):
    payload = dict(three=three.decode(), geometry=geo.decode(), layer=model["layer"],
                   bodies=model["bodies"], frame=model["frames"][0], extra=extra)
    parts = json.loads(subprocess.check_output(["node", str(HERE / "standing.js")],
                                               input=compact(payload)))
    bones = {}
    for b in model["meshes"][:2]:
        pts, ix = base.unpack(b)
        matrix = model["frames"][0]["matrices"][model["bodies"].index(b["body"])]
        m = np.reshape(matrix, (4, 4), order="F")
        bones[b["mesh"]] = (pts @ m[:3, :3].T + m[:3, 3], ix)
    return plate.analyze(bones, parts, np.array(model["knee0"]), source)


def assemble(path):
    items, old, model = original(path)
    three, raw, geo, _ = scripts(items["index.html"])
    extra = flexors.extension(model)
    validate_overlay(extra)
    cuts = sections(model, extra, three, geo, old["sections"])
    plate.check_original(items["SECTIONS.svg"], cuts)
    report = plate.summary(cuts)
    sheet, panels = plate.artwork(cuts)
    css, = re.findall(rb"<style>(.*?)</style>", items["index.html"], re.S)
    # Keep B's model JSON (incl. all 309 poses), renderer and geometry verbatim.
    overlay = compact(extra)
    html = (HERE / "index.in").read_bytes()
    for token, value in {
        "STYLE": css + b"\n" + (HERE / "style.css").read_bytes(),
        "RENDERER": three, "MODEL": raw, "HASH": sha(raw).encode(),
        "EXT": overlay, "EXT_HASH": sha(overlay).encode(), "GEOMETRY": geo,
        "APP": (HERE / "viewer.js").read_bytes(), "PANELS": panels.encode(),
    }.items():
        marker = ("@@" + token + "@@").encode()
        require(html.count(marker) == 1 and b"</script" not in value.lower(), "inline " + token)
        html = html.replace(marker, value)
    require(scripts(html)[:4] == [three, raw, overlay, geo], "base scripts changed")
    files = {"index.html": html, "START.txt": (HERE / "START.txt").read_bytes(),
             "serve.py": items["serve.py"],
             "CREDITS.txt": items["CREDITS.txt"] + b"\nOriginal FDL/FHL shank illustrations. No new donor or MRI data.\n",
             "SECTIONS.svg": sheet.encode(), "sections.csv": plate.csv_bytes(report)}
    retained = ("c06", "trajectory", "blob", "clock", "axes", "layout", "side", "skeleton",
                "rendererSha256", "modelJsonSha256", "shapeSha256", "replaySha256", "shared",
                "pathIds", "rimRadiiM", "transition", "septum", "meshPayload", "fit")
    meta = {k: old[k] for k in retained}
    groups = {**old["groups"], "posterior_deep": ["tibialis_post", *flexors.ADDED]}
    meta.update(
        scope="PRIVATE / MUSCLE-04 / B and B plus FDL and FHL only",
        original=dict(commit=REV, archiveSha256=ORIGINAL, htmlSha256=old["htmlSha256"],
                      sectionsSha256=old["membersSHA256"]["SECTIONS.svg"], track="v2"),
        sourceFilesSHA256={n: sha((HERE / n).read_bytes()) for n in SOURCES},
        tracks={"B": list(base.LAYERS), "B+": list(LAYER_IDS)},
        groups=groups, structures={**old["structures"], **extra["status"]},
        overlaySha256=sha(overlay), overlayFields="separate JSON, id=flexors, model JSON is unchanged",
        displayFrames=flexors.BODIES, sections=report,
        omitted=["popliteus (separate step)", "plantaris", "fibularis tertius", "fascia",
                 "interosseous membrane", "transverse intermuscular septum", "vessels", "fat",
                 "other connective tissues", "proximal attachments and distal routes of FDL and FHL",
                 "foot continuations of PL, PB, EDL and EHL"],
        donorAttachment=None, registeredMRI=None, force=None, activation=None, mechanics=None,
        sliding=None, volumeConstraint=None, newPaths=None, notes=old["provenanceNotes"],
        htmlSha256=sha(html), membersSHA256={n: sha(raw) for n, raw in files.items()})
    files["manifest.json"] = json.dumps(meta, ensure_ascii=False, allow_nan=False, indent=2).encode()+b"\n"
    return files


def private(path):
    p = path.resolve()
    require(not p.is_relative_to(REPO) and not any((d / ".git/HEAD").exists() or
                (d / ".git").is_file() for d in p.parents), "private ZIP outside Git only")
    require(p.suffix.lower() == ".zip" and not path.exists(), "use a new ZIP path")


def write(path, out):
    private(out)
    files = assemble(path)
    with ZipFile(out, "x") as archive:
        for name, content in files.items():
            info = ZipInfo(name, (2026, 12, 18, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100600 << 16
            archive.writestr(info, content, compress_type=ZIP_DEFLATED, compresslevel=6)
    with ZipFile(out) as archive:
        require(archive.testzip() is None and all(archive.read(k) == v for k, v in files.items()), "ZIP readback")
    print(json.dumps(dict(name=out.name, size=out.stat().st_size, sha256=sha(out.read_bytes()),
                          html=sha(files["index.html"]), svg=sha(files["SECTIONS.svg"]))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path, help="exact MUSCLE-04-c06-R309.zip")
    parser.add_argument("output", type=Path, help="new private ZIP outside Git")
    args = parser.parse_args()
    os.umask(0o077)
    write(args.original, args.output)
