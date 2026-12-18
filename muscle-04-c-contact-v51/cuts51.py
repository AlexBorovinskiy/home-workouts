"""Private diagnostic plates. The two cuts and the local ring projection are distinct."""
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
import numpy as np
from shapely.plotting import patch_from_polygon

from v51_io import GL, GM, ci, require
from planes51 import anatomy, frame, regions, sections
from profiles import LEVELS
from sections5 import COLOURS, INK, LABELS, SOFT, TIMES, axes, canvas, outline, png
from shape5 import polygons
from shape51 import states_for
from visibility51 import DRAW

PALETTE = {"C": "#3f5062", "v4": "#af5520", "v5": "#8a4b8e", "F64": "#006ea0"}
DASHES = {"C": "--", "v4": ":", "v5": "-.", "F64": "-"}
NAMES = dict(zip(DRAW, ("C", "v4", "v5", "v5.1"), strict=True))
PM, PL, LOSS = "#66b89b", "#58b7d9", "#e39172"


def legend():
    return [Line2D([], [], color=PALETTE[k], lw=2, label=NAMES[k], ls=DASHES[k]) for k in DRAW]


def matched(snapshots):
    handles = [Line2D([], [], color=COLOURS[k], lw=2.8, label=s)
               for k, s in zip(ci.BELLIES, ("SOL", "GM", "GL"), strict=True)]
    fig = canvas(23, 13.7, "Контуры на 40 и 60 мм   /   пять записей C",
                 "Авторские плоскости от обода ACH. Спереди вверху, снаружи правой голени справа. Одна сетка с шагом 5 мм.",
                 handles)
    gs = fig.add_gridspec(5, 8, left=.102, right=.976, top=.85, bottom=.067, wspace=.065, hspace=.14)
    for row, sid in enumerate(ci.POSES):
        states = snapshots[sid]
        for col, h in enumerate((40, 60)):
            pp = polygons(states, h, frame(states["C"][ci.ACH]))
            for i, mode in enumerate(DRAW):
                ax = fig.add_subplot(gs[row, 4*col+i])
                axes(ax, (25, 20), 5)
                for name, p in pp[mode].items():
                    require((np.abs(p.bounds) < [25, 20, 25, 20]).all(), "cut-bounds")
                    ax.fill(*p.exterior.xy, color=COLOURS[name], alpha=.09)
                    outline(ax, p, COLOURS[name])
                if row == 0:
                    ax.set_title(f"{h} мм   /   {NAMES[mode]}", fontsize=12, color=INK, weight="bold", pad=10)
                if i == col == 0:
                    cy = (ax.get_position().y0+ax.get_position().y1)/2
                    fig.text(.033, cy+.005, LABELS[row], color=INK, fontsize=11, weight="bold")
                    fig.text(.033, cy-.016, TIMES[row], color=SOFT, fontsize=10)
    fig.text(.033, .029, "Четыре разные позы и повтор ключа 154 при удержании. Сечения исходных треугольников без сглаживания.",
             fontsize=11, color=SOFT)
    return png(fig)


