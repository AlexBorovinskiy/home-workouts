"""Exact standing triangle cuts for B and B plus FDL/FHL. Private outputs only."""
import csv
import io
import xml.etree.ElementTree as ET

import numpy as np

from flexors import FDL, FHL, ADDED
import sections as original
from sections import (area, section, label, box, polyline, origin, W, H, SCALE, FONT,
                      INK, MUTED, TEAL, FRACTIONS, KINDS)

# The letters describe the style drawn at the three levels. A hatched
# transition is neither a measured MTJ nor an area of contractile tissue.
PARTS = {**original.T,
         FDL: ("FDL", "Длинный сгибатель пальцев", "#007653", "BBS"),
         FHL: ("FHL", "Длинный сгибатель большого пальца", "#006da3", "-BM")}
LEVELS = ("Проксимальный", "Средний", "Дистальный")
TRACKS = ("B", "B+")
TITLE = ("ДО   /   B", "ПОСЛЕ   /   B + FDL + FHL")
TYPE = {"K": "Кость", "B": "Брюшко", "M": "Переход", "S": "Сухожилие", "-": "Вне среза"}


def centre(item):
    """Planar centroid for the depicted ordering only, never a registration point."""
    loop, = item["loops"]
    z, x = loop.T
    signed = z*np.roll(x, -1) - x*np.roll(z, -1)
    return signed @ (loop + np.roll(loop, -1, axis=0)) / (3*signed.sum())


def analyze(bones, dump, knee, reference):
    tibia = bones["tibia"][0][:, 1]
    shapes = {k: (np.reshape(v["points"], (-1, 3)), np.reshape(v["faces"], (-1, 3)))
              for k, v in dump["shells"].items()}
    shapes.update(bones)
    if set(shapes) != set(PARTS):
        raise ValueError("unexpected layer set")
    cuts = []
    for i, (f, ref) in enumerate(zip(FRACTIONS, reference["data"], strict=True)):
        y = float(tibia.max() - f*np.ptp(tibia))
        if y != ref["worldY_m"] or ref["percent"] != int(100*f):
            raise ValueError("standing level differs from B")
        after = {}
        for name, (v, ix) in shapes.items():
            code, _, _, schedule = PARTS[name]
            loops = section(v, ix, y, knee)
            a = area(loops)
            if (schedule[i] == "-") != (not loops) or (loops and a <= 0):
                raise ValueError("unexpected cut " + code)
            if name not in ADDED:
                b = ref["v2"][name]
                if b["area_mm2"] != round(a, 5) or b["display"] != KINDS[schedule[i]]:
                    raise ValueError("B profile mismatch " + code)
            after[name] = dict(code=code, loops=loops, area=a, kind=schedule[i])
        before = {k: v for k, v in after.items() if k not in ADDED}
        # These checks describe this drawing only. Do not fit dimensions to them.
        d, tp, t, sol = map(lambda k: centre(after[k]), (FDL, "tibialis_post", "tibia", "soleus"))
        if not (d[0] < min(tp[0], t[0]) and sol[1] < d[1] < t[1]):
            raise ValueError("FDL order")
        if after[FHL]["loops"]:
            h, fibula = centre(after[FHL]), centre(after["fibula"])
            if not (tp[0] < h[0] and sol[1] < h[1] < fibula[1]):
                raise ValueError("FHL order")
        # Same anterior/lateral display guide in BOTH tracks.
        edge = []
        for p in np.asarray(dump["divider"]).transpose(1, 0, 2):
            k = np.searchsorted(-p[:, 1], -y)
            if not 0 < k < len(p):
                raise ValueError("missing anterior/lateral guide")
            a, b = p[k-1], p[k]
            edge.append(((a+(y-a[1])/(b[1]-a[1])*(b-a)-knee)*1000)[[2, 0]])
        cuts.append({"y": y, "percent": int(f*100), "B": before, "B+": after, "divider": np.array(edge)})
    return cuts


