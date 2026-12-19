"""Matched raw and final author views, including the 27 genuinely present neighbours."""
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw

from cycle_io import GL, GM, HEADS, ci, require
from capture_cycle import EXTRA_SKINS
from focus_cycle import camera
from geometry import mm
from plates_cycle import PHASE, TITLE, png
from scene_cycle import bone_world
from timeline import HALVES
from views5 import COLORS, INK, MUTED, PAPER, font, kernel, normals, projection

SKIN = (137, 155, 179)
BONE = (210, 205, 195)


def prepare(scene, basis):
    for k, obj in scene.items():
        v, f = mm(obj), np.ascontiguousarray(obj.F, np.int32)
        color = COLORS.get(k, SKIN if k in EXTRA_SKINS else BONE)
        yield v @ basis, normals(v, f) @ basis, f, np.array(color, dtype=float)


def render_view(render, models, center, height, w, h):
    width, rows = 2*w, 2*h
    z = np.full((rows, width), -np.inf)
    rgb = np.full((rows, width, 3), PAPER, np.uint8)
    for v, u, f, color in models:
        xyz = v-center
        xyz[:, :2] = xyz[:, :2]*(rows/height)+[(width-1)/2, (rows-1)/2]
        if (xyz[:, :2].max(0) < 0).any() or (xyz[:, :2].min(0) >= [width, rows]).any():
            continue
        render(width, rows, len(f), xyz, u, f, color, z, rgb)
    require(np.isfinite(z).any(), "framing")
    return Image.fromarray(rgb).resize((w, h), Image.Resampling.LANCZOS)


def context(render, study, evidence, bones, skins, phase, k):
    tag = phase+"_"+k
    step = evidence["focus"]["samples"][tag]["step"]
    a, b, i = step["left"], step["right"], step["peak_change_id"]
    label, eye, title = (("lateral", [0., 0., 1.], "снаружи") if k == GL
                         else ("posterolateral", [-1., 0., 1.], "сзади и снаружи"))
    basis = projection(eye)
    at = camera(study, a, b, k, i)[0] @ basis
    extras = {s: {**skins[s], **{name: bone_world(obj, study.poses[s]) for name, obj in bones.items()}}
              for s in (a, b)}
    require(all(len(aux) == 27 for aux in extras.values()), "scene")
    lo, hi = [], []
    for sid in (a, b):
        for obj in [*extras[sid].values(), *study.states[sid]["C"].values(),
                    *study.states[sid]["F64"].values()]:
            p = mm(obj) @ basis
            lo.append(p.min(0))
            hi.append(p.max(0))
    lower, upper = np.min(lo, axis=0), np.max(hi, axis=0)
    center = (lower+upper)/2
    w, h, small, top, margin, gap = 400, 684, 374, 155, 45, 12
    fov = max(upper[1]-lower[1], (upper[0]-lower[0])*h/w)*1.055
    width = 2*margin+4*w+3*gap
    height = top+h+small+170
    pic = Image.new("RGB", (width, height), "white")
    ink = ImageDraw.Draw(pic)
    ink.text((margin, 17), f"{PHASE[phase]}   /   {TITLE[k]}   /   вид {title}   /   31 сетка C",
             INK, font(32, True))
    ink.text((margin, 67), "Общая камера для двух моментов. Голубовато-серым показаны шесть других оболочек,"
             " бежевым — кости.", MUTED, font(21))
    for j, sid in enumerate((a, b)):
        neighbours = list(prepare(extras[sid], basis))
        for n, mode in enumerate(("C", "F64")):
            models = [*neighbours, *prepare(study.states[sid][mode], basis)]
            x = margin+(2*n+j)*(w+gap)
            mark = "C" if mode == "C" else "v5.1"
            ink.text((x+w/2, top-27), f"{mark}   /   {study.poses[sid]['time']:.10f} с", INK,
                     font(21, True), "mm")
            pic.paste(render_view(render, models, center, fov, w, h), (x, top))
            y = top+h+14
            pic.paste(render_view(render, models, at, 54., w, small), (x, y))
            u, v = (at-center)[:2]*(h/fov)+[x+w/2, top+h/2]
            rx, ry = 27*h/fov*w/small, 27*h/fov
            ink.rectangle((u-rx, v-ry, u+rx, v+ry), outline="#8c3644", width=2)
            position = (mm(study.states[sid][mode][k])[i] @ basis-at)[:2]
            u, v = position*(small/54.)+[x+w/2, y+small/2]
            for color, radius in (("white", 13), (INK, 11)):
                ink.ellipse((u-radius, v-radius, u+radius, v+radius), outline=color, width=2)
    ray = evidence["rays"]["samples"][tag]
    visible = [ray[sid][label]["scene"]["assembled"] for sid in (a, b)]
    y = height-125
    ink.text((margin, y), f"Видимость центров прилегающих граней в v5.1    /    {visible[0]} → {visible[1]}"
             f"    /    ID {i}    /    шаг между пробами {step['dt_s']*1e6:.3f} мкс", INK, font(23, True))
    ink.text((margin, y+42), "Рамка отмечает увеличенную область высотой 54 мм. Круг обозначает проекцию ID, "
             "в том числе у закрытых граней.", MUTED, font(20))
    ink.text((margin, y+78), "Диагностическая проекция точных сеток. Материалы и свет выбраны для сравнения двух моментов.",
             MUTED, font(20))
    return png(pic)


def scene_views(study, evidence, bones, skins):
    with TemporaryDirectory() as tmp:
        render = kernel(tmp)
        return {f"scene-{phase}-{TITLE[k]}.png": context(render, study, evidence, bones, skins, phase, k)
                for phase, _ in HALVES for k in HEADS}
