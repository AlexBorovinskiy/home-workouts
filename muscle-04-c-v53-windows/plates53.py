"""Matched static diagnostic triplets, with all 31 synchronous C meshes. Never a playback test."""
from tempfile import TemporaryDirectory
import json
import os

import numpy as np
from PIL import Image, ImageDraw

from grid53 import GL, ci, require, location, world, sha
from saved53 import attach, controls, Study
from time53 import PRIMARY, triplet
from screen_cycle import write
from geometry import mm
from context_cycle import prepare
from views5 import INK, MUTED, PAPER, kernel, font, projection
from plates_cycle import png
from plates_full import spatial

SIZE, EYE, FIELDS = 512, [-1., 0., 1.], (60, 480)
TEAL = "#03695D"
VERSIONS = ("C", "v52", "v53")


def draw_view(render, models, center, field):
    """Native 512 square, no resampling. Match camera direction and field, not the VTK renderer."""
    z = np.full((SIZE, SIZE), -np.inf)
    rgb = np.full((SIZE, SIZE, 3), PAPER, np.uint8)
    for v, u, f, color in models:
        xyz = v-center
        xyz[:, :2] = xyz[:, :2]*(SIZE/field)+(SIZE-1)/2
        render(SIZE, SIZE, len(f), xyz, u, f, color, z, rgb)
    require(np.isfinite(z).any(), "scene-framing")
    return rgb


def diff(a, b):
    strength = np.abs(a.astype(np.int16)-b.astype(np.int16)).max(2)
    return np.minimum(255, 16*strength).astype("u1")


def render_track(q, old, name, render):
    track = q.grid.tracks[name]
    k, v = track["head"], track["id"]
    last = track["levels"][-1]
    ids = triplet(last)
    t = [q.poses[s]["time"] for s in ids]
    event = ids.index(last["pair"][0])
    require(k == GL and v in (2218, 2286) and abs((t[0]+t[2])/2-t[1]) < 1.e-14, "view-time")
    basis = projection(EYE)
    focus = np.mean([mm(q.source[s][k])[v] for s in ids], axis=0) @ basis
    points = np.vstack([mm(obj) @ basis for s in ids for obj in q.source[s].values()])
    center = {60: focus, 480: (points.min(0)+points.max(0))/2}
    scenes = {s: world(q, s) for s in ids}
    data = {}
    for ver, model, tag in (("C", q, "C"), ("v52", old, "F32"), ("v53", q, "F32")):
        for s in ids:
            state = model.states[s][tag]
            scene = {**scenes[s], **state}
            require(len(scene) == 31, "synchronous")
            models = list(prepare(scene, basis))
            for field in FIELDS:
                pixels = draw_view(render, models, center[field], field)
                if s == ids[0] and ver == "v53":
                    require(ci.identical(pixels, draw_view(render, models, center[field], field)), "repeat-render")
                xy = ((mm(state[k])[v] @ basis-center[field])[:2]*SIZE/field+(SIZE-1)/2)
                data[ver, s, field] = pixels, xy
    meta = dict(times=ids, pair=last["pair"], sibling=last["sibling"], eye=EYE, index=track["index"],
                pivot=v, head=k, event=event, antialias=False, scale=SIZE, fields={})
    return {field: sheet(meta, data, field, center[field], t) for field in FIELDS}, meta


