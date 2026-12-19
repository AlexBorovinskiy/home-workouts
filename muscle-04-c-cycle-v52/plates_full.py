"""Static paired diagnostics for the registered brackets. No browser or animation."""
from tempfile import TemporaryDirectory
import json

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import label

from base52 import HEADS, require, location, sha, world, m
from geometry import mm
from study import restored, inspect_all
from screen_cycle import write
from exposure import all_views, EYES
from views52 import descriptor
from context_cycle import prepare, render_view
from plates_cycle import TITLE, PHASE, png
from views5 import projection, INK, MUTED, kernel, font

LABELS = dict(lateral="Снаружи", posterolateral="Сзади и снаружи", posterior="Сзади",
              posteromedial="Сзади и изнутри", medial="Изнутри", anteromedial="Спереди и изнутри",
              anterior="Спереди", anterolateral="Спереди и снаружи")
TEAL = "#00685e"


def spatial(a, b, pivot_xy):
    """Spatial support of the same descriptive RGB differences. No perceptual decision."""
    stats = descriptor(a, b)
    change = np.abs(np.asarray(b, dtype=np.int16)-np.asarray(a, dtype=np.int16)).max(2) > 10
    mask, n = label(change, np.ones((3, 3), bool))
    sizes = np.bincount(mask.ravel())[1:]
    require(int(sizes.sum()) == stats["rgb_over_10"], "component-coverage")
    distance = None
    if n:
        y, x = np.nonzero(change)
        distance = float(np.min(np.hypot(x-pivot_xy[0], y-pivot_xy[1])))
    return dict(stats, components8=int(n), largest8=int(sizes.max(initial=0)), nearest_pivot_px=distance)


def draw_sheet(q, render, name, track, last, visibility):
    k, v = track["head"], track["id"]
    i = track["index"]
    ids = last["triplet"]
    j = last["index"]
    phase = PHASE["down" if i < 154 else "up"]
    anchor = np.mean([mm(q.source[s][k])[v] for s in ids], axis=0)
    fan = np.flatnonzero((q.source[ids[0]][k].F == v).any(1))
    eyes = list(EYES)
    tags = np.stack([visibility[s]["tags"][:, HEADS.index(k)][:, fan] for s in ids])
    counts = (tags == 0).sum((0, 2))
    choices = [0, 1]
    if counts.max() > max(counts[:2]):
        choices.append(int(counts.argmax()))
    fields = (50, 320)
    width, line, margin, header = 400, 456, 36, 186
    xpos = [margin+414*c+30*(c//3) for c in range(6)]
    w = xpos[-1]+width+margin
    h = header+len(choices)*len(fields)*line+32
    pic = Image.new("RGB", (w, h), "white")
    draw = ImageDraw.Draw(pic)
    dt = 1e6*(q.poses[ids[j+1]]["time"]-q.poses[ids[j]]["time"])
    draw.text((margin, 20), f"{phase}   /   ключи {i}–{i+1}   /   {TITLE[k]}   /   ID {v}   /   "
              f"{dt:.3f} мкс", INK, font(32, True))
    draw.text((margin, 72), f"Пара {j+1} → {j+2} выделена цветом. Соседняя пара служит контролем. "
              "В каждой строке одинаковый ракурс, свет и поле. Время в секундах.", MUTED, font(21))
    for col, version in enumerate(("Исходная C", "Результат v5.2   ·   F64")):
        x = xpos[3*col]
        draw.text((x, 112), version, INK, font(23, True))
        for n, s in enumerate(ids):
            shade = TEAL if n in (j, j+1) else MUTED
            x = xpos[3*col+n]
            draw.text((x, 148), f"{n+1}   /   {q.poses[s]['time']:.10f}", shade, font(21, True))
            draw.line((x, 178, x+width-1, 178), fill=shade, width=3)
    scenes = {s: world(q, s) for s in ids}
    meta = dict(name=name, head=k, pivot=v, faces=fan.tolist(), times=ids, pair=last["pair"],
                sibling=last["sibling"], focus_mm=anchor.tolist(), views={}, centroid_counts=counts.tolist())
    for row, which in enumerate(choices):
        label = eyes[which]
        basis = projection(EYES[label])
        report = meta["views"][label] = dict(centroid_flags=tags[:, which, :].tolist(), results={})
        images = {field: {} for field in fields}
        for col, mode in enumerate(("C", "F64", "F32")):
            for n, s in enumerate(ids):
                state = {**scenes[s], **q.states[s][mode]}
                require(len(state) == 31, "matched-scene")
                models = list(prepare(state, basis))
                for f, field in enumerate(fields):
                    y = header+(2*row+f)*line
                    if not col and not n:
                        draw.text((margin, y+6), f"{LABELS[label]}   /   поле {field} мм",
                                  MUTED, font(21, True))
                    tile = render_view(render, models, anchor @ basis, field, width, width)
                    if col < 2:
                        pic.paste(tile, (xpos[3*col+n], y+40))
                    images[field].setdefault(mode, []).append(tile)
        for field, versions in images.items():
            results = report["results"][str(field)] = {}
            for mode, shots in versions.items():
                xy = np.stack([((mm(q.states[s][mode][k])[v]-anchor) @ basis)[:2] for s in ids])
                pixels = xy*(width/field)+(width-1)/2
                results[mode] = dict(pivot_xy_px=pixels.tolist(),
                                     event=spatial(shots[j], shots[j+1], pixels[j:j+2].mean(0)),
                                     sibling=spatial(shots[1-j], shots[2-j], pixels[1-j:3-j].mean(0)))
            results["cast"] = [descriptor(x, y) for x, y in zip(versions["F64"], versions["F32"], strict=True)]
    draw.text((margin, h-36), "На каждом виде показана 31 сетка C. Обычное воспроизведение не проверялось.",
              MUTED, font(18))
    return meta, png(pic)


def produce(root, q):
    tracks = json.loads((root/"selection.json").read_bytes())["tracks"]
    cycle = json.loads((root/"cycle.json").read_bytes())
    views = all_views(q)
    folder = root/"plates"
    folder.mkdir(mode=0o700, exist_ok=True)
    files = {}
    with TemporaryDirectory() as tmp:
        render = kernel(tmp)
        for name, spec in tracks.items():
            last = cycle["paths"][name][-1]
            meta, raw = draw_sheet(q, render, name, spec, last, views)
            out = folder/(name+".png")
            if not out.exists():
                with out.open("xb") as f:
                    f.write(raw)
            require(out.read_bytes() == raw, "raster-receipt")
            files[name] = dict(meta, sha256=sha(raw))
            print(name, len(raw), sha(raw), flush=True)
    ids = list(q.unique.values())
    tags = np.stack([views[r]["tags"] for r in ids])
    data = m.npy(tags)
    file = root/"centroids.npy"
    if not file.exists():
        with file.open("xb") as stream:
            stream.write(data)
    require(file.read_bytes() == data, "visibility-agreement")
    from exposure import scene
    doc = dict(plates=files, centroids=sha(data), index=ids, names=list(scene(q, ids[0])), angles=list(EYES.items()),
               unknown=int((tags == 255).sum()), tested=tags.size, dimensions=list(tags.shape))
    print("views", write(root/"views.json", doc), flush=True)


if __name__ == "__main__":
    base = location()
    produce(base, inspect_all(restored(base)))
