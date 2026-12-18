"""Matched, private planar sections of actual stored C triangles. No mesh reconstruction."""
from io import BytesIO

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.collections import LineCollection
from matplotlib.figure import Figure
from matplotlib.lines import Line2D

from adapter import GM, GL, SOL, ci, require
from audit import SERIES
from geometry import mm
from pilot_data import surfaces


INK, SOFT, ACCENT = "#152e42", "#4f6173", "#b01b44"
COLORS = {SOL: "#00847b", GM: "#334bbb", GL: "#c45a0c"}
TITLES = ["Исходный C", "Метод 4c7bc2e", "Сдвиг 7 колец"]
LABELS = ["Стойка", "Ключ 120", "Между 120 и 121", "Ключ 154", "Удержание"]
TIMES = ["0 с", "1,169380 с", "1,176128 с", "2,00 с", "2,25 с"]


def aligned(s, pose, standing):
    """Use tibia rotation to express positions relative to this join in standing world axes."""
    def rot(p):
        return np.array(p["body_to_world"]["tibia"]).reshape(4, 4, order="F")[:3, :3]
    return (mm(s) - np.array(pose["profile"]["join"]) * 1000) @ rot(pose) @ rot(standing).T


def section(v, f, height):
    """Return original face indices and Z,X segments for a transverse Y plane."""
    require(not np.any(v[:, 1] == height), "plane-vertex")
    y = v[f, 1]
    ids = np.flatnonzero((y.min(1) < height) & (y.max(1) > height))
    tri = v[f[ids]]
    neighbors = np.roll(tri, -1, axis=1)
    cut = (tri[:, :, 1] < height) != (neighbors[:, :, 1] < height)
    start, end = tri[cut], neighbors[cut]
    t = (height - start[:, 1]) / (end[:, 1] - start[:, 1])
    points = start + t[:, None] * (end - start)
    return ids, points[:, [2, 0]].reshape(len(ids), 2, 2)


def section_folds(ids, segments, pairs):
    """Only mark strict in-plane crossings from already confirmed non-shared 3D pairs."""
    by_face = dict(zip(ids, segments, strict=True))
    points = []
    for i, j in pairs:
        if i not in by_face or j not in by_face:
            continue
        a, b = by_face[i]
        c, d = by_face[j]
        coeff = np.column_stack((b - a, c - d))
        if np.linalg.det(coeff) == 0:
            continue
        u, v = np.linalg.solve(coeff, c - a)
        if 0 < u < 1 and 0 < v < 1:
            points.append(a + u * (b - a))
    return np.array(points).reshape(-1, 2)


def panel(batch, results, folds, pose, stage, h):
    sid = pose["id"]
    row = surfaces(batch, results, stage, sid)
    cuts = {}
    for name in ci.BELLIES:
        s = row[name]
        data = aligned(s, pose, batch.manifest["poses"][0])
        ids, cuts[name] = section(data, s.F, h)
        if name == GL:
            pairs = folds[sid].get(stage + "/" + GL, {}).get("pairs", [])
            points = section_folds(ids, cuts[name], pairs)
    return cuts, points


def canvas(w, h, title, caption):
    fig = Figure(figsize=(w, h), dpi=150, facecolor="#ffffff")
    FigureCanvasAgg(fig)
    fig.text(.04, 1-.43/h, title, weight="bold", color=INK, fontsize=18)
    fig.text(.04, 1-.74/h, caption, color=SOFT, fontsize=10)
    legend = [Line2D([], [], color=COLORS[k], lw=2.3, label=label)
              for k, label in zip(ci.BELLIES, ["SOL  Камбаловидная", "GM  Медиальная головка",
                                              "GL  Латеральная головка"], strict=True)]
    legend.append(Line2D([], [], marker="o", markerfacecolor="none", markeredgecolor=ACCENT,
                         markeredgewidth=1.6, linestyle="", label="Самопересечение GL в срезе"))
    fig.legend(handles=legend, frameon=False, loc="upper left", bbox_to_anchor=(.032, 1-.82/h),
               ncol=4, handlelength=1.6, fontsize=9.5, labelcolor=INK, columnspacing=2.3)
    return fig


def draw(ax, cuts, points, limits, scale):
    x0, x1, y0, y1 = limits
    ax.set(xlim=(x0, x1), ylim=(y0, y1), aspect="equal")
    ax.set_axis_off()
    for name, lines in cuts.items():
        ax.add_collection(LineCollection(lines, colors=COLORS[name], linewidths=1.55,
                                         capstyle="round", clip_on=True))
    if len(points):
        ax.scatter(*points.T, s=54, facecolors="none", edgecolors=ACCENT, lw=1.4, zorder=5)
    x, y = x1 - (x1-x0)*.05, y0 + (y1-y0)*.07
    ax.plot([x-scale, x], [y, y], color=SOFT, lw=1.4, solid_capstyle="butt")
    ax.text(x-scale/2, y + (y1-y0)*.027, f"{scale:g} мм".replace(".", ","),
            color=SOFT, ha="center", va="bottom", fontsize=8)


