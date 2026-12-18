"""Build a private, disconnected right-leg viewer. Never put its output in Git."""
import argparse
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

import numpy as np

import shells

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
C06 = "9936071bef94ae6cfff5a3120ed484ea755d8079"
C05 = "3b8ebf3f0bc864300eb6eed2d1e644ac2e5d598c"
MOTION = "30e58d4082af49b1647e159bde86184be10ba068"
ATLAS = "89238d8e1c87b0c94fe23db3c7b277b44e0b4265"
PILOT = "af08353e9637fe28960a8a49901f4639961afc4b"
ROOT = "experiments/ankle-recalibration/results/"
PIN = {
    "base": (C06, "knee-fix-c06/manifest.json", "fda22f22dec8bef738e5929c2320b644ed8cca14"),
    "builder": (C06, "knee-fix-c06/build.py", "e6bf79a3160d82caa769600b085f635fd879d406"),
    "archive": (C05, "frontal-chain-c05/squat-r5-frontal-c05.zip", "bdb796e4981658004197f34541ecdd5084b69aea"),
    "frames": (MOTION, ROOT+"squat_frames_tripod_sup.json", "32fddda70e3eb37564056fca8379eb5fd3e0b125"),
    "boundary": (MOTION, ROOT+"boundary_poses_tripod_sup.json", "6b27b13d093e43a78d9631d49e61551b4cd6a038"),
    "credit": (ATLAS, "CT-SOURCE.txt", "4299fde543c3986652bbf3bffcf72d854e27994b"),
    "bindings": (PILOT, "muscle-01/bindings/right.json", "549b20319684e2c0ab9896b0785566f40f0e5c22"),
    "ids": (PILOT, "muscle-01/registry.synthetic.json", "6117e6bbf3eaa24bcc11fa9f9e257f07b121294c"),
}
ZIP_HASH = "6c8afdca9c1c6a2690fa0fd1ceb1121d603e1bdd98ab5928468f55408734ea61"
BODIES = ("tibia", "fibula", "talus", "calcaneus", "forefoot", "femur", "patella")
MESHES = ("tibia fibula talus calcaneus navicular cuboid medial_cuneiform intermediate_cuneiform "
          "lateral_cuneiform metatarsal_1 metatarsal_2 metatarsal_3 metatarsal_4 metatarsal_5 "
          "phalange_foot_1 phalange_foot_2 phalange_foot_3 phalange_foot_4 phalange_foot_5 femur patella").split()
