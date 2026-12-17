"""SHOULDER-01. Private review of two separate right bone surfaces.

Use the original authorized B-s3soft + LP2 A/B ZIP on each reviewer's computer.
Python 3.10+, NumPy and Pillow 10.1+ with FreeType. No viewer or web server.
From the repo root, set ZIP to the existing private input, OUT to a new private
directory outside Git, and TOOL to shoulder/review_pack.py.

  python3 -I -B "$TOOL" "$ZIP" export "$OUT"
  python3 -I -B "$TOOL" "$ZIP" pick "$OUT/S132-face.png" X Y
  python3 -I -B "$TOOL" "$ZIP" resolve S132 FACE W0 W1 W2
  python3 -I -B "$TOOL" "$ZIP" check "$OUT/draft-1.json"
  python3 -I -B shoulder/test_review_pack.py

Each reviewer works separately. Start with a clean export. Inspect the unchanged
PNGs at native coordinates. X,Y are integer column,row in the FULL PNG, from
zero at upper left. The plot is x=60..859 and y=100..899. A 10 mm bar spans
100 pixels. Pick uses the closest visible triangle at the pixel centre.
Background, margins and tied depths are refused. No hidden-surface selection.

Copy the entire unlabelled pick JSON object into one array under labels in
your own draft-1.json or draft-2.json. Use commas between objects. Scapula S132
accepts rim and bed, humerus H72 accepts head. Either accepts exclusion and
UNKNOWN. An omission stays unmarked. Keep all weight digits. Resolve takes
the original zero-based face and three weights in original corner order,
without needing a PNG or pose. Check validates one draft. Add --local-m to
check only for private local coordinate output in the supplied point order.
Keep the ZIP, images, manifest, JSON and terminal output local and private.

Convention for a single bone, in its own local metres. N points to the observer,
R = unit(+Y cross N), U = N cross R. Image right, up, observer are (R,U,N) for
face, (N,U,-R) for profile and (R,-N,U) for cross. These fixed engineering views
do not define an anatomical normal. The two crops have the same scale and
independent origins. Do not overlay them or subtract points across bones.
A point check cannot certify authorship, independent review, anatomy or
registration. No contact, fitting, motion or clinical inference is performed.

Context in issue 3: 7785890300, 7784196588, 7783950753. No prior candidates
are drawn or included in the templates.
"""
import argparse
import base64
from copy import deepcopy
from hashlib import sha256
import io
import json
import os
from pathlib import Path
from zipfile import BadZipFile, ZipFile

import numpy as np
from PIL import Image, ImageDraw, ImageFont


ARCHIVE = "5af02516d1e3a4566272c5bb545b92b227893de697d6c4c78bb4b1b2f9495f56"
REPLAY = "bd0ed3a9191d32a681f2f06d1601d30298e33baa5cd34bdc0d8ae79f27dd25d0"
SOURCE = "049a2611b435b381e3facdc54cf79068f8ba36cd"
SHARDS = {
    1: "07f5707270382f30ac787d85ccaaeba4065ef750f1efb35d573b7f2db84af821",
    7: "a8c25e6d9181cb7fe11efdcd8f7b0bcb3bf51358dcee36b878a19c05adaecbb9",
}
BONES = {
    "S132": dict(slot=132, group="shoulder", shard=7,
                 id='["CTShoulder","right","RA_scapula",null,null,"mesh"]',
                 vertices=398004, faces=132668, indexBits=None,
                 positionsSha256="61a209a812e3b5955c5d67b0d9fe889686dd483488bb47275e9b856002729a31",
                 indicesSha256=None),
    "H72": dict(slot=72, group="arm", shard=1,
                id='["AAH","right","RA1H",null,"humerus.vtp","mesh"]',
                vertices=309, faces=588, indexBits=16,
                positionsSha256="d7d82f278b450eaaf4714db85c1a8eb8bb9899a79a2126788981caa57b08501b",
                indicesSha256="6c74a5db764f6d82f0536be559c46029bb7442a638637c26a95bdac6e9305b77"),
}
PIN = dict(zipSha256=ARCHIVE, replaySha256=REPLAY, sourceCommit=SOURCE,
           build="56f095c74a9af70a5d6ab3796c7ba8d635734cc8",
           adapter="db4d44f232530da61d390a6ef22261e0165674df",
           reference="c7bc73d76b3b766d51ddb4579bad5b9bc4401a3d",
           side="right", mirrorZ=False, bones=BONES, indexBase=0,
           units="m", frame="per-mesh local", weights="original corners 0,1,2")
