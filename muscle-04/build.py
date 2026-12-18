"""MUSCLE-04. Offline only. Refuse unpinned input and any private output inside Git."""
import argparse
import base64
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

import numpy as np

import profiles
import sections

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
OLD = REPO/"muscle-03"
V1 = "087e9d9af65c7ddb66cad8756281e9f7ebe6d6c0"
V1_ZIP = "3dca537997d88337cebad39cc4f166132fa07a0fa306c7f1ed384a53340358c0"
V1_JSON = "5e1634e81dc21245c77efbaee63469ee18dbf8660f61e88757789a44d1edb287"
C06 = "9936071bef94ae6cfff5a3120ed484ea755d8079"
MOTION = "30e58d4082af49b1647e159bde86184be10ba068"
BLOB = "32fddda70e3eb37564056fca8379eb5fd3e0b125"
BODIES = ("tibia", "fibula", "talus", "calcaneus", "forefoot", "femur", "patella")
MESHES = ("tibia fibula talus calcaneus navicular cuboid medial_cuneiform intermediate_cuneiform "
          "lateral_cuneiform metatarsal_1 metatarsal_2 metatarsal_3 metatarsal_4 metatarsal_5 "
          "phalange_foot_1 phalange_foot_2 phalange_foot_3 phalange_foot_4 phalange_foot_5 femur patella").split()
EDGE = dict(members=["gastroc_med", "gastroc_lat", "soleus"], path=["join", "heel"])
ORIGINAL = (*EDGE["members"], "tibialis_ant", "tibialis_post", "achilles")
LAYERS = (*ORIGINAL, *profiles.NAMES)
GEOMETRY_V1 = "81f24d48b329ae04a3d146db769d6bba1162bf9b12a6dade493542ad58ee053c"