def sectors(states):
    handles = legend()+[Patch(facecolor=c, label=t) for c, t in
                        ((PM, "Прибавка сзади изнутри"), (PL, "Прибавка сзади снаружи"), (LOSS, "Потеря"))]
    fig = canvas(17, 18.8, "Куда смещается внешний контур   /   ключ 154",
                 "Плоскости ANATOMY. Числа показывают прибавку сзади в мм², сначала с медиальной стороны, затем с латеральной.",
                 handles)
    gs = fig.add_gridspec(4, 3, left=.037, right=.964, top=.9, bottom=.069, wspace=.1, hspace=.26)
    report, data = sections(states, anatomy(states["C"][ci.ACH]), True)
    for i, h in enumerate(LEVELS):
        ax = fig.add_subplot(gs[i//3, i%3])
        axes(ax, (40, 30), 5)
        ax.set_ylim(-20, 35)
        ax.set_yticks(np.arange(-20, 36, 5), labels=[""]*12)
        u = {k: data[h][k][1] for k in DRAW}
        c = u["C"]
        x, y = c.centroid.coords[0]
        ax.axhline(y, color="#adbbc5", lw=.95)
        ax.axvline(x, color="#adbbc5", lw=.95)
        split = regions(c)
        extra = u["F64"].difference(c)
        for area, color in ((extra.intersection(split["PM"]), PM), (extra.intersection(split["PL"]), PL),
                            (c.difference(u["F64"]), LOSS)):
            if not area.is_empty and area.area:
                ax.add_patch(patch_from_polygon(area, edgecolor="none", facecolor=color, alpha=.95))
        for stage in DRAW:
            x0, y0, x1, y1 = u[stage].bounds
            require(x0 > -40 and x1 < 40 and y0 > -20 and y1 < 35, "union-bounds")
            for p in getattr(u[stage], "geoms", [u[stage]]):
                outline(ax, p, PALETTE[stage], lw=1.15, ls=DASHES[stage])
                for hole in p.interiors:
                    ax.plot(*hole.xy, color=PALETTE[stage], lw=1.15, ls=DASHES[stage])
        g = report[str(h)]["F64"]["union"]["sectors_mm2"]["gain"]
        require(g["AM"] == g["AL"] == 0., "unplotted-gain")
        ax.set_title(f"{h} мм      +{g['PM']:.2f}   /   +{g['PL']:.2f}".replace(".", ","),
                     fontsize=12, color=INK, weight="bold")
    fig.text(.037, .033, "Оси проходят через центр площади объединения C на каждом уровне. Шаг 5 мм. Спереди вверху, снаружи справа. Заливка для v5.1 относительно C.",
             fontsize=10.8, color=SOFT)
    return png(fig)


def rings(states, measured):
    fig = canvas(16, 14.3, "Локальные кольца и грани   /   ключ 154",
                 "Точки отмечают одни и те же слоты. Числа показывают изменение площади веера относительно C для v5 и v5.1.",
                 legend())
    gs = fig.add_gridspec(3, 3, left=.04, right=.96, top=.868, bottom=.093, wspace=.1, hspace=.29)
    plane = frame(states["C"][ci.ACH])[1][:, [2, 0]]
    for i, (k, levels, slots) in enumerate(((GM, (70, 71, 72), (1, 2)),
                                            (GM, (72, 73, 74), (24, 25)),
                                            (GL, (71, 72, 73), (30, 31)))):
        raw = states["C"][k]
        fan = measured["shape"][k]["stages"]
        for j, level in enumerate(levels):
            idx = np.flatnonzero(raw.ids[:, 1] == level)
            require(np.array_equal(raw.ids[idx, 2], np.arange(32)), "ring-order")
            ax = fig.add_subplot(gs[i, j])
            axes(ax, (12, 8), 2)
            for mode in DRAW:
                points = 1000*(states[mode][k].V[idx].astype(float)-raw.C[level]) @ plane
                require((np.abs(points) < [12, 8]).all(), "ring-image-bounds")
                seq = np.vstack([points, points[0]])
                ax.plot(*seq.T, lw=1.65, color=PALETTE[mode], ls=DASHES[mode])
                ax.scatter(*points[list(slots)].T, color=PALETTE[mode], s=17, zorder=3)
                if k == GL:
                    ax.scatter(*points[3], marker="D", color=PALETTE[mode], s=17, zorder=3)
            s = f"{'GM' if k == GM else 'GL'}  {level}      "
            delta = (100*fan[l]["ring_delta_rel"][level-1] for l in ("v5", "F64"))
            s += " → ".join(f"{x:+.3f}%" if abs(x) >= .0005 else "≈ 0%" for x in delta)
            ax.set_title(s.replace(".", ",").replace("-", "−"), fontsize=12, color=INK, weight="bold")
    fig.text(.04, .052, "Сверху вниз   /   GM 1–2 у ребра 70–71, GM 24–25 у грани 4625, GL 30–31 у грани 4636. Ромб показывает слот 3 на GL.",
             fontsize=11, color=INK)
    fig.text(.04, .027, "Проекция вокруг центра кольца в базисе обода ACH с шагом 2 мм. Площадь веера вычислена в 3D. Сечения в фиксированных плоскостях измерены отдельно.",
             fontsize=10.5, color=SOFT)
    return png(fig)


def images(snapshots, measured):
    low = snapshots["key154"]
    return {"matched.png": matched(snapshots), "sectors.png": sectors(low),
            "rings.png": rings(low, measured["key154"])}