CATEGORIES = ("rim", "bed", "head", "exclusion", "UNKNOWN")


def require(test, reason):
    if not test:
        raise ValueError(reason)


def digest(data):
    return sha256(data).hexdigest()


def verify_slots(meshes):
    require(len(meshes) == len({item["id"] for item in meshes}) == 160, "mesh table")
    for spec in BONES.values():
        m = meshes[spec["slot"]]
        require(m["id"] == m["geometry"] == spec["id"] and m["group"] == spec["group"]
                and m["mirrorZ"] is False, "wrong slot, identity or reflection")


def decode(source, spec):
    # Adapted from shoulder/surfaces.py at PIN.reference. Never reflect, weld or sort.
    raw = base64.b64decode(source["positionsF32LE"], validate=True)
    require(source["id"] == spec["id"] and source["positionCount"] == spec["vertices"]
            and digest(raw) == source["positionsSha256"] == spec["positionsSha256"],
            "wrong surface positions")
    v = np.frombuffer(raw, "<f4").reshape(spec["vertices"], 3).astype(np.float64)
    require(np.isfinite(v).all(), "non-finite positions")
    if spec["indexBits"] is None:
        require(not {"indicesLE", "indexBits", "indexCount"}.intersection(source), "unexpected indices")
        faces = np.arange(len(v), dtype=np.int32).reshape(-1, 3)
    else:
        raw = base64.b64decode(source["indicesLE"], validate=True)
        require(source["indexBits"] == spec["indexBits"] == 16
                and source["indexCount"] == 3 * spec["faces"]
                and digest(raw) == spec["indicesSha256"], "wrong index buffer")
        faces = np.frombuffer(raw, "<u2").reshape(-1, 3).astype(np.int32)
    require(len(faces) == spec["faces"] and faces.max() < len(v), "triangle table")
    return v, faces


def load_archive(path):
    # Hash and read the same bytes. No extraction or execution of archive JS.
    with path.open("rb") as f:
        data = f.read(49890803 + 1)
    require(len(data) == 49890803 and digest(data) == ARCHIVE, "wrong A/B ZIP SHA-256 or size")
    result = {}
    with ZipFile(io.BytesIO(data)) as z:
        raw = z.read("replay-data.js")
        require(digest(raw) == REPLAY, "wrong replay SHA-256")
        replay = json.loads(raw.removeprefix(b"window.CT_REPLAY = ").removesuffix(b";\n"))
        require(replay["sourceCommit"] == SOURCE and replay["modelRevision"] == 5
                and replay["schema"] == "claude-v5d-ct-replay-v1", "wrong replay identity")
        verify_slots(replay["meshes"])
        del replay, raw
        for name, spec in BONES.items():
            part = spec["shard"]
            raw = z.read(f"ct-geometry-{part:02d}.js")
            require(digest(raw) == SHARDS[part], "wrong shard SHA-256")
            args = raw.removeprefix(b"window.CT_REPLAY.geometry.push(").removesuffix(b");\n")
            rows = [s for s in json.loads(b"[" + args + b"]") if s["id"] == spec["id"]]
            require(len(rows) == 1, "missing or ambiguous surface")
            result[name] = decode(rows[0], spec)
    return result


# Pixel centres are at (x + 0.5, y + 0.5) in the original PNG, top left origin.
SIZE, LEFT, TOP, WIDTH, HEIGHT = 800, 60, 100, 920, 960
FIELD_M = 0.080
PIXELS_PER_M = SIZE / FIELD_M
TIE_M = 1.e-12
VIEWS = ("face", "profile", "cross")
DIRECTIONS = {"S132": (1, 0, 1), "H72": (-1, 2, -1)}


def axes(bone, view):
    """Rows are right, up and object-to-camera in the individual local frame."""
    normal = np.array(DIRECTIONS[bone], dtype=float)
    normal /= np.linalg.norm(normal)
    right = np.cross([0., 1., 0.], normal)
    right /= np.linalg.norm(right)
    up = np.cross(normal, right)
    return np.stack({"face": (right, up, normal),
                     "profile": (normal, up, -right),
                     "cross": (right, -normal, up)}[view])


def framing(v, bone):
    # Box-derived crop only. No labelled faces or fitted anatomical points.
    if bone == "S132":
        return v.min(0) + np.ptp(v, axis=0) * [2/3, 3/4, 3/4]
    top = v[:, 1].max()
    band = v[v[:, 1] >= top - .050]
    anchor = (band.min(0) + band.max(0)) / 2
    anchor[1] = top - .025
    return anchor


