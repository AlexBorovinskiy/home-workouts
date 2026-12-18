"""Standing sections computed from indexed triangles. All output stays private."""
import csv
import hashlib
import io
from html import escape
import numpy as np

from profiles import PL, PB, EDL, EHL

# Phase tags are a graphic reading of the tint schedules at these three
# levels, not segmented tissue types or inferred musculotendinous junctions.
# Body cross-sections and non-bony silhouettes are both in geometric mm².
T = {
    "tibia": ("T", "Большеберцовая кость", "#dfd4bc", "KKK"),
    "fibula": ("F", "Малоберцовая кость", "#c8b79d", "KKK"),
    "tibialis_ant": ("TA", "Передняя большеберцовая", "#087e83", "BBM"),
    EDL: ("EDL", "Длинный разгибатель пальцев", "#3166bb", "BBM"),
    EHL: ("EHL", "Длинный разгибатель большого пальца", "#71a347", "-BM"),
    PL: ("PL", "Длинная малоберцовая", "#824394", "BBS"),
    PB: ("PB", "Короткая малоберцовая", "#d25991", "-BM"),
    "tibialis_post": ("TP", "Задняя большеберцовая", "#6653ac", "BBM"),
    "soleus": ("SOL", "Камбаловидная", "#ad365f", "BBM"),
    "gastroc_med": ("GM", "Икроножная, медиальная головка", "#c54831", "BBS"),
    "gastroc_lat": ("GL", "Икроножная, латеральная головка", "#c47724", "BMS"),
    "achilles": ("ACH", "Общий ахиллов путь", "#94703d", "---"),
}
FRACTIONS = (.25,.5,.75)
KINDS = {"K":"bone", "B":"belly", "M":"transition", "S":"tendon", "-":"absent"}
# Digest of the 24 rounded cross-sections in #7839959441. Sort by code,
# then by plane index (0..2). Include empty rings, no trailing newline.
# Diagnostic of registration to the old display only. Never a fitting target.
BASELINE = "63c9888239ffeb478faf53b814b829388f7ddb7d4df68027599cc57f5b5c3082"


def centroid_z(loops):
    # Check the lateral order of the drawing, never used as a path or landmark.
    if len(loops)!=1:
        raise ValueError("expected one graphic contour")
    z,x = loops[0].T
    signed = z*np.roll(x,-1)-x*np.roll(z,-1)
    return (signed@(z+np.roll(z,-1)))/(3*signed.sum())


def section(points,faces,y,knee):
    """Intersect a horizontal plane and walk the exact shared edge IDs.

    Use the same formula irrespective of face order. Reject ambiguous cuts
    and open chains. Keep all loops, including holes, for even-odd fill.
    """
    above = points[:,1] > y
    a = above[faces].sum(1)
    f = faces[(a!=0) & (a!=3)].astype(np.int64)
    if not len(f):
        return []
    pair = np.stack((f,np.roll(f,-1,axis=1)),axis=-1)
    pair = pair[above[pair[:,:,0]] != above[pair[:,:,1]]]
    ends, ids = np.unique(np.sort(pair,axis=1), axis=0, return_inverse=True)
    p, q = points[ends[:,0]], points[ends[:,1]]
    z = (y-p[:,1])/(q[:,1]-p[:,1])
    px = ((p+z[:,None]*(q-p)-knee)*1000)[:,[2,0]]
    neighbors = [[] for _ in ends]
    for i,j in ids.reshape(-1,2):
        neighbors[i].append(j)
        neighbors[j].append(i)
    if any(len(e)!=2 for e in neighbors):
        raise ValueError("section not closed")
    loops = []
    seen = set()
    for root in range(len(ends)):
        if root in seen:
            continue
        k,prev = root,None
        walk = []
        while k not in seen:
            walk.append(k)
            seen.add(k)
            first,second = neighbors[k]
            prev,k = k,first if first!=prev else second
        if k!=root or len(walk)<3:
            raise ValueError("ambiguous section")
        loops.append(px[walk])
    return loops


def contains(loop,pt):
    x,y = pt
    a,b = loop, np.roll(loop,1,axis=0)
    mask = (a[:,1]>y)!=(b[:,1]>y)
    p,q = a[mask], b[mask]
    return np.count_nonzero(x < p[:,0]+(y-p[:,1])*(q[:,0]-p[:,0])/(q[:,1]-p[:,1]))%2


def area(loops):
    total = 0.
    for loop in loops:
        x,y = loop.T
        a = abs(x@np.roll(y,1)-y@np.roll(x,1))/2
        depth = sum(contains(outer,loop[0]) for outer in loops if outer is not loop)
        total += a*(-1)**depth
    return float(total)


