"""Synchronized export for a finite list of poses. Optional private cache, not an input substitute."""
from io import BytesIO
import json
from types import SimpleNamespace
from zipfile import ZipFile

from inputs52 import Inputs, ci, location, m, require, sha, check_source
from cycle_io import Batch, immutable
from capture_cycle import EXTRA_SKINS
from neighbours5 import mesh
from scene_cycle import bone_world


def encode(q, sid):
    p = q.poses[sid]
    data = {f"{k}/{f}": getattr(s, f).tobytes() for k, s in q.source[sid].items() for f in ci.DYNAMIC}
    others = q.neighbours[sid]
    for k, obj in others.items():
        data[k+"/V"] = obj.V.tobytes()
        data[k+"/F"] = obj.F.tobytes()
    meta = dict(source=ci.C_ZIP, pose=p, anatomy={k: [len(v.V), len(v.F)] for k, v in others.items()})
    return m.pack(data, meta)


def load(q, folder, sid):
    raw = (folder/(sid+".zip")).read_bytes()
    with ZipFile(BytesIO(raw)) as z:
        meta = json.loads(z.read("manifest.json"))
        p = meta["pose"]
        require(meta["source"] == ci.C_ZIP and p["id"] == sid, "source")
        data = {n: z.read(n) for n in meta["files_sha256"]}
        require(all(sha(b) == meta["files_sha256"][k] for k, b in data.items()), "scene-hash")
    source, others = {}, {}
    ref = q.cap.old
    for k in ci.NAMES:
        control = ref.surfaces["standing"][k]
        fields = {key: getattr(control, key) for key in ci.STATIC}
        source[k] = ci.Surface(sid, k, **fields, V=immutable(data.pop(k+"/V"), "<f4", len(control.V)),
                               C=immutable(data.pop(k+"/C"), "<f8", len(control.C)))
    for k in EXTRA_SKINS:
        nv, nf = meta["anatomy"][k]
        others[k] = mesh(immutable(data.pop(k+"/V"), "<f4", nv), immutable(data.pop(k+"/F"), "<i4", nf))
    require(not data, "scene-fields")
    check_source(Batch(ref.manifest, {sid: source}), p)
    return p, source, others


def capture(q, folder, samples):
    folder.mkdir(mode=0o700, exist_ok=True)
    tasks = [s for s in samples if not (folder/(s.id+".zip")).exists()]
    if tasks:
        batch, neighbours = q.cap.run(tasks, extra=True)
        work = SimpleNamespace(poses={p["id"]: p for p in batch.manifest["poses"]},
                               source=batch.surfaces, neighbours=neighbours)
        for s in tasks:
            sid = s.id
            data = encode(work, sid)
            m.publish(data, folder/(sid+".zip"))


def world(q, sid):
    return {**q.neighbours[sid], **{k: bone_world(item, q.poses[sid]) for k, item in q.bones.items()}}


if __name__ == "__main__":
    root = location()
    q = Inputs()
    capture(q, root/"scene", q.grid.initial)
    print("initial scenes", len(q.grid.initial))
