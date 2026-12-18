"""Restricted matched orthographic views. Same calibrated scale, lighting and IDs in each row."""
from io import BytesIO
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw

from v51_io import GL, GM, ci
from geometry import mm
from shape51 import WINDOWS, states_for
from visibility51 import DRAW, camera
from views5 import INK, MUTED, anchor, font, image, kernel

TITLES = ("Исходный C", "v4    radial", "v5    smooth", "v5.1    smooth")
REGIONS = {"GM": "GM   ·   кольца 67–75, слоты 1–2",
           "GL_in": "GL   ·   кольца 70–76, слоты 16–19",
           "GL_out": "GL   ·   кольца 67–79, слоты 30–31"}


def sheet(render, states, title, sub, rows, size=(462, 440)):
    w, h = size
    pad, gap, top = 50, 16, 178
    width = 2*pad+4*w+3*gap
    height = top+len(rows)*(h+64)+68
    board = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(board)
    draw.text((pad, 25), title, INK, font(38, True))
    draw.text((pad, 84), sub, MUTED, font(23))
    for col, name in enumerate(TITLES):
        draw.text((pad+col*(w+gap)+w//2, top-29), name, INK, font(25, True), "mm")
    for i, (label, names, center, eye, field) in enumerate(rows):
        y = top+i*(h+64)
        for j, mode in enumerate(DRAW):
            pic = image(render, states[mode], names, center, eye, field, size)
            x = pad+j*(w+gap)
            board.paste(pic, (x, y))
        draw.text((pad, y+h+10), label, INK, font(22, True))
        length = {38: 5, 70: 10, 480: 50}[field]
        end = width-pad-8
        start = end-round(length*h/field)
        draw.line((start, y+h+23, end, y+h+23), fill=INK, width=4)
        draw.text((start-12, y+h+23), f"{length} мм", INK, font(18), "rm")
    draw.line((pad, height-64, width-pad, height-64), fill="#b6cbd4", width=2)
    draw.text((pad, height-48), "Правая голень    /    Ортографическая проекция    /    Сравниваются те же треугольники в одном ракурсе и масштабе",
              MUTED, font(21))
    data = BytesIO()
    board.save(data, "PNG")
    return data.getvalue()


def paired(render, states, key):
    rows = []
    for label, (k, *_) in WINDOWS.items():
        at, eye, _ = camera(states["C"], label)
        title = REGIONS[label]
        rows.append((title+"    /    отдельно, поле 38 мм", [k], at, eye, 38))
        rows.append((title+"    /    в сборке, поле 70 мм", ci.NAMES, at, eye, 70))
    return sheet(render, states, "Форма в трёх областях   /   ключ "+str(key),
                 "Камера направлена к выбранному участку вдоль среднего радиуса C. В сборке показаны SOL, GM, GL и ахиллово сухожилие.",
                 rows)


def reference(render, states):
    # Use precisely the same cameras as views5.images on the stored v5 handoff.
    source = states["C"]
    all_points = np.vstack([mm(s) for s in source.values()])
    at = (all_points.min(0)+all_points.max(0))/2
    gl = anchor(source[GL], 70, 76, 16, 19)
    gm = anchor(source[GM], 67, 75, 1, 2)
    side = anchor(source[GL], 70, 76, 30, 31)
    overview = [("Вид сзади", ci.NAMES, at, (-1, 0, 0), 480),
                ("Вид снаружи правой голени", ci.NAMES, at, (0, 0, 1), 480)]
    detail = [("GL спереди", [GL], gl, (1, 0, 0), 70),
              ("GL со стороны GM", [GL], gl, (.35, .18, -.92), 70),
              ("GL спереди и с медиальной стороны", [GL], gl, (.84, .08, -.55), 70),
              ("GM со стороны GL", [GM], gm, (0, 0, 1), 70),
              ("GM сзади и с наружной стороны", [GM], gm, (-.58, .12, .81), 70),
              ("GL с наружной стороны", [GL], side, (.51, -.34, .79), 70)]
    return {"assembly.png": sheet(render, states, "Общий вид   /   ключ 154",
                                  "Высота поля 480 мм. SOL показана бирюзовым, GM красным, GL охристым, ACH бежевым.",
                                  overview, (500, 800)),
            "heads.png": sheet(render, states, "Изолированные головки   /   ключ 154",
                               "Те же камеры и свет, что в контрольной поставке v5. Высота поля 70 мм.", detail, (540, 540))}


def images(batch, rows4, rows5, rows):
    result = {}
    with TemporaryDirectory() as tmp:
        render = kernel(tmp)
        for key in (120, 154):
            sid = "key"+str(key)
            states = states_for(batch.surfaces[sid], rows4[sid], rows5[sid], rows[sid])
            result[sid+".png"] = paired(render, states, key)
        result.update(reference(render, states))
    return result