def analyze(bones, dump, knee):
    y = bones["tibia"][0][:,1]
    cuts = []
    baseline = []
    for j,fraction in enumerate(FRACTIONS):
        plane = float(y.max()-fraction*np.ptp(y))
        cut = dict(fraction=fraction, y=plane)
        for version in ("v1","v2"):
            parts = {name:(np.asarray(m["points"]).reshape(-1,3),np.asarray(m["faces"]).reshape(-1,3))
                     for name,m in dump[version].items()}
            parts.update(bones)
            result = {}
            for name, (v, ix) in parts.items():
                code,_,_,schedule = T[name]
                loops = section(v,ix,plane,knee)
                size = area(loops)
                if (schedule[j]=="-") != (not loops):
                    raise ValueError("unexpected section "+code)
                if version=="v1":
                    baseline.append(f"{code} {j} {size:.2f}")
                result[name] = dict(code=code,loops=loops,area=size,kind=schedule[j])
            cut[version] = result
        outer = cut["v2"]
        ta = centroid_z(outer["tibialis_ant"]["loops"])
        for name in (EDL,EHL):
            loops = outer[name]["loops"]
            if loops and centroid_z(loops)<=ta:
                raise ValueError("extensor order "+outer[name]["code"])
        # Cut precisely the two edges of the same ruled display guide used in 3D.
        divider = np.asarray(dump["divider"])
        edge = []
        for p in divider.transpose(1,0,2):
            k = np.searchsorted(-p[:,1],-plane)
            if not 0 < k < len(p):
                raise ValueError("missing compartment guide")
            a,b = p[k-1],p[k]
            edge.append(((a+(plane-a[1])/(b[1]-a[1])*(b-a)-knee)*1000)[[2,0]])
        cut["divider"] = np.asarray(edge)
        cuts.append(cut)
    if hashlib.sha256("\n".join(sorted(baseline)).encode()).hexdigest()!=BASELINE:
        raise ValueError("standing baseline differs from #7839959441")
    return cuts


def summary(cuts):
    result = []
    for cut in cuts:
        row = dict(percent=int(cut["fraction"]*100), worldY_m=cut["y"])
        for version in ("v1","v2"):
            parts = cut[version]
            total = sum(a["area"] for a in parts.values() if a["kind"] not in ("K","-"))
            row[version] = {k:dict(code=d["code"], area_mm2=round(d["area"],5),
                                    display=KINDS[d["kind"]],
                                    share_of_drawn_soft_profiles_pct=(
                                        round(100*d["area"]/total,5) if d["kind"] not in ("K","-") else None))
                            for k,d in parts.items()}
        result.append(row)
    return dict(frame=0, side="R", camera="X up / Z right", units="m",
                level="world Y from proximal to distal tibial vertex extrema, standing",
                drawing="level labels follow the illustration, no measured MTJ",
                share="sum of individual nonbone contour areas including tendon styling, not tissue fractions",
                registration=None, reference24Sha256=BASELINE, data=result)


def csv_bytes(report):
    out = io.StringIO(newline="")
    w = csv.writer(out)
    w.writerow(["level_pct","world_Y_m","version","mesh","code","graphic_type","area_mm2",
                "share_of_drawn_soft_profiles_pct"])
    for level in report["data"]:
        for v in ("v1","v2"):
            for name, (code,*_) in T.items():
                row = level[v].get(name)
                w.writerow([level["percent"],level["worldY_m"],v,name,code]+(
                    [row["display"],row["area_mm2"],row["share_of_drawn_soft_profiles_pct"]]
                    if row else ["not_modelled",None,None]))
    return out.getvalue().encode()


INK, MUTED, TEAL = "#162f39", "#49616c", "#075d58"
W,H = 550,438
SCALE = 2.58
FONT = "'Open Sans', 'DejaVu Sans', Arial, sans-serif"


def label(x,y,s,size=15,color=INK,weight=500,anchor="start",extra=""):
    return (f'<text x="{x}" y="{y}" fill="{color}" stroke="none" font-size="{size}" '
            f'font-weight="{weight}" text-anchor="{anchor}" {extra}>{escape(s)}</text>')


def box(x,y,w,h,fill="#ffffff",stroke="none",r=12):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}"/>'


def polyline(coords,color,width=1.5,extra=""):
    points = " ".join("%.2f,%.2f"%tuple(p) for p in coords)
    return (f'<polyline points="{points}" stroke="{color}" stroke-width="{width}" '
            f'stroke-linejoin="round" fill="none" {extra}/>')


