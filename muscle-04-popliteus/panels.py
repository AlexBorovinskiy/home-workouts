"""Identical standing cut planes and scale in the browser, vector plate and CSV."""
import csv
import io
from xml.etree import ElementTree as ET

import numpy as np

from build import require
from flexors import FDL, FHL
import plate
from plate import centre, outline, TYPE
from popliteus import POP
from sections import (area, section, label, box, polyline, origin, W, H, SCALE, FONT,
                      INK, MUTED, TEAL, KINDS, PL, PB, EDL, EHL)

BEFORE, AFTER = TRACKS = ("B+", "B+POP")
TITLE = ("ДО  /  B+", "ПОСЛЕ  /  B+ с POP")
LEVELS = (10, 25, 50, 75)
NAMES = ("Дополнительный проксимальный", "Проксимальный", "Средний", "Дистальный")
GOLD, BROWN = "#eba81e", "#86520b"
# First digit is the *graphic* profile at the extra level. The three
# original columns are unchanged. At 10% the SOL, TA and EDL cuts cross
# their light proximal transitions. These are not tissue segmentations.
PROXIMAL = {"tibia": "K", "fibula": "K", "gastroc_med": "B", "gastroc_lat": "B",
            "soleus": "M", "tibialis_ant": "M", EDL: "M"}
PARTS = {name: (code, desc, color, PROXIMAL.get(name, "-")+schedule)
         for name, (code, desc, color, schedule) in plate.PARTS.items()}
PARTS[POP] = ("POP", "Подколенная мышца", GOLD, "B---")


def guide(edges, y, knee):
    intersections = []
    for p in np.asarray(edges).transpose(1, 0, 2):
        k = np.searchsorted(-p[:, 1], -y)
        if not 0 < k < len(p):
            continue
        a, b = p[k-1], p[k]
        intersections.append(((a+(y-a[1])/(b[1]-a[1])*(b-a)-knee)*1000)[[2, 0]])
    require(len(intersections) in (0, 2), "partial anterior/lateral guide")
    return np.array(intersections)


def analyze(bones, dump, knee, old, svg):
    ty = bones["tibia"][0][:, 1]
    shapes = {k: (np.reshape(d["points"], (-1, 3)), np.reshape(d["faces"], (-1, 3)))
              for k, d in dump["shells"].items()}
    shapes.update(bones)
    require(set(shapes) == set(PARTS), "plate inventory")
    prior = {d["percent"]: d for d in old["data"]}
    groups = {int(g.get("data-level")): g for g in ET.fromstring(svg).findall("{*}g[@data-track='B+']")}
    require(set(groups) == set(prior) == set(LEVELS[1:]), "B+ reference panels")
    cuts = []
    for i, pct in enumerate(LEVELS):
        y = float(ty.max() - (pct/100)*np.ptp(ty))
        after = {}
        for name, (v, ix) in shapes.items():
            code, _, _, schedule = PARTS[name]
            loops = section(v, ix, y, knee)
            a = area(loops)
            require((schedule[i] == "-") == (not loops) and (not loops or a > 0), "unexpected cut " + code)
            after[name] = dict(code=code, loops=loops, area=a, kind=schedule[i])
        before = {k: item for k, item in after.items() if k != POP}
        divider = guide(dump["divider"], y, knee)
        require(bool(len(divider)) == (i > 0), "guide extent")
        if i:
            ref = prior[pct]
            require(y == ref["worldY_m"], "B+ slice height")
            for name, d in before.items():
                original = ref[BEFORE][name]
                require(original["area_mm2"] == round(d["area"], 5) and
                        original["display"] == KINDS[d["kind"]], "B+ area or style " + name)
            old_paths = {p.get("data-part"): p.get("d") for p in groups[pct].findall("{*}path[@data-part]")}
            new_paths = {p["code"]: outline(p["loops"]) for p in before.values() if p["loops"]}
            require(old_paths == new_paths, "B+ contour paths")
        else:
            # Relative order of this drawing only. No clinical landmarks.
            pop, tib, fib, sol = [centre(after[k]) for k in (POP, "tibia", "fibula", "soleus")]
            require(sol[1] < pop[1] < tib[1] and pop[0] < fib[0], "posterior drawing order")
        cuts.append(dict(y=y, percent=pct, divider=divider, **{BEFORE: before, AFTER: after}))
    return cuts


