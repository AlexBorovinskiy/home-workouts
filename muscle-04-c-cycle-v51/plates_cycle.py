"""Private matched diagnostic stills and time plots. Every point is a recorded sample."""
from io import BytesIO
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw

from cycle_io import GM, GL, HEADS, ci, require
from focus_cycle import camera
from geometry import mm
from timeline import HALVES
from views5 import INK, MUTED, font, image, kernel, projection

TITLE = {GM: "GM", GL: "GL"}
PHASE = {"down": "Спуск", "up": "Подъём"}
PALETTE = {GM: "#a74745", GL: "#00736c"}


def png(pic):
    data = BytesIO()
    pic.save(data, "PNG")
    return data.getvalue()


def view(render, study, item, phase):
    rec = item["step"]
    a, b, k, i = [rec[x] for x in ("left", "right", "head", "peak_change_id")]
    ring, slot = rec["label"]
    at, eye = camera(study, a, b, k, i)
    times = [study.poses[s]["time"] for s in (a, b)]
    w, h = 420, 380
    pad, top, gap = 52, 182, 14
    width = 2*pad+4*w+3*gap
    height = top+2*(h+60)+146
    pic = Image.new("RGB", (width, height), "white")
    ink = ImageDraw.Draw(pic)
    ink.text((pad, 22), f"{PHASE[phase]}   /   {TITLE[k]}   /   кольцо {ring}, слот {slot}   /   ID {i}",
             INK, font(36, True))
    ink.text((pad, 79), f"Максимум изменения поправки на уточнённой сетке   ·   "
             f"{1e6*rec['dt_s']:.3f} мкс между пробами   ·   одна радиальная камера и свет",
             MUTED, font(23))
    for j, (mode, sid) in enumerate((("C", a), ("C", b), ("F64", a), ("F64", b))):
        x = pad+j*(w+gap)
        title = "C" if mode == "C" else "v5.1"
        ink.text((x+w//2, top-32), f"{title}   /   {times[j%2]:.10f} с", INK, font(22, True), "mm")
        for row, (names, fov) in enumerate((([k], 26.), (ci.NAMES, 44.))):
            y = top+row*(h+60)
            state = study.states[sid][mode]
            pic.paste(image(render, state, names, at, eye, fov, (w, h)), (x, y))
            draw_at = ((mm(state[k])[i]-at) @ projection(eye))[:2] * (h/fov)
            u, v = np.array([x+w/2, y+h/2])+draw_at
            for radius, color in ((16, "white"), (14, INK)):
                ink.ellipse((u-radius, v-radius, u+radius, v+radius), outline=color, width=2)
            ink.rounded_rectangle((x+12, y+h-46, x+126, y+h-10), radius=7, fill="white")
            end = x+19+round(3*h/fov)
            ink.line((x+19, y+h-27, end, y+h-27), fill=INK, width=3)
            ink.text((end+8, y+h-28), "3 мм", INK, font(17), "lm")
            visible = item["modes"][mode]["visibility"][j%2]["assembled" if row else "isolated"]
            text = "Сборка" if row else TITLE[k]
            ink.text((x, y+h+12), f"{text}   ·   видны центры {visible} из {len(item['faces'])} граней",
                     MUTED, font(19))
    y = height-142
    ink.line((pad, y, width-pad, y), fill="#c2d2d8", width=2)
    ink.text((pad, y+17), f"Перемещение ID   /   C  {rec['raw_at_change_mm']:.6f} мм      "
             f"v5.1  {rec['final_at_change_mm']:.6f} мм      "
             f"Изменение поправки  {rec['peak_change_mm']:.6f} мм", INK, font(24, True))
    ink.text((pad, y+59), f"Поворот нормали соседней грани до {item['modes']['F64']['angle_deg']:.2f}°"
             f"   ·   в C до {item['modes']['C']['angle_deg']:.2f}°"
             "   ·   круг отмечает проекцию ID даже при перекрытии.", MUTED, font(21))
    ink.text((pad, y+97), "Сверху головка отдельно, снизу SOL, GM, GL и ACH. Поля по высоте 26 и 44 мм. "
             "Цвет и свет служат для проверки формы.", MUTED, font(21))
    return png(pic)


def profile(study, cases):
    """Same conventional ID in the same order across each original time interval."""
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    fig = Figure(figsize=(14.4, 9.8), dpi=136)
    FigureCanvasAgg(fig)
    fig.subplots_adjust(left=.076, right=.969, bottom=.104, top=.834, wspace=.17, hspace=.47)
    fig.text(.05, .943, "Момент переключения компенсации", fontsize=23, color=INK, weight="bold")
    fig.text(.05, .900, "Радиальная поправка относительно C на одном ID. Выбраны максимумы уточнённой сетки. "
             "Каждая точка взята из расчёта.", fontsize=12, color=MUTED)
    for index, (phase, _) in enumerate(HALVES):
        for j, k in enumerate(HEADS):
            ax = fig.add_subplot(2, 2, 2*index+j+1)
            r = cases[phase+"_"+k]["step"]
            a, b, i = r["left"], r["right"], r["peak_change_id"]
            center = (study.poses[a]["time"]+study.poses[b]["time"])/2
            times, shifts, mask = [], [], []
            for s, p in study.poses.items():
                if abs(p["time"]-center) > .024:
                    continue
                times.append(1000*(p["time"]-center))
                source = study.batch.surfaces[s][k]
                c = source.C[source.ids[i, 1]]
                value = study.heads[s][k].V64[i]
                shifts.append((np.linalg.norm(value-c)-np.linalg.norm(source.V[i]-c))*1000)
                mask.append(study.heads[s][k].contact[i])
            x, y, active = map(np.asarray, (times, shifts, mask))
            ax.set_title(f"{PHASE[phase]}    /    {TITLE[k]}    {r['label'][0]} · {r['label'][1]}"
                         f"    /    t₀ = {center:.8f} с", loc="left", fontsize=13, pad=9, color=INK)
            ax.axvline(0, lw=1, color="#9cacb3", ls="--")
            ax.axhline(0, lw=.8, color="#a4b6bb")
            signs = np.sign(x)
            scale = np.min(np.abs(x[signs != 0]))
            ax.set_xscale("symlog", linthresh=scale)
            for selected, label, color, marker in ((~active, "вне маски сжатия", "#00736c", "o"),
                                                    (active, "в маске сжатия", "#b54036", "s")):
                ax.scatter(x[selected], y[selected], s=46, color=color, marker=marker,
                           label=label, edgecolors="white", linewidth=.65, zorder=4)
            ticks = np.array([-10, -1, -.1, 0, .1, 1, 10], float)
            ticks = ticks[(np.abs(ticks) >= scale) | (ticks == 0)]
            ax.set_xticks(ticks, labels=[f"{v:g}" for v in ticks])
            ax.set_xlim(-26, 26)
            ax.set_ylabel("смещение по радиусу, мм", color=MUTED, fontsize=10)
            ax.set_xlabel("время от середины пары, мс", color=MUTED, fontsize=10)
            ax.set_axisbelow(True)
            ax.grid(axis="y", lw=.6, color="#dae4e9")
            ax.tick_params(axis="both", which="minor", length=0)
            ax.tick_params(which="major", colors=MUTED)
            for spine in ax.spines.values():
                spine.set_visible(False)
    handles, labels = ax.get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower left", bbox_to_anchor=(.045, .011),
               ncol=2, frameon=False, fontsize=12)
    fig.text(.47, .034, "Шкала времени симметрично-логарифмическая с линейным центром.",
             color=MUTED, fontsize=11)
    out = BytesIO()
    fig.savefig(out, format="png")
    return out.getvalue()


def overview(study):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    fig = Figure(figsize=(14.4, 9.8), dpi=136)
    FigureCanvasAgg(fig)
    fig.subplots_adjust(left=.073, right=.965, bottom=.092, top=.841, hspace=.49)
    fig.text(.05, .944, "Полный набор ключей и проверочные пробы", fontsize=22, color=INK, weight="bold")
    fig.text(.05, .899, "Серое поле отмечает удержание от 2 до 2,5 с. Изменение поправки вычислено по одному и тому же ID, "
             "затем взят максимум по головке.", fontsize=11.8, color=MUTED)
    time = np.array([p["time"] for p in study.poses.values()])
    sets = study.temporal["F64"]
    for row, tag in enumerate(("keys", "samples", "depth")):
        ax = fig.add_subplot(3, 1, row+1)
        ax.axvspan(2., 2.5, lw=0, color="#e7eeef")
        if row < 2:
            for k in HEADS:
                seq = [p for p in sets[tag] if p["head"] == k]
                # The 154→155 step moves only after holdUntil. Do not place
                # this key-to-key increment in the middle of the stationary hold.
                abscissa = []
                for r in seq:
                    begin = study.poses[r["left"]]["time"]
                    if (r["left"], r["right"]) == ("k154", "k155"):
                        begin = study.poses["h5"]["time"]
                    abscissa.append((begin+study.poses[r["right"]]["time"])/2)
                ax.scatter(abscissa, [r["peak_change_mm"] for r in seq], color=PALETTE[k],
                           label=TITLE[k], s=22 if row == 0 else 13, alpha=.78, edgecolors="none")
            title = ("Изменение поправки за шаг между соседними ключами",
                     "Изменение поправки за шаг с учётом промежуточных проб")[row]
        else:
            for prec, col, mark, size in (("F32", "#af612c", "s", 23), ("F64", "#193f59", "o", 10)):
                ax.scatter(time, [study.audit[sid]["states"][prec]["max_depth_mm"] for sid in study.poses],
                           label=prec, color=col, marker=mark, s=size, alpha=.78, edgecolors="none")
            title = "Глубина по всем шести направлениям, максимум на пробах поверхности"
        ax.set_title(title, loc="left", fontsize=13, weight="bold", color=INK, pad=9)
        ax.set_ylabel("мм", color=MUTED)
        ax.set_xticks(np.arange(0, time[-1]+.1, .5))
        ax.set_xlim(-.025, time[-1]+.025)
        ax.set_ylim(-.035*ax.get_ylim()[1], 1.04*ax.get_ylim()[1])
        ax.tick_params(axis="both", colors=MUTED)
        ax.legend(loc="upper center", ncol=2, frameon=False, markerscale=1.5)
        ax.set_axisbelow(True)
        ax.grid(axis="y", lw=.6, color="#dae4e9")
        for spine in ax.spines.values():
            spine.set_visible(False)
    ax.set_xlabel("время C, с", color=MUTED)
    fig.text(.05, .018, "Сверху шаги Float64 показаны в середине интервала движения. Для ключей 154–155 отсчёт с 2,5 с. "
             "Снизу — сами пробы.", color=MUTED, fontsize=11)
    out = BytesIO()
    fig.savefig(out, format="png")
    return out.getvalue()


def plots(study, focus, boundaries):
    cases = focus["samples"]
    files = {"timeline.png": overview(study), "peaks.png": profile(study, cases)}
    files["rings.png"] = ring_views(study, cases)
    with TemporaryDirectory() as tmp:
        render = kernel(tmp)
        files["switches.png"] = switch_views(render, study, boundaries["F64"])
        for phase, _ in HALVES:
            for k in HEADS:
                files[f"{phase}-{TITLE[k]}.png"] = view(render, study, cases[phase+"_"+k], phase)
    return files


def ring_views(study, cases):
    """Orthogonal projection on one fixed radial-tangential plane, in actual mm."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from views5 import unit
    fig = Figure(figsize=(14.4, 9.9), dpi=140)
    FigureCanvasAgg(fig)
    fig.subplots_adjust(left=.065, right=.97, bottom=.126, top=.83, wspace=.18, hspace=.41)
    fig.text(.05, .943, "Как меняется кольцо при смене маски", fontsize=23, color=INK, weight="bold")
    fig.text(.05, .897, "Семь соседних слотов в общей плоскости радиуса и касательной. Обе оси в миллиметрах. "
             "Крупная отметка показывает ID максимума.", fontsize=12, color=MUTED)
    for index, (phase, _) in enumerate(HALVES):
        for j, k in enumerate(HEADS):
            ax = fig.add_subplot(2, 2, 2*index+j+1)
            step = cases[phase+"_"+k]["step"]
            a, b, i = step["left"], step["right"], step["peak_change_id"]
            ring, slot = step["label"]
            base = study.states[a]["C"][k]
            ids = np.array([np.flatnonzero((base.ids[:, 1] == ring) &
                                            (base.ids[:, 2] == (slot+delta) % 32)).item()
                            for delta in range(-3, 4)])
            require(ids[3] == i, "profile-id")
            at, eye = camera(study, a, b, k, i)
            width = mm(base)[ids[4]]-mm(base)[ids[2]]
            tx = unit(width-eye*(eye @ width))
            basis = np.column_stack((tx, eye))
            for n, (mode, sid, label, color, style) in enumerate((
                    ("C", a, "C в первой пробе", "#536c7a", "-"),
                    ("C", b, "C во второй", "#91a4af", "--"),
                    ("F64", a, "v5.1 в первой", "#00736c", "-"),
                    ("F64", b, "v5.1 во второй", "#b54036", "--"))):
                v = (mm(study.states[sid][mode][k])[ids]-at) @ basis
                ax.plot(*v.T, ls=style, marker="o", ms=4, lw=2, color=color, label=label)
                ax.scatter(*v[3], s=90 if n != 3 else 52, zorder=4, color=color,
                           edgecolors="white", linewidth=.75)
            ax.set_title(f"{PHASE[phase]}   /   {TITLE[k]}   {ring} · {slot}"
                         f"   /   шаг ID {step['final_at_change_mm']:.4f} мм", loc="left", fontsize=13,
                         color=INK, pad=10)
            ax.set_aspect("equal", adjustable="datalim")
            ax.set_ylabel("вдоль радиуса ID, мм", fontsize=10, color=MUTED)
            ax.set_xlabel("вдоль касательной, мм", fontsize=10, color=MUTED)
            ax.set_axisbelow(True)
            ax.grid(lw=.6, color="#dae4e9")
            ax.tick_params(colors=MUTED)
            for spine in ax.spines.values():
                spine.set_visible(False)
    handles, labels = ax.get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", bbox_to_anchor=(.5, .045), ncol=4,
               frameon=False, fontsize=12)
    fig.text(.05, .021, "Начало координат в середине двух исходных положений ID. При совпадении линий "
             "последняя линия перекрывает предыдущую. Шаг ID измерен в 3D.", color=MUTED, fontsize=11)
    out = BytesIO()
    fig.savefig(out, format="png")
    return out.getvalue()


def switch_views(render, study, pairs):
    """Four surfaces only. Same camera for the two measured times in each row."""
    rows = []
    for item in pairs["changes"]:
        step = item["step"]
        label = "Включение" if item["right_count"] else "Выключение"
        rows.append((label+" "+TITLE[step["head"]], step))
    for side, label in (("right", "Перед удержанием"), ("left", "После удержания")):
        selected = [s for s in pairs["hold_edges"] if s[side] in ("k154", "h5")]
        rows.append((label, max(selected, key=lambda s: s["peak_change_mm"])))
    rows.sort(key=lambda item: study.poses[item[1]["left"]]["time"])
    w, h, margin, space, top = 381, 225, 44, 12, 170
    width = 2*margin+4*w+3*space
    pic = Image.new("RGB", (width, top+len(rows)*(h+52)+70), "white")
    ink = ImageDraw.Draw(pic)
    ink.text((margin, 17), "Начало и конец коррекции   /   края удержания", INK, font(32, True))
    ink.text((margin, 66), "SOL, GM, GL и ACH. Общий ракурс и свет внутри строки. Камера сзади и снаружи. "
             "Высота поля 44 мм.", MUTED, font(21))
    for j, label in enumerate(("C   /   раньше", "C   /   позже", "v5.1   /   раньше", "v5.1   /   позже")):
        ink.text((margin+j*(w+space)+w/2, top-45), label, INK, font(22, True), "mm")
    for row, (title, r) in enumerate(rows):
        y = top+row*(h+52)
        a, b, k, i = (r[tag] for tag in ("left", "right", "head", "peak_change_id"))
        at = np.mean([mm(study.states[s]["C"][k])[i] for s in (a, b)], axis=0)
        for j, (mode, sid) in enumerate((("C", a), ("C", b), ("F64", a), ("F64", b))):
            thumb = image(render, study.states[sid][mode], ci.NAMES, at, [-1, 0, 1], 44., (w, h))
            pic.paste(thumb, (margin+j*(w+space), y))
        text = (f"{title}    /    {study.poses[a]['time']:.9f} → {study.poses[b]['time']:.9f} с"
                f"    /    {TITLE[k]}   ID {i}    /    изменение поправки {r['peak_change_mm']:.6f} мм")
        ink.text((margin, y+h+8), text, INK, font(20))
    ink.text((margin, pic.height-46), "Для краёв удержания выбрана головка с большим изменением. "
             "Полный список измерений обеих головок есть в отчёте.", MUTED, font(19))
    return png(pic)