def project(v, origin, basis):
    out = (v - origin) @ basis.T
    out[:, 0] = LEFT + SIZE / 2 + PIXELS_PER_M * out[:, 0]
    out[:, 1] = TOP + SIZE / 2 - PIXELS_PER_M * out[:, 1]
    return out


def pixel_hits(tri, pixel=None):
    """Batch triangle boxes without changing source order. Return original ID and weights."""
    lo = np.ceil(tri[:, :, :2].min(1) - .5).astype(np.int64)
    hi = np.floor(tri[:, :, :2].max(1) - .5).astype(np.int64)
    if pixel is None:
        lo = np.maximum(lo, (LEFT, TOP))
        hi = np.minimum(hi, (LEFT + SIZE - 1, TOP + SIZE - 1))
    else:
        x, y = pixel
        require(LEFT <= x < LEFT + SIZE and TOP <= y < TOP + SIZE, "outside image panel")
        lo, hi = np.maximum(lo, pixel), np.minimum(hi, pixel)
    span = np.maximum(0, hi - lo + 1)
    count = span[:, 0] * span[:, 1]
    ends = count.cumsum()
    begin = ends - count
    batch = 131072
    for start in range(0, int(ends[-1]), batch):
        k = np.arange(start, min(start + batch, ends[-1]))
        ids = np.searchsorted(ends, k, side="right")
        offset = k - begin[ids]
        x = lo[ids, 0] + offset % span[ids, 0]
        y = lo[ids, 1] + offset // span[ids, 0]
        a, b, c = tri[ids].transpose(1, 2, 0)
        ux, uy = b[0] - a[0], b[1] - a[1]
        vx, vy = c[0] - a[0], c[1] - a[1]
        dx, dy = x + .5 - a[0], y + .5 - a[1]
        det = ux*vy - uy*vx
        usable = np.abs(det) > 1.e-12
        det = np.where(usable, det, 1.)
        wb, wc = (dx*vy - dy*vx) / det, (dy*ux - dx*uy) / det
        wa = 1. - wb - wc
        keep = usable & (wa >= 0) & (wb >= 0) & (wc >= 0)
        z = wa*a[2] + wb*b[2] + wc*c[2]
        flat = (y - TOP) * SIZE + x - LEFT
        yield flat[keep], ids[keep], z[keep], np.stack((wa[keep], wb[keep], wc[keep]), 1)


def visible(tri):
    front = np.full(SIZE * SIZE, -np.inf)
    selected = np.full(SIZE * SIZE, -1, dtype=np.int32)
    for ix, ids, depth, _ in pixel_hits(tri):
        np.maximum.at(front, ix, depth)
        wins = depth == front[ix]
        selected[ix[wins]] = ids[wins]
    return selected.reshape(SIZE, SIZE)


def pick(tri, pixel):
    hits = []
    for _, ids, z, bary in pixel_hits(tri, pixel):
        hits.extend(zip(z, ids, bary))
    require(hits, "background or edge-on surface")
    hits.sort(key=lambda t: t[0], reverse=True)
    require(len(hits) == 1 or hits[0][0]-hits[1][0] > TIE_M, "ambiguous depth")
    return int(hits[0][1]), hits[0][2].tolist()


def resolve(mesh, face, weights):
    v, faces = mesh
    require(type(face) is int and 0 <= face < len(faces), "invalid original face ID")
    require(type(weights) is list and len(weights) == 3
            and all(type(w) in (float, int) and 0 <= w <= 1 for w in weights)
            and abs(sum(weights)-1) <= 1.e-12, "invalid barycentric triple")
    return np.array(weights) @ v[faces[face]]


CAMERA = dict(version="local-ortho/1", imageWH=[WIDTH, HEIGHT], panelXY=[LEFT, TOP],
              panelSize=SIZE, fieldMetres=FIELD_M, pixelSample="x+0.5, y+0.5",
              pixelOrigin="top left, zero-based, x right, y down",
              axes="unit rows: image right, image up, object to observer",
              crop="S132 bounding box fractions 2/3 3/4 3/4; H72 top 50 mm box")
PANELS = {f"{bone}-{view}.png": (bone, view) for bone in BONES for view in VIEWS}


def camera_rows(bone, view):
    return axes(bone, view).round(12).tolist()


