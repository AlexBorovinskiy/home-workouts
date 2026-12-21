"""Offline VI translation only. Coordinates in shaft metres. No renderer or file output."""
from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "distal"), str(ROOT)]
from contacts import (Bone, EPS, GuardError, SCREEN, SIDES, TIP, TriangleIndex, Zones,
                      clears, dot, require, validate_surface, volume)
from screen import sections
from seek2 import FEMUR, PATELLA, TIBIA, FIBULA, xform

START, END = 27, 45
BAND = slice(START*SIDES, (END+1)*SIDES)
MOVABLE = slice((START+1)*SIDES, END*SIDES)
LABEL = {FEMUR: "femur", PATELLA: "patella", TIBIA: "tibia", FIBULA: "fibula"}
PEERS = ("VL", "VM")


@dataclass(frozen=True)
class Result:
    summary: dict
    pending: np.ndarray | None = None


def length(v):
    return np.linalg.norm(v, axis=-1)


def normals(t):
    return np.cross(t[:, 1]-t[:, 0], t[:, 2]-t[:, 0])


def band_faces(faces):
    require(faces.shape == (3216, 3) and np.issubdtype(faces.dtype, np.integer)
            and faces.min() == 0 and faces.max() == TIP, "wrong VI topology")
    change = (faces >= MOVABLE.start) & (faces < MOVABLE.stop)
    band = faces[change.any(axis=1)]
    require(len(band) == 2*SIDES*(END-START) and
            np.array_equal(np.unique(band), np.arange(BAND.start, BAND.stop)),
            "band or shared boundary changed")
    return band


def transforms(poses, frame):
    require(frame.shape == (4, 4) and poses.shape == (160, 4, 4), "pose dimensions")
    for m in [frame, *(poses[i] for i in LABEL)]:
        require(np.isfinite(m).all() and np.array_equal(m[3], [0, 0, 0, 1]) and
                np.linalg.det(m[:3, :3]) > 0, "invalid right frame")
    return {k: np.linalg.solve(poses[k], frame) for k in LABEL}


def membership(bone, p, faces, selected, summary):
    # The closed, connected support cannot lie wholly in VI if at least
    # one of its vertices is beyond the complete VI bounding box.
    require(np.any(bone.index.bottom+2*EPS < p.min(axis=0)) or
            np.any(bone.index.top-2*EPS > p.max(axis=0)), "possible enclosed support")
    hits = bone.index.hits(p[faces])
    inside = bone.signed(p[selected], parity=True)
    deepest = int(np.arange(len(p))[selected][np.argmax(inside)])
    summary.update(pairs=len(hits), inside=int(np.count_nonzero(inside)),
                   overFilter=int(np.count_nonzero(inside > SCREEN)),
                   deepestRing=deepest//SIDES if inside.any() and deepest < TIP-1 else None,
                   peakMm=float(inside.max()*1000))
    return hits, inside