def origin(x):
    # Every plot shares the same origin, scale and direction. No per-panel fit.
    return (x - np.array([12.5,-30.0]))*np.array([SCALE,-SCALE])+np.array([W/2,H/2-2])


def panel(cut, version, uid):
    defs = (f'<defs><pattern id="stripe{uid}" width="7" height="7" patternUnits="userSpaceOnUse" '
            'patternTransform="rotate(30)"><path d="M0 0V7" stroke="#fff" stroke-width="2.5" '
            'opacity=".78"/></pattern></defs>')
    items = [defs, box(.5,.5,W-1,H-1,"#fcfdfd","#d8e3e2",15)]
    # Scale is identical in the independent plate and in both cards in the viewer.
    for i in range(-3,4):
        x = W/2 + i*SCALE*20
        items.append(polyline([(x,17),(x,H-17)], "#e9eff0",.8))
        y = H/2 + i*SCALE*20
        items.append(polyline([(68,y),(W-68,y)], "#e9eff0",.8))
    items += [label(W/2,25,"+X   ·   ПЕРЕД",12,MUTED,600,"middle"),
              label(W/2,H-15,"ЗАД",12,MUTED,600,"middle"),
              label(W-16,25,"+Z   НАРУЖУ  →",11,MUTED,600,"end"),
              label(16,25,"←  ВНУТРЬ",11,MUTED,600)]
    left = {"T","TA","TP","SOL","GM"}
    contacts = [[],[]]
    for key,d in cut[version].items():
        if not d["loops"]:
            continue
        code,_,color,_ = T[key]
        kind = d["kind"]
        paths = []
        for loop in d["loops"]:
            paths.append("M"+"L".join("%.3f %.3f"%tuple(p) for p in origin(loop))+"Z")
        path = "".join(paths)
        stroke = "#897a67" if kind=="K" else color
        opacity = {"K":.84,"B":.92,"M":.83,"S":.21}[kind]
        items.append(f'<path data-part="{code}" d="{path}" fill="{color}" fill-opacity="{opacity}" '
                     f'fill-rule="evenodd" stroke="{stroke}" stroke-width="1.45" stroke-linejoin="round"/>')
        if kind=="M":
            items.append(f'<path d="{path}" fill="url(#stripe{uid})" stroke="none"/>')
        side = int(code not in left)
        ring = origin(max(d["loops"],key=lambda x:area([x])))
        # Anchor to a visible edge. The selector has no anatomical meaning.
        target = np.array([1 if side else -1, -.38 if code in ("EDL","EHL","TA") else .10])
        x,y = ring[np.argmax(ring@target)]
        contacts[side].append((y,x,code,stroke))
    if version=="v2":
        edge = origin(cut["divider"])
        items += [polyline(edge,"#fcfdfd",4),
                  polyline(edge,INK,2.2,'stroke-dasharray="6 3"')]
    for side, names in enumerate(contacts):
        names.sort()
        slots = []
        for y,x,code,color in names:
            slots.append(max(y,slots[-1]+32 if slots else 55))
        maximum = H-53
        for k in range(len(slots)-1,-1,-1):
            slots[k] = min(slots[k],maximum)
            maximum = slots[k]-32
        for yy,(y,x,code,color) in zip(slots,names,strict=True):
            xc = W-37 if side else 37
            edge = W-63 if side else 63
            elbow = W-87 if side else 87
            line = [(x,y),(elbow,yy),(edge,yy)]
            items += [polyline(line,"#ffffff",3.2),polyline(line,color,1.33),
                      f'<circle cx="{x:.2f}" cy="{y:.2f}" r="2.7" stroke="#fff" stroke-width="1" fill="{color}"/>',
                      box(xc-24,yy-12,48,24,"#ffffff",color,7),
                      label(xc,yy+5,code,13.5,INK,700,"middle")]
    a=22; b=a+20*SCALE
    items += [polyline([(a,H-22),(a,H-16),(b,H-16),(b,H-22)],INK,2),
              label((a+b)*.5,H-25,"20 мм",11.5,INK,600,"middle")]
    return "".join(items)


