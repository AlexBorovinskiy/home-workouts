"""Check final SVG paths, exported panel pixels and the proximal-only change."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import numpy as np
from PIL import Image


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_panel(g, rgb):
    x, y = map(int, re.fullmatch(r"translate\((\d+) (\d+)\)", g.get("transform")).groups())
    rect = g.find("{*}rect")
    w, h = int(rect.get("width"))+1, int(rect.get("height"))+1
    require((w, h) == (550, 438), "panel size")
    pixels = rgb[2*y:2*(y+h), 2*x:2*(x+w)]
    require(pixels.shape == (2*h, 2*w, 3) and np.ptp(pixels) > 0, "empty panel")
    shapes = {p.get("data-part"): (p.get("data-kind"), p.get("d"))
              for p in g.findall("{*}path[@data-part]")}
    return pixels, shapes


def verify(archive, image):
    with ZipFile(archive) as z:
        sheet = z.read("SECTIONS.svg")
        meta = json.loads(z.read("manifest.json"))
    require(sha256(sheet).hexdigest() == meta["membersSHA256"]["SECTIONS.svg"], "SVG hash")
    with Image.open(image) as im:
        require(im.format == "PNG" and im.size == (4680, 3240) and im.mode in ("RGB", "RGBA"),
                "expected 2x PNG")
        rgba = np.asarray(im)
        if im.mode == "RGBA":
            require(rgba[:, :, 3].min() == 255, "transparent plate")
        rgb = rgba[:, :, :3]
    groups = ET.fromstring(sheet).findall("{*}g[@data-track]")
    require(len(groups) == 8, "panel count")
    total = 0
    changed = []
    for j, pct in enumerate((10, 25, 50, 75)):
        first, second = groups[2*j:2*j+2]
        require(first.get("data-track") == "B+" and second.get("data-track") == "B+POP" and
                first.get("data-level") == second.get("data-level") == str(pct), "panel order")
        a, before = read_panel(first, rgb)
        b, after = read_panel(second, rgb)
        require(before == {k: v for k, v in after.items() if k != "POP"} and
                ("POP" in after) == (j == 0), "unexpected contour delta")
        total += len(before) + len(after)
        pixels = np.any(a != b, axis=2)
        changed.append(int(pixels.sum()))
        if j:
            require(changed[-1] == 0, "old pair no longer pixel-identical")
        else:
            kind, path = after["POP"]
            require(kind == "belly" and path.count("M") == path.count("Z") == 1, "POP outline")
            # In the actual projection the only change must be the filled
            # contour and its left-facing leader, dot and label.
            x, y = np.asarray(re.findall(r"[\d.]+", path), dtype=float).reshape(-1, 2).T*2
            dy, dx = np.nonzero(pixels)
            require(len(dx) and dx.max() <= x.max()+4 and dy.min() >= y.min()-26 and
                    dy.max() <= y.max()+26 and pixels[round(y.mean()), round(x.mean())],
                    "missing or unrelated proximal raster change")
    require(total == 87, "visible contour count")
    return dict(pngSha256=sha256(image.read_bytes()).hexdigest(), visiblePaths=total,
                identicalPairs=sum(x == 0 for x in changed), additionalChangedPixels=changed[0])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("image", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.archive, args.image)))
