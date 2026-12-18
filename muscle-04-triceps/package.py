"""Build private A/B/C from the immutable A/B ZIP and two exact local Git blobs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import numpy as np

HERE = Path(__file__).resolve().parent
AB = HERE.parent / "muscle-04"
sys.path.insert(0, str(AB))
import build as base
from build import require, sha

BASE = "6d17c9a75ddb0d20eea76424928dade49f7499fa"
ARCHIVE = "2a8ee833a9828f3ef9de6ed84ac560fc574e819322b21364d6f8f299942a8255"
PRODUCER = ("47a76034497c8557d3c53f22d600838ef801c448",
            "experiments/muscle-display/triceps_deform.py",
            "441e1ce67d146af5003ad718b78ece4e8dd52705",
            "d2ea505596e880a74b53ace62ea921912f00001cc140c3ca9dd7b4aebeee2f84")
MOTION = (base.MOTION, "experiments/ankle-recalibration/results/squat_frames_tripod_sup.json",
          base.BLOB, "98938fe52a460230e6f09ada831caff6b106e35df592afd58e2ec048948f7e5b")
MEMBERS = tuple(base.EDGE["members"])
CHAIN = (*MEMBERS, "achilles")
SCHEMA = "muscle-04/triceps-display-deform-v1"


def once(s, old, new, count=1):
    require(s.count(old) == count, "unexpected A/B source near " + old[:36])
    return s.replace(old, new)


def pinned(spec):
    commit, path, oid, digest = spec
    def git(*args):
        return subprocess.check_output(["git", "--no-replace-objects", *args], cwd=HERE,
             env={**os.environ, "GIT_NO_LAZY_FETCH":"1", "GIT_ALLOW_PROTOCOL":""})
    require(git("rev-parse", "--verify", commit+":"+path).strip().decode() == oid, "object pin "+path)
    raw = git("cat-file", "blob", oid)
    require(hashlib.sha1(b"blob %d\0"%len(raw)+raw).hexdigest()==oid and sha(raw)==digest,
            "raw object identity "+path)
    return raw


def provenance(spec, raw):
    return dict(commit=spec[0], path=spec[1], blob=spec[2], sha256=sha(raw), bytes=len(raw))


def original(path):
    # No archive script runs before the outer pin and manifest are checked.
    with path.open("rb") as f:
        require(hashlib.file_digest(f,"sha256").hexdigest()==ARCHIVE, "exact private A/B ZIP required")
        f.seek(0)
        with ZipFile(f) as z:
            files = {name:z.read(name) for name in z.namelist()}
    meta = json.loads(files["manifest.json"])
    require(meta["membersSHA256"]=={k:sha(v) for k,v in files.items() if k!="manifest.json"}, "A/B manifest")
    for name, digest in meta["sourceFilesSHA256"].items():
        require(sha((AB/name).read_bytes())==digest, "A/B checkout mismatch "+name)
    html = files["index.html"]
    three, raw, geometry, viewer = re.findall(b"<script[^>]*>(.*?)</script>",html,re.S)
    require(sha(html)==meta["htmlSha256"] and sha(raw)==meta["modelJsonSha256"] and
            sha(geometry)==meta["shapeSha256"] and sha(three)==meta["rendererSha256"] and
            viewer==(AB/"viewer.js").read_bytes(), "A/B embedded scripts")
    model = json.loads(raw)
    base.validate(model, base.LAYERS)
    return files, meta, model


def check_clock(model, meta, raw):
    doc = json.loads(raw)
    schema = doc["schema"]
    require(schema["frame"]==meta["axes"] and "metres" in schema["frame"] and
            schema["matrices"]==meta["layout"] and schema["time"].startswith("seconds") and
            meta["clock"]["unit"]=="s" and meta["side"]=="R", "right local metres, seconds")
    for key, f in zip(model["frames"], doc["frames"], strict=True):
        require((key["t"],key["holdUntil"]) == (f["t"],f.get("hold_until")) and
                key["matrices"]==[f["bones_right"][b] for b in model["bodies"]], "A/B motion mismatch")


def run_claude(code, html, raw):
    """The primary call uses raw object bytes. A test may pass labelled secondary poses."""
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for name, content in (("triceps_deform.py",code),("index.html",html),("frames.json",raw)):
            (folder/name).write_bytes(content)
        summary = json.loads(subprocess.check_output([sys.executable,"-IB","triceps_deform.py",
                              "index.html","frames.json","keys.json"], cwd=folder))
        output = (folder/"keys.json").read_bytes()
    require(sha(output)==summary["private_sha256"], "producer output")
    return output, summary


def check_rows(model, raw):
    payload = json.loads(raw)
    require(payload["schema"]==SCHEMA, "display schema")
    profiles = model["layer"]["profiles"]
    rows = payload["rows"]
    for row, f in zip(rows, model["frames"], strict=True):
        require(row["t"]==f["t"] and tuple(row["bellies"])==MEMBERS, "display keys")
        ends = np.array([row["join"],row["heel"]])
        require(ends.shape==(2,3) and np.isfinite(ends).all(), "display controls")
        for name, data in row["bellies"].items():
            n = len(profiles[name])
            points, radii = np.array(data["points"]), np.array(data["radii"])
            require(points.shape==(n,3) and np.isfinite(points).all() and data["points"][-1]==row["join"]
                    and radii.shape==(n,2) and np.isfinite(radii).all() and np.all(radii>=0)
                    and 0<data["scale"]<float("inf")
                    and np.array_equal(radii,np.array([g["radii"] for g in profiles[name]])*data["scale"]),
                    "display profile "+name)
    require({**rows[-1],"t":rows[0]["t"]}==rows[0], "display return")


def viewer(source):
    # Small, count-checked hooks in the pinned player. Both the clock and all
    # Three.js geometry source bytes remain original, including the A/B rim.
    s = once(source, "const {layer,frames,bodies,meshes}=data;",
             "const {layer,frames,bodies,meshes}=data;\n    const display=await tricepsDisplay(T,data,digest,require);")
    s = once(s, "ids.forEach(id=>skin[id].update(matrices));",
             "display.update(ids,skin,matrices,index,alpha);", 2)
    s = once(s, "focus.copy(skin.achilles.controls[0]);","focus.copy(display.cameraAnchor(matrices));")
    s = once(s, "function version(old) {\n      if(old===before) return;",
             "function version(mode) {\n      if(mode===display.mode()) return;\n      const old=mode==='A';")
    s = once(s, "pressed($('before'),before);pressed($('after'),!before);", "display.choose(mode);")
    s = once(s, """    $('before').onclick=()=>version(true);
    $('after').onclick=()=>version(false);""","""    $('before').onclick=()=>version('A');
    $('after').onclick=()=>version('B');
    $('deform').onclick=()=>version('C');""")
    s = once(s, "let selected='fibularis_longus',","let selected='soleus',")
    s = once(s, "pose(0);orient('overview');refresh();","pose(0);orient('back');refresh();")
    s = once(s, "nearJoin, version:before?'v1':'v2',",
             "nearJoin, version:before?'v1':display.mode()==='B'?'v2':'v2-deform', display:display.state(),")
    return s


def page(original_html, keys):
    # Retain the original model payload byte for byte, not a JSON round trip.
    s = original_html.decode()
    def read(name):
        return (HERE/name).read_text(encoding="utf-8")
    s = once(s,"</style>",read("display.css")+"</style>")
    s = once(s,"<title>Правая голень · MUSCLE 04", "<title>Деформация · Правая голень · MUSCLE 04")
    s = once(s,'<button id="before" aria-pressed="false">До · 03</button>',
             '<button id="before" aria-pressed="false" title="До · MUSCLE 03">A · 03</button>')
    s = once(s,'<button id="after" aria-pressed="true">После · 04</button>',
             """<button id="after" aria-pressed="false" title="После · MUSCLE 04">B · 04</button>
    <button id="deform" aria-pressed="true" aria-label="C · Визуальная деформация"><span class="long">C · Деформация</span><span class="short">C · Форма</span></button>""")
    s = once(s,'aria-label="Срезы до и после"', 'aria-label="Срезы A и B в стойке" title="Только срезы A и B"')
    s = once(s,"</svg>Срезы</button>","</svg><span>Срезы A/B</span></button>")
    s = once(s,"СПРАВА · СТОЙКА · 0,00 с","ИСХОДНЫЕ A/B · СТОЙКА · 0,00 с")
    s = once(s,'id="sliceHeading">Срезы голени','id="sliceHeading">Срезы A/B')
    s = once(s,'    <div id="groupbar">',read("panel.html")+'    <div id="groupbar">')
    s = once(s, "«До» возвращает", "«A · 03» возвращает")
    s = once(s, "«После» добавляет", "«B · 04» добавляет")
    s = once(s, "  <h3>Как читать границы</h3>", read("about.html")+"  <h3>Как читать границы</h3>")
    s = once(s,"Длина между узлом на голени и пяткой меняется", "В A и B длина между узлом на голени и пяткой меняется")
    s = once(s,"всегда показывает стойку.","показывает только исходные A/B в стойке.")
    app = (AB/"viewer.js").read_text(encoding="utf-8")
    scripts = (keys.decode(),read("display.js"),viewer(app))
    require(all("</script" not in v.lower() for v in scripts), "unsafe script boundary")
    embedded = '<script type="application/json" id="triceps-keys" data-sha256="'+sha(keys)+'">'
    s = once(s,"<script>"+app+"</script>", embedded+"</script>\n<script>".join(scripts)+"</script>")
    return s.encode()


def assemble(path):
    files, meta, model = original(path)
    code, raw = pinned(PRODUCER), pinned(MOTION)
    check_clock(model, meta, raw)
    keys, summary = run_claude(code, files["index.html"], raw)
    check_rows(model, keys)
    sources = ("package.py","display.js","panel.html","display.css","about.html","START.txt")
    meta.update(scope="MUSCLE-04 / PRIVATE A+B+C / RIGHT SHANK / DISPLAY ONLY",
                ab=dict(commit=BASE, archiveSha256=ARCHIVE, htmlSha256=meta["htmlSha256"],
                        manifestSha256=sha(files["manifest.json"]), sources=meta["sourceFilesSHA256"]),
                sourceFilesSHA256={name:sha((HERE/name).read_bytes()) for name in sources},
                display=dict(affected=list(CHAIN), producer=provenance(PRODUCER,code),
                    rawFrames=provenance(MOTION,raw), python=sys.version.split()[0], numpy=np.__version__,
                    keySchema=SCHEMA, keysSha256=sha(keys), keysBytes=len(keys), keyCount=309,
                    units=dict(points="world m",radii="m",scale="1",t="s",uiLength="mm"),
                    defaultMode="C", A="MUSCLE-03", B="MUSCLE-04 without display deformation",
                    C="B with visual triceps deformation. Standing length for the shared tendon.",
                    offKey="Re-evaluate the same rule on the A/B interpolated right body matrices",
                    volume="Elliptic guide frusta per belly. No exact mesh-volume constraint.",
                    producerSummary=summary, force=None, activation=None, materialSlip=None, contactModel=None),
                sectionsScope="Original A and B at t=0 only. No C sections.",
                provenanceNotes=meta["provenanceNotes"][:2]+[
                    "A/B fixed tibial guide. C fixed display length. Neither measures strain."])
    files["index.html"] = page(files["index.html"],keys)
    files["START.txt"] = (HERE/"START.txt").read_bytes()
    files["CREDITS.txt"] += (b"\nMUSCLE-04 C: visual triceps deformation by Claude, triceps_deform.py "+
                             PRODUCER[0].encode()+b". Integrated for local display only.\n")
    meta["htmlSha256"] = sha(files["index.html"])
    meta["membersSHA256"] = {k:sha(v) for k,v in files.items() if k!="manifest.json"}
    files["manifest.json"] = json.dumps(meta,ensure_ascii=False,allow_nan=False,indent=2).encode()+b"\n"
    return files


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ab",type=Path)
    parser.add_argument("out",type=Path,help="new private ZIP outside Git")
    a = parser.parse_args()
    os.umask(0o077)
    require(not a.out.exists(), "will not overwrite an existing file")
    base.write_zip(assemble(a.ab),a.out)