def sheet(meta, data, field, center, t):
    ids = meta["times"]
    event = meta["event"]
    xs = [40+524*j+(32 if j >= 3 else 0) for j in range(5)]
    ys = [190+j*578 for j in range(3)]
    canvas = Image.new("RGB", (xs[-1]+SIZE+40, ys[-1]+SIZE+80), "white")
    draw = ImageDraw.Draw(canvas)
    i, v = meta["index"], meta["pivot"]
    phase = "Спуск" if i < 154 else "Подъём"
    text = f"{phase}   /   GL {v}   /   ключи {i}–{i+1}   /   поле {field} мм   /   {(t[1]-t[0])*1.e6:.3f} мкс"
    draw.text((40, 14), text, INK, font(34, True))
    draw.text((40, 66), "Сзади и снаружи    ·    31 синхронная поверхность    ·    неизменная камера и освещение",
              MUTED, font(23))
    for j, stamp in enumerate(t):
        txt = f"{j+1}    /    {stamp:.11f} с"
        draw.text((xs[j], 112), txt, TEAL if j in (event, event+1) else MUTED, font(22, True))
    for j, label in enumerate(("Старая пара", "Соседний контроль")):
        rank = (event, 1-event)[j]
        draw.text((xs[j+3], 112), f"{label}   {rank+1} → {rank+2}", TEAL if j == 0 else MUTED, font(22, True))
    rec = meta["fields"][str(field)] = dict(center_camera_mm=center.tolist(), x=xs, y=ys, observations={})
    for row, (ver, label) in enumerate(zip(VERSIONS, ("Исходная C", "v5.2   /   F32", "v5.3   /   F32"), strict=True)):
        y = ys[row]
        draw.text((xs[0], y-40), label, INK, font(24, True))
        images = [data[ver, s, field][0] for s in ids]
        pivots = np.stack([data[ver, s, field][1] for s in ids])
        values = rec["observations"][ver] = dict(pivot_px=pivots.tolist())
        for j, arr in enumerate(images):
            canvas.paste(Image.fromarray(arr), (xs[j], y))
        for j, role in enumerate(("pair", "sibling")):
            p = (event, 1-event)[j]
            a, b = images[p:p+2]
            metric = values[role] = spatial(a, b, pivots[p:p+2].mean(0))
            canvas.paste(Image.fromarray(diff(a, b)), (xs[j+3], y))
            draw.text((xs[j+3], y-38), f'{metric["rgb_over_10"]} пикс.   /   группа {metric["largest8"]}',
                      INK, font(22, True))
    draw.text((40, ys[-1]+SIZE+20), "Справа показано изменение яркости по самому изменившемуся каналу RGB ×16. "
              "Числа учитывают разницу >10/255 и крупнейшую 8-связную область. Видимость в Play не оценивалась.",
              MUTED, font(21))
    raw = png(canvas)
    rec["sha256"] = sha(raw)
    return raw


def subset(root, names):
    """Read the actual recorded rows only. No solver or new source export."""
    q = Study(root)
    spec = json.loads((root/"base.schedule").read_bytes())
    needed = {s for name in names for s in triplet(q.grid.tracks[name]["levels"][-1])}
    reps = spec["reps"]
    ids = needed | {reps[s] for s in needed}
    q.acquire([q.grid.points[s] for s in ids])
    for s in q.ordered():
        require(q.reps[s] == reps[s] and q.poses[s]["input_sha256"] == spec["input_sha256"][s], "subset")
        attach(q, s)
    q.grid.common = [s for s in q.grid.common if s in needed]
    require(len(q.grid.common) == len(needed), "comparable")
    return q, controls(q)


def make(root, names=PRIMARY):
    q, old = subset(root, names)
    folder = root/"plates"
    folder.mkdir(mode=0o700, exist_ok=True)
    views = {}
    with TemporaryDirectory() as tmp:
        render = kernel(tmp)
        for name in names:
            results, meta = render_track(q, old, name, render)
            for field, raw in results.items():
                dest = folder/f"{name}_{field}.png"
                if not dest.exists():
                    with dest.open("xb") as stream:
                        stream.write(raw)
                require(dest.read_bytes() == raw, "image-binding")
                stats = meta["fields"][str(field)]["observations"]
                print(name, field, [[stats[k][s]["rgb_over_10"] for s in ("pair", "sibling")]
                                    for k in VERSIONS], len(raw), flush=True)
            views[name] = meta
    if tuple(names) == PRIMARY:
        print("views", write(root/"views.json", views), flush=True)
    return views


if __name__ == "__main__":
    os.umask(0o077)
    make(location())
