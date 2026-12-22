"""Verify placements in the original Git objects. Only aggregate diagnostics go to the CLI."""
import hashlib
import json
from pathlib import Path
import runpy

import numpy as np

HERE = Path(__file__).resolve().parent
PLAYER = HERE.parent / "engine-01-a-offline-player"
FIELD_SHA = "0add097311d036e8d9aec86ab71b3751bf322d04b35146beb6d51bae1a41abef"
PINS = {
    PLAYER/"sacrum_input.py": "17b8ee31b68439a25f654280579a99e056d70f711b8f01ceeeaba742adfd2f52",
    HERE.parent/"engine-01-a-c05-witness/donor.py": "bb6d8d741a0194527d4bf2360a8891fd4deb8e2cedb72b62738b33a7d642fff2",
    HERE.parent/"engine-01-a-c05-witness/witness.py": "5919d3f6c8d4e13b12f08f89bbf780e0b15ef0b285a0043d078aa852cbb0ae1d",
    HERE.parent/"engine-01-a-buffer-binding/binding.py": "e616fd382aba9006b6c28f8449faa26b0bfa9fd25dc6019f03cdef016adddc85",
}


def original():
    """Return the unchanged driver's fields and an independent two-sided provenance check."""
    if any(hashlib.sha256(p.read_bytes()).hexdigest() != h for p, h in PINS.items()):
        raise ValueError("version")
    module = runpy.run_path(str(PLAYER/"sacrum_input.py"))
    d, w = module["d"], module["w"]
    raw = module["source_fields"]()
    w.need(w.sha(raw) == FIELD_SHA, "source-fields")
    f = json.loads(raw)
    hip = d.record(d.HIP, module["HIP_NAME"], module["HIP_SHA"])
    art = d.record(d.BILATERAL, module["ART_NAME"], module["ART"])
    top = d.binding.parse(d.blob(d.TOPOLOGY))
    w.need(hip["referenceSequence"] == art["rigReference"] == f["sequence"] == "pronation"
           and art["inputsSha256"]["hip"] == module["HIP_SHA"], "origin")
    zero, = [x for x in art["samples"] if x["closed"] and x["ankleAdvanceDeg"] == 0]
    right, left = (hip["sides"][side] for side in "rl")
    # Two distinct geometry records. In this serialized donor they use the same body basis.
    for side, row, position_sha in (
        ("r", right, "b632ad973beca89142a3a8e30589db5d8567957cc973ec36d719368911ca3cc4"),
        ("l", left, "7cae6c9e1503df0efdd6a527f671608ebc3f849f93b38acc44f0f2d059adc786"),
    ):
        edge, = [j for j in top["joints"] if j["child"] == "femur_" + side]
        mesh = row["meshes"]["pelvis"]
        w.need(edge["parent"] == mesh["body"] == "pelvis" and edge["joint"] == "hip_" + side
               and mesh["positionsSha256"] == position_sha and mesh["restToWorld"] == f["pelvisRest"]
               and zero["pelvisMatrices"][side] == f["pelvisPlaced"], "side-placement")
    # The native CT left femur is not the reflected right buffer selected by the lower exporter.
    native = left["meshes"]["femur"]
    w.need(native["body"] == "femur_l" and native["positionCount"] == 656472
           and native["positionsSha256"] == "e7e015940e20fdbc5f5cae57305fcc67359c6f0673c2c32d3a9d75b0166f6f7f"
           and right["centerM"] == f["socketM"], "native-left")
    # Compare *points in the same parent basis*, using only the named r5 reference.
    rest = d.mat(f["pelvisRest"])
    pr, pl = (np.linalg.solve(rest, np.r_[s["centerM"], 1.]) for s in (right, left))
    from scipy.spatial.transform import Rotation
    n = np.array(f["planeNormal"])
    n /= np.linalg.norm(n)
    align = Rotation.from_quat(np.r_[np.cross(n, [0., 0., 1.]), 1. + n[2]]).as_matrix()
    offset = (d.mat(f["pelvisPlaced"]) @ (pl-pr))[:3]
    native_world = f["r5RightM"] + align @ offset
    reflected = np.array(f["r5RightM"]) * [1., 1., -1.]
    report = dict(sourceFieldsSha256=w.sha(raw), sides=2, oneBody=True,
                  equalPlacements=True, nativeLeftVertices=native["positionCount"],
                  nativeVsReflectedSocketMm=1000*float(np.linalg.norm(native_world-reflected)),
                  nativeMountRegistered=False)
    return raw, w.canonical(zero["pelvisMatrices"]["l"]), report


if __name__ == "__main__":
    try:
        print(json.dumps(original()[2], allow_nan=False))
    except Exception:
        raise SystemExit("Original CT, bilateral, c05 or producer inputs failed validation.") from None
