"""Matched bottom stills around GL 2250 / 4573 / 4598, without any temporal interpretation."""
from tempfile import TemporaryDirectory
import json
import os

import numpy as np
from PIL import Image, ImageDraw

from grid53 import GL, location, require, sha, world
from saved53 import attach, controls, Study
from exposure import EYES
from plates53 import draw_view, SIZE
from plates_full import LABELS
from context_cycle import prepare
from geometry import mm
from views5 import INK, MUTED, font, kernel, projection
from plates_cycle import png
from screen_cycle import write

VIEWS = ("lateral", "posterolateral", "posterior", "posteromedial")


def sheet(q, old, render):
    sid, pivot, field = "k154", 2250, 60
    source = q.source[sid][GL]
    focus = np.union1d(source.F[[4573, 4598]].ravel(), [pivot])
    center = mm(source)[focus].mean(0)
    extra = world(q, sid)
    results = {}
    xs, ys = [36+526*j for j in range(3)], [182+568*j for j in range(len(VIEWS))]
    canvas = Image.new("RGB", (xs[-1]+SIZE+36, ys[-1]+SIZE+60), "white")
    draw = ImageDraw.Draw(canvas)
    draw.text((36, 14), "Нижняя поза    /    GL 2250, грани 4573 и 4598", INK, font(33, True))
    draw.text((36, 66), "Ключ 154   ·   2 с   ·   поле 60 мм   ·   одна поза, 31 синхронная сетка",
              MUTED, font(23))
    for j, title in enumerate(("Исходная C", "v5.2   /   F32", "v5.3   /   F32")):
        draw.text((xs[j], 106), title, INK, font(24, True))
    for row, name in enumerate(VIEWS):
        basis = projection(EYES[name])
        y = ys[row]
        draw.text((36, y-35), LABELS[name], MUTED, font(22, True))
        tile_hashes = {}
        for col, (title, m, mode) in enumerate((("C", q, "C"), ("v52", old, "F32"), ("v53", q, "F32"))):
            scene = {**extra, **m.states[sid][mode]}
            require(len(scene) == 31, "synchronous")
            pixels = draw_view(render, list(prepare(scene, basis)), center @ basis, field)
            canvas.paste(Image.fromarray(pixels), (xs[col], y))
            tile_hashes[title] = sha(pixels.tobytes())
        results[name] = dict(eye=EYES[name], images=tile_hashes, y=y)
    draw.text((36, ys[-1]+SIZE+12), "Во всех столбцах одинаковые свет и камера. Показано различие статической формы.",
              MUTED, font(21))
    data = png(canvas)
    return data, dict(sid=sid, center_mm=center.tolist(), field_mm=field, size=SIZE, x=xs, views=results,
                      sha256=sha(data))


def make(root):
    q = Study(root)
    q.acquire([q.grid.points["k154"]])
    sched = json.loads((root/"base.schedule").read_bytes())
    require(sched["reps"]["k154"] == "k154" and
            sched["input_sha256"]["k154"] == q.poses["k154"]["input_sha256"], "bottom")
    attach(q, "k154")
    q.grid.common = ["k154"]
    old = controls(q)
    with TemporaryDirectory() as tmp:
        data, summary = sheet(q, old, kernel(tmp))
    (root/"plates").mkdir(mode=0o700, exist_ok=True)
    dest = root/"plates"/"bottom.png"
    if not dest.exists():
        with dest.open("xb") as f:
            f.write(data)
    require(dest.read_bytes() == data, "bottom-pixels")
    print("bottom", len(data), summary["sha256"], write(root/"bottom.json", summary), flush=True)


if __name__ == "__main__":
    os.umask(0o077)
    make(location())
