"""Private plots from actual triangle sections. All labels and data are cap-relative."""
from io import StringIO
import csv

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.collections import LineCollection
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
import numpy as np

from v4_io import GL, HEADS, ci
from geometry import mm
from planes import frame
from profiles import LEVELS, distribution
from sections import COLORS, INK, LABELS, SOFT, TIMES, draw, png, section


def section_data(batch, rows, sid, state, h):
    source = batch.surfaces[sid]
    current, heads, _, _ = rows[sid]
    ctr, axes = frame(source[ci.ACH])
    cuts = {}
    for k in ci.BELLIES:
        s = source[k]
        if state == "F64" and k in HEADS:
            v = heads[k].V64*1000
        else:
            v = mm(s if state == "C" else current[k])
        cuts[k] = section((v-ctr) @ axes, s.F, h)[1]
    return cuts


def base(height, title, intro, overlay=False):
    fig = Figure(figsize=(16, height), dpi=150, facecolor="white")
    FigureCanvasAgg(fig)
    fig.text(.037, 1-.48/height, title, color=INK, fontsize=19, weight="bold")
    fig.text(.037, 1-.8/height, intro, color=SOFT, fontsize=11)
    legend = [Line2D([], [], lw=2.7, color=COLORS[k], label=label)
              for k, label in zip(ci.BELLIES, ("SOL  Камбаловидная", "GM  Медиальная головка",
                                               "GL  Латеральная головка"), strict=True)]
    if overlay:
        legend.append(Line2D([], [], lw=2.7, color="#a3adbb", label="Исходные GM и GL"))
    fig.legend(handles=legend, frameon=False, loc="upper left",
               bbox_to_anchor=(.03, 1-.86/height), ncol=len(legend),
               fontsize=10, columnspacing=2.5, labelcolor=INK)
    return fig


def divider(fig, y):
    fig.add_artist(Line2D([.032, .969], [y, y], transform=fig.transFigure, lw=.7, color="#dbe1e9"))


def value(x, percent=False):
    if x is None:
        return "н/д"
    return (f"{100*x:+.1f}%" if percent else f"{x:.2f}").replace(".", ",").replace("-", "−")


def matched(batch, rows, records):
    fig = base(15.4, "Пять записей C  ·  срезы на 40 и 60 мм от ахилла",
               "Одинаковые плоскости и масштаб до и после радиальной коррекции. Спереди — вверху, снаружи правой голени — справа.")
    combos = [("C", 40), ("F64", 40), ("C", 60), ("F64", 60)]
    for c, (kind, h) in enumerate(combos):
        x = .144+c*.205
        fig.text(x+.102, .891, ("Исходный C" if kind == "C" else "v4")+"   ·   "+str(h)+" мм",
                 fontsize=12, color=INK, ha="center", weight="bold")
        if kind == "F64":
            fig.add_artist(Rectangle((x, .082), .205, .793, transform=fig.transFigure,
                                     color="#f4f7fb", lw=0, zorder=-1))
    for r, sid in enumerate(ci.POSES):
        y = .722-r*.159
        fig.text(.035, y+.087, LABELS[r], fontsize=11, color=INK, weight="bold")
        fig.text(.035, y+.064, TIMES[r], color=SOFT, fontsize=10)
        for c, (kind, h) in enumerate(combos):
            x = .144+c*.205
            ax = fig.add_axes((x, y+.023, .205, .129))
            draw(ax, section_data(batch, rows, sid, kind, h), [], (-25, 25, -18, 18), 5)
            metrics = records[sid]["profiles"][kind][str(h)]["muscles"]
            for idx, (k, abbr) in enumerate(zip(HEADS, ("GM", "GL"), strict=True)):
                fig.text(x+.055+idx*.095, y+.007, abbr+"  "+value(metrics[k]["area_mm2"]),
                         ha="center", fontsize=9.6, weight="bold", color=COLORS[k])
        divider(fig, y-.005)
    fig.text(.036, .048, "Под каждым срезом указаны площади GM и GL в мм². Плоскости параллельны первому кольцу ACH. Геометрия C взята из исходных треугольников, v4 — из Float64.",
             color=INK, fontsize=10)
    fig.text(.036, .025, "На обоих уровнях контуры простые. Нулевая площадь перекрытия в плоскости среза не исключает межмышечных пересечений в других точках.",
             color=SOFT, fontsize=10)
    return png(fig)