def peer_barriers(vi, band, peers):
    # An existing contact freezes every supporting ring, not just a
    # vertex. No obligation to reroute a different muscle or its contacts.
    locked = {START, END}
    for peer in peers.values():
        pairs = peer.index.hits(vi[band])
        inside = peer.signed(vi[BAND], parity=True)
        locked.update((np.unique(band[pairs[:, 0]])//SIDES).tolist())
        locked.update((START+np.flatnonzero(inside)//SIDES).tolist())
    return sorted(locked)


def weights_and_bound(vi, touched, locked, report):
    """Piecewise cubic in measured arc length with zero end slopes."""
    rings = vi[BAND].reshape(-1, SIDES, 3)
    centres = (rings[:, 6]+rings[:, 18])/2
    steps = length(np.diff(centres, axis=0))
    require(np.all(steps > EPS), "unresolved centreline")
    arc = np.r_[0., np.cumsum(steps)]
    # Each VI triangle counts once, independent of the other mesh's density.
    area2 = length(normals(vi[touched]))
    middle = float(np.average(arc[touched//SIDES-START].mean(axis=1), weights=area2))
    fences = np.array(locked)-START
    interval = int(np.searchsorted(arc[fences], middle))
    require(0 < interval < len(fences), "blocked contact centre")
    left, right = fences[interval-1:interval+1]
    report.update(fixedLeft=int(START+left), fixedRight=int(START+right))
    require(arc[left+1] < middle < arc[right-1], "insufficient space for both tapers")
    u = np.clip(np.minimum((arc-arc[left])/(middle-arc[left]),
                           (arc[right]-arc)/(arc[right]-middle)), 0., 1.)
    w = u*u*(3-2*u)
    require(np.all(w[fences] == 0), "peer barrier moved")
    # Maximum per-ring translation is the smaller measured half-span
    # or half-depth. Neighbouring shifts may differ by at most half of
    # the original centre spacing. No fixed number of millimetres.
    half = .5*np.minimum(length(rings[:, 0]-rings[:, 12]), length(rings[:, 6]-rings[:, 18]))
    slope = np.abs(np.diff(w))
    bound = min(np.min(half[w > 0]/w[w > 0]), np.min(.5*steps[slope > 0]/slope[slope > 0]))
    require(np.isfinite(bound) and bound > 0, "no finite travel bound")
    report.update(boundMm=float(1000*bound), activeRings=int(np.count_nonzero(w)))
    full = np.zeros(len(vi))
    full[BAND] = np.repeat(w, SIDES)
    return full, bound


def direction(vi, band, w, bone_faces, local, report):
    """Outward area vector of the actual contacting patch, in shaft space.
    Resolve within the constant-signed-volume plane of this translation.
    """
    require(len(bone_faces) >= 2, "no multi-face femur patch")
    areas = normals(xform(np.linalg.inv(local), bone_faces))
    n = areas.sum(axis=0)
    report["contactFaces"] = len(areas)
    # For p_i + w_i*d all terms with two copies of d vanish in the
    # determinant. The change in volume is exactly g dot d before F32.
    parts = normals(vi[band])*w[band].mean(axis=1)[:, None]/2
    g = parts.sum(axis=0)
    eps = np.finfo(float).eps
    if length(g) > len(parts)*eps*length(parts).sum():
        n -= g*(g@n)/(g@g)
    require(length(n) > len(areas)*eps*length(areas).sum(), "ambiguous volume-neutral direction")
    n /= length(n)
    alignment = (areas@n)/length(areas)
    report["minOutwardCosine"] = float(alignment.min())
    require(np.all(alignment > 0), "opposed femur contact normals")
    return n


def projected_travel(q, band, w, axis, bound, bone, report):
    """Bound one common scalar using the entire linearly weighted surface.

    Cull only by the six-point swept box of each VI triangle. At projected
    polygon vertices (including crossing edges), height and weight are
    affine. Never accept this calculation without the separate 3-D tests.
    """
    d = axis/length(axis)
    a = np.cross(d, np.eye(3)[np.argmin(np.abs(d))])
    a /= length(a)
    basis = np.stack([a, np.cross(d, a), d], axis=1)
    origin = q[BAND].mean(axis=0)
    shell = np.column_stack(((q-origin)@basis, w*length(axis)))
    target = q+bound*w[:, None]*axis
    sweep = np.concatenate((q[band], target[band]), axis=1)
    chunks = []
    for i, j in bone.index.pairs(sweep):
        f = np.zeros((len(j), 3, 4))
        f[:, :, :3] = (bone.index.tri[j]-origin)@basis
        chunks.append(np.concatenate((shell[band[i]], f), axis=1).astype("<f8").tobytes())
    require(chunks, "empty projected patch")
    process = subprocess.run(["node", str(Path(__file__).with_name("projection.cjs"))],
                             input=b"".join(chunks), capture_output=True, timeout=60)
    require(process.returncode == 0, "triangle projection failed")
    result = json.loads(process.stdout)
    require(not result["blocked"], "projection hits a fixed ring")
    amount = result["travel"]
    require(np.isfinite(amount) and amount > 0, "no resolved forward travel")
    report["projectedMm"] = 1000*amount
    require(amount <= bound, "projected travel exceeds local bound")
    return min(amount*(1+1/16), bound)


def translate(source, band, matrix, femur, peers, report):
    vi = source.astype(float)
    q = xform(matrix, vi)
    hits, inside = membership(femur, q, band, BAND, report.setdefault("before", {}))
    if not len(hits) and not inside.any():
        return source.copy(), np.zeros_like(vi)
    info = report.setdefault("solve", {})
    touched = band[np.unique(hits[:, 0])]
    require(len(touched) >= 2, "unresolved VI contact patch")
    w, bound = weights_and_bound(vi, touched, peer_barriers(vi, band, peers), info)
    d = direction(vi, band, w, femur.index.tri[np.unique(hits[:, 1])], matrix, info)
    axis = matrix[:3, :3]@d
    moving = w[BAND] > 0
    require(not inside[~moving].any(), "contained fixed or peer-locked ring")
    necessary = np.max(inside[moving]/w[BAND][moving])/length(axis)
    info["depthLowerBoundMm"] = float(1000*necessary)
    require(necessary <= bound, "interior exceeds available travel")
    travel = projected_travel(q, band, w, axis, bound, femur, info)
    shift = travel*w[:, None]*d
    out = source.copy()
    out[w > 0] = vi[w > 0]+shift[w > 0]
    return out, shift


def swept_contacts(a, b, peer):
    """A moving face lies inside the convex hull of its six endpoints.
    Reject any prism/peer pair without a separating axis. Degenerate or
    coplanar ambiguity is a reason to hide, never to allow a crossing.
    """
    changed = np.any(a != b, axis=(1, 2))
    sweep = np.concatenate((a[changed], b[changed]), axis=1)
    if not len(sweep):
        return 0
    i, j, k = np.array(list(combinations(range(6), 3))).T
    lo, hi = np.array(list(combinations(range(6), 2))).T
    count = 0
    for u, v in peer.index.pairs(sweep):
        for start in range(0, len(u), 1024):
            p, q = sweep[u[start:start+1024]], peer.index.tri[v[start:start+1024]]
            p, q = p-p[:, :1], q-p[:, :1]
            hull_axes = np.cross(p[:, j]-p[:, i], p[:, k]-p[:, i])
            edges = np.cross((p[:, hi]-p[:, lo])[:, :, None], (np.roll(q, -1, 1)-q)[:, None])
            axes = np.concatenate((normals(q)[:, None], hull_axes, edges.reshape(len(p), -1, 3)), axis=1)
            x, y = axes@p.swapaxes(1, 2), axes@q.swapaxes(1, 2)
            gap = np.maximum(x.min(axis=2)-y.max(axis=2), y.min(axis=2)-x.max(axis=2))
            count += int(np.count_nonzero(~np.any(gap > EPS*length(axes), axis=1)))
    return count


def peer_check(a, b, peers, faces, band, report):
    # Use corresponding vertices, not only the worst depth of each pair.
    vi = [Bone(p[faces]) for p in (a, b)]
    require(all(v.closed for v in vi), "invalid VI for peer test")
    for name, other in peers.items():
        sets = [set(map(tuple, other.index.hits(p[faces]))) for p in (a, b)]
        touched = [{int(j) for _, j in pairs} for pairs in sets]
        info = report[name] = dict(beforePairs=len(sets[0]), afterPairs=len(sets[1]),
                                   newPairs=len(sets[1]-sets[0]),
                                   newPeerFaces=len(touched[1]-touched[0]),
                                   sweptPairs=swept_contacts(a[band], b[band], other))
        for tag, (old, new) in (
                ("VI_in_peer", [other.signed(p, parity=True) for p in (a, b)]),
                ("peer_in_VI", [target.signed(other.points, parity=True) for target in vi])):
            info[tag] = dict(beforeMm=float(old.max()*1000), afterMm=float(new.max()*1000),
                             increased=int((new > old).sum()))
    for name, r in report.items():
        require(not (r["newPairs"] or r["newPeerFaces"] or r["sweptPairs"]
                     or r["afterPairs"] > r["beforePairs"] or r["VI_in_peer"]["increased"]
                     or r["peer_in_VI"]["increased"]), name+" contact or depth increased")


def ring_areas(p):
    rings = p[:-2].reshape(-1, SIDES, 3)
    r = rings-rings[:, :1]
    area = length(np.cross(r, np.roll(r, -1, axis=1)).sum(axis=1))/2
    perimeter = length(r-np.roll(r, -1, axis=1)).sum(axis=1)
    return area, perimeter


def check_sections(a, b, shift, report):
    """Compare every polygon, not just end-to-end width or total volume."""
    rings = shift[:-2].reshape(-1, SIDES, 3)
    require(np.all(rings == rings[:, :1]), "different motion within a ring")
    residual = length((b-a)-shift)
    require(np.all(residual <= EPS) and np.array_equal((a+shift).astype(np.float32), b),
            "different from the prescribed Float32 translation")
    r = a[BAND].reshape(-1, SIDES, 3)
    centre = (r[:, 6]+r[:, 18])/2
    step = length(np.diff(centre, axis=0))
    offset = shift[BAND][::SIDES]
    spacing = length(np.diff(offset, axis=0))
    require(np.all(step > EPS) and np.all(spacing <= .5*step+EPS), "abrupt centreline step")
    extent = .5*np.minimum(length(r[:, 0]-r[:, 12]), length(r[:, 6]-r[:, 18]))
    require(np.all(length(offset) <= extent+EPS), "local ring travel exceeded")
    area, perimeter = ring_areas(a)
    updated, _ = ring_areas(b)
    # With each point perturbed by at most E, polygon area vector change
    # is bounded by E times perimeter plus n E^2/2 (cross-product formula).
    err = residual[:-2].reshape(-1, SIDES).max(axis=1)
    tolerance = err*perimeter+SIDES*err**2/2+np.finfo(float).eps*perimeter**2*SIDES
    require(np.all(area > EPS**2) and np.all(np.abs(updated-area) <= tolerance),
            "section area changed beyond storage roundoff")
    change = (updated/area-1)*100
    report.update(maxAreaDeltaPct=float(abs(change).max()), ring35AreaDeltaPct=float(change[35]),
                  ring36AreaDeltaPct=float(change[36]), maxStepRatio=float((spacing/step).max()),
                  maxTravelMm=float(1000*length(offset).max()),
                  maxStorageResidualMm=float(1000*residual.max()))


def contour(a, b, shift, faces, band, report):
    check_sections(a, b, shift, report)
    require(validate_surface(b, faces), "invalid VI volume or winding")
    shape = sections(b, SIDES)
    require(not shape["reversed"] and not shape["degenerate"], "VI strip fold")
    old, new = a[band], b[band]
    v, w = old[:, 1:]-old[:, :1], new[:, 1:]-new[:, :1]
    mid = (np.cross(v[:, 0], w[:, 1])+np.cross(w[:, 0], v[:, 1]))/2
    # Positive Bernstein coefficients relative to the initial normal exclude
    # a local flip along the straight edit, including after Float32 rounding.
    require(np.all(dot(normals(old), normals(new)) > 0) and np.all(dot(normals(old), mid) > 0),
            "fold during translation")
    ring = faces//SIDES
    relevant = faces[((ring >= START-1) & (ring <= END+1)).all(axis=1)]
    n = normals(b[relevant])
    n /= length(n)[:, None]
    edges = np.stack((relevant, np.roll(relevant, -1, axis=1)), axis=-1).reshape(-1, 2)
    _, inverse, counts = np.unique(np.sort(edges, axis=1), axis=0,
                                   return_inverse=True, return_counts=True)
    idx = np.flatnonzero(counts[inverse.ravel()] == 2)
    paired = idx[np.argsort(inverse.ravel()[idx])].reshape(-1, 2)//3
    cosine = dot(n[paired[:, 0]], n[paired[:, 1]])
    report["maxDihedralDeg"] = float(np.degrees(np.arccos(cosine.min().clip(-1, 1))))
    require(np.all(cosine > 0), "right-angle or sharper VI crease")
    hits = TriangleIndex(b[faces]).hits(b[faces], (faces, faces))
    report["nonSharedSelfPairs"] = len(hits)//2
    require(not len(hits), "VI nonlocal self-contact")
    before, ideal, actual = [volume(p[faces]) for p in (a, a+shift, b)]
    # Bound integrated flux from rounding a translated vertex by EPS.
    # Edge lengths along the rounding segment are bounded by endpoint maxima.
    edges = [p[band[:, 1:]]-p[band[:, :1]] for p in (a+shift, b)]
    upper = np.maximum(length(edges[0]), length(edges[1]))
    storage = EPS*(upper[:, 0]*upper[:, 1]).sum()/2
    numeric = len(faces)*np.finfo(float).eps*np.ptp(a, axis=0).max()**3
    report["signedVolumeDeltaPct"] = float(100*(actual/before-1))
    require(before > 0 and actual > 0 and abs(ideal-before) <= numeric and
            abs(actual-ideal) <= storage+numeric, "volume drift beyond storage roundoff")


def bones_check(p, zones, bones, local, cap, report):
    for slot in (FEMUR, TIBIA, FIBULA):
        membership(bones[slot], xform(local[slot], p), zones.faces, slice(None),
                   report.setdefault(LABEL[slot], {}))
    # Preserve the a6d4867 contact exception: only the original fan and
    # its own representative face, with an outward rim at the original tip.
    result = bones[PATELLA].audit(xform(local[PATELLA], p), zones, cap, parity=True)
    report["patella"] = dict(nonTargetPairs=sum(result["contacts"]), tipPairs=result["targetPairs"],
                             peakMm=1000*result["peak"], tipErrorMm=1000*result["tipError"],
                             centrePairs=result["centrePairs"], cleared=clears(result))
    for slot in (FEMUR, TIBIA, FIBULA):
        r = report[LABEL[slot]]
        require(not r["pairs"] and not r["inside"], LABEL[slot]+" unresolved")
    require(clears(result), "combined patella contact unresolved")


def propose(layers, faces, bones, poses, frame, cap):
    """VL original, VM and VI pending from a6d4867, from the same pose.
    Only a successful audit yields a read-only VI copy. Nothing is displayed.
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
        local = transforms(poses, frame)
        src = layers["VI"]
        a = src.astype(float)
        require(validate_surface(a, faces), "invalid VI input")
        peers = {k: Bone(layers[k][faces]) for k in PEERS}
        require(all(p.closed for p in peers.values()), "invalid peer surface")
        candidate, shift = translate(src, band, local[FEMUR], bones[FEMUR], peers, info)
        fixed = ~np.any(shift, axis=1)
        require(not np.any(shift[:MOVABLE.start]) and not np.any(shift[MOVABLE.stop:]) and
                src[fixed].tobytes() == candidate[fixed].tobytes(), "boundary or cap changed")
        b = candidate.astype(float)
        contour(a, b, shift, faces, band, info.setdefault("contour", {}))
        bones_check(b, Zones.of(faces), bones, local, cap, info.setdefault("bones", {}))
        peer_check(a, b, peers, faces, band, info.setdefault("peers", {}))
        candidate.setflags(write=False)
        info["disposition"] = "NO_EDIT" if fixed.all() else "PENDING_REVIEW"
        return Result(info, candidate)
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, ArithmeticError,
            OSError, subprocess.SubprocessError, np.linalg.LinAlgError) as exc:
        info["reason"] = str(exc) if isinstance(exc, GuardError) else "invalid VI input or geometry"
        return Result(info)
