"""Compare the built-in synthetic cases. Report measurements without acceptance gates."""
import argparse
import json
from math import ceil, dist, isfinite

from fixture import CASES, PHASES, REGIONS, SPACE, VIEWS, fixture

REGION_SLOTS = {i for i, _ in REGIONS.values()}


class Incompatible(ValueError):
    pass


def validate(source, candidate):
    for clip in (source, candidate):
        if clip.space != SPACE:
            raise Incompatible('coordinate convention')
        if clip.views != VIEWS:
            raise Incompatible('camera, viewport or scale')
        if tuple(i for i, _ in clip.slots) != tuple(range(160)):
            raise Incompatible('slot identity or order')
        if tuple(t for t, _ in clip.frames) != tuple(t for t, _ in PHASES):
            raise Incompatible('frame times or order')
        for _, transforms in clip.frames:
            if len(transforms) != 160 or any(len(m) != 16 or not all(map(isfinite, m)) for m in transforms):
                raise Incompatible('transform coverage')
        for _, group in clip.slots:
            if not group or any(len(body) != 8 or any(len(p) != 3 or not all(map(isfinite, p))
                                for p in body) for body in group):
                raise Incompatible('invalid fixture solid or missing anchor')
    if source.frames != candidate.frames:
        raise Incompatible('different transforms')


def world(m, p):
    return tuple(m[i]*p[0] + m[4+i]*p[1] + m[8+i]*p[2] + m[12+i] for i in range(3))


def project(view, p):
    dx, dz = view.right_xz
    w, h = view.size
    return w/2 + view.scale*(dx*p[0] + dz*p[2]), h/2 - view.scale*p[1]


def raster(view, vertices):
    """Fill projected convex boxes at pixel centres, half-open on right and bottom."""
    points = [project(view, p) for p in vertices]
    w, h = view.size
    if any(not (0 <= x <= w and 0 <= y <= h) for x, y in points):
        raise Incompatible('out of fixed viewport')
    # Product-order corners: flipping one bit follows one of the 12 box edges.
    edges = [(points[i], points[i+bit]) for bit in (1, 2, 4) for i in range(8) if not i & bit]
    ys = [y for _, y in points]
    pixels = set()
    for j in range(ceil(min(ys)-.5), ceil(max(ys)-.5)):
        y = j + .5
        xs = [a + (y-b)*(c-a)/(d-b) for (a, b), (c, d) in edges if min(b,d) <= y < max(b,d)]
        if xs:
            pixels.update((i, j) for i in range(ceil(min(xs)-.5), ceil(max(xs)-.5)))
    return pixels


def render(clip, transforms, view):
    union, parts = set(), {}
    for i, group in clip.slots:
        solids = [tuple(world(transforms[i], p) for p in body) for body in group]
        pixels = set().union(*(raster(view, body) for body in solids))
        union.update(pixels)
        if i in REGION_SLOTS:
            marker = tuple((a+b)/2 for a, b in zip(solids[0][4], solids[0][7]))
            parts[i] = pixels, marker, project(view, marker)
    return union, parts


def local_metrics(source, candidate, radius_px):
    ref, p, uv = source
    alt, q, xy = candidate

    # The source centre fixes both masks. Other slots cannot fill a missing feature.
    def masked(pixels):
        return {(x, y) for x, y in pixels if dist((x+.5, y+.5), uv) <= radius_px}

    left, right = masked(ref), masked(alt)
    if not left:
        raise Incompatible('empty source region')
    return dict(worldMm=dist(p, q), projectedPx=dist(uv, xy), referencePx=len(left),
                lostPx=len(left-right), addedPx=len(right-left), retained=len(left & right)/len(left))


def compare(source, candidate):
    validate(source, candidate)
    for t, transforms in source.frames:
        for view in source.views:
            a, src = render(source, transforms, view)
            b, dst = render(candidate, transforms, view)
            if not a:
                raise Incompatible('empty source silhouette')
            regions = {name: local_metrics(src[slot], dst[slot], radius*view.scale)
                       for name, (slot, radius) in REGIONS.items()}
            yield dict(t=t, view=view.name, iou=len(a & b)/len(a | b), referencePx=len(a),
                       lostPx=len(a-b), addedPx=len(b-a), regions=regions)


def summary(rows):
    out = dict(pairs=len(rows), minIoU=min(r['iou'] for r in rows),
               maxLostPx=max(r['lostPx'] for r in rows), maxAddedPx=max(r['addedPx'] for r in rows))
    for name in REGIONS:
        values = [r['regions'][name] for r in rows]
        projected = {v.name: max(r['regions'][name]['projectedPx'] for r in rows if r['view'] == v.name)
                     for v in VIEWS}
        out[name] = dict(maxWorldMm=max(v['worldMm'] for v in values), maxProjectedPx=projected,
                         minRetained=min(v['retained'] for v in values),
                         maxLostPx=max(v['lostPx'] for v in values), maxAddedPx=max(v['addedPx'] for v in values))
    return out


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case', choices=CASES)
    parser.add_argument('--rows', action='store_true', help='include every frame/view pair')
    args = parser.parse_args()
    try:
        pairs = list(compare(fixture(), fixture(args.case)))
    except Incompatible as error:
        parser.error(f'incomparable: {error}')
    result = dict(synthetic=True, case=args.case, **summary(pairs))
    if args.rows:
        result['rows'] = pairs
    print(json.dumps(result, allow_nan=False, indent=2))
