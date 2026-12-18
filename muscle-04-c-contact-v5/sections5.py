"""Matched sections and local ring traces for the restricted review package."""
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
import numpy as np
from shapely import union_all
from shapely.plotting import patch_from_polygon

from v5_io import GL, GM, HEADS, SOL, ci, coords, require
from planes import frame
from profiles import LEVELS
from sections import INK, LABELS, SOFT, TIMES, png
from shape5 import polygons, states_for

COLOURS = {SOL: "#00796f", GM: "#aa2948", GL: "#be6409"}
GAIN, LOSS = "#39ad8d", "#de9575"
MAIN = {"C": "#525e6d", "v4": "#b64b1e", "F64": "#006fa3"}


def canvas(w, h, title, sub, legend):
    fig = Figure(figsize=(w, h), dpi=150, facecolor="white")
    FigureCanvasAgg(fig)
    fig.text(.033, 1-.42/h, title, color=INK, weight="bold", fontsize=19)
    fig.text(.033, 1-.74/h, sub, color=SOFT, fontsize=11)
    fig.legend(handles=legend, ncols=len(legend), fontsize=11, labelcolor=INK, frameon=False,
               loc="upper left", bbox_to_anchor=(.026, 1-.87/h), borderaxespad=0.)
    return fig


def axes(ax, limits, step):
    x, y = limits
    ax.set_xlim(-x, x)
    ax.set_ylim(-y, y)
    ax.set_xticks(np.arange(-x, x+.01, step))
    ax.set_yticks(np.arange(-y, y+.01, step))
    ax.set_xticklabels([])
    ax.set_yticklabels([])
    ax.tick_params(length=0)
    ax.set_aspect("equal")
    ax.set_axisbelow(True)
    ax.grid(color="#e2e9ee", lw=.6)
    for sp in ax.spines.values():
        sp.set_visible(False)


def outline(ax, p, color, lw=1.5, ls="-"):
    ax.plot(*p.exterior.xy, color=color, lw=lw, ls=ls)


def matched(batch, rows4, rows5):
    handles = [Line2D([], [], color=COLOURS[k], lw=2.8, label=s)
               for k, s in zip(ci.BELLIES, ("SOL", "GM", "GL"), strict=True)]
    fig = canvas(19, 13.8, "Что меняется на 40 и 60 мм от общего торца",
                 "Фиксированные плоскости от обода ACH. Спереди вверху, снаружи правой голени справа. Шаг сетки 5 мм. Масштаб общий.",
                 handles)
    gs = fig.add_gridspec(5, 6, left=.118, right=.972, top=.85, bottom=.067, wspace=.07, hspace=.12)
    for row, sid in enumerate(ci.POSES):
        source = batch.surfaces[sid]
        states = states_for(source, rows4[sid], rows5[sid])
        for col, h in enumerate((40, 60)):
            pp = polygons(states, h, frame(source[ci.ACH]))
            for i, k in enumerate(("C", "v4", "F64")):
                ax = fig.add_subplot(gs[row, 3*col+i])
                axes(ax, (25, 20), 5)
                for name, s in pp[k].items():
                    ax.fill(*s.exterior.xy, color=COLOURS[name], alpha=.09)
                    outline(ax, s, COLOURS[name])
                if row == 0:
                    ax.set_title(f"{h} мм   /   {('C','v4','v5')[i]}", fontsize=12, color=INK, weight="bold", pad=10)
                if i == col == 0:
                    cy = (ax.get_position().y0+ax.get_position().y1)/2
                    fig.text(.033, cy+.005, LABELS[row], color=INK, fontsize=11, weight="bold")
                    fig.text(.033, cy-.016, TIMES[row], color=SOFT, fontsize=10)
    fig.text(.033, .029, "Четыре разные позы и повтор ключа 154 при удержании. Контуры получены на исходных треугольниках без сглаживания.",
             fontsize=11, color=SOFT)
    return png(fig)