def summary(cuts):
    levels = []
    for cut in cuts:
        level = dict(percent=cut["percent"], worldY_m=cut["y"], additional=cut["percent"] == 10)
        for v in TRACKS:
            level[v] = {k: dict(code=d["code"], display=KINDS[d["kind"]], area_mm2=round(d["area"], 5))
                        for k, d in cut[v].items()}
        levels.append(level)
    return dict(frame=0, time_s=0, side="R", level="Ymax - f*(Ymax - Ymin), right tibia in standing world",
                orientation="anterior +X up, lateral +Z right", graphicUnitsPerMm=SCALE, scaleBarMm=20,
                area="individual graphic contours, including transition/tendon styling, no tissue inference",
                registration=None, data=levels)


def csv_bytes(report):
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    writer.writerow(["level_pct", "world_Y_m", "version", "mesh", "code", "graphic_type", "area_mm2"])
    for cut in report["data"]:
        for v in TRACKS:
            for name, (code, *_) in PARTS.items():
                d = cut[v].get(name)
                writer.writerow([cut["percent"], cut["worldY_m"], v, name, code,
                                 d["display"] if d else "not_modelled", d["area_mm2"] if d else None])
    return out.getvalue().encode()


def anchors(cut):
    if cut["percent"] != 10:
        # Same label anchors as B+, including its centred TP.
        yield from plate.anchors(cut)
        return
    # Reserve the POP label slot even when POP is off. Keep all shared
    # marks in the exact same pixel positions for the proximal pair.
    for side, names in enumerate((("tibia", POP, "gastroc_med"),
                                  ("tibialis_ant", EDL, "fibula", "soleus", "gastroc_lat"))):
        prev = 27
        for name in names:
            ring = origin(cut[AFTER][name]["loops"][0])
            x, y = ring[np.argmax(ring[:, 0]*(1 if side else -1))]
            slot = max(prev+35, y)
            yield side, name, slot, y, x
            prev = slot


def panel(cut, version, uid):
    items = [f'<defs><pattern id="stripe{uid}" width="7" height="7" patternUnits="userSpaceOnUse" '
             'patternTransform="rotate(30)"><path d="M0 0V7" stroke="#fff" stroke-width="2.5" '
             'opacity=".8"/></pattern></defs>', box(.5, .5, W-1, H-1, "#fcfdfd", "#c9dbda", 14)]
    for i in range(-3, 4):
        x, y = W/2 + i*SCALE*20, H/2 + i*SCALE*20
        items += [polyline([(x, 38), (x, H-34)], "#e6eded", .75),
                  polyline([(70, y), (W-70, y)], "#e6eded", .75)]
    items += [label(W/2, 26, "+X   ПЕРЕД", 12, MUTED, 700, "middle"),
              label(W/2, H-14, "ЗАД", 12, MUTED, 700, "middle"),
              label(W-16, 26, "+Z   ЛАТЕРАЛЬНО →", 11.5, MUTED, 600, "end"),
              label(16, 26, "← МЕДИАЛЬНО", 11.5, MUTED, 600)]
    for key, d in cut[version].items():
        if not d["loops"]:
            continue
        code, _, color, _ = PARTS[key]
        kind = d["kind"]
        path = outline(d["loops"])
        stroke = BROWN if key == POP else "#897a67" if kind == "K" else color
        opacity = {"K": .84, "B": .93, "M": .86, "S": .17}[kind]
        items.append(f'<path data-part="{code}" data-kind="{KINDS[kind]}" d="{path}" fill="{color}" '
                     f'fill-opacity="{opacity}" fill-rule="evenodd" stroke="{stroke}" '
                     f'stroke-width="1.45" stroke-linejoin="round"><title>{code} · {TYPE[kind]}</title></path>')
        if kind == "M":
            items.append(f'<path d="{path}" fill="url(#stripe{uid})" stroke="none"/>')
    if len(cut["divider"]):
        divider = origin(cut["divider"])
        items += [polyline(divider, "#fcfdfd", 3.8),
                  polyline(divider, INK, 2.2, 'stroke-dasharray="6 3"')]
    if cut[version]["tibialis_post"]["loops"]:
        tx, ty = origin(centre(cut[version]["tibialis_post"]))
        items.append(label(tx, ty+4, "TP", 11.8, "#fff", 700, "middle",
                           'style="paint-order:stroke;stroke:#6151a9;stroke-width:2.7px;stroke-linejoin:round"'))
    for side, key, yy, y, x in anchors(cut):
        if key not in cut[version]:
            continue
        code, _, color, _ = PARTS[key]
        if code in ("T", "F"):
            color = "#897a67"
        if key == POP:
            color = BROWN
        xc, edge, elbow = (W-39, W-65, W-92) if side else (39, 65, 92)
        line = [(x, y), (elbow, yy), (edge, yy)]
        items += [polyline(line, "#fff", 3.5), polyline(line, color, 2 if key == POP else 1.25),
                  f'<circle cx="{x:.2f}" cy="{y:.2f}" r="2.7" stroke="#fff" stroke-width="1" fill="{color}"/>',
                  box(xc-25, yy-12, 50, 24, GOLD if key == POP else "#fff", color, 6),
                  label(xc, yy+5, code, 14, INK, 700, "middle")]
    b = 22 + 20*SCALE
    items += [polyline([(22, H-22), (22, H-16), (b, H-16), (b, H-22)], INK, 2),
              label((22+b)*.5, H-25, "20 мм", 12, INK, 600, "middle")]
    return "".join(items)


