"""Compile a standalone POP comparison from the exact private B+ archive only."""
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
FLEX = HERE.parent / "muscle-04-flexors"
sys.path.insert(0, str(FLEX))
import package as bp
from package import base, compact, require, sha, scripts
import popliteus
from popliteus import POP
import panels

PIN = "cf3e8663c355cf2980397088c18df8cd754f2543"
ORIGINAL = "fb4384333e7e450f0fb7a5640c5cecc6da1f6a108aa48977adf46c3eb31bfb20"
LAYERS = (*bp.LAYER_IDS, POP)
SOURCES = ("build_pop.py", "popliteus.py", "panels.py", "index.in", "style.css", "viewer.js", "START.txt")
ROUTE = "287daf3092565bb4e23ab10fb823b6177473cacd"


def original(path):
    # No archive member is read, let alone run, until the outer pin matches.
    with path.open("rb") as f:
        require(hashlib.file_digest(f, "sha256").hexdigest() == ORIGINAL, "expected exact B+ ZIP")
        f.seek(0)
        with ZipFile(f) as z:
            require(z.testzip() is None and len(z.namelist()) == len(set(z.namelist())), "B+ CRC")
            files = {name: z.read(name) for name in z.namelist()}
    meta = json.loads(files["manifest.json"])
    require({k: sha(v) for k, v in files.items() if k != "manifest.json"} == meta["membersSHA256"],
            "B+ member hashes")
    for k in ("package.py", "flexors.py", "plate.py", "standing.js"):
        require(sha((FLEX/k).read_bytes()) == meta["sourceFilesSHA256"][k], "B+ helper " + k)
    html = files["index.html"]
    three, raw, ext, geo, app = scripts(html)
    require(sha(html) == meta["htmlSha256"] and sha(three) == meta["rendererSha256"] and
            sha(raw) == meta["modelJsonSha256"] and sha(ext) == meta["overlaySha256"] and
            sha(geo) == meta["shapeSha256"] and sha(app) == meta["sourceFilesSHA256"]["viewer.js"],
            "B+ scripts")
    model, flex = json.loads(raw), json.loads(ext)
    base.validate(model, base.LAYERS)
    bp.validate_overlay(flex)
    require(tuple(meta["tracks"]["B+"]) == bp.LAYER_IDS and
            meta["groups"]["posterior_deep"] == ["tibialis_post", *bp.flexors.ADDED],
            "B+ inventory")
    return files, meta, model, flex


def standing_bones(model):
    bones = {}
    for row in model["meshes"][:2]:
        xyz, faces = base.unpack(row)
        m = np.reshape(model["frames"][0]["matrices"][model["bodies"].index(row["body"])],
                       (4, 4), order="F")
        bones[row["mesh"]] = (xyz @ m[:3, :3].T + m[:3, 3], faces)
    return bones