def shaded(mesh, basis, screen):
    # Double-sided flat shading. One colour per original face, without smoothing.
    v, faces = mesh
    a, b, c = v[faces].transpose(1, 0, 2)
    normals = np.cross(b-a, c-a) @ basis.T
    norm = np.linalg.norm(normals, axis=1, keepdims=True)
    normals /= np.where(norm > 0, norm, 1.)
    normals[normals[:, 2] < 0] *= -1
    key = np.maximum(0., normals @ [-.45, .57, .68])
    fill = np.maximum(0., normals @ [.78, -.36, .50])
    light = .18 + .66*key + .16*fill
    rgb = np.array([7, 15, 24]) + light[:, None] * [252, 231, 204]
    ids = visible(screen[faces])
    frame = np.empty((SIZE, SIZE, 3), np.uint8)
    frame[:] = [14, 28, 39]
    mask = ids >= 0
    frame[mask] = np.clip(rgb[ids[mask]], 0, 255).astype(np.uint8)
    return Image.fromarray(frame)


def render(mesh, bone, view):
    v, _ = mesh
    basis = axes(bone, view)
    screen = project(v, framing(v, bone), basis)
    image = Image.new("RGB", (WIDTH, HEIGHT), "#0a1620")
    image.paste(shaded(mesh, basis, screen), (LEFT, TOP))
    d = ImageDraw.Draw(image)
    accent, ink, muted = "#71e3d0", "#f2f5f6", "#afc6d5"

    def text(x, y, s, size=15, color=muted, align="lm"):
        d.text((x, y), s, fill=color, font=ImageFont.load_default(size=size), anchor=align)

    title = "Scapula" if bone == "S132" else "Humerus"
    caption = {"face": "En face", "profile": "Profile", "cross": "Cross view"}[view]
    text(LEFT, 32, f"{title}    /    {caption}", 26, ink)
    text(LEFT+SIZE, 32, f"RIGHT    {bone}    /    LOCAL", 17, accent, "rm")
    for i, (tag, axis) in enumerate(zip(("RIGHT", "UP", "OBSERVER"), basis)):
        components = "  ".join(f"{n if abs(n) > .001 else 0:+.2f}" for n in axis)
        text(LEFT + i*266, 69, f"{tag}   {components}", 14)
    d.rectangle((LEFT-1, TOP-1, LEFT+SIZE, TOP+SIZE), outline="#344c5e")
    # Ticks refer to the whole PNG. No grid, markers or text on the surface.
    for t in range(0, SIZE, 25):
        x, y = LEFT + t, TOP + t
        width = 10 if t % 100 == 0 else 5
        d.line((x, TOP+SIZE, x, TOP+SIZE+width), fill=muted)
        d.line((LEFT-width, y, LEFT-1, y), fill=muted)
        if t % 100 == 0:
            text(x, TOP+SIZE+24, str(x), 13, muted, "mm")
            text(LEFT-15, y, str(y), 13, muted, "rm")
    text(LEFT, HEIGHT-13, "PNG pixels   /   x right, y down", 13)
    text(LEFT+SIZE, HEIGHT-13, "10 mm", 14, accent, "rm")
    end = LEFT+SIZE-62
    start = end-round(.01*PIXELS_PER_M)
    d.line((start, HEIGHT-17, start, HEIGHT-12, end, HEIGHT-12, end, HEIGHT-17),
           fill=accent, width=2)
    buf = io.BytesIO()
    image.save(buf, "PNG")
    return buf.getvalue()


def template(reviewer):
    return dict(schema="shoulder01.right-draft/1", reviewer=reviewer,
                source=deepcopy(PIN), labels={k: [] for k in CATEGORIES})


def pretty(obj):
    return (json.dumps(obj, indent=2, allow_nan=False) + "\n").encode("utf-8")


def export_pack(meshes, folder):
    require(not folder.exists(), "use a new private output directory")
    require(not any((d/".git").is_file() or (d/".git"/"HEAD").is_file()
                    for d in folder.resolve().parents),
            "choose a private location outside Git")
    manifest = dict(schema="shoulder01.right-views/1", source=PIN, camera=CAMERA, images={})
    files = {}
    for name, (bone, view) in PANELS.items():
        data = render(meshes[bone], bone, view)
        files[name] = data
        manifest["images"][name] = dict(bone=bone, view=view, axes=camera_rows(bone, view),
                                       pngSha256=digest(data))
    files["manifest.json"] = pretty(manifest)
    for reviewer in ("1", "2"):
        files[f"draft-{reviewer}.json"] = pretty(template(reviewer))
    folder.mkdir(mode=0o700)
    for name, data in files.items():
        with open(folder/name, "xb", opener=lambda p, flags: os.open(p, flags, 0o600)) as f:
            f.write(data)