def union_sheet(states, comparison):
    legend = [Line2D([], [], color=c, lw=2, label=s, ls=ls)
              for c, s, ls in ((MAIN["C"], "Объединение C", "--"), (MAIN["v4"], "v4", ":"), (MAIN["F64"], "v5", "-"))]
    legend += [Patch(facecolor=GAIN, label="v5 вне C"), Patch(facecolor=LOSS, label="Часть C вне v5")]
    fig = canvas(16, 18.2, "Внешний контур трёх брюшек   /   ключ 154",
                 "Площади прибавки и потери указаны раздельно в мм². Внутреннее перекрытие исходных брюшек в объединении считается один раз.",
                 legend)
    gs = fig.add_gridspec(4, 3, left=.036, right=.964, top=.895, bottom=.069, wspace=.1, hspace=.26)
    for i, h in enumerate(LEVELS):
        raw = polygons(states, h, frame(states["C"][ci.ACH]))
        u = {name: union_all(list(poly.values())) for name, poly in raw.items()}
        ax = fig.add_subplot(gs[i//3, i%3])
        axes(ax, (35, 25), 5)
        for area, color in ((u["F64"].difference(u["C"]), GAIN), (u["C"].difference(u["F64"]), LOSS)):
            if not area.is_empty:
                ax.add_patch(patch_from_polygon(area, edgecolor="none", facecolor=color, alpha=.8))
        for stage, dash in (("C", "--"), ("v4", ":"), ("F64", "-")):
            for area in getattr(u[stage], "geoms", [u[stage]]):
                outline(ax, area, MAIN[stage], lw=1.3, ls=dash)
        r = comparison["planes"]["F64"][str(h)]["union"]
        label = f"{h} мм      +{r['gain_mm2']:.2f}     −{r['loss_mm2']:.2f}".replace(".", ",")
        ax.set_title(label, fontsize=12, color=INK, weight="bold")
    fig.text(.036, .033, "Шаг сетки 5 мм. Уровни от торца ACH, спереди вверху, снаружи справа. Суммарное изменение равно разности двух площадей.",
             fontsize=10.5, color=SOFT)
    return png(fig)


def ring_sheet(states, row, comparison):
    colours = {**MAIN, "shrink": "#698043"}
    legend = [Line2D([], [], color=colours[k], lw=2, label=t, ls=dash)
              for k, t, dash in (("C", "C", "--"), ("v4", "v4", ":"), ("shrink", "v5 после сжатия", "-."), ("F64", "v5 итог", "-"))]
    fig = canvas(15, 10.8, "Локальные кольца   /   ключ 154",
                 "Проекция вокруг своего центра в базисе обода ACH. Шаг 2 мм. Маркеры на тех же слотах во всех состояниях.",
                 legend)
    gs = fig.add_gridspec(2, 3, left=.04, right=.96, top=.825, bottom=.092, wspace=.1, hspace=.27)
    plane = frame(states["C"][ci.ACH])[1][:, [2, 0]]
    for r, k in enumerate(HEADS):
        raw = states["C"][k]
        fields, = [logs for e, _, logs in row[2] if e["mesh"] == k]
        values = {label: states[label][k].V.astype(float) for label in MAIN}
        values["shrink"] = coords(raw, fields[0])
        for c, level in enumerate((70, 71, 74)):
            idx = np.flatnonzero(raw.ids[:, 1] == level)
            ax = fig.add_subplot(gs[r, c])
            axes(ax, (12, 8), 2)
            for stage, dash in (("C", "--"), ("v4", ":"), ("shrink", "-."), ("F64", "-")):
                points = 1000*(values[stage][idx]-raw.C[level]) @ plane
                require((np.abs(points) < [12, 8]).all(), "ring-image-bounds")
                seq = np.vstack([points, points[0]])
                ax.plot(*seq.T, lw=1.8, color=colours[stage], ls=dash)
                focus = points[1:3] if k == GM else points[16:20]
                ax.scatter(*focus.T, color=colours[stage], s=14, zorder=3)
            fan = comparison["shape"][k]["stages"]
            text = f"{'GM' if k == GM else 'GL'}  {level}     {100*fan['v4']['ring_delta_rel'][level-1]:+.2f}%  →  {100*fan['F64']['ring_delta_rel'][level-1]:+.2f}%"
            ax.set_title(text.replace(".", ",").replace("-", "−"), fontsize=12, color=INK, weight="bold")
    fig.text(.04, .04, "В заголовках изменение площади веера относительно C для v4 и v5. Маркеры GM 1–2, GL 16–19. Срезы в фиксированных плоскостях измерены отдельно.",
             fontsize=10.2, color=SOFT)
    return png(fig)


def images(batch, rows4, rows5, comparison):
    k = "key154"
    states = states_for(batch.surfaces[k], rows4[k], rows5[k])
    return {"matched.png": matched(batch, rows4, rows5),
            "union.png": union_sheet(states, comparison[k]),
            "rings.png": ring_sheet(states, rows5[k], comparison[k])}
