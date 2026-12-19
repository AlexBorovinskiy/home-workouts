"""Matched C skin and bone witnesses. Never loads other branches or fits new anatomy."""
import numpy as np

from cycle_io import MATCH, ci, m, require, sha
from capture_cycle import EXTRA_SKINS
from neighbours5 import mesh_info, mesh
from timeline import Sample


def snapshot(cap, batch, selected, old, bones):
    poses = {p["id"]: p for p in batch.manifest["poses"]}
    times = [Sample(**{key: poses[sid][key] for key in Sample.__annotations__}) for sid in selected]
    witnesses, muscles = cap.run(times, extra=True)
    for p in witnesses.manifest["poses"]:
        sid = p["id"]
        require(ci.canonical(p) == ci.canonical(poses[sid]), "clock-and-input")
        batch.check_input(sid, witnesses.surfaces[sid])
        if sid in MATCH:
            expected = old["neighbours"]["poses"][MATCH[sid]]
            for k, item in expected.items():
                other = (muscles[sid][k] if k in EXTRA_SKINS
                         else bone_world(bones[k], p))
                require(sha(other.V.tobytes()) == item["geometry"]["V_sha256"]
                        and sha(other.F.tobytes()) == item["geometry"]["F_sha256"], "prior-neighbour")
    return muscles


def bone_world(pair, pose):
    body, obj = pair
    matrix = np.reshape(pose["body_to_world"][body], (4, 4), order="F")
    require(np.array_equal(matrix[3], [0, 0, 0, 1]), "affine")
    return mesh(obj.V.astype(float) @ matrix[:3, :3].T + matrix[:3, 3], obj.F)


def describe(bones, muscles):
    names = set(bones)
    require(len(names) == 21 and {"tibia", "fibula", "femur"} <= names
            and not names.intersection(EXTRA_SKINS), "skeleton")
    exemplar = next(iter(muscles.values()))
    require(set(exemplar) == set(EXTRA_SKINS), "skins")
    return dict(bones={k: dict(body=body, **mesh_info(s)) for k, (body, s) in bones.items()},
                skins={k: mesh_info(s) for k, s in exemplar.items()})


def save_skins(root, muscles):
    for sid, skins in muscles.items():
        files = {k+".V": s.V.tobytes() for k, s in skins.items()}
        meta = dict(id=sid, scene=ci.C_ZIP, topology={k: sha(s.F.tobytes()) for k, s in skins.items()})
        m.publish(m.pack(files, meta), root/(sid+".zip"))


def verify_hold(poses, bones, muscles):
    poses = {p["id"]: p for p in poses}
    for x, y in (("k154", "h2"), ("k154", "h5"), ("k000", "k308")):
        for k in EXTRA_SKINS:
            require(ci.identical(muscles[x][k].V, muscles[y][k].V), "skin-freeze")
        for pair in bones.values():
            require(ci.identical(bone_world(pair, poses[x]).V, bone_world(pair, poses[y]).V), "bone-freeze")