def overview(batch, rows, records):
    sid = "key154"
    fig = base(12.6, "Нижний ключ 154  ·  где меняется площадь",
               "Цветные контуры показывают v4. Проценты — изменение площади относительно C. Масштаб одинаков внутри каждой строки.", True)
    sizes = ((-16.5, 16.5, -11, 9), (-23, 23, -15, 13), (-36, 36, -22, 22))
    for i, h in enumerate(LEVELS):
        r, c = divmod(i, 4)
        x, y = .035+c*.236, .627-r*.264
        ax = fig.add_axes((x, y+.023, .223, .184))
        raw = section_data(batch, rows, sid, "C", h)
        for k in HEADS:
            ax.add_collection(LineCollection(raw[k], colors="#a3adbb", linewidths=1.9,
                                             capstyle="round", clip_on=True))
        draw(ax, section_data(batch, rows, sid, "F64", h), [], sizes[r], 5 if r < 2 else 10)
        fig.text(x+.11, y+.220, f"{h} мм", color=INK, fontsize=12, weight="bold", ha="center")
        metrics = records[sid]["profiles"]["F64"][str(h)]["muscles"]
        for idx, (k, abbr) in enumerate(zip(HEADS, ("GM", "GL"), strict=True)):
            fig.text(x+.059+idx*.104, y+.002, abbr+"  "+value(metrics[k]["delta_rel"], True),
                     color=COLORS[k], weight="bold", ha="center", fontsize=10)
        if c == 3:
            divider(fig, y-.015)
    fig.text(.036, .047, "Площади сравниваются на тех же высотах от первого кольца ACH. Ориентация на всех срезах одинакова. Камбаловидная мышца сохраняет исходную форму.",
             color=INK, fontsize=10.2)
    fig.text(.036, .024, "В исходном C оболочки частично перекрывались. Изменение площади описывает форму модели. Физиологическую деформацию тканей по нему определить нельзя.",
             color=SOFT, fontsize=10)
    return png(fig)


def csv_profile(records):
    buf = StringIO(newline="")
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(("pose", "state", "height_mm", "muscle", "valid", "area_mm2",
                     "area_change_rel", "centroid_shift_mm", "three_muscle_union_mm2",
                     "union_change_rel", "sum_minus_union_mm2"))
    for sid in ci.POSES:
        profiles = records[sid]["profiles"]
        change = distribution(profiles)
        for stage in ("C", "F64", "F32"):
            for level in LEVELS:
                h = str(level)
                sample = profiles[stage][h]
                for name in ci.BELLIES:
                    info = sample["muscles"][name]
                    writer.writerow((sid, stage, level, name, info["valid"], info["area_mm2"],
                                     info["delta_rel"], info["centroid_shift_mm"],
                                     change[stage][h]["union_mm2"], change[stage][h]["delta_rel"],
                                     sample["overlap"]["excess_mm2"]))
    return buf.getvalue().encode()


def closeup(batch, rows, notes):
    """Separate the 3D extremum from the fixed 40 mm plane and show their locations."""
    fig = base(11.5, "Латеральная головка  ·  локальный излом",
               "Слева срез через середину ребра с наибольшим углом между соседними нормалями GL. Справа срез на 40 мм. Поле каждого окна 8 × 6 мм.")
    for i, text in enumerate(("C  ·  у ребра", "v4  ·  у ребра", "С  ·  40 мм", "v4  ·  40 мм")):
        fig.text(.247+i*.205, .852, text, ha="center", fontsize=11, weight="bold", color=INK)
    for i, sid in enumerate(("key120", "mid120_121", "key154")):
        y = .602-i*.24
        bend = notes[sid]["bend"][GL]
        patch = notes[sid]["gl"]["40"]["F64"]
        src = batch.surfaces[sid]
        ctr, axes = frame(src[ci.ACH])
        a, b = bend["shared"]
        corrected = rows[sid][1][GL].V64*1000
        x, h, z = ((corrected[a]+corrected[b])/2-ctr) @ axes
        fig.text(.033, y+.139, LABELS[i+1], fontsize=11, weight="bold", color=INK)
        fig.text(.033, y+.110, value(h)+" мм", fontsize=10, color=SOFT)
        fig.text(.033, y+.082, "у ребра", fontsize=10, color=SOFT)
        for c, state in enumerate(("C", "F64", "C", "F64")):
            left = .146+.205*c
            ax = fig.add_axes((left, y+.033, .195, .195))
            a0, b0 = (z, x) if c < 2 else patch["vertex"]
            cuts = section_data(batch, rows, sid, state, h if c < 2 else 40)
            draw(ax, cuts, [], (a0-4, a0+4, b0-3, b0+3), 1)
            if c < 2:
                label = value(bend["before_deg" if c == 0 else "peak_deg"])+"°"
                if c == 1:
                    ax.scatter([z], [x], color=INK, s=22, zorder=5)
            else:
                obs = notes[sid]["gl"]["40"][state]
                label = value(obs["inset_mm"])+" мм"
                if c == 3:
                    ax.plot(*np.array([obs["vertex"], obs["on_hull"]]).T, color=INK,
                            lw=2, marker="o", markersize=3.7, zorder=5)
            fig.text(left+.097, y+.006, label, ha="center", fontsize=10, color=INK)
        divider(fig, y-.008)
    fig.text(.034, .068, "Первые два столбца дают угол между нормалями одной и той же пары граней в пространстве. Точка отмечает середину ребра v4. В каждой паре окон рамка зафиксирована.",
             fontsize=10, color=INK)
    fig.text(.034, .042, "Справа указано наибольшее расстояние от вершины контура GL до границы его выпуклой оболочки. Отрезок показывает эту величину в v4.",
             fontsize=10, color=INK)
    fig.text(.034, .019, "Обе меры описывают форму поверхности. Они не задают допустимую глубину пересечения или степень сжатия мышцы.", fontsize=9.7, color=SOFT)
    return png(fig)