def summary(cuts):
    levels = []
    for cut in cuts:
        level = dict(percent=cut["percent"], worldY_m=cut["y"])
        for v in TRACKS:
            level[v] = {k: dict(code=d["code"], display=KINDS[d["kind"]], area_mm2=round(d["area"], 5))
                        for k, d in cut[v].items()}
        levels.append(level)
    return dict(frame=0, time_s=0, side="R", level="Ymax - f*(Ymax - Ymin), right tibia in standing world",
                orientation="anterior +X up, lateral +Z right", graphicUnitsPerMm=SCALE, scaleBarMm=20,
                area="individual contours including transition and tendon styling, no tissue inference",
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


def outline(loops):
    return "".join("M"+"L".join("%.3f %.3f" % tuple(p) for p in origin(loop))+"Z" for loop in loops)


def check_original(sheet, cuts):
    """Compare every nonempty B path string against the exact prior sheet, not raster pixels."""
    tree = ET.fromstring(sheet)
    groups = tree.findall("{*}g")
    if len(groups) != 6:
        raise ValueError("original panels")
    for g, cut in zip(groups[1::2], cuts, strict=True):
        expected = {p.attrib["data-part"]: p.attrib["d"] for p in g.findall("{*}path[@data-part]")}
        drawn = {p["code"]: outline(p["loops"]) for p in cut["B"].values() if p["loops"]}
        if drawn != expected:
            raise ValueError("B contour coordinates differ")


def anchors(cut):
    # Compute once on the larger inventory, so all common labels remain fixed.
    sides = [[], []]
    for key, d in cut["B+"].items():
        if not d["loops"] or key == "tibialis_post":
            continue
        code = d["code"]
        side = int(code not in ("T", "TA", "SOL", "GM", "FDL"))
        ring = origin(max(d["loops"], key=lambda x: area([x])))
        dy = {"EDL": -.38, "EHL": -.42, "TA": -.38, "FHL": .85, "F": -.2}.get(code, .1)
        x, y = ring[np.argmax(ring @ np.array([1 if side else -1, dy]))]
        sides[side].append((y, x, key))
    for side, rows in enumerate(sides):
        rows.sort()
        slots = []
        for y, _, __ in rows:
            slots.append(max(y, slots[-1]+32 if slots else 54))
        max_y = H-52
        for k in range(len(slots)-1, -1, -1):
            slots[k] = min(slots[k], max_y)
            max_y = slots[k]-32
        for yy, (y, x, key) in zip(slots, rows, strict=True):
            yield side, key, yy, y, x


def panel(cut, version, uid):
    defs = (f'<defs><pattern id="stripe{uid}" width="7" height="7" patternUnits="userSpaceOnUse" '
            'patternTransform="rotate(30)"><path d="M0 0V7" stroke="#fff" stroke-width="2.5" '
            'opacity=".80"/></pattern></defs>')
    items = [defs, box(.5, .5, W-1, H-1, "#fcfdfd", "#d0dfdf", 14)]
    for i in range(-3, 4):
        x = W/2 + i*SCALE*20
        y = H/2 + i*SCALE*20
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
        stroke = "#897a67" if kind == "K" else color
        opacity = {"K": .84, "B": .93, "M": .86, "S": .17}[kind]
        items.append(f'<path data-part="{code}" data-kind="{KINDS[kind]}" d="{path}" fill="{color}" '
                     f'fill-opacity="{opacity}" fill-rule="evenodd" stroke="{stroke}" '
                     f'stroke-width="1.45" stroke-linejoin="round"><title>{code} · {TYPE[kind]}</title></path>')
        if kind == "M":
            items.append(f'<path d="{path}" fill="url(#stripe{uid})" stroke="none"/>')
    divider = origin(cut["divider"])
    items += [polyline(divider, "#fcfdfd", 3.8),
              polyline(divider, INK, 2.2, 'stroke-dasharray="6 3"')]
    # Centre TP in its own contour. No leader traverses either new profile.
    tx, ty = origin(centre(cut[version]["tibialis_post"]))
    items += [label(tx, ty+4, "TP", 11.8, "#fff", 700, "middle",
                    'style="paint-order:stroke;stroke:#6151a9;stroke-width:2.7px;stroke-linejoin:round"')]
    for side, key, yy, y, x in anchors(cut):
        if key not in cut[version]:
            continue
        code, _, color, _ = PARTS[key]
        if code in ("T", "F"):
            color = "#897a67"
        xc = W-39 if side else 39
        edge = W-65 if side else 65
        elbow = W-92 if side else 92
        line = [(x, y), (elbow, yy), (edge, yy)]
        strong = key in ADDED
        items += [polyline(line, "#fff", 3.5), polyline(line, color, 1.9 if strong else 1.25),
                  f'<circle cx="{x:.2f}" cy="{y:.2f}" r="2.7" stroke="#fff" stroke-width="1" fill="{color}"/>',
                  box(xc-25, yy-12, 50, 24, color if strong else "#fff", color, 6),
                  label(xc, yy+5, code, 14, "#fff" if strong else INK, 700, "middle")]
    a = 22
    b = a + 20*SCALE
    items += [polyline([(a, H-22), (a, H-16), (b, H-16), (b, H-22)], INK, 2),
              label((a+b)*.5, H-25, "20 мм", 12, INK, 600, "middle")]
    return "".join(items)


def table(cut):
    rows = []
    for name, (code, desc, color, _) in PARTS.items():
        def cell(v):
            d = cut[v].get(name)
            if not d:
                return "Нет слоя"
            if not d["loops"]:
                return "Вне среза"
            return f'{d["area"]:.1f}'.replace(".", ",")
        kind = TYPE[cut["B+"][name]["kind"]]
        rows.append(f'<tr><th scope="row"><i style="background:{color}"></i>{code}</th>'
                    f'<td>{desc}<small>{kind}</small></td><td>{cell("B")}</td><td>{cell("B+")}</td></tr>')
    return ('<details><summary>Площади контуров, мм²</summary><table><thead><tr><th>ID</th>'
            '<th>Структура и профиль</th><th>До</th><th>После</th></tr></thead><tbody>'
            + "".join(rows) + '</tbody></table></details>')


def artwork(cuts):
    w, h = 1760, 1640
    content = [box(0, 0, w, h, "#f1f5f4", r=0),
               label(40, 43, "MUSCLE 04     /     c06 · R309      /      ПРАВАЯ ГОЛЕНЬ     /     СТОЙКА  0,00 с", 16, TEAL, 700),
               label(40, 102, "Глубокие сгибатели голени", 45, INK, 700),
               label(40, 142, "Срезы от верхней до нижней точки большеберцовой кости по мировой оси Y. Один масштаб и ориентация для всех шести панелей.", 19, MUTED),
               box(1370, 48, 350, 47, "#e0eae6", r=23),
               label(1545, 78, "УСЛОВНЫЕ ОБОЛОЧКИ", 17, TEAL, 700, "middle")]
    cards = []
    captions = ("FDL · брюшко, FHL ниже", "FDL и FHL · брюшки", "FDL · сухожилие, FHL · переход")
    for j, cut in enumerate(cuts):
        col = 40+565*j
        y = ("%.6f" % cut["y"]).replace("-", "−").replace(".", ",")
        level = LEVELS[j]
        content += [label(col, 197, f'{cut["percent"]} %', 30, TEAL, 700),
                    label(col+95, 195, level+" уровень", 19, INK, 600),
                    label(col+W, 195, "Y = "+y+" м", 16, MUTED, 500, "end")]
        charts = []
        for n, v in enumerate(TRACKS):
            top = 255 + n*496
            ink = [MUTED, TEAL][n]
            body = panel(cut, v, f"{j}{n}")
            content += [label(col, top-13, TITLE[n], 16, ink, 700),
                        label(col+W, top-13, ("Исходная дорожка", captions[j])[n], 15, ink, 600, "end"),
                        f'<g data-track="{v}" data-level="{cut["percent"]}" transform="translate({col} {top})">{body}</g>']
            charts.append(f'<article><h3>{TITLE[n]}</h3><svg role="img" aria-label="{TITLE[n]}, {level.lower()} уровень" '
                          f'width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{FONT}">{body}</svg></article>')
        cards.append(f'<section class="pair" data-level="{j}" hidden><p>{level} уровень · Y = {y} м · {captions[j]}</p>'
                     f'<div class="pairGrid">{"".join(charts)}</div>{table(cut)}</section>')
    content += [box(40, 1209, 1680, 210, "#fff", "#d0dfdf", 16)]
    groups = [
        (63, "ГЛУБОКИЙ ЗАДНИЙ", [FDL, FHL, "tibialis_post"]),
        (502, "ПОВЕРХНОСТНЫЙ ЗАДНИЙ", ["soleus", "gastroc_med", "gastroc_lat"]),
        (875, "ПЕРЕДНИЙ", ["tibialis_ant", original.EDL, original.EHL]),
        (1352, "ЛАТЕРАЛЬНЫЙ И КОСТИ", [original.PL, original.PB, "tibia", "fibula"]),
    ]
    for x, header, names in groups:
        content.append(label(x, 1245, header, 15.5, MUTED, 700))
        for n, name in enumerate(names):
            y = 1280+n*35
            code, desc, color, _ = PARTS[name]
            desc = desc.replace("Икроножная, медиальная головка", "Медиальная головка икроножной")
            desc = desc.replace("Икроножная, латеральная головка", "Латеральная головка икроножной")
            content += [box(x, y-15, 14, 16, color, r=4), label(x+23, y, code, 16.5, INK, 700),
                        label(x+67, y, desc, 16)]
    content += [box(63, 1441, 24, 20, TEAL, r=3), label(100, 1458, "Брюшко", 18),
                box(308, 1441, 24, 20, TEAL, r=3), box(308, 1441, 24, 20, "url(#stripe00)", r=3),
                label(345, 1458, "Переход", 18),
                box(575, 1441, 24, 20, "#e4f2ec", TEAL, 3), label(612, 1458, "Сухожилие", 18),
                polyline([(872, 1450), (910, 1450)], INK, 2.4, 'stroke-dasharray="6 3"'),
                label(926, 1458, "Условная граница переднего и латерального отделов", 18),
                label(40, 1505, "На 25 % срез выше FHL, PB и EHL. Общий ахиллов путь ниже всех трёх уровней. Сухожильные части выделены условно.", 18.5, INK, 600),
                label(40, 1541, "Не показаны подколенная, подошвенная и третья малоберцовая мышцы, фасции, поперечная перегородка, межкостная перепонка, жир, другие соединительные ткани и сосуды.", 17, MUTED),
                label(40, 1575, "У FDL и FHL опущены проксимальные прикрепления и продолжения на стопе. По просветам нельзя оценить долю недостающей мышцы.", 17, MUTED),
                label(40, 1610, "МРТ и донорная геометрия не совмещены. Формы и крепления условны. Силы и скольжение не вычислялись.", 17, MUTED)]
    sheet = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
             f'font-family="{FONT}">' + "".join(content) + '</svg>')
    return sheet, "".join(cards)