def draw(cuts):
    w,h = 1760,1582
    content = [box(0,0,w,h,"#f1f5f4",r=0),
               label(40,44,"MUSCLE 04     /     c06  ·  R309      /      ПРАВАЯ СТОРОНА     +     СТОЙКА  0,00 с",16,TEAL,700),
               label(40,103,"Правая голень в поперечном сечении",44,INK,700),
               label(40,140,"Высота от верхней до нижней точки большеберцовой кости по мировой оси Y. Единый масштаб и ракурс.",20,MUTED),
               box(1395,41,324,48,"#e0eae6",r=24),
               label(1557,72,"УСЛОВНЫЕ ОБОЛОЧКИ",17,TEAL,700,"middle")]
    cards=[]
    for j,cut in enumerate(cuts):
        col = 40+565*j
        y = ("%.6f"%cut["y"]).replace("-", "−").replace(".",",")
        level = ["Проксимальный","Средний","Дистальный"][j]
        content.extend([label(col,196,f'{int(cut["fraction"]*100)} %',29,TEAL,700),
                        label(col+94,194,level+" уровень",19,INK,600),
                        label(col+W,194,"Y = "+y+" м",16,MUTED,500,"end")])
        charts = []
        for n,v in enumerate(("v1","v2")):
            t = 255 + n*496
            title = ("ДО   /   MUSCLE 03","ПОСЛЕ   /   MUSCLE 04")[n]
            ink = [MUTED,TEAL][n]
            body = panel(cut,v,f"{j}{n}")
            content.extend([label(col,t-13,title,16,ink,700),
                            label(col+W,t-13,("Исходная версия", "Добавлены PL, EDL" if j==0 else
                                             "Добавлены PL, PB, EDL, EHL")[n],16,ink,600,"end"),
                            f'<g transform="translate({col} {t})">{body}</g>'])
            charts.append(f'<article><h3>{title}</h3><svg role="img" aria-label="{title}, {level.lower()} уровень" '
                          f'width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{FONT}">{body}</svg></article>')
        rows = []
        for name, (code,desc,color,_) in T.items():
            if name=="achilles":
                continue
            def cell(v):
                if name not in cut[v]:
                    return "нет слоя"
                area_mm2 = cut[v][name]["area"]
                return f"{area_mm2:.1f}".replace(".",",") if area_mm2 else "вне среза"
            rows.append(f'<tr><th scope="row"><i style="background:{color}"></i>{code}</th><td>{desc}</td>'
                        f'<td>{cell("v1")}</td><td>{cell("v2")}</td></tr>')
        cards.append(f'<section class="pair" data-level="{j}" hidden><p>{level} уровень · Y = {y} м · один масштаб</p>'
                     f'<div class="pairGrid">{"".join(charts)}</div>'
                     '<details><summary>Площади контуров, мм²</summary><table><thead><tr><th>ID</th>'
                     '<th>Структура</th><th>До</th><th>После</th></tr></thead><tbody>'
                     +"".join(rows)+'</tbody></table></details></section>')
    content += [box(40,1213,1680,212,"#ffffff","#d8e3e2",16)]
    groups = [
        (64, "ПЕРЕДНИЙ",["tibialis_ant",EDL,EHL]),
        (578, "ЛАТЕРАЛЬНЫЙ",[PL,PB]),
        (934, "ЗАДНИЙ", ["soleus","gastroc_med","gastroc_lat","tibialis_post"]),
        (1421, "КОСТИ", ["tibia","fibula"]),
    ]
    for x,header,names in groups:
        content += [label(x,1249,header,16,MUTED,700)]
        for n,name in enumerate(names):
            y = 1284+n*35
            code,desc,color,_ = T[name]
            if name=="tibialis_post":
                desc += " · глубоко"
            content.extend([box(x,y-15,14,16,color,r=4),label(x+23,y,code,17,INK,700),label(x+70,y,desc,16.5)])
    content.extend([box(65,1446,24,20,TEAL,r=3),label(101,1462,"Брюшко",18),
                    box(312,1446,24,20,TEAL,r=3),box(312,1446,24,20,"url(#stripe00)",r=3),
                    label(348,1462,"Переход",18),
                    box(578,1446,24,20,"#e4f2ec",TEAL,3),label(614,1462,"Сухожилие",18),
                    polyline([(934,1455),(972,1455)],INK,2.4,'stroke-dasharray="6 3"'),
                    label(988,1462,"Условная перегородка между передним и латеральным отделами",18)])
    content += [label(40,1510,"На 25 % плоскость проходит выше PB и EHL. Общий ахиллов путь начинается ниже среза 75 %. Стили переходов условны.",19,INK,600),
                label(40,1549,"Остаются места для других тканей. Не показаны FDL, FHL и подколенная мышца. Сопоставление серии МРТ открыто. Силы не рассчитаны.",18,MUTED)]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
            f'font-family="{FONT}">'+"".join(content)+'</svg>'), "".join(cards)
