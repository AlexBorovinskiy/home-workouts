"""Private, procedural vasti. Never export fitted coordinates or surfaces to source control.

Only seek2 B's unmodified femur and patella are used. A geometric shaft frame
and the anterior silhouette guide a schematic display, not an anatomical fit.
All dimensionless proportions below are declared display choices. No tissue
measurements, predicted tension or fascicle-length signals enter the recipe.
"""
from __future__ import annotations

import numpy as np

from seek2 import FEMUR, PATELLA, Seek2, require, xform


# [fraction of femur height, polar direction from anterior towards right in degrees,
#  transverse half-span / height, radial half-thickness / height, tendon colour weight].
# Proximal to distal. The three lobes end in a separate superficial guide to the
# moving patellar cap. The unlabelled distal ligament is not generated here.
PROFILES = {
    "VL": [
        (.84, 105, .011, .006, .86), (.81, 103, .030, .015, .42),
        (.75, 96, .049, .029, .13), (.68, 87, .065, .040, .02),
        (.59, 82, .075, .047, .00), (.51, 80, .074, .048, .00),
        (.44, 77, .067, .046, .00), (.37, 72, .060, .040, .02),
        (.31, 63, .048, .033, .09), (.26, 54, .032, .022, .25),
    ],
    "VM": [
        (.76, -118, .008, .005, .80), (.73, -116, .017, .011, .38),
        (.68, -110, .024, .015, .14), (.61, -99, .033, .020, .04),
        (.55, -91, .044, .025, .02), (.49, -84, .051, .031, .00),
        (.43, -78, .061, .037, .00), (.37, -71, .066, .042, .00),
        (.31, -62, .058, .042, .00), (.26, -54, .043, .035, .07),
    ],
    "VI": [
        (.77, 21, .009, .004, .65), (.73, 18, .026, .012, .24),
        (.67, 14, .037, .017, .04), (.61, 10, .044, .021, .00),
        (.55, 7, .047, .023, .00), (.49, 5, .047, .024, .00),
        (.43, 4, .045, .023, .00), (.37, 3, .039, .020, .06),
        (.31, 1, .031, .016, .24), (.26, 0, .020, .011, .51),
    ],
}
CAP = {"VM": 0, "VI": 1, "VL": 2}


def unit(a):
    length = np.linalg.norm(a)
    require(np.isfinite(length) and length>1e-10,"unresolved shaft frame")
    return a/length


def band(verts, fraction, width=.018):
    low = verts[:,1].min()
    height = np.ptp(verts[:,1])
    strip = verts[np.abs((verts[:,1]-low)/height-fraction)<=width]
    require(len(strip)>=3,"empty femoral section")
    return strip


def midpoint(points):
    return (points.max(axis=0)+points.min(axis=0))*.5


def shaft_frame(standing, cap):
    """Standing world → shaft axes. The patellar thirds only resolve the transverse direction."""
    p = standing.reshape(-1,3)
    lower = midpoint(band(p,.29,.035))
    upper = midpoint(band(p,.66,.035))
    up = unit(upper-lower)
    anterior = unit(np.cross(up,cap[2]-cap[0]))
    lateral = unit(np.cross(anterior,up))
    rotation = np.column_stack((anterior,up,lateral))
    require(np.all(np.diag(rotation)>.6),"unexpected right orientation")
    local = (p-lower)@rotation
    shift = local[:,1].min()
    origin = lower+shift*up
    frame = np.eye(4)
    frame[:3,:3],frame[:3,3] = rotation,origin
    return frame, (p-origin)@rotation


def raw_body(femur, height, key):
    """Keep the back of each arched ellipse outside a local supporting plane."""
    out=[]
    for y,deg,a,b,tendon in PROFILES[key]:
        strip = band(femur,y)
        center = midpoint(strip)
        center[1] = y*height
        angle = np.deg2rad(deg)
        normal = np.array([np.cos(angle),0,np.sin(angle)])
        transverse = np.array([np.sin(angle),0,-np.cos(angle)])
        span,depth=a*height,b*height
        # A bend across the station gives a broad inner face. With bend <= .5
        # the deepest point is always the radial pole at x=0.
        arch = .48 if key=="VI" else .42
        support = ((strip-center)@normal).max()
        anchor = center+(support+depth+.005*height)*normal
        out.append([anchor.tolist(),(span*transverse).tolist(),(depth*normal).tolist(),arch,tendon])
    return out


def outline(row):
    """Unposed transverse polygon, matching the 24 vertices of a section.js ring."""
    p,w,h,arch,_=row
    angle=np.arange(24)*(2*np.pi/24)
    x=np.cos(angle)
    return (p+np.outer(x,w)+np.outer(np.sin(angle)-arch*x*x,h))[:,[0,2]]


