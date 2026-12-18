"""Private oriented contours and first-event details from captured states."""
from dataclasses import replace

import numpy as np
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle

from v3_io import GL, ci, replay, require
from geometry import mm
from inclusive import positive, scan
from planes import frame
from sections import (ACCENT, INK, LABELS, SOFT, TIMES, canvas, draw, png,
                      section, section_folds)


def number(value):
    return f"{value:.2f}".replace(".", ",")


def line(fig, y):
    fig.add_artist(Line2D([.033, .965], [y, y], transform=fig.transFigure,
                          lw=.6, color="#dce4eb"))


def overview(data, pictures):
    fig = canvas(16, 15, "Поперечные срезы трёх мышц на пяти позах C",
                 "Отсчёт от первого кольца ахилла. Спереди — вверху, снаружи правой голени — справа. Общий масштаб на всех срезах.")
    for c, title in enumerate(("C  ·  40 мм", "v3  ·  40 мм", "C  ·  60 мм", "v3  ·  60 мм")):
        x = .14 + .207*c
        fig.text(x+.104, .893, title, ha="center", weight="bold", color=INK, fontsize=12)
        if c % 2:
            fig.add_artist(Rectangle((x, .083), .208, .798, transform=fig.transFigure,
                                     color="#f6f8fb", lw=0, zorder=-1))
    for r, sid in enumerate(ci.POSES):
        y = .726 - r*.16
        fig.text(.035, y+.085, LABELS[r], color=INK, weight="bold", fontsize=11)
        fig.text(.035, y+.064, TIMES[r], color=SOFT, fontsize=10)
        for c, key in enumerate(("C_40", "v3_40", "C_60", "v3_60")):
            x = .14 + .207*c
            axes = fig.add_axes((x, y+.022, .208, .128))
            draw(axes, *pictures[sid][c], (-25, 25, -18, 18), 5)
            st = data[sid][key]
            if st["invalid"]:
                n = st["gl_strict_section_points"]
                label = "Складка GL   ·   1 точка" if n == 1 else f"Складка GL   ·   {n} точки"
            else:
                metric = st["excess_mm2"] if any(st["pairs_mm2"].values()) else 0.
                label = f"Избыток {number(metric)} мм²"
            fig.text(x+.104, y+.005, label, ha="center", fontsize=10,
                     color=ACCENT if st["invalid"] else INK)
        line(fig, y-.005)
    fig.text(.035, .049, "Избыток равен сумме площадей трёх контуров за вычетом площади их объединения. При самопересечении площадь не вычислялась.",
             color=INK, fontsize=10.3)
    fig.text(.035, .027, "Метки показывают пересечения несмежных граней GL в плоскости среза. Точки могут совпадать при этом масштабе. Положение контура между срезами не проверяется по этой схеме.",
             color=SOFT, fontsize=9.6)
    return png(fig)


def chord(tri_a, tri_b, expected):
    import vtk
    a, b, coplanar = [0.]*3, [0.]*3, vtk.reference(0)
    hit = vtk.vtkIntersectionPolyDataFilter.TriangleTriangleIntersection(
        *tri_a, *tri_b, coplanar, a, b, [0., 0.], 1e-12)
    require(hit and not int(coplanar) and
            abs(np.linalg.norm(np.subtract(a, b))*1000-expected) < 1e-7, "trace-chord")
    return (np.asarray(a)+b)*500


def zoom_states(batch, rows, records, sid):
    source = batch.surfaces[sid]
    s = source[GL]
    current, heads, events, stats = rows[sid]
    center, axes = frame(source[ci.ACH])
    first = records[sid]["history"]["first_new"]
    tri = [p["face"] for p in first["faces"]]
    states = {}
    for step, before, after in replay(source, events, heads):
        if step["mesh"] == GL and step["iteration"] == 1 and step["master"] == ci.BELLIES[1]:
            if step["phase"] == "vertex":
                states["before"] = replace(s, V=before)
            if step["phase"] in ("vertex", "facet"):
                states[step["phase"]] = replace(s, V=after)
    states["final"] = current[GL]
    phase = first["event"]["step"]["phase"]
    focus = states[phase].V[s.F[tri]]
    x, level, z = (chord(*focus, first["measure"])-center) @ axes
    result = []
    for stage, gl in states.items():
        ids, seg = section((mm(gl)-center) @ axes, gl.F, level)
        pairs = sorted(positive(scan(gl)))
        points = section_folds(ids, seg, pairs)
        if stage == phase:
            require(len(points) and np.min(np.linalg.norm(points-[z, x], axis=1)) < 1e-6,
                    "trace-focus")
        cuts = {GL: seg}
        for k in ci.BELLIES[:2]:
            other = current[k]
            cuts[k] = section((mm(other)-center) @ axes, other.F, level)[1]
        result.append((cuts, points, len(pairs)))
    return level, (z-4.5, z+4.5, x-4., x+4.), result


def detail(batch, rows, records):
    fig = canvas(16, 8.9, "Первые самопересечения GL на первом проходе относительно GM",
                 "В каждой строке плоскость проходит через середину самого длинного отрезка в момент появления первых пар. Положение камеры неизменно в пределах строки.")
    for c, title in enumerate(("GL после SOL", "Вершины GL к GM", "Грани GL к GM", "Итог Float32")):
        fig.text(.24 + .208*c, .82, title, ha="center", weight="bold", color=INK, fontsize=11.5)
    for row, sid in enumerate(("key120", "key154")):
        y = .476 - .352*row
        level, limits, results = zoom_states(batch, rows, records, sid)
        fig.text(.035, y+.19, LABELS[1+row*2], color=INK, weight="bold", fontsize=11.5)
        fig.text(.035, y+.15, number(level)+" мм", color=SOFT, fontsize=10.5)
        for col, (cuts, points, count) in enumerate(results):
            x = .143 + col*.208
            ax = fig.add_axes((x, y+.052, .197, .272))
            draw(ax, cuts, points, limits, 1)
            fig.text(x+.098, y+.014, f"Пар на всей GL  ·  {count}", color=INK if not count else ACCENT,
                     fontsize=10, ha="center")
        line(fig, y-.013)
    fig.text(.035, .066, "Вершины и грани обозначают способы коррекции GL относительно уже зафиксированной GM. На каждом срезе показана только окрестность первых пар.",
             color=INK, fontsize=10.2)
    fig.text(.035, .033, "Первые три столбца построены по записанным состояниям Float64. Последний — сохранённый результат после всех итераций. Маркеры ограничены данным срезом.",
             color=SOFT, fontsize=10)
    return png(fig)
