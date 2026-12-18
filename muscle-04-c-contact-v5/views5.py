"""Private matched views. CPU z-buffer of actual triangles. No player or remeshing."""
import ctypes
from io import BytesIO
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from v5_io import GL, GM, HERE, SOL, ci, require
from geometry import mm
from shape5 import states_for

COLORS = {SOL: (88, 165, 170), GL: (218, 136, 85), GM: (196, 104, 102), ci.ACH: (195, 181, 145)}
PAPER = (244, 247, 248)
INK, MUTED = "#132e3c", "#465f6e"
COLUMNS = ("C", "v4", "F64")


def unit(v):
    return v/np.linalg.norm(v)


def projection(eye):
    z = unit(np.asarray(eye, float))
    x = unit(np.cross([0., 1., 0.], z))
    y = np.cross(z, x)
    return np.array([x, -y, z]).T


def normals(v, f):
    a, b, c = v[f].transpose(1, 0, 2)
    face = np.cross(b-a, c-a)
    out = np.zeros_like(v)
    for ids in f.T:
        np.add.at(out, ids, face)
    d = np.linalg.norm(out, axis=1)
    require((d > 0).all(), "render-normal")
    return out/d[:, None]


def kernel(tmp):
    dest = Path(tmp) / "raster.so"
    subprocess.run(["gcc", "-std=c11", "-Wall", "-Wextra", "-O3", "-fPIC", "-shared",
                    str(HERE / "raster.c"), "-o", str(dest), "-lm"], check=True)
    render = ctypes.CDLL(str(dest)).render
    def buf(t):
        return np.ctypeslib.ndpointer(dtype=t, flags="C_CONTIGUOUS")
    render.argtypes = [ctypes.c_int]*3 + [buf(np.float64), buf(np.float64), buf(np.int32),
                                           buf(np.float64), buf(np.float64), buf(np.uint8)]
    render.restype = None
    return render


def image(render, state, names, at, eye, field, size):
    w, h = size
    w *= 2
    h *= 2
    basis = projection(eye)
    depth = np.full((h, w), -np.inf)
    rgb = np.full((h, w, 3), PAPER, dtype=np.uint8)
    for k in names:
        s = state[k]
        f = np.ascontiguousarray(s.F, np.int32)
        world = mm(s)
        p = (world-at) @ basis
        p[:, :2] = p[:, :2] * (h/field) + [(w-1)/2, (h-1)/2]
        n = normals(world, f) @ basis
        require(f.ndim == 2 and f.shape[1] == 3 and f.min() >= 0 and f.max() < len(p)
                and p.shape == n.shape == (len(world), 3) and np.isfinite(p).all(), "render-mesh")
        render(w, h, len(f), p, n, f, np.array(COLORS[k], float), depth, rgb)
    require(np.isfinite(depth).any(), "render-framing")
    return Image.fromarray(rgb).resize(size, Image.Resampling.LANCZOS)


def font(size, bold=False):
    from matplotlib.font_manager import FontProperties, findfont
    return ImageFont.truetype(findfont(FontProperties(family="DejaVu Sans",
                              weight="bold" if bold else "normal")), size)


def sheet(render, states, title, subtitle, views, size=(540, 540)):
    w, h = size
    pad, gap, top, after = 54, 16, 167, 86
    width = 2*pad+3*w+2*gap
    height = top+len(views)*(h+64)+after
    pic = Image.new("RGB", (width, height), "white")
    ink = ImageDraw.Draw(pic)
    ink.text((pad, 23), title, INK, font(38, True))
    ink.text((pad, 80), subtitle, MUTED, font(23))
    for j, label in enumerate(("Исходный C", "v4   /   radial", "v5   /   smooth")):
        ink.text((pad+j*(w+gap)+w//2, top-24), label, INK, font(26, True), "mm")
    for i, (label, names, at, eye, field) in enumerate(views):
        y = top+i*(h+64)
        for j, stage in enumerate(COLUMNS):
            img = image(render, states[stage], names, at, eye, field, size)
            x = pad+j*(w+gap)
            pic.paste(img, (x, y))
            length = 50 if field == 480 else 10
            bar = x+18 if field != 480 else x+w-120
            ink.line((bar, y+h-23, bar+round(length*h/field), y+h-23), fill=INK, width=4)
            ink.text((bar, y+h-52), str(length)+" мм", INK, font(17, True))
        ink.text((pad, y+h+10), label, INK, font(23, True))
    ink.line((pad, height-74, width-pad, height-74), fill="#bbcbd3", width=2)
    ink.text((pad, height-56), "Ключ 154   /   правая голень   /   ортографическая проекция   /   общая камера и свет в каждой строке",
             MUTED, font(22))
    out = BytesIO()
    pic.save(out, "PNG")
    return out.getvalue()


def anchor(s, lo, hi, p, q):
    r, j = s.ids[:, 1:].T
    return mm(s)[(lo <= r) & (r <= hi) & (p <= j) & (j <= q)].mean(0)


def images(source, v4, v5):
    states = states_for(source, v4, v5)
    all_points = np.vstack([mm(s) for s in source.values()])
    at = (all_points.min(0)+all_points.max(0))/2
    gl = anchor(source[GL], 70, 76, 16, 19)
    gm = anchor(source[GM], 67, 75, 1, 2)
    side = anchor(source[GL], 70, 76, 30, 31)
    overview = [("Вид сзади", ci.NAMES, at, (-1, 0, 0), 480),
                ("Вид снаружи правой голени", ci.NAMES, at, (0, 0, 1), 480)]
    detail = [("GL спереди", [GL], gl, (1, 0, 0), 70),
              ("GL со стороны GM", [GL], gl, (.35, .18, -.92), 70),
              ("GL спереди и с медиальной стороны", [GL], gl, (.84, .08, -.55), 70)]
    ridge = [("GM со стороны GL", [GM], gm, (0, 0, 1), 70),
             ("GM сзади и с наружной стороны", [GM], gm, (-.58, .12, .81), 70),
             ("GL с наружной стороны   /   область расширения колец", [GL], side, (.51, -.34, .79), 70)]
    with TemporaryDirectory() as tmp:
        render = kernel(tmp)
        return {"assembly.png": sheet(render, states, "Общий вид трёх брюшек и ахилла",
                                      "Высота поля 480 мм. SOL показана бирюзовым, GM красным, GL охристым, ACH бежевым.",
                                      overview, (500, 800)),
                "GL.png": sheet(render, states, "GL   /   область излома в v4",
                                "Кольца 70–76, угловые слоты 16–19. Высота поля 70 мм. Головка показана отдельно.", detail),
                "GM.png": sheet(render, states, "GM   /   зона изменения формы в v5",
                                "Верхние два ряда центрированы на кольцах 67–75 GM, нижний на кольцах 70–76 GL. Поле 70 мм.", ridge)}