ENV = {**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_NO_REPLACE_OBJECTS": "1", "OPENBLAS_NUM_THREADS": "1"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def compact(data):
    return json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()


def git(*args):
    return subprocess.check_output(["git", *args], cwd=REPO, env=ENV)


def pinned(name, read=True):
    ref, path, oid = PIN[name]
    require(git("rev-parse", ref + ":" + path).strip().decode() == oid, name + " pin")
    if read:
        raw = git("cat-file", "blob", oid)
        require(hashlib.sha1(b"blob %d\0" % len(raw)+raw).hexdigest() == oid, name + " contents")
        return raw


def c06_bytes(path):
    if path:
        raw = path.read_bytes()
    else:
        pinned("archive", False)
        with TemporaryDirectory(dir=REPO.parent) as tmp:
            build = Path(tmp)/"c06.py"
            out = build.with_name("control.zip")
            build.write_bytes(pinned("builder"))
            subprocess.run([sys.executable, "-B", str(build), str(out)], env=ENV, cwd=REPO, check=True)
            raw = out.read_bytes()
    require(sha(raw) == ZIP_HASH, "wrong original c06 archive")
    return raw


def binding(name):
    return name if name in BODIES else "forefoot"


def verify_motion(inv, base, motion, replay):
    require(inv["units"] == "m" and inv["frame"] == motion["schema"]["frame"] and
            inv["layout"] == "column-major 4x4, column vectors", "units/frame")
    require(base["trajectoryCommit"] == replay["sourceCommit"] == inv["refs"]["trajectory"] == MOTION
            and base["zipSha256"] == ZIP_HASH and base["baseCommit"] == C05, "provenance")
    frames = motion["frames"]
    require(base["frameCount"] == len(frames) == len(replay["frames"]) == 309, "frame count")
    times = [f["t"] for f in frames]
    require(times[0] == 0 and times[-1] == 4.5 and np.all(np.diff(times) > 0), "clock")
    require([(i, f["t"], f["hold_until"]) for i, f in enumerate(frames) if "hold_until" in f]
            == [(154, 2., 2.5)] and times[155] > 2.5, "hold")
    require(motion["floor"]["y_m"] == replay["floorY"] and
            frames[154]["pelvis_drop_mm"] == base["holdDepth"], "scale")
    for name, mesh in zip(MESHES, replay["meshes"][:21], strict=True):
        group = name if name in ("femur", "patella") else ("lower" if name in ("tibia", "fibula") else "foot")
        require(mesh == dict(id=name+"-r", geometry=name, mirrorZ=False, group=group), "right slot "+name)
    for name, b in inv["bones"].items():
        require(b["side"] == "R" and b["mesh"] == name.upper()+"_RIGHT.stl" and b["body"] == binding(name)
                and b["rigidProxy"] == (binding(name) == "forefoot"), "right binding "+name)
        require(inv["bodies"][b["body"]]["localToStanding"] == frames[0]["bones_right"][b["body"]], "standing")
    for f, ref in zip(frames, replay["frames"], strict=True):
        require(f["t"] == ref["t"] and f.get("hold_until") == ref.get("holdUntil") and
                f["direction"] == ref["phase"] and f["joints"]["knee_flex_deg"] == ref["kneeFlexDeg"], "time/phase")
        require([f["bones_right"][binding(k)] for k in MESHES] == ref["matrices"][:21], "right matrices")
    require(frames[0]["bones_right"] == frames[-1]["bones_right"], "return")
    m = np.array([[f["bones_right"][b] for b in BODIES] for f in frames]).reshape(-1, 4, 4).transpose(0, 2, 1)
    rot = m[:, :3, :3]
    require(np.isfinite(m).all() and np.max(abs(m[:, 3]-[0, 0, 0, 1])) < 1e-10 and
            np.min(np.linalg.det(rot)) > .999999 and
            np.max(abs(rot.transpose(0, 2, 1)@rot-np.eye(3))) < 1e-7, "rigid transforms")
    return [dict(t=f["t"], holdUntil=f.get("hold_until"), phase=f["direction"],
                 knee=f["joints"]["knee_flex_deg"], drop=f["pelvis_drop_mm"],
                 matrices=[f["bones_right"][b] for b in BODIES]) for f in frames]

def meshes(archive, inv):
    boundary = json.loads(pinned("boundary"))["meshes"]
    for i in (0, 1):
        raw = archive.read(f"ct-geometry-{i:02d}.js")
        require(raw.startswith(b"window.CT_REPLAY.geometry.push(") and raw.endswith(b");\n"), "geometry shard")
        for data in json.loads(b"[" + raw[raw.index(b"{"): -3] + b"]"):
            name = data["id"]
            if name not in MESHES:
                continue
            pos = base64.b64decode(data["positionsF32LE"], validate=True)
            vertices = np.frombuffer(pos, "<f4").reshape(-1, 3)
            require(not data.get("indexCount") and len(vertices) % 3 == 0 and np.isfinite(vertices).all()
                    and data["positionsSha256"] == sha(pos), "mesh "+name)
            if name in inv["bones"]:
                b = inv["bones"][name]
                require(sha(pos) == b["positionsF32LESha256"] and len(vertices) == b["vertices"], "binding hash "+name)
            if name in boundary:
                npy = io.BytesIO()
                np.save(npy, vertices, allow_pickle=False)
                require(sha(npy.getvalue()) == boundary[name]["sha256"], "boundary hash "+name)
            yield name, vertices


def encode(name, vertices):
    # Byte-exact indexing. Keep even signed zeros, face order and winding.
    unique, ix = np.unique(vertices.view("V12").reshape(-1), return_inverse=True)
    ix = ix.astype("<u2" if len(unique) <= 65536 else "<u4")
    raw = vertices.tobytes()
    require(unique[ix].tobytes() == raw, "lossless index")
    return dict(id=name+"-r", mesh=name, body=binding(name), side="R",
                sha256=sha(raw), vertices=len(vertices), width=ix.itemsize,
                xyz=base64.b64encode(unique).decode(), faces=base64.b64encode(ix).decode())


def load(path):
    credit = pinned("credit")
    require(b"Creative Commons Attribution 4.0 International" in credit, "atlas attribution")
    inv = json.loads(pinned("bindings"))
    require(inv["refs"]["atlas"] == ATLAS, "atlas")
    motion = json.loads(pinned("frames"))
    with ZipFile(io.BytesIO(c06_bytes(path))) as archive:
        script = archive.read("replay-data.js")
        replay = json.loads(script[script.index(b"{"):script.rindex(b"}")+1])
        frames = verify_motion(inv, json.loads(pinned("base")), motion, replay)
        surfaces = dict(meshes(archive, inv))
        require(list(surfaces) == MESHES, "right mesh selection")
        three, mit = archive.read("three-offline.js"), archive.read("THREE-MIT-LICENSE.txt")
        require(b"three.js authors" in mit and b"</script" not in three.lower(), "renderer")
    return motion, frames, surfaces, (three, mit, credit)


def assemble(path):
    motion, frames, surfaces, (three, mit, credit) = load(path)
    layer = shells.make(motion, surfaces, json.loads(pinned("ids")))
    model = dict(base=C06, source=MOTION, blob=PIN["frames"][2], clock="seconds", bodies=BODIES,
                 floor=motion["floor"]["y_m"], frames=frames, layer=layer,
                 knee0=motion["frames"][0]["knee_centre_right"],
                 meshes=[encode(k, v) for k, v in surfaces.items()])
    source_files = ("build.py", "shells.py", "shape.js", "index.in", "style.css", "viewer.js", "serve.py", "START.txt")
    sources = {name: sha((HERE/name).read_bytes()) for name in source_files}
    meta = dict(scope="PRIVATE VISUAL PROTOTYPE ONLY", sourceFilesSHA256=sources, pins=PIN,
                baseZipSha256=ZIP_HASH, rendererSha256=sha(three), modelJsonSha256=sha(compact(model)),
                axes=motion["schema"]["frame"], layout=motion["schema"]["matrices"], side="R",
                clock=dict(unit="s", count=len(frames), first=0, last=4.5, hold=[154, 2, 2.5],
                           keysSha256=sha(compact([[f['t'], f['holdUntil']] for f in frames]))),
                skeleton=[{k: v for k, v in d.items() if k not in ("xyz", "faces")} for d in model["meshes"]],
                bodyMatricesComparedToC06=len(frames)*len(MESHES), exactKeyReturn=True,
                shared=layer["shared"], pathIds=layer["pathIds"], structures=layer["status"],
                ids=list(layer["profiles"]), fit="illustrative", donorAttachment=None,
                force=None, activation=None, fibres=None,
                meshPayload="Lossless indexing of c06 right slots. Restore original float32 LE triangles by xyz[faces].")
    html = (HERE/"index.in").read_bytes()
    for key, value in {
        b"HASH": meta["modelJsonSha256"].encode(),
        b"STYLE": (HERE/"style.css").read_bytes(),
        b"RENDERER": three, b"MODEL": compact(model), b"GEOMETRY": (HERE/"shape.js").read_bytes(),
        b"APP": (HERE/"viewer.js").read_bytes(),
    }.items():
        marker = b"@@"+key+b"@@"
        require(html.count(marker) == 1 and b"</script" not in value.lower(), "inline "+key.decode())
        html = html.replace(marker, value)
    meta["htmlSha256"] = sha(html)
    return {"index.html": html, "START.txt": (HERE/"START.txt").read_bytes(),
            "serve.py": (HERE/"serve.py").read_bytes(), "manifest.json": json.dumps(
                meta, indent=2, ensure_ascii=False, allow_nan=False).encode()+b"\n",
            "CREDITS.txt": credit.split(b"The triangle")[0]+
            b"Right skeleton from c06, re-indexed losslessly for display. New procedural envelopes.\n\n"+mit}


def write_zip(files, target):
    require(target.suffix.lower() == ".zip" and not target.resolve().is_relative_to(REPO), "private ZIP outside Git only")
    with ZipFile(target, "x") as z:
        for name, content in files.items():
            info = ZipInfo(name, (2026, 12, 18, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100600 << 16
            z.writestr(info, content, compress_type=ZIP_DEFLATED, compresslevel=6)
    with ZipFile(target) as z:
        require(z.testzip() is None and all(z.read(k) == v for k, v in files.items()), "zip verification")
    print(json.dumps(dict(file=target.name, bytes=target.stat().st_size, sha256=sha(target.read_bytes()),
                          html=sha(files["index.html"]), meshes=21, keys=309, layers=6)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new private .zip path outside checkout")
    parser.add_argument("--c06", type=Path, help="reuse exact local control ZIP, otherwise rebuild from Git")
    args = parser.parse_args()
    os.umask(0o077)
    write_zip(assemble(args.c06), args.output)