def assembly(path):
    files, old, model, flex = original(path)
    three, raw, ext, geo, _ = scripts(files["index.html"])
    bones = standing_bones(model)
    extra = popliteus.extension(model, bones["tibia"][0])
    popliteus.validate(extra)
    overlay = compact(extra)
    # Use B+'s verified standing mesh function with all twelve original
    # profiles, plus just the new independent display overlay.
    payload = dict(three=three.decode(), geometry=geo.decode(), layer=model["layer"],
                   bodies=model["bodies"], frame=model["frames"][0],
                   extra=dict(profiles={**flex["profiles"], **extra["profiles"]}))
    dump = json.loads(subprocess.check_output(["node", str(FLEX/"standing.js")], input=compact(payload)))
    cuts = panels.analyze(bones, dump, np.asarray(model["knee0"]), old["sections"], files["SECTIONS.svg"])
    report = panels.summary(cuts)
    sheet, cards = panels.artwork(cuts)
    css, = re.findall(rb"<style>(.*?)</style>", files["index.html"], re.S)
    html = (HERE/"index.in").read_bytes()
    for token, value in {
        "STYLE": css + b"\n" + (HERE/"style.css").read_bytes(),
        "RENDERER": three, "MODEL": raw, "HASH": sha(raw).encode(),
        "EXT": ext, "EXT_HASH": sha(ext).encode(), "GEOMETRY": geo,
        "POP": overlay, "POP_HASH": sha(overlay).encode(),
        "APP": (HERE/"viewer.js").read_bytes(), "PANELS": cards.encode(),
    }.items():
        marker = ("@@" + token + "@@").encode()
        require(html.count(marker) == 1 and b"</script" not in value.lower(), "inline " + token)
        html = html.replace(marker, value)
    require(scripts(html)[:4] == [three, raw, ext, geo] and
            scripts(html)[4] == overlay and b"@@" not in html, "B+ embedded data altered")
    out = {"index.html": html, "START.txt": (HERE/"START.txt").read_bytes(),
           "serve.py": files["serve.py"], "CREDITS.txt": files["CREDITS.txt"] +
           b"\nPOP belly is an original schematic drawing. No donor landmarks or MRI imported.\n",
           "SECTIONS.svg": sheet.encode(), "sections.csv": panels.csv_bytes(report)}
    keep = ("c06", "trajectory", "blob", "clock", "axes", "layout", "side", "skeleton",
            "rendererSha256", "modelJsonSha256", "shapeSha256", "replaySha256", "shared",
            "pathIds", "rimRadiiM", "transition", "septum", "meshPayload", "fit",
            "overlaySha256", "notes", "overlayFields", "donorAttachment", "registeredMRI",
            "force", "activation", "mechanics", "sliding", "volumeConstraint", "newPaths")
    meta = {k: old[k] for k in keep}
    omitted = [k for k in old["omitted"] if not k.startswith("popliteus ")]
    omitted += ["POP tendon, femoral continuation, tibial footprint, meniscal and fibular connections"]
    meta.update(
        scope="PRIVATE / MUSCLE-04 / right B+ compared with B+ plus proximal POP belly",
        original=dict(commit=PIN, track="B+", archiveSha256=ORIGINAL,
                      htmlSha256=old["htmlSha256"], membersSHA256=old["membersSHA256"]),
        sourceFilesSHA256={n: sha((HERE/n).read_bytes()) for n in SOURCES},
        routeCommit=ROUTE, projectReferences=[7839862365, 7842822040, 7846413382, 7846467156],
        tracks={panels.BEFORE: list(bp.LAYER_IDS), panels.AFTER: list(LAYERS)},
        groups={**old["groups"], "posterior_deep": [*old["groups"]["posterior_deep"], POP]},
        structures={**old["structures"], **extra["status"]},
        popliteusSha256=sha(overlay), popliteusFields="separate JSON, id=popliteus",
        displayFrames={**old["displayFrames"], POP: "tibia"}, sections=report,
        illustration=dict(boundsPercent=[popliteus.FAN[0][0], popliteus.FAN[-1][0]],
                          guide="posterior proximal tibia, superior-lateral to inferior-medial fan",
                          solealLine="not identified on this mesh", tendonRoute=None, scanRegistration=None,
                          references=["https://pmc.ncbi.nlm.nih.gov/articles/PMC8173307/",
                                      "https://doi.org/10.1186/s13244-024-01606-x"]),
        omitted=omitted, htmlSha256=sha(html), membersSHA256={k: sha(v) for k, v in out.items()})
    out["manifest.json"] = json.dumps(meta, ensure_ascii=False, allow_nan=False, indent=2).encode()+b"\n"
    return out


def write(source, target):
    bp.private(target)
    files = assembly(source)
    with ZipFile(target, "x") as z:
        for name, raw in files.items():
            info = ZipInfo(name, (2026, 12, 18, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100600 << 16
            z.writestr(info, raw, compress_type=ZIP_DEFLATED, compresslevel=6)
    with ZipFile(target) as z:
        require(z.testzip() is None and all(z.read(n) == v for n, v in files.items()), "ZIP readback")
    print(json.dumps(dict(name=target.name, size=target.stat().st_size, sha256=sha(target.read_bytes()),
                          html=sha(files["index.html"]), svg=sha(files["SECTIONS.svg"]),
                          manifest=sha(files["manifest.json"]))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path, help="exact private MUSCLE-04-c06-R309-flexors.zip")
    parser.add_argument("output", type=Path, help="new private ZIP outside Git")
    args = parser.parse_args()
    os.umask(0o077)
    write(args.original, args.output)
