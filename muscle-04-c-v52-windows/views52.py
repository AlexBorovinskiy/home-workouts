"""Private 31-mesh diagnostic plates. Each comparison uses a common fixed orthographic camera."""
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw

from inputs52 import GL, HEADS, require, location, sha
from scene52 import world
from study52 import open_study
from geometry import mm
from context_cycle import prepare, render_view
from focus_cycle import sight
from plates_cycle import TITLE, PHASE, png
from views5 import projection, INK, MUTED, kernel, font
from audit52 import canonical

VIEWS = (("lateral", "Снаружи", [0., 0., 1.]), ("oblique", "Сзади и снаружи", [-1., 0., 1.]))
LABEL = {"C": "C", "v51_64": "v5.1", "F64": "v5.2"}


def descriptor(a, b):
    dif = np.abs(np.asarray(b, dtype=np.int16)-np.asarray(a, dtype=np.int16))
    return dict(any=int((dif.max(2) > 0).sum()), rgb_over_10=int((dif.max(2) > 10).sum()),
                mean_abs=float(dif.mean()), max_abs=int(dif.max()))


def sheet(q, render, title, anchor, columns, transforms):
    k, v = anchor
    sids = list(dict.fromkeys(s for s, mode in columns))
    # Point to the same source ID for each variant, including the controls.
    focus = np.mean([mm(q.source[s][k])[v] for s in sids], axis=0)
    faces = np.flatnonzero((q.source[sids[0]][k].F == v).any(1))
    width = 400
    margin, step, top = 34, 414, 157
    pic = Image.new("RGB", (2*margin+len(columns)*step-14, top+4*468+10), "white")
    draw = ImageDraw.Draw(pic)
    draw.text((margin, 16), title, INK, font(30, True))
    draw.text((margin, 63), f"{TITLE[k]}   /   ID {v}      ·      31 сетка C      ·      "
              "единый свет и камера в каждой строке      ·      время в секундах", MUTED, font(19))
    for j, (sid, mode) in enumerate(columns):
        x = margin+j*step
        draw.text((x, 113), LABEL[mode], "#00685e" if mode == "F64" else INK, font(23, True))
        draw.text((x+103, 115), f"{q.poses[sid]['time']:.9f}", MUTED, font(21))
    data = dict(columns=columns, anchor=anchor, faces=faces.tolist(), views={})
    for r, (name, desc, eye) in enumerate(VIEWS):
        basis = projection(eye)
        rows = data["views"][name] = dict(visibility=[], plots={})
        images = {50: [], 320: []}
        for j, (sid, mode) in enumerate(columns):
            scene = {**world(q, sid), **q.states[sid][mode]}
            require(len(scene) == 31, "view-mesh-total")
            models = list(prepare(scene, basis))
            rows["visibility"].append(sight(scene, k, faces, focus, eye))
            for i, (field, views) in enumerate(images.items()):
                tile = render_view(render, models, focus @ basis, field, width, width)
                y = top+(r*2+i)*468
                if not j:
                    draw.text((margin, y+5), f"{desc}   /   поле {field} мм", MUTED, font(21, True))
                pic.paste(tile, (margin+j*step, y+43))
                views.append(tile)
        for size, shots in images.items():
            rows["plots"][str(size)] = {tag: descriptor(shots[a], shots[b])
                                       for tag, a, b in transforms}
    return data, png(pic)


def plates(q, render):
    for name, case in q.small.events.items():
        k, i = case["head"], case["target"][0]
        pair = case["levels"][-1]["event"]
        if not set(pair) <= set(q.states):
            continue
        title = f"{PHASE[name.split('_')[0]]}   /   прежний интервал {TITLE[k]}   /   последнее уточнение"
        cols = [(s, v) for v in LABEL for s in pair]
        views = [(v, 2*j, 2*j+1) for j, v in enumerate(LABEL)]
        yield name, sheet(q, render, title, (k, i), cols, views)

    for k in HEADS:
        sid = "k154"
        if sid not in q.states:
            continue
        v1, v2 = (q.states[sid][v][k].V for v in ("v51_64", "F64"))
        i = int(np.linalg.norm(v2-v1, axis=1).argmax())
        title = "Нижний ключ   /   максимум смещения между версиями"
        yield "bottom_"+k, sheet(q, render, title, (k, i), [(sid, v) for v in LABEL],
                                 [("v51_vs_v52", 1, 2)])

    hold = ["m153", "k154", "h2", "h5", "m154"]
    if set(hold) <= set(q.states):
        desc = [(a+">"+b, i, i+1) for i, (a, b) in enumerate(zip(hold, hold[1:]))]
        data, raw = sheet(q, render, "Удержание   /   подход и выход", (GL, 2335),
                          [(s, "F64") for s in hold], desc)
        for row in data["views"].values():
            for scale in row["plots"].values():
                require(scale["k154>h2"]["any"] == scale["h2>h5"]["any"] == 0, "hold-raster")
        yield "hold", (data, raw)

    chosen = set()
    for path in q.grid.paths.values():
        r = path[-1]
        a, b = r["pair"]
        k = r["head"]
        if (a, b, k) in chosen:
            continue
        chosen.add((a, b, k))
        i = int(np.linalg.norm(q.local[b][k]-q.local[a][k], axis=1).argmax())
        key, lo, hi = r["ticks"]
        title = f"Ключи {key}–{key+1}   /   от {lo} до {hi} из 4096   /   шестое уточнение"
        name = r["track"]+"_"+k
        yield name, sheet(q, render, title, (k, i), [(s, v) for v in ("C", "F64") for s in (a, b)],
                          [("C", 0, 1), ("F64", 2, 3)])


def produce(root, q):
    folder = root/"plates"
    folder.mkdir(mode=0o700, exist_ok=True)
    results = {}
    with TemporaryDirectory() as tmp:
        render = kernel(tmp)
        for name, (data, raw) in plates(q, render):
            target = folder/(name+".png")
            if not target.exists():
                with target.open("xb") as f:
                    f.write(raw)
            require(target.read_bytes() == raw, "render-agreement")
            results[name] = dict(sha256=sha(raw), **data)
            print(name, len(raw), flush=True)
    return results


if __name__ == "__main__":
    target = location()
    result = produce(target, open_study(target))
    (target/"views.json").write_bytes(canonical(result))