def require(ok, why):
    if not ok:
        raise ValueError(why)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def compact(d):
    return json.dumps(d, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()


def binding(k):
    return k if k in BODIES else "forefoot"


def unpack(d):
    xyz = np.frombuffer(base64.b64decode(d["xyz"], validate=True), "<f4").reshape(-1, 3)
    ix = np.frombuffer(base64.b64decode(d["faces"], validate=True), "<u"+str(d["width"]))
    require(len(ix) == d["vertices"] and ix.max() < len(xyz), "indices")
    require(sha(xyz[ix].tobytes()) == d["sha256"], "face order")
    return xyz, ix.reshape(-1, 3)


def validate(model, ids):
    require(model["base"] == C06 and model["source"] == MOTION and model["blob"] == BLOB, "motion pin")
    require(model["clock"] == "seconds" and model["layer"]["units"] == "m", "units")
    require(model["layer"]["side"] == "R" and tuple(model["bodies"]) == BODIES, "right frame")
    require(tuple(model["layer"]["profiles"]) == ids, "layers")
    require(model["layer"]["shared"] == {"achilles": EDGE}, "shared edge")
    f = model["frames"]
    require(len(f)==309 and f[0]["t"]==0 and f[-1]["t"]==4.5 and
            np.all(np.diff([p["t"] for p in f])>0) and f[0]["matrices"]==f[-1]["matrices"], "timeline")
    require([(i,p["t"],p["holdUntil"]) for i,p in enumerate(f) if p["holdUntil"] is not None]
            == [(154,2,2.5)] and f[155]["t"]>2.5, "hold")
    for m,k in zip(model["meshes"],MESHES,strict=True):
        require(m["id"] == k+"-r" and m["mesh"] == k and m["body"] == binding(k)
                and m["side"] == "R" and m["width"] in (2,4), "right mesh")
        unpack(m)


def source(path):
    # The outer pin is checked before unzipping or executing any embedded script.
    with path.open("rb") as f:
        require(hashlib.file_digest(f, "sha256").hexdigest()==V1_ZIP, "not the exact v1 ZIP")
        f.seek(0)
        with ZipFile(f) as z:
            html = z.read("index.html")
            meta = json.loads(z.read("manifest.json"))
            credits, serve = z.read("CREDITS.txt"),z.read("serve.py")
    require(sha(html)==meta["htmlSha256"], "v1 html")
    three, raw, original, _ = re.findall(b"<script[^>]*>(.*?)</script>",html,re.S)
    require(sha(raw)==V1_JSON==meta["modelJsonSha256"] and sha(three)==meta["rendererSha256"]
            and sha(original)==GEOMETRY_V1, "v1 blobs")
    model = json.loads(raw)
    validate(model, ORIGINAL)
    return model,meta,three,original,credits,serve


def compare_fixed(before, after):
    for field in before:
        if field != "layer":
            require(before[field]==after[field], "replay changed "+field)
    for name in ORIGINAL:
        require(before["layer"]["profiles"][name]==after["layer"]["profiles"][name],
                "original guides changed "+name)
    for key in ("activation", "shared", "pathIds", "scale"):
        require(before["layer"][key]==after["layer"][key], "pilot contract "+key)


def prepare(path):
    v1,meta,three,original,credits,serve = source(path)
    model = profiles.augment(deepcopy(v1))
    validate(model, LAYERS)
    compare_fixed(v1, model)
    geometry = (b"'use strict';\nconst makeLegacySkin=(()=>{\n"+original+
                b"\nreturn makeSkin;})();\n"+(HERE/"geometry.js").read_bytes())
    payload = dict(three=three.decode(), geometry=geometry.decode(), layer=model["layer"],
                   legacyLayer=v1["layer"], bodies=model["bodies"], frame=model["frames"][0])
    dump = json.loads(subprocess.check_output(["node",str(HERE/"section_meshes.js")],input=compact(payload)))
    width,depth = dump["rimRadiiM"]
    require(np.isfinite([width,depth]).all() and width>depth>0, "v1 tendon ring")
    model["layer"]["rimRadiiM"] = [width,depth]
    bones = {}
    for row in model["meshes"][:2]:
        xyz, ix = unpack(row)
        m = np.reshape(model["frames"][0]["matrices"][BODIES.index(row["body"])],(4,4),order="F")
        bones[row["mesh"]] = (xyz@m[:3,:3].T + m[:3,3], ix)
    cuts = sections.analyze(bones, dump, np.array(model["knee0"]))
    return model,meta,three,geometry,credits,serve,cuts


def assemble(path):
    model,meta,three,geometry,credits,serve,cuts = prepare(path)
    summary = sections.summary(cuts)
    artwork, panels = sections.draw(cuts)
    sources = ("build.py","profiles.py","geometry.js","section_meshes.js","sections.py",
               "viewer.js","style.css","index.in","START.txt")
    meta.update(scope="MUSCLE-04 / RIGHT SHANK / PRIVATE ILLUSTRATION ONLY",
                previous=dict(source=V1, archiveSha256=V1_ZIP, modelJsonSha256=V1_JSON, shapeSha256=GEOMETRY_V1),
                sourceFilesSHA256={**{s:sha((HERE/s).read_bytes()) for s in sources},
                                   "../muscle-03/style.css":sha((OLD/"style.css").read_bytes())},
                c06=C06, trajectory=MOTION, blob=BLOB, ids=list(LAYERS),
                structures=model["layer"]["status"], groups=profiles.GROUPS,
                transition=model["layer"]["transition"], septum="display guide, unregistered",
                rimSource="MUSCLE-03. Standing Achilles ring 1. Half diagonals (0,16) and (8,24) in m.",
                rimRadiiM=model["layer"]["rimRadiiM"],
                newPaths=None, newTerminalFootRoutes=None, registeredMRI=None,
                omitted=["FDL","FHL","popliteus","plantaris","fibularis tertius","fascia",
                         "interosseous membrane","vessels","fat and other connective tissues"],
                newDisplayBodies={k:model["layer"]["profiles"][k][0]["body"] for k in profiles.NAMES},
                provenanceNotes=["illustrative display handles, no MRI imported",
                                 "SOL p0-p3 search regions only, p4/p5 not SOL-specific",
                                 "fixed tibial guide. Display length changes do not measure tendon strain"],
                mechanics=None, sliding=None, volumeConstraint=None,
                sections=summary, modelJsonSha256=sha(compact(model)), shapeSha256=sha(geometry),
                replaySha256=sha(compact({k:v for k,v in model.items() if k!="layer"})),
                inheritedC06Comparisons=meta.pop("bodyMatricesComparedToC06"))
    html = (HERE/"index.in").read_bytes()
    for key,value in {b"STYLE":(OLD/"style.css").read_bytes()+b"\n"+(HERE/"style.css").read_bytes(),
                      b"RENDERER":three, b"MODEL":compact(model), b"HASH":meta["modelJsonSha256"].encode(),
                      b"GEOMETRY":geometry,b"APP":(HERE/"viewer.js").read_bytes(),
                      b"PANELS":panels.encode()}.items():
        marker = b"@@"+key+b"@@"
        require(html.count(marker)==1 and b"</script" not in value.lower(), "inline "+key.decode())
        html = html.replace(marker,value)
    files = {"index.html":html, "START.txt":(HERE/"START.txt").read_bytes(), "serve.py":serve,
             "CREDITS.txt":credits+b"\nMUSCLE-04: original illustrative profiles and sections. No MRI data imported.\n",
             "SECTIONS.svg":artwork.encode(), "sections.csv":sections.csv_bytes(summary)}
    meta["htmlSha256"] = sha(html)
    meta["membersSHA256"] = {name:sha(raw) for name,raw in files.items()}
    files["manifest.json"] = json.dumps(meta,ensure_ascii=False,allow_nan=False,indent=2).encode()+b"\n"
    return files


def write_zip(files, out):
    require(out.suffix.lower()==".zip" and not out.resolve().is_relative_to(REPO), "private ZIP outside Git only")
    with ZipFile(out, "x") as z:
        for name, content in files.items():
            info = ZipInfo(name, (2026,12,18,0,0,0))
            info.create_system = 3
            info.external_attr = 0o100600 << 16
            z.writestr(info, content, compress_type=ZIP_DEFLATED, compresslevel=6)
    with ZipFile(out) as z:
        require(z.testzip() is None and all(z.read(k)==v for k,v in files.items()), "ZIP verification")
    print(json.dumps(dict(name=out.name, size=out.stat().st_size, sha256=sha(out.read_bytes()),
                          html=sha(files["index.html"]), sections=sha(files["SECTIONS.svg"]),
                          manifest=sha(files["manifest.json"]), bones=21, keys=309, layers=len(LAYERS))))


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("v1",type=Path,help="exact unmodified private MUSCLE-03 ZIP")
    p.add_argument("output",type=Path,help="new private ZIP outside checkout")
    args = p.parse_args()
    os.umask(0o077)
    write_zip(assemble(args.v1),args.output)