def separate_lateral(lateral,deep,height):
    """Coarse, static VL/VI partition after QA #7884934943.

    Compare corresponding shaft heights, not matching row indices. On overlapping
    convex station outlines, estimate how far VL could slide along its supporting
    tangent to reach a separating plane. Smooth and bound that estimate. Both
    terminal stations, all dimensions and the other volumes stay unchanged.
    This construction does not guarantee separation between sections or in motion.
    """
    levels=np.array([row[0][1] for row in deep[::-1]])
    profiles=[outline(row) for row in deep[::-1]]
    shift=np.zeros(len(lateral))
    for k,row in enumerate(lateral):
        y=row[0][1]
        if not levels[0]<y<levels[-1]:
            continue
        i=np.searchsorted(levels,y)
        t=(y-levels[i-1])/(levels[i]-levels[i-1])
        vi=(1-t)*profiles[i-1]+t*profiles[i]
        vl=outline(row)
        edges=np.concatenate([np.roll(r,-1,axis=0)-r for r in (vi,vl)])
        normals=edges[:,[1,0]]*[1,-1]
        normals/=np.linalg.norm(normals,axis=1)[:,None]
        axes=np.concatenate([normals,-normals])
        intrusion=(vl@axes.T).max(axis=0)-(vi@axes.T).min(axis=0)
        if np.any(intrusion<=0):
            continue
        alignment=axes@unit(np.asarray(row[1])[[0,2]])
        use=alignment>.25
        shift[k]=(intrusion[use]/alignment[use]).min()
    # These are display choices. Avoid a notch at an isolated wide station
    # and avoid displacing the whole lobe behind a narrow shaft.
    shift=np.minimum(np.convolve(shift,[.25,.5,.25],mode="same"),.04*height)
    shift[0]=shift[-1]=0
    return [[(np.asarray(p)-d*unit(np.asarray(w))).tolist(),w,h,arch,tone]
            for d,(p,w,h,arch,tone) in zip(shift,lateral,strict=True)]


def body(femur,height,key):
    stations=raw_body(femur,height,key)
    if key=="VL":
        return separate_lateral(stations,raw_body(femur,height,"VI"),height)
    return stations


def smooth_support(r):
    """Five-bin maximum and Gaussian smoothing with symmetric ends, in NumPy."""
    peak=np.lib.stride_tricks.sliding_window_view(np.pad(r,2,mode="symmetric"),5).max(axis=-1)
    weights=np.exp(-.5*(np.arange(-8,9)/2)**2)
    return np.convolve(np.pad(peak,8,mode="symmetric"),weights/weights.sum(),mode="valid")


def anterior_envelope(femur,height):
    """A conservative sagittal template of the distal femur, in the shaft frame.

    This is used to bend a visual quadriceps extension around the condyles.
    It cannot identify cartilage, tendon laminae or a contact surface.
    """
    center = midpoint(band(femur,.075,.025))
    center[1]=.075*height
    p = femur[femur[:,1]<=.27*height]-center
    # Positive knee angles sweep from the superior axis through anterior to distal.
    a = np.arctan2(p[:,0],p[:,1])
    a = np.where(a<-.5,a+2*np.pi,a)
    bins = np.linspace(-.25,4.0,341)
    r = np.zeros_like(bins)
    valid = (a>=bins[0]) & (a<=bins[-1])
    idx = np.rint((a[valid]-bins[0])/(bins[1]-bins[0])).astype(int)
    np.maximum.at(r,idx,np.linalg.norm(p[valid,:2],axis=1))
    seen = r>0
    require(seen.sum()>len(bins)//2,"unresolved distal envelope")
    r = np.interp(bins,bins[seen],r[seen])
    # Fill angular gaps before a short smoothing pass. Preserve the observed maxima.
    smooth = smooth_support(r)
    return dict(center=center.tolist(),start=float(bins[0]),step=float(bins[1]-bins[0]),
                radii=np.maximum(smooth,r).tolist())


def fit(source):
    """Make a private display recipe from the verified ZIP only."""
    require(isinstance(source,Seek2),"seek2 object required")
    frame,femur = shaft_frame(source.standing(FEMUR),source.cap)
    height = float(np.ptp(femur[:,1]))
    local_to_femur = np.linalg.solve(source.poses[0,FEMUR],frame)
    local_caps = xform(np.linalg.inv(source.poses[0,PATELLA]),source.cap)
    require(np.allclose(xform(source.poses[0,PATELLA],local_caps),source.cap,atol=1e-10,rtol=0),
            "patella local coordinates")
    members = []
    for key in PROFILES:
        members.append(dict(id=key,body=body(femur,height,key),cap=local_caps[CAP[key]].tolist()))
    return dict(frame=local_to_femur.T.ravel().tolist(),height=height,
                envelope=anterior_envelope(femur,height),members=members)
