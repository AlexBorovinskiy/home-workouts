"""Mathematical fixtures only. No private meshes, replay, source emulation or ZIP."""
import numpy as np
from scipy.spatial import ConvexHull

from contacts import Bone
from inputs import HERE, IDS, plan
from fit import body, anterior_envelope


def hull(points):
    faces = ConvexHull(points).simplices.copy()
    a, b, c = points[faces].transpose(1, 0, 2)
    flip = np.einsum("ij,ij->i", np.cross(b-a, c-a), a-points.mean(axis=0)) < 0
    faces[flip] = faces[flip][:, [0, 2, 1]]
    return points[faces]


def sphere(count=482, radius=.019):
    i = np.arange(count)
    z = (2*i+1)/count-1
    phi = i*np.pi*(3-np.sqrt(5.))
    r = np.sqrt(1-z*z)
    return Bone(hull(radius*np.stack([np.sin(phi)*r, np.cos(phi)*r, z], axis=1)), strict=True)


def cylinder_body():
    t, y = np.meshgrid(np.linspace(0, 2*np.pi, 80, endpoint=False), np.linspace(0, .44, 321))
    r = np.maximum(.015, np.sqrt(np.clip(.036**2-(y-.033)**2, 0, None)))
    return np.stack([r*np.cos(t), y, r*np.sin(t)], axis=-1).reshape(-1, 3)


def transform(angle, offset):
    a, b = np.cos(angle), np.sin(angle)
    m = np.eye(4)
    m[:2, :2] = [[a, -b], [b, a]]
    m[:3, 3] = offset
    return m


def fixture(count=482, sweep=(.85, 2.1), spin=(.75, -.05)):
    ball = sphere(count)
    centres = ball.index.tri.mean(axis=1)
    landmarks = {}
    members = []
    cylinder = cylinder_body()
    for k, a in zip(IDS, [.6, -.6, 0], strict=True):
        axis = np.array([0, np.cos(a), np.sin(a)])
        face = int(np.argmax(centres@axis))
        landmarks[k] = face
        members.append(dict(id=k, body=body(cylinder, .44, k), cap=centres[face].tolist()))
    recipe = dict(frame=np.eye(4).ravel().tolist(), height=.44,
                  envelope=anterior_envelope(cylinder, .44), members=members)
    identity = np.eye(4).ravel().tolist()
    rows = []
    for j in range(286):
        t = 2*j/285
        v = j/285
        angle = sweep[0]+v*(sweep[1]-sweep[0])
        tilt = spin[0]+v*(spin[1]-spin[0])
        # Independently spinning obstacle with a centre on a circular arc.
        target = np.array(recipe["envelope"]["center"])+.052*np.array([np.sin(angle), np.cos(angle), 0])
        base = transform(v*.55, [v*.04, -.15*v, 0])
        rot = transform(tilt-angle, [0, 0, 0])
        rot[:3, 3] = target-rot[:3, :3]@np.array(members[2]["cap"])
        mats = [identity for _ in range(160)]
        mats[19] = base.T.ravel().tolist()
        mats[20] = (base@rot).T.ravel().tolist()
        rows.append(dict(t=t, phase="descent", pelvisDropMm=100*v, kneeFlexDeg=60*v, matrices=mats))
    rows[285]["holdUntil"] = 2.5
    rows.extend(dict(r, t=4.5-r["t"], phase="ascent") for r in rows[-2::-1])
    three = (HERE.parent.parent/"phone"/"three-offline.js").read_text(encoding="utf-8")
    return recipe, rows, plan(rows), three, ball, landmarks


def full_cycle():
    """Only for this reproducible stress test. Not a mode of the private CLI."""
    from offline import audit
    from seek2 import PATELLA, FEMUR, TIBIA, FIBULA
    recipe, frames, rows, three, ball, ids = fixture(7494)
    # Faraway negative controls exercise exclusion. A separate unit test puts
    # a tiny obstacle directly in a changed ring to check the positive case.
    def block(x):
        return Bone(hull(np.array([[x+a*.003, b*.005, c*.004] for a in (-1, 1)
                                  for b in (-1, 1) for c in (-1, 1)])), strict=True)
    bones = {PATELLA: ball, FEMUR: block(-.3), TIBIA: block(-.45), FIBULA: block(-.65)}
    result = audit(recipe, frames, rows, three, bones, ids, full=True)
    result["scope"] = "Synthetic only: spinning sphere, cylinder, three distant boxes. No R1 data."
    if any(result["blockers"].values()):
        raise AssertionError("unresolved synthetic case")
    for k in IDS[1:]:
        before = result["original"][k]["patella"]["counts"]
        after = result["proposed"][k]["patella"]["counts"]
        if not (before["preOverFilterKeys"] and after["observed"] == len(rows) and
                after["targetFanPairs"] == 24*len(rows) and not after["anyInside"]):
            raise AssertionError("missing synthetic control or contact")
    return result


if __name__ == "__main__":
    import json
    print(json.dumps(full_cycle(), sort_keys=True, allow_nan=False))
