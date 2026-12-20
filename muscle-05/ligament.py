"""Private right-side search masks and one rejected-route control, Anatomy #7883154190.

No production attachment, straight tube, contact certificate or tissue estimate.
The control samples one material failure rather than repeating the variant sweep.
"""
from __future__ import annotations

import numpy as np

from seek2 import TIBIA, PATELLA, sha, require, xform


CANDIDATES = {
    TIBIA: (2163, 113927, "52956dbfb218054d9535c02210f7c4fa744f62a75c76dc581e91721132e0ce5d"),
    PATELLA: (2502, 1686, "3ad76c5da95d3458abc5bdc15de8109e28b4906d3d8972f36cc7d89b474b8f7e"),
}


def candidates(slot, faces):
    """Use original indices in reference-pose metres, with outward face normals."""
    require(slot in CANDIDATES, "unexpected ligament support")
    mesh = np.asarray(faces, dtype=float)
    c = mesh.mean(axis=1)
    n = np.cross(mesh[:, 1]-mesh[:, 0],mesh[:, 2]-mesh[:, 0])
    area2 = np.linalg.norm(n, axis=1)
    n /= np.where(area2>0,area2,1)[:,None]
    lo, hi = mesh.min(axis=(0,1)), mesh.max(axis=(0,1))
    if slot == TIBIA:
        below = hi[1]-c[:, 1]
        keep = ((below>=.034) & (below<=.062) & (hi[0]-c[:, 0]<=.006) & (n[:, 0]>=.25))
    else:
        y = (c[:, 1]-lo[1])/(hi[1]-lo[1])
        keep = (y<=.35) & ((n[:, 0]>=.25) | (n[:, 1]<=-.5)) & (n[:, 0]>=-.25)
    ids = np.flatnonzero(keep & (area2>0))
    count, face, expected = CANDIDATES[slot]
    require(len(ids)==count and sha(ids.astype("<u4").tobytes())==expected,
            "ligament search region identity")
    mean = np.average(c[ids],axis=0,weights=area2[ids])
    chosen = ids[np.argmin(np.linalg.norm(c[ids]-mean,axis=1))]
    require(chosen==face,"ligament candidate representative")
    return c[face], n[face]


def intersections_m(a, b, triangles, trim=.0001):
    """Distances *along* the open chord from a. Exclude terminal contacts.

    This two-sided Möller–Trumbore negative control is not a safety predicate.
    Coplanar/tangent intervals and finite-width overlap need separate review.
    """
    a, b = np.asarray(a,dtype=float), np.asarray(b,dtype=float)
    require(a.shape==b.shape==(3,) and np.isfinite([a,b]).all() and trim>=0,"chord controls")
    length = float(np.linalg.norm(b-a))
    require(length>2*trim,"short control chord")
    d = (b-a)/length
    t = np.asarray(triangles,dtype=float)
    require(t.ndim==3 and t.shape[1:]==(3,3) and np.isfinite(t).all(),"control triangles")
    overlap = ((t.max(axis=1)>=np.minimum(a,b)) & (t.min(axis=1)<=np.maximum(a,b))).all(axis=1)
    faces = t[overlap]
    u, v = faces[:,1]-faces[:,0], faces[:,2]-faces[:,0]
    h = np.cross(d,v)
    dot = lambda x,y: (x*y).sum(axis=1)
    den = dot(h,u)
    use = np.abs(den)>np.finfo(float).eps * np.linalg.norm(u,axis=1)*np.linalg.norm(v,axis=1)
    inv = np.divide(1.,den,where=use,out=np.zeros_like(den))
    r = a-faces[:,0]
    q = np.cross(r,u)
    alpha, beta, along = dot(h,r)*inv, dot(q,d)*inv, dot(q,v)*inv
    hits = use & (alpha>=0) & (beta>=0) & (alpha+beta<=1) & (along>trim) & (along<length-trim)
    return np.sort(along[hits])


def rejected_chord(source):
    """Require the known key-239 material crossing to be observable from the exact input."""
    i = 239
    a, _ = candidates(TIBIA,source.standing(TIBIA))
    b, _ = candidates(PATELLA,source.standing(PATELLA))
    tibial_local = xform(np.linalg.inv(source.poses[0,TIBIA]),a)
    patellar_local = xform(np.linalg.inv(source.poses[0,PATELLA]),b)
    relative = np.linalg.solve(source.poses[i,TIBIA],source.poses[i,PATELLA])
    hits = intersections_m(tibial_local,xform(relative,patellar_local),source.local(TIBIA))
    require(hits.size and hits[-1]>.010,"missed known straight-route failure")
    return {"key":i,"alongChordFromTibiaMm":round(float(1000*hits[-1]),1),
            "classification":"REJECT straight centroid chord","attachment":"UNKNOWN"}