def table(cut):
    rows = []
    for name in (POP, *plate.PARTS):
        code, desc, color, _ = PARTS[name]

        def cell(v):
            d = cut[v].get(name)
            if not d:
                return "Нет слоя"
            if not d["loops"]:
                return "Вне среза"
            return f'{d["area"]:.1f}'.replace(".", ",")

        kind = TYPE[cut[AFTER][name]["kind"]]
        rows.append(f'<tr><th scope="row"><i style="background:{color}"></i>{code}</th>'
                    f'<td>{desc}<small>{kind}</small></td><td>{cell(BEFORE)}</td><td>{cell(AFTER)}</td></tr>')
    return ('<details><summary>Площади контуров, мм²</summary><table><thead><tr><th>ID</th>'
            '<th>Структура и профиль</th><th>До</th><th>После</th></tr></thead><tbody>'
            + "".join(rows) + '</tbody></table></details>')


def artwork(cuts):
    w, h = 2340, 1620
    a = f'{cuts[0][AFTER][POP]["area"]:.1f}'.replace(".", ",")
    content = [box(0, 0, w, h, "#f0f5f4", r=0),
               label(40, 44, "MUSCLE 04     /     c06 · R309      /      ПРАВАЯ ГОЛЕНЬ     /     СТОЙКА  0,00 с", 18, TEAL, 700),
               label(40, 108, "Подколенная мышца", 50, INK, 700),
               label(40, 152, "Срезы от верхней до нижней точки большеберцовой кости по мировой оси Y. Масштаб и ориентация одинаковы.", 22, MUTED),
               box(1470, 39, 830, 116, "#fff8e8", "#e8cd8e", 16), box(1499, 60, 76, 34, GOLD, r=7),
               label(1537, 84, "POP", 21, INK, 750, "middle"),
               label(1592, 85, f"Брюшко на 10 %   ·   площадь контура {a} мм²", 23, INK, 700),
               label(1499, 128, "На трёх исходных уровнях контуры до и после совпадают.", 20, MUTED)]
    cards = []
    captions = ("Только брюшко POP", "Выше FHL, PB и EHL", "FDL и FHL · брюшки", "FDL · сухожилие, FHL · переход")
    for j, cut in enumerate(cuts):
        col = 40+570*j
        y = ("%.6f" % cut["y"]).replace("-", "−").replace(".", ",")
        ink = BROWN if not j else TEAL
        name = NAMES[j] + " уровень"
        content += [label(col, 213, f'{cut["percent"]} %', 32, ink, 700),
                    label(col+102, 210, "ДОП. ПРОКСИМАЛЬНЫЙ" if not j else NAMES[j].upper(), 17, ink, 700),
                    label(col+W, 210, "Y = "+y+" м", 16, MUTED, 500, "end")]
        charts = []
        for n, v in enumerate(TRACKS):
            top = 266 + n*494
            color = MUTED if not n else ink
            body = panel(cut, v, f"{j}{n}")
            content += [label(col, top-13, TITLE[n], 17, color, 700),
                        label(col+W, top-13, ("Исходная дорожка", captions[j])[n], 15, color, 600, "end"),
                        f'<g data-track="{v}" data-level="{cut["percent"]}" transform="translate({col} {top})">{body}</g>']
            charts.append(f'<article><h3>{TITLE[n]}</h3><svg role="img" aria-label="{TITLE[n]}, {name.lower()}" '
                          f'width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{FONT}">{body}</svg></article>')
        text = f"POP · брюшко, {a} мм²" if not j else "POP выше среза · " + captions[j]
        cards.append(f'<section class="pair" data-level="{j}" hidden><p>{name} · Y = {y} м · {text}</p>'
                     f'<div class="pairGrid">{"".join(charts)}</div>{table(cut)}</section>')
    content += [box(40, 1224, 2260, 206, "#fff", "#d0dfdf", 16)]
    groups = [
        (68, "ГЛУБОКИЙ ЗАДНИЙ", [POP, "tibialis_post", FDL, FHL]),
        (585, "ПОВЕРХНОСТНЫЙ ЗАДНИЙ", ["soleus", "gastroc_med", "gastroc_lat"]),
        (1056, "ПЕРЕДНИЙ", ["tibialis_ant", EDL, EHL]),
        (1573, "ЛАТЕРАЛЬНЫЙ", [PL, PB]),
        (1955, "КОСТИ", ["tibia", "fibula"]),
    ]
    for x, header, names in groups:
        content.append(label(x, 1262, header, 17, MUTED, 700))
        for n, name in enumerate(names):
            y = 1299+n*35
            code, desc, color, _ = PARTS[name]
            desc = desc.replace("Икроножная, медиальная головка", "Медиальная головка икроножной")
            desc = desc.replace("Икроножная, латеральная головка", "Латеральная головка икроножной")
            content += [box(x, y-15, 16, 16, color, r=4), label(x+26, y, code, 17, INK, 700),
                        label(x+84, y, desc, 17)]
    content += [box(68, 1456, 26, 20, TEAL, r=3), label(108, 1473, "Брюшко", 20),
                box(316, 1456, 26, 20, TEAL, r=3), box(316, 1456, 26, 20, "url(#stripe00)", r=3),
                label(356, 1473, "Переход", 20),
                box(587, 1456, 26, 20, "#e4f2ec", TEAL, 3), label(627, 1473, "Сухожилие", 20),
                polyline([(1056, 1466), (1094, 1466)], INK, 2.4, 'stroke-dasharray="6 3"'),
                label(1110, 1473, "Условная граница переднего и латерального отделов", 20),
                label(40, 1520, "Показан только проксимальный фрагмент POP. Путь сухожилия к бедренной кости и площадки прикрепления опущены. Совмещения с МРТ нет.", 21, INK, 600),
                label(40, 1558, "Отсутствуют подошвенная и третья малоберцовая мышцы, фасции, поперечная перегородка, межкостная перепонка, жир, другие соединительные ткани и сосуды.", 19.5, MUTED),
                label(40, 1593, "Формы и переходы условны. Общий ахиллов путь ниже всех срезов. Просветы не показывают долю недостающей мышцы. Площади относятся к рисунку в стойке.", 19.5, MUTED)]
    sheet = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
             f'font-family="{FONT}">' + "".join(content) + '</svg>')
    return sheet, "".join(cards)
