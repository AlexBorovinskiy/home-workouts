"""Pinned par B balance inputs only. See PAR_BALANCE.md. No solve or dynamics."""
import argparse
import hashlib
import io
import json
import math
import re
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
BASE = "1a5028feee84d2c9c32cb69b748595e05d731de9"
GEN = "52660aa992b9c9d488b968d9b26e6b4e219cdadf"
ARCHIVE = "b299cf2aba10c4fe4657d0c5df3a1f7fa82026c2eedfa4c204f16dc3d4367d40"
A = "d7bbda7e7f5c13cee52cf670ec9ba0e657feba956e6c377d794a8bc01c08d662"
B = "69deacda28a168d7d07e015e8d9882bb394ceaee33ac492a90e56aadc2840cae"
ROW = "6aa3895605c80203cda9750f851ebafbf99212cf2d153120c78db805dc99975a"
CLOCK = "3bcaf59fc7f451f3f619cc6b0ae63206cbe5a7e70a118cc2fa94815bbc6b6fa9"
MANIFEST = "6f190670abebb3924b45c50bcdf80c65ddd3209066cdfa3336ca18351cf028aa"
BINDING = "897820ba198dac3e96e984b623cc9ff719bbdbe1b5c2e9329745bb4f10acc4e9"
PARTIAL_ZIP = "fb5cc0e4d69158ee2532cd3b2002e8dd82253f8eb28fcb53ba432c9d98513091"
PARTIAL_BODY = "c32c4cc10aa04a1b7d0ca5f8d30a15fd3d9735b6ebcf7a86040d7c8710265e8e"
N, HOLD = 571, 285
AR = "experiments/ankle-recalibration/"
PH = "experiments/physics/"
CODE = {AR+"analysis/shoulder_coupled.py": "e8690a9a837400cd2a8ccc78034844ccbd6e1e18",
        AR+"analysis/lumbopelvic.py": "6ea146b2d75297c0263c63c905425236b4b87d58",
        PH+"fullbody_cop.py": "a83df4900c4b0d100be9b85db1bdf238a7d95584",
        PH+"foot_contact.py": "418da413894824fcec217e93e03d23105a570aa0",
        PH+"inverse_dynamics.py": "1090d42624ed6091ac86151cd49947c1c8348167"}
LOCAL = {AR+"data_sym/plantar.json": "71bcc8be527db1a189ca3c406ac15fcd710530d5461570be80c81a8f2c0710fd",
         AR+"data_sym/talus_r.npy": "a3bf9b438ab7228cb4f5255e8c7ab931c32f82f10ca0e654c608ed68fca4d54e"}
PINS = dict(integrator=BASE, generator=GEN, zipSha256=ARCHIVE, replayA=A, replayB=B,
            rowSha256=ROW, clockSha256=CLOCK, manifestSha256=MANIFEST,
            bindingSha256=BINDING, codeBlobs=CODE, localSha256=LOCAL)
UNITS = dict(t="s", drop="mm", comXY="m", supportXYZ="m", floorY="m", phi="rad",
             I="kg*m^2/kg body mass", mass="fraction of body mass", g="m/s^2",
             armBasis=["origin XY m", "thorax up XY unit vector", "arm COM offset XY m"],
             world=["X anterior","Y up","Z right"], spin="counterclockwise in XY")
MASSES = dict(pelvis=.142, abdomen=.139, upper=.297, arms=.100, thigh=.200, shank=.093)
SPINS = dict(point=["thigh","shank"], rigid_hat_spin=["thigh","shank","upper"])
MISSING = "PARTIAL_MISSING_AUTHOR_ANCHORS"
ANCHOR = dict(schema="motion01.par-b-anchor/1", generator=GEN, rowSha256=ROW,
              units="m", axes=["anterior","up"])


class Invalid(Exception):
    pass


def require(ok, why):
    if not ok:
        raise Invalid(why)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def pinned(data, key, what):
    require(sha(data)==key, what+"-sha256")
    return data


def encode(value):
    return json.dumps(value, separators=(",",":"), allow_nan=False).encode()


def unique(items):
    require(len(dict(items))==len(items), "duplicate-field")
    return dict(items)


def number(n):
    return type(n) in (int,float) and math.isfinite(n)


