"""Optional check of the delivered PNG and visibility tables without the scene or renderer."""
import argparse
from io import BytesIO
import json

import numpy as np
from PIL import Image

from read_full import FullCycle, HEADS, check, digest


def components(mask):
    # Count the eight-connected components directly on the encoded pixels.
    pixels = set(zip(*np.nonzero(mask), strict=True))
    sizes = []
    while pixels:
        stack = [pixels.pop()]
        n = 0
        while stack:
            y, x = stack.pop()
            n += 1
            for v in range(y-1, y+2):
                for u in range(x-1, x+2):
                    if (v, u) in pixels:
                        pixels.remove((v, u))
                        stack.append((v, u))
        sizes.append(n)
    return len(sizes), max(sizes, default=0)


def verify(w):
    meta = json.loads(w.files["views.json"])
    raw = w.files["centroids.npy"]
    check(digest(raw) == meta["centroids"], "visibility-bytes")
    tags = np.load(BytesIO(raw), allow_pickle=False)
    check(list(tags.shape) == meta["dimensions"] and int((tags == 255).sum()) == meta["unknown"]
          and tags.size == meta["tested"] and set(meta["plates"]) == set(w.events), "visibility")
    positions = {s: i for i, s in enumerate(meta["index"])}
    checks = 0
    for name, view in meta["plates"].items():
        rec = w.cycle["paths"][name][-1]
        data = w.files[f"plates/{name}.png"]
        check(digest(data) == view["sha256"] and view["times"] == rec["triplet"]
              and view["pair"] == rec["pair"] and view["sibling"] == rec["sibling"], "sheet")
        rgb = np.asarray(Image.open(BytesIO(data)), dtype=np.int16)
        spec = w.events[name]
        k, v = spec["head"], spec["id"]
        f = w.surface(view["times"][0], k, "C")["F"]
        faces = np.flatnonzero((f == v).any(1))
        check(faces.tolist() == view["faces"] and view["pivot"] == v and k == view["head"], "pivot")
        rows = [positions[w.run["representatives"][s]] for s in view["times"]]
        selected = tags[rows, :, HEADS.index(k)][:, :, faces]
        exposure = (selected == 0).sum((0, 2))
        angles = [0, 1]
        if exposure.max() > max(exposure[:2]):
            angles.append(int(exposure.argmax()))
        check(exposure.tolist() == view["centroid_counts"] and len(angles) == len(view["views"]), "angles")
        for line, a in enumerate(angles):
            eye = meta["angles"][a][0]
            saved = view["views"][eye]
            check(saved["centroid_flags"] == selected[:, a].tolist(), "rays")
            for zoom, field in enumerate(("50", "320")):
                y = 226+456*(line*2+zoom)
                for i, mode in enumerate(("C", "F64")):
                    row = saved["results"][field][mode]
                    for role in ("event", "sibling"):
                        j = rec["index"] if role == "event" else 1-rec["index"]
                        x = 36+414*(3*i+j)+30*i
                        d = np.abs(rgb[y:y+400, x:x+400]-rgb[y:y+400, x+414:x+814])
                        mask = d.max(2) > 10
                        r = row[role]
                        check(d.shape == (400, 400, 3) and r["max_abs"] == d.max()
                              and r["mean_abs"] == d.mean() and r["any"] == (d.max(2) > 0).sum()
                              and r["rgb_over_10"] == mask.sum()
                              and components(mask) == (r["components8"], r["largest8"]), "image-step")
                        checks += 1
    return checks


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("archive")
    args.add_argument("sha256")
    cfg = args.parse_args()
    packet = FullCycle(cfg.archive, cfg.sha256)
    print("C and F64 image pairs", verify(packet), "sheets", len(packet.events))