def unique(pairs):
    d = dict(pairs)
    require(len(d) == len(pairs), "duplicate JSON field")
    return d


def read_json(path):
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def same(a, b):
    # Booleans and integers must remain distinct even for 0 and 1.
    return json.dumps(a, sort_keys=True, allow_nan=False) == json.dumps(b, sort_keys=True)


def select_pixel(meshes, path, pixel):
    require(path.name in PANELS, "expected an original named panel")
    bone, view = PANELS[path.name]
    pack = read_json(path.with_name("manifest.json"))
    require(pack["schema"] == "shoulder01.right-views/1" and same(pack["source"], PIN)
            and same(pack["camera"], CAMERA), "wrong source, side or camera")
    item = pack["images"][path.name]
    require(item["bone"] == bone and item["view"] == view
            and same(item["axes"], camera_rows(bone, view))
            and item["pngSha256"] == digest(path.read_bytes()), "modified image or view")
    v, faces = meshes[bone]
    tri = project(v, framing(v, bone), axes(bone, view))[faces]
    face, bary = pick(tri, pixel)
    return dict(bone=bone, face=face, barycentric=bary)


def check_draft(meshes, doc, coordinates=False):
    require(doc["reviewer"] in ("1", "2") and doc["schema"] == "shoulder01.right-draft/1"
            and same(doc["source"], PIN), "wrong reviewer, schema or source")
    require(doc.keys() == template("1").keys() and doc["labels"].keys() == set(CATEGORIES),
            "unexpected fields or categories")
    seen, counts, positions = set(), {}, {}
    for label in CATEGORIES:
        items = doc["labels"][label]
        require(type(items) is list, "expected array")
        counts[label], positions[label] = len(items), []
        for item in items:
            require(item.keys() == {"bone", "face", "barycentric"}, "wrong point fields")
            bone, face, weights = item["bone"], item["face"], item["barycentric"]
            require(bone in BONES and (label in ("exclusion", "UNKNOWN")
                    or bone == ("H72" if label == "head" else "S132")), "wrong bone for category")
            p = resolve(meshes[bone], face, weights)
            key = (bone, face, *weights)
            require(key not in seen, "duplicate or conflicting point")
            seen.add(key)
            if coordinates:
                positions[label].append(dict(bone=bone, localMetres=p.tolist()))
    result = dict(reviewer=doc["reviewer"], counts=counts)
    if coordinates:
        result["positionsInDraftOrder"] = positions
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("archive", type=Path, help="original private B-s3soft + LP2 A/B ZIP")
    sub = parser.add_subparsers(dest="action", required=True)
    export = sub.add_parser("export", help="create six static views and two empty drafts")
    export.add_argument("folder", type=Path, help="new directory outside Git")
    query = sub.add_parser("pick", help="return one unlabelled point for a native PNG pixel")
    query.add_argument("image", type=Path)
    query.add_argument("x", type=int, help="column, zero-based")
    query.add_argument("y", type=int, help="row, zero-based")
    point = sub.add_parser("resolve", help="print a point in its original local metres")
    point.add_argument("bone", choices=BONES)
    point.add_argument("face", type=int)
    point.add_argument("weights", nargs=3, type=float, metavar="WEIGHT")
    check = sub.add_parser("check", help="validate a private draft without modifying it")
    check.add_argument("draft", type=Path)
    check.add_argument("--local-m", action="store_true", help="also print private local points")
    args = parser.parse_args()
    try:
        meshes = load_archive(args.archive)
        if args.action == "export":
            export_pack(meshes, args.folder)
            result = dict(views=len(PANELS), emptyDrafts=2, side="right", zipSha256=ARCHIVE)
        elif args.action == "pick":
            result = select_pixel(meshes, args.image, (args.x, args.y))
        elif args.action == "resolve":
            p = resolve(meshes[args.bone], args.face, args.weights)
            result = dict(bone=args.bone, side="right", localMetres=p.tolist())
        else:
            result = check_draft(meshes, read_json(args.draft), args.local_m)
    except (OSError, BadZipFile, KeyError, TypeError, AttributeError, RecursionError):
        parser.exit(2, "Review refused. Check local files, schema and output location.\n")
    except ValueError as exc:
        parser.exit(2, f"Review refused. {exc}\n")
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main()