def read_player(path):
    data = pinned(path.read_bytes(), ARCHIVE, "par-AB-zip")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        pinned(z.read("replay-data.js"), A, "replay-A")
        b = pinned(z.read("shoulder-replay.js"), B, "replay-B")
        report = json.loads(z.read("shoulder-report.json"))
    require(report["binding"]["coupledSha256"]==ROW and report["binding"]["generator"]==GEN
            and report["preflight"]["clockSha256"]==CLOCK, "replay-binding")
    v = json.loads(b.removeprefix(b"window.CT_REPLAY = ").removesuffix(b";\n"))
    keys = [{k:f[k] for k in ("t","phase","pelvisDropMm","holdUntil") if k in f}
            for f in v["frames"]]
    require(v["sourceCommit"]==GEN and len(keys)==N and sha(encode(keys))==CLOCK
            and keys[HOLD]["holdUntil"]==2.5, "par-B-time-or-source")
    return keys, v


def expanded(keys):
    for i,f in enumerate(keys):
        yield i, False, f["t"]
        if "holdUntil" in f:
            yield i, True, f["holdUntil"]


def read_author(author, manifest):
    """Snapshot only pinned code, calibration and schedules. Never import the generator."""
    require(__debug__ and sys.flags.isolated, "use-python-I-without-O")
    git = ["git","--no-replace-objects","-C",str(author),"rev-parse","--verify"]
    def oid(ref):
        return subprocess.check_output(git+[ref], stderr=subprocess.DEVNULL).decode().strip()
    require(oid("HEAD")==GEN, "author-checkout")
    source = {}
    files = {manifest[k]["path"]:manifest[k]["blob"] for k in ("lower","ramp","lp")}
    for name, expected in {**CODE,**files}.items():
        b = (author/name).read_bytes()
        require(oid(GEN+":"+name)==expected==hashlib.sha1(b"blob %d\0"%len(b)+b).hexdigest(),
                "author-blob/"+Path(name).name)
        source[name] = b
    for name, key in LOCAL.items():
        source[name] = pinned((author/name).read_bytes(), key, Path(name).name)
    return source


def load_physics(folder, source):
    # Private, disposable import root avoids stale bytecode or fallback to unpinned modules.
    require(not any(n in sys.modules for n in ("foot_contact","inverse_dynamics","lumbopelvic",
                                               "fullbody_cop")), "preloaded-module")
    require(not os.getenv("ARM_ANCHOR_THORAX_M"), "unexpected-global-arm-anchor")
    for name in (*CODE,*LOCAL):
        if name.endswith("/shoulder_coupled.py"):
            continue
        dest = folder/name
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(source[name])
    sys.path.insert(0,str(folder/PH))
    import fullbody_cop as fb
    for mod in (fb,fb.ID,fb.FC,fb.LP):
        path = Path(mod.__file__)
        require(path.read_bytes()==source[str(path.relative_to(folder))], "import-identity")
    require(fb.M==MASSES and fb.G==9.81 and fb.FC.ZONES==("heel","mt1","mt5"),"model-fields")
    return fb


