"""One reversible, offline-only VI wall correction on the a6d4867 output.

Arrays are the actual emitted right-side Float32 surfaces, in shaft metres.
Only a private caller can inspect the pending array. Nothing drives a viewer.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "distal"), str(ROOT)]
from contacts import (Bone, EPS, GuardError, SCREEN, SIDES, TIP, TriangleIndex,
                      dot, require, validate_surface, volume)
from screen import sections
from seek2 import FEMUR, PATELLA, TIBIA, FIBULA, xform

# Ring 27 ends the authored VI body. Ring 45 is the last stationary ring of
# a6d4867. Only their open interval can move. Faces up to 44->45 are queried.
START, FOCUS, END = 27, 35, 45
BAND = slice(START*SIDES, (END+1)*SIDES)
MOVABLE = slice((START+1)*SIDES, END*SIDES)
LIMIT = .5
LABEL = {FEMUR: "femur", PATELLA: "patella", TIBIA: "tibia", FIBULA: "fibula"}
PEERS = ("VL", "VM")


@dataclass(frozen=True)
class Result:
    summary: dict
    pending: np.ndarray | None = None


def band_faces(faces):
    require(faces.shape == (3216, 3) and np.issubdtype(faces.dtype, np.integer)
            and faces.min() == 0 and faces.max() == TIP, "wrong VI topology")
    change = (faces >= MOVABLE.start) & (faces < MOVABLE.stop)
    band = faces[change.any(axis=1)]
    require(len(band) == 2*SIDES*(END-START) and
            np.array_equal(np.unique(band), np.arange(BAND.start, BAND.stop)),
            "band or shared boundary changed")
    return band


def offsets(vi):
    """One parameter. Interpolate a contraction, never a fitted attachment.

    Opposite vertices 6/18 are the unarched +depth and -depth poles.
    0/12 cancel the common arch term and recover the span vector. Preserve
    the arch and angle ordering without assuming orthogonal input axes.
    """
    rings = vi[MOVABLE].astype(float).reshape(-1, SIDES, 3)
    front, back = rings[:, 6], rings[:, 18]
    width = (rings[:, 0]-rings[:, 12])/2
    # Keep the focus two thirds of a half-depth toward the superficial
    # pole. A focus too close to the pole can produce outward facet speeds
    # on arched sections even when every section loses area.
    target = (5*front+back)/6
    cos = np.cos(np.arange(SIDES)*(2*np.pi/SIDES))
    # At fraction f the depth scale is 1-f, span scale 1-f/2.
    delta = target[:, None]-rings+.5*width[:, None]*cos[None, :, None]
    i = np.arange(START+1, END)
    # A short plateau covers 35 and the adjacent two rings on each side.
    s = np.minimum((i-START)/(FOCUS-2-START), (END-i)/(END-FOCUS-2)).clip(0, 1)
    return (delta*(s*s*(3-2*s))[:, None, None]).reshape(-1, 3)


def trial(vi, direction, amount):
    require(np.isfinite(amount) and 0 <= amount <= LIMIT, "VI contraction outside bound")
    out = vi.copy()
    if amount:
        out[MOVABLE] = vi[MOVABLE].astype(float)+amount*direction
    return out


def support_transforms(poses, frame):
    """frame is shaft-to-world, poses are bone-to-world, both column-vector maps."""
    require(frame.shape == (4, 4) and poses.shape == (160, 4, 4), "pose dimensions")
    for m in [frame, *(poses[i] for i in LABEL)]:
        require(np.isfinite(m).all() and np.array_equal(m[3], [0, 0, 0, 1]) and
                np.linalg.det(m[:3, :3]) > 0, "invalid right frame")
    return {k: np.linalg.solve(poses[k], frame) for k in LABEL}


def contact(p, band, bone, matrix):
    """Actual emitted Float32 triangles in the bone frame. Never use an
    unsigned closest point as a membership or attachment observation.
    """
    q = xform(matrix, p.astype(float))
    require(bone.closed, "support not closed and oriented")
    # A wholly enclosed small solid can give zero surface pairs. Exclude
    # this reverse-containment case only by a point outside the VI box.
    require(np.any(bone.index.bottom+2*EPS < q.min(axis=0)) or
            np.any(bone.index.top-2*EPS > q.max(axis=0)), "possible enclosed support")
    hits = bone.index.hits(q[band])
    depth = bone.signed(q[BAND], parity=True)
    return dict(pairs=len(hits), inside=int(np.count_nonzero(depth)),
                overFilter=int(np.count_nonzero(depth > SCREEN)),
                deepestRing=START+int(np.argmax(depth))//SIDES if depth.any() else None,
                peakMm=float(depth.max()*1000))


def clear(report):
    return report["inside"] == 0 and report["pairs"] == 0


def choose(before, band, femur, transform, audit):
    """Keep a verified upper trial. No monotonicity assumption grants clearance."""
    def measure(vertices):
        return contact(vertices, band, femur, transform)

    audit["before"] = measure(before)
    if clear(audit["before"]):
        audit.update(amount=0., after=audit["before"])
        return before.copy()
    direction = offsets(before)
    lo, hi = 0., LIMIT
    top = trial(before, direction, hi)
    audit["atLimit"] = measure(top)
    require(clear(audit["atLimit"]), "femur contact remains at local bound")
    # Coarse dimensionless bracket, not a millimetre fitting target. Each
    # retained upper endpoint was tested on the rounded triangles themselves.
    for _ in range(5):
        mid = (lo+hi)/2
        if clear(measure(trial(before, direction, mid))):
            hi = mid
        else:
            lo = mid
    # Modest relative reserve within the same cap. Recheck actual output.
    amount = min(LIMIT, hi*1.0625)
    out = trial(before, direction, amount)
    audit.update(amount=amount, after=measure(out))
    require(clear(audit["after"]), "unresolved final femur contact")
    return out


def normals(t):
    return np.cross(t[:, 1]-t[:, 0], t[:, 2]-t[:, 0])


def inward(before, after):
    """Sufficient inward-motion check for the linear edit, not for playback.

    The normal of an interpolated triangle is quadratic. Its three Bernstein
    coefficients must face the original normal. Dotting each coefficient with
    each corner velocity bounds the normal speed on the entire triangle.
    Reject even a local outward sweep, including one caused by F32 rounding.
    """
    a, b = before[:, 1:]-before[:, :1], after[:, 1:]-after[:, :1]
    middle = (np.cross(a[:, 0], b[:, 1])+np.cross(b[:, 0], a[:, 1]))/2
    n = np.stack((normals(before), middle, normals(after)), axis=1)
    v = after-before
    require(np.all(dot(n, n[:, :1]) > 0), "inverted or collapsed face during edit")
    speed = n @ v.swapaxes(1, 2)
    require(np.isfinite(speed).all() and np.all(speed <= 0), "outward sweep on VI")


def contour(before, after, faces, band, audit):
    require(before[:MOVABLE.start].tobytes() == after[:MOVABLE.start].tobytes() and
            before[MOVABLE.stop:].tobytes() == after[MOVABLE.stop:].tobytes(),
            "fixed rings, distal correction or end caps changed")
    a, b = before.astype(float), after.astype(float)
    inward(a[band], b[band])
    require(validate_surface(b, faces), "invalid VI volume or winding")
    shape = sections(np.vstack((b[BAND], b[-2:])), SIDES)
    require(not shape["reversed"] and not shape["degenerate"], "VI strip fold")
    # Check section dimensions *after* Float32 storage, including edges of
    # the window. A global positive volume cannot detect a local pinch.
    def spans(p):
        r = p[BAND].reshape(-1, SIDES, 3)
        return np.linalg.norm(r[:, [0, 6]]-r[:, [12, 18]], axis=-1)
    old, new = spans(a), spans(b)
    require(np.all(old > EPS) and np.all(new+EPS >= old*[1-LIMIT/2, 1-LIMIT])
            and np.all(new <= old+EPS), "VI thickness or span outside bound")
    # Inspect abrupt creases at both fixed seams as well as the interior.
    ring = faces//SIDES
    relevant = faces[((ring >= START-1) & (ring <= END+1)).all(axis=1)]
    n = normals(b[relevant])
    n /= np.linalg.norm(n, axis=1)[:, None]
    edges = np.stack((relevant, np.roll(relevant, -1, axis=1)), axis=-1).reshape(-1, 2)
    _, inverse, counts = np.unique(np.sort(edges, axis=1), axis=0,
                                   return_inverse=True, return_counts=True)
    idx = np.flatnonzero(counts[inverse.ravel()] == 2)
    paired = idx[np.argsort(inverse.ravel()[idx])].reshape(-1, 2)//3
    cosine = dot(n[paired[:, 0]], n[paired[:, 1]])
    audit["maxDihedralDeg"] = float(np.degrees(np.arccos(cosine.min().clip(-1, 1))))
    require(np.all(cosine > 0), "right-angle or sharper VI crease")
    hits = TriangleIndex(b[faces]).hits(b[band], (band, faces))
    audit["remoteSelfPairs"] = len(hits)
    require(not len(hits), "VI nonlocal self-contact")
    v0, v1 = volume(a[faces]), volume(b[faces])
    require(0 < v1 <= v0, "VI expanded or collapsed")
    audit.update(minSpanRatio=float((new/old)[:, 0].min()),
                 minThicknessRatio=float((new/old)[:, 1].min()),
                 volumeLossPct=float(100*(1-v1/v0)),
                 maxEditMm=float(1000*np.linalg.norm(b-a, axis=1).max()))


def peers(old, new, neighbours, faces, band, summary):
    """Check the edited band against both complete peers. The reverse
    direction probes all peer vertices against the whole closed VI.
    """
    vi = [Bone(p[faces]) for p in (old, new)]
    require(all(v.closed for v in vi), "invalid VI for peer test")
    for name in PEERS:
        peer = neighbours[name].astype(float)
        other = Bone(peer[faces])
        require(other.closed, "invalid peer surface")
        sets = [set(map(tuple, other.index.hits(p[band]))) for p in (old, new)]
        # An existing intersection can recede across a VI triangle edge
        # *on the same peer face*. Retain the changed pair count. The
        # no-outward-sweep test above is mandatory even if counts fall.
        touched = [{int(j) for i, j in pairs} for pairs in sets]
        info = summary[name] = dict(beforePairs=len(sets[0]), afterPairs=len(sets[1]),
                                    newPairs=len(sets[1]-sets[0]),
                                    newPeerFaces=len(touched[1]-touched[0]))
        for direction, (a, b) in (
                ("VI_in_peer", [other.signed(p[BAND], parity=True) for p in (old, new)]),
                ("peer_in_VI", [target.signed(peer, parity=True) for target in vi])):
            info[direction] = dict(beforeMm=float(a.max()*1000), afterMm=float(b.max()*1000),
                                   increased=int((b > a).sum()))
        require(not (info["newPeerFaces"] or info["afterPairs"] > info["beforePairs"]
                     or info["VI_in_peer"]["increased"] or info["peer_in_VI"]["increased"]),
                name+" overlap increased")


def propose(layers, faces, bones, poses, frame):
    """Input contract: VL original, VM and VI *pending* from the same verified
    a6d4867 pose, all in shaft coordinates. Never fall back to R1 or overwrite
    the inputs. A missing output hides this experimental VI only.
    """
    info = dict(structure="VI", visible=False, disposition="HIDDEN", reason=None)
    try:
        require(set(layers) == {"VL", "VM", "VI"} and
                all(isinstance(p, np.ndarray) and p.shape == (TIP+1, 3) and p.dtype == np.float32
                    and np.isfinite(p).all() for p in layers.values()), "missing a6d4867 loft")
        require(set(bones) == set(LABEL) and
                all(isinstance(b, Bone) and b.closed for b in bones.values()),
                "missing or open support")
        band = band_faces(faces)
        transforms = support_transforms(poses, frame)
        before = layers["VI"]
        after = choose(before, band, bones[FEMUR], transforms[FEMUR], info)
        contour(before, after, faces, band, info.setdefault("contour", {}))
        for k in (PATELLA, TIBIA, FIBULA):
            probe = contact(after, band, bones[k], transforms[k])
            info.setdefault("otherBones", {})[LABEL[k]] = probe
            require(clear(probe), LABEL[k]+" contact within VI band")
        peers(before.astype(float), after.astype(float), layers, faces, band,
              info.setdefault("peers", {}))
        after.setflags(write=False)
        info["disposition"] = "PENDING_REVIEW" if info["amount"] else "NO_EDIT"
        return Result(info, after)
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, ArithmeticError,
            np.linalg.LinAlgError) as exc:
        info["reason"] = str(exc) if isinstance(exc, GuardError) else "invalid VI input or geometry"
        return Result(info)