def png(fig):
    buf = BytesIO()
    fig.savefig(buf, format="png", dpi=150, metadata={"Software": "MUSCLE-04 C pilot"})
    return buf.getvalue()


def overview(batch, results, audit, folds, probes):
    fig = canvas(13.4, 14.5, "Переход к ахиллу на пяти позах C",
                 "Поперечный срез на 17,5 мм выше узла. Спереди — вверху, снаружи правой голени — справа. Масштаб одинаковый.")
    for col, title in enumerate(TITLES):
        fig.text(.301 + .271*col, .889, title, ha="center", color=INK, weight="bold", fontsize=12)
    for row, pose in enumerate(batch.manifest["poses"]):
        y = .710 - .157*row
        fig.text(.04, y+.093, LABELS[row], fontsize=11, weight="bold", color=INK)
        fig.text(.04, y+.070, TIMES[row], fontsize=10, color=SOFT)
        for col, stage in enumerate(SERIES):
            x = .166 + .271*col
            ax = fig.add_axes((x, y+.020, .27, .130))
            cuts, points = panel(batch, results, folds, pose, stage, 17.5)
            draw(ax, cuts, points, (-15.5, 15.5, -8.7, 8.7), 5)
            q = audit["poses"][pose["id"]][stage]
            depth = max(m["max_mm"] for m in q["directed"].values())
            probe = max(m["max_mm"] for r in probes[pose["id"]][stage].values() for m in r.values())
            n = sum(m["both_transition"] for m in q["face_pairs"].values())
            nf = q["mesh"][GL]["self_crossings"]
            line = f"{depth:.4f}  /  {probe:.4f} мм     ·     {n}  /  {nf}".replace(".", ",")
            fig.text(x+.135, y+.002, line, ha="center", color=INK, fontsize=9.5)
        fig.add_artist(Line2D([.04, .962], [y-.011]*2, transform=fig.transFigure,
                              lw=.6, color="#dce4eb"))
    fig.text(.04, .043, "Слева — максимумы глубины на вершинах и в серединах рёбер или центрах граней. Справа — пары пересечений перехода и самопересечений GL.",
             color=INK, fontsize=9.6)
    fig.text(.04, .021, "Числа относятся ко всей позе. Срез построен по треугольникам Float32 в осях стойки. Синтетическая геометрия, обе коррекции требуют доработки.",
             color=SOFT, fontsize=9.3)
    return png(fig)


def detail(batch, results, audit, folds):
    fig = canvas(13.4, 8.25, "Складки латеральной головки в нижней позе",
                 "Ключ 154. Увеличен участок около трёх оболочек. Высота среза отсчитывается от узла в осях стойки. Вверху — передняя сторона.")
    for col, title in enumerate(TITLES):
        fig.text(.294 + .271*col, .804, title, ha="center", color=INK, weight="bold", fontsize=12)
    pose = batch.manifest["poses"][3]
    for row, h in enumerate((28.5, 37.5)):
        y = .483 - .330*row
        fig.text(.04, y+.149, f"{h:g} мм".replace(".", ","), fontsize=13, weight="bold", color=INK)
        fig.text(.04, y+.111, "выше узла", fontsize=10, color=SOFT)
        for col, stage in enumerate(SERIES):
            x = .159 + .271*col
            ax = fig.add_axes((x, y+.027, .27, .262))
            cuts, points = panel(batch, results, folds, pose, stage, h)
            bounds = (-4.2, 3.8, -8, -3.2) if row == 0 else (-4.2, 3.8, -9.4, -4.6)
            draw(ax, cuts, points, bounds, 1)
            for x0, y0 in points:
                require(bounds[0] < x0 < bounds[1] and bounds[2] < y0 < bounds[3], "fold-out-of-view")
            fig.text(x+.135, y, f"Пересечений GL в срезе — {len(points)}",
                     ha="center", color=INK, fontsize=9.5)
        fig.add_artist(Line2D([.04, .962], [y-.022]*2, transform=fig.transFigure,
                              lw=.6, color="#dce4eb"))
    counts = [audit["poses"]["key154"][stage]["mesh"][GL]["self_crossings"] for stage in SERIES]
    fig.text(.04, .077, f"Во всей оболочке GL число самопересечений несмежных пар граней меняется от {counts[0]} до {counts[1]} и {counts[2]} соответственно.",
             color=INK, fontsize=10)
    fig.text(.04, .037, "Обведены точки пересечения срезов двух граней GL без общих вершин. Соседние отметки могут накладываться друг на друга.",
             color=SOFT, fontsize=9.5)
    return png(fig)