def columns(fb, legs, sched, track, offsets=None):
    """Only data preparation upstream of FB.cop. The arm column is absent until authenticated."""
    np, lp = fb.np, fb.LP
    F, L = fb.expand_hold(legs), fb.expand_hold(sched)
    mapping = list(expanded(track))
    require(len(mapping)==len(F)==len(L), "expanded-count")
    arm_basis = []
    dmax = max(f["pelvis_drop_mm"] for f in F)
    saved = lp.ARM_ANCHOR
    def rows():
        for (i,duplicate,t),f,r in zip(mapping,F,L,strict=True):
            b = track[i]
            require(f["t"]==r["t"]==t and bool(f.get("hold_copy"))==duplicate and
                    f["direction"]==b["phase"] and f["pelvis_drop_mm"]==b["pelvisDropMm"]
                    and r["pelvis_pitch_deg"]==b["pelvisPitchDeg"], "source-time-pose")
            h = np.array(f["pelvis"]["hip_centre_right"][:2])
            args = (h,r["pelvis_pitch_deg"],b["lumbarFlexDeg"],r["thoracic_flex_deg"])
            # At zero offset only the affine origin is meaningful. Never export a zero-offset
            # arm COM as B. All five other COMs, angles and inertias are anchor-independent.
            lp.ARM_ANCHOR = np.zeros(2)
            g = lp.segments(*args)
            require(g["up"]==b["trunkDeg"], "B-upper-angle")
            a = np.radians(90.0*f["pelvis_drop_mm"]/dmax)
            arm_basis.append([g["shoulder"].tolist(),g["u_up"].tolist(),
                              (lp.ARM_COM*np.array([np.sin(a),-np.cos(a)])).tolist()])
            if offsets is not None:  # synthetic equivalence check only
                lp.ARM_ANCHOR = np.asarray(offsets[i],float)
                g = lp.segments(*args)
            yield dict(t=t, pelvis_pitch_deg=args[1], lumbar_flex_deg=args[2],
                       thoracic_flex_deg=args[3], shoulder=g["shoulder"])
    try:
        pos, ang, inertia = fb.positions(F, rows())
    finally:
        lp.ARM_ANCHOR = saved
    if offsets is None:
        del pos["arms"]
    samples = []
    for n,(i,dup,t) in enumerate(mapping):
        pts = fb.FC.supports(F[n])
        samples.append(dict(key=i, holdCopy=dup, t=t, phase=track[i]["phase"],
             drop=track[i]["pelvisDropMm"],
             comXY={k:pos[k][n].tolist() if k in pos else None for k in fb.M},
             phi={k:float(ang[k][n]) for k in ang}, I={k:float(inertia[k][n]) for k in inertia},
             armBasis=arm_basis[n], supportXYZ=pts.tolist(),
             supportZ=[float(min(pts[:,2])),float(max(pts[:,2]))]))
    return samples


def export_data(author, row, keys, replay):
    sys.path.insert(0,str(HERE))
    import par_coupled as ab
    manifest = json.loads(pinned((HERE/"par_sources.json").read_bytes(),MANIFEST,"manifest"))
    require(ab.BIND_SHA==BINDING and ab.SECOND==B and ab.COMPARISON==ARCHIVE, "adapter-pins")
    doc = json.loads(pinned(row.read_bytes(),ROW,"coupled"))
    ab.gate.check_coupled(manifest,keys,ab.BINDING,doc)
    for f,b in zip(doc["frames"],replay["frames"],strict=True):
        require(all(f[k]==b[k] for k in ab.ig.AXES), "B-channel")
    source = read_author(author,manifest)
    lower,lp = (json.loads(source[manifest[k]["path"]]) for k in ("lower","lp"))
    require(replay["floorY"]==lower["floor"]["y_m"],"floor")
    with tempfile.TemporaryDirectory(prefix="balance-inputs-") as temp:
        fb = load_physics(Path(temp),source)
        rows = columns(fb,lower["frames"],lp["rows"]["candidate"],replay["frames"])
        return dict(schema="motion01.par-b-inputs/1", status=MISSING, source=PINS, units=UNITS,
                    manifest=manifest, track="B", authorAnchorsRequired=ANCHOR,
                    g=fb.G, mass=fb.M, movingMass=sum(fb.M.values()), spins=SPINS,
                    floorY=lower["floor"]["y_m"], supportSide="right", zones=list(fb.FC.ZONES),
                    loadShare=0.5, zSamplesInclusive=201, differentiation="foot_contact.d2",
                    rows=rows)


def package(doc):
    data = encode(doc)
    out = io.BytesIO()
    zinfo = zipfile.ZipInfo("inputs.json",date_time=(2026,12,18,0,0,0))
    zinfo.create_system = 3
    zinfo.external_attr = 0o100600 << 16
    with zipfile.ZipFile(out,"w") as z:
        z.writestr(zinfo,data,compress_type=zipfile.ZIP_STORED)
    return out.getvalue()


def read_partial(raw, keys, replay):
    with zipfile.ZipFile(io.BytesIO(pinned(raw,PARTIAL_ZIP,"inputs"))) as z:
        require(z.namelist()==["inputs.json"],"members")
        doc = json.loads(pinned(z.read("inputs.json"),PARTIAL_BODY,"table"),object_pairs_hook=unique)
    require(doc["schema"]=="motion01.par-b-inputs/1" and doc["status"]==MISSING and
            doc["track"]=="B" and doc["authorAnchorsRequired"]==ANCHOR and
            doc["source"]==PINS and doc["units"]==UNITS and doc["mass"]==MASSES and
            doc["floorY"]==replay["floorY"] and doc["spins"]==SPINS, "contract")
    for (i,dup,t),f in zip(expanded(keys),doc["rows"],strict=True):
        require((f["key"],f["holdCopy"],f["t"],f["phase"],f["drop"])==
                (i,dup,t,keys[i]["phase"],keys[i]["pelvisDropMm"]), "time")
        require(f["comXY"]["arms"] is None and len(f["supportXYZ"])==3, "partial-layout")
    return doc


def arm_offsets(data, digest, keys):
    require(re.fullmatch("[0-9a-f]{64}",digest), "anchor-pin")
    x = json.loads(pinned(data,digest,"author-anchors"),object_pairs_hook=unique)
    require(isinstance(x,dict) and x==dict(ANCHOR,rows=x.get("rows")) and
            isinstance(x["rows"],list) and len(x["rows"])==len(keys),"anchor-binding")
    offsets = []
    for row,k in zip(x["rows"],keys,strict=True):
        require(isinstance(row,list) and len(row)==3 and all(map(number,row))
                and row[0]==k["t"],"anchor-time-or-number")
        offsets.append(row[1:])
    require(any(v for p in offsets for v in p),"zero-anchors")
    return offsets


def add_arms(doc, offsets, digest):
    # Preserve LP.segments and FB.positions evaluation order. Do not estimate from replay.
    for r in doc["rows"]:
        o,u,v = r["armBasis"]
        da,du = offsets[r["key"]]
        xy = [((o[j]+da*n)+du*u[j])+v[j] for j,n in enumerate((u[1],-u[0]))]
        require(all(map(number,xy)) and r["comXY"]["arms"] is None,"arm-input")
        r["comXY"]["arms"] = xy
    doc.pop("authorAnchorsRequired")
    doc.update(status="INPUTS_WITH_EXTERNALLY_PINNED_ANCHORS",anchorsSha256=digest)


def save(path,data,suffix):
    path = path.absolute()
    require(path.suffix==suffix and not path.is_symlink() and not path.exists()
            and ".git" not in path.resolve().parts and not any(
                (d/".git").is_file() or (d/".git"/"HEAD").is_file() or
                ((d/"HEAD").is_file() and (d/"objects").is_dir())
                for d in path.resolve().parents), "new-private-output")
    with path.open("xb") as dst:
        dst.write(data)
    require(path.read_bytes()==data,"output-readback")


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    modes = p.add_subparsers(dest="mode",required=True)
    export = modes.add_parser("export-partial")
    export.add_argument("player",type=Path)
    export.add_argument("author",type=Path)
    export.add_argument("row",type=Path)
    export.add_argument("out",type=Path)
    check = modes.add_parser("check")
    attach = modes.add_parser("attach")
    for m in (check,attach):
        m.add_argument("player",type=Path)
        m.add_argument("inputs",type=Path)
    check.add_argument("--allow-partial",action="store_true")
    attach.add_argument("anchors",type=Path)
    attach.add_argument("author_sha256")
    attach.add_argument("out",type=Path)
    a = p.parse_args()
    os.umask(0o077)
    os.environ["GIT_NO_LAZY_FETCH"]="1"
    keys,replay = read_player(a.player)
    if a.mode=="export-partial":
        raw = package(export_data(a.author,a.row,keys,replay))
    else:
        raw = a.inputs.read_bytes()
    doc = read_partial(raw,keys,replay)
    if a.mode=="export-partial":
        save(a.out,raw,".zip")
    elif a.mode=="attach":
        add_arms(doc,arm_offsets(a.anchors.read_bytes(),a.author_sha256,keys),a.author_sha256)
        save(a.out,encode(doc),".json")
    else:
        require(a.allow_partial,MISSING)
    print(json.dumps(dict(status=doc["status"], keys=len(keys),samples=len(doc["rows"]),
                          inputZipSha256=sha(raw), tableSha256=sha(encode(doc))),sort_keys=True))


if __name__=="__main__":
    try:
        main()
    except (Invalid, OSError, ValueError, KeyError, TypeError, IndexError, AssertionError,
            OverflowError, subprocess.CalledProcessError, zipfile.BadZipFile) as exc:
        sys.exit("BLOCKED: "+(str(exc) if isinstance(exc,Invalid) else type(exc).__name__))
