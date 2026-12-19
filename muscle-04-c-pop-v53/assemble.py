"""Offline release assembly from checked B+POP/C streams and local key deltas only."""
import argparse
from io import BytesIO
import json
import re
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from pop53_pins import (HEADS, HERE, METHOD, NAME, PIN, SCOPE, canonical,
                        parents, private, put, require, scripts, sha)

TABS = """    <button id="deform" aria-pressed="false" title="Прежние оболочки B+ с подколенной мышцей">B+POP</button>
    <button id="before" aria-pressed="false" title="Исходная деформация C"><span class="wide">До · </span>C</button>
    <button id="after" aria-pressed="true" title="C с коррекцией двух головок икроножной"><span class="wide">После · </span>v5.3</button>"""
ABOUT = """  <p>В каждой версии доступны все 13 слоёв и скелет. Время, камера и выбранные слои общие. «B+POP» показывает прежний вариант. В «До · C» три мышечные оболочки деформируются с общей площадкой и заданной по стойке длиной ахиллова пути.</p>
  <p>«После · v5.3» меняет форму обеих головок икроножной, уменьшая их пересечения с камбаловидной и друг с другом. Поправки рассчитаны на исходных ключах. Между ними они плавно смешиваются в осях голени и прибавляются к текущей форме C. Небольшие пересечения остаются.</p>
  <p>Для сравнения нажмите «Пауза» под шкалой, затем «Узел» и переключайте «До · C» и «После · v5.3». На узком экране это «C» и «v5.3». Во время движения переключение не останавливает показ.</p>
  <section id="reading">
    <h3 id="read-title"></h3>
    <div id="read-method"></div>
    <div>Путь от узла до пятки <output id="ach-length"></output> мм. Для сравнения <span id="ach-other"></span>.</div>
    <div class="ratio"><span>SOL <output id="factor-soleus"></output></span><span>GM <output id="factor-gastroc_med"></output></span><span>GL <output id="factor-gastroc_lat"></output></span></div>
    <small>Коэффициенты исходного профиля C до коррекции. Длина задана для рисунка.</small>
  </section>
"""
BASELINE = """      const focusId=selected;
      const info=meta[focusId];
      $('comparisonNote').hidden=contact.mode()==='B+POP'||visible.has('gastroc_med')||visible.has('gastroc_lat');
      $('comparisonNote').textContent='Чтобы сравнить C и v5.3, включите GM или GL.';
      $('inspector').classList.toggle('pop',visible.has(pop) && selected===pop);
      $('inspector').style.setProperty('--color',info.color);
      $('inspector').innerHTML=visible.size ?
"""
SWITCH = """    function version(next) {
      if(next===contact.mode()) return;
      contact.choose(next);
      // Refresh this exact pose, including while playing. Camera and clock stay untouched.
      contact.update(matrices,index,alpha);
      refresh();
    }
    $('deform').onclick=()=>version('B+POP');
    $('before').onclick=()=>version('C');
    $('after').onclick=()=>version('v5.3');
"""


def once(page, src, dst):
    require(page.count(src) == 1, "wrong upstream binding: " + src[:36])
    return page.replace(src, dst)


def splice(page, start, end, replacement):
    require(page.count(start) == page.count(end) == 1, "expected one section: " + start)
    i, j = page.index(start), page.index(end)
    require(i < j, "section order")
    return page[:i] + replacement + page[j:]


def viewer(raw):
    require(sha(raw) == "b7889a753f6ca2bde3bfc1785dc119a8f267583ccdccaba79fef45936e8bc4cf", "POP player")
    app = raw.decode()
    app = splice(app, "    // One instance of every shell.", "    function popMaterial(",
                 "    const skin={}, requested=new Set(allIds), visible=new Set();\n")
    app = splice(app, "      const missing=before", "        '<h3><b>'+info.code", BASELINE)
    app = splice(app, "    function version(old)", "    $('septum').onclick", SWITCH)
    for a, b in (
        ("added=[pop], ", ""),
        ("let ids=allIds, before=false, dividerOn=true;", "const ids=allIds;\n    let dividerOn=true;"),
        ("let selected=pop,", "let selected='gastroc_med',"),
        ("    const kneeLocal=", "    const contact=await bindContactTrack(T,data,digest,require,skin,allIds);\n"
                               "    const kneeLocal="),
        ("allIds.forEach(id=>skin[id].update(matrices));", "contact.update(matrices,index,alpha);"),
        ("// Use the identical target even when POP is hidden on the B+ track.",
         "// Consistent knee camera even when the isolated selection hides POP."),
        ("focus.copy(skin.achilles.controls[0]);", "focus.copy(contact.cameraAnchor(matrices));"),
        ("before?'Глубокие · 3 слоя':'Глубокие · 4 слоя'", "'Глубокие · 4 слоя'"),
        ("g==='posterior_deep'&&!before?", "g==='posterior_deep'?"),
        ("version:before?'B+':'B+POP'", "version:contact.mode()"),
        ("...(surface ? {position:", """...(surface && id.startsWith('gastroc_') ? {
                  capNormals:Array.from(g.attributes.normal.array.subarray(-99))} : {}),
                ...(surface ? {position:"""),
        ("START.txt", "START-RU.txt")):
        app = once(app, a, b)
    return app.encode()


def ui(html):
    page = html.decode()
    page = splice(page,'    <button id="before"', '  </div>\n  <button id="cuts"', TABS+"\n")
    page = splice(page, "  <p>Обе дорожки показывают", "  <h3>Подколенная мышца", ABOUT)
    page = splice(page, "    <div class=\"note\">«Колено»", "  </aside>",
        '    <div class="note">Для сравнения нажмите «Пауза» и «Узел». Меняйте C и v5.3, сохраняя ракурс.</div>\n')
    for a,b in (
        ("<title>Подколенная мышца ·", "<title>C и v5.3 ·"),
        ("<i></i>POP · только брюшко", "<i></i>Форма икроножной"),
        (">4 из 13<", ">13 из 13<"),
        ('id="all" aria-pressed="false"', 'id="all" aria-pressed="true"'),
        ('id="posterior_deep" aria-pressed="true"', 'id="posterior_deep" aria-pressed="false"'),
        ('aria-label="Срезы до и после"', 'aria-label="Срезы в стойке B+ и B+POP"'),
        ("ПРАВАЯ ГОЛЕНЬ · СТОЙКА · 0,00 с", "B+ И B+POP · СТОЙКА · 0,00 с"),
        (">Срезы голени</h2>", ">Срезы B+ и B+POP</h2>"),
        ("<strong>Дополнительный срез на 10 %.</strong>",
         "<strong>Здесь сравниваются прежние B+ и B+POP в стойке.</strong> Срезы не меняются вместе с 3D-позой."),
        ("Длина между узлом на голени и пяткой меняется вслед за костями.",
         "Длина меняется вслед за костями в B+POP и задана по стойке в C и v5.3."),
        ("</style>", "\n"+(HERE/"player.css").read_text()+"</style>")):
        page = once(page,a,b)
    return page.encode()


def payload(root):
    raw = (root/"offsets.json").read_bytes()
    rec = json.loads((root/"offsets-receipt.json").read_bytes())
    require(sha(raw) == rec["sha256"], "offset checksum")
    done = (root/"knots"/"done.json").read_bytes()
    plan = (root/"knots"/"plan.json").read_bytes()
    require(rec["knots"] == sha(done) and json.loads(done)["plan"] == sha(plan)
            and json.loads(plan)["pins"] == PIN, "wrong inputs")
    doc = json.loads(raw)
    require(doc["schema"] == SCOPE and doc["method"] == METHOD and len(doc["ref"]) == 309 and
            set(doc["tracks"]) == set(HEADS) and b"</" not in raw, "correction record")
    return raw, rec, doc


def assemble(root):
    pop, c, p, s = parents()
    raw, receipt, doc = payload(root)
    app = viewer(p[5])
    js = (HERE/"contact-track.js").read_bytes()
    old = b"<script>"+p[5]+b"</script>"
    keytag = re.findall(rb'<script [^>]*id="triceps-keys"[^>]*>.*?</script>',c["index.html"], re.S)
    require(len(keytag) == 1, "display keys")
    tags = b"\n".join([keytag[0], b"<script>"+s[4]+b"</script>",
        b'<script type="application/json" id="tibia-offsets" data-sha256="'+sha(raw).encode()+b'">'+raw+b'</script>',
        b"<script>"+js+b"</script>", b"<script>"+app+b"</script>"])
    html = ui(pop["index.html"])
    require(html.count(old) == 1, "one player")
    html = html.replace(old, tags)
    require(scripts(html) == [*p[:5], s[3], s[4], raw, js, app], "embedded streams changed")
    old_meta = json.loads(pop["manifest.json"])
    final = {"index.html": html, "START-RU.txt": (HERE/"START-RU.txt").read_bytes(),
             "serve.py":pop["serve.py"], "CREDITS.txt":pop["CREDITS.txt"]+
             b"\nC profile and v5.3 surface correction are experimental display models only.\n",
             "SECTIONS.svg":pop["SECTIONS.svg"], "sections.csv":pop["sections.csv"]}
    files = ("pop53_pins.py","prepare.py","assemble.py","contact-track.js","player.css","START-RU.txt")
    model = json.loads(p[1])
    tracks = list(model["layer"]["profiles"])+list(json.loads(p[2])["profiles"])+list(json.loads(p[4])["profiles"])
    require(len(set(tracks)) == len(tracks) == 13 and doc['times'] == [r['t'] for r in model['frames']], "track set")
    meta = {k:old_meta[k] for k in ("c06","trajectory","blob","clock","axes","layout","side","skeleton",
            "rendererSha256","modelJsonSha256","shapeSha256","overlaySha256","rimRadiiM","shared","septum")}
    meta.update(schema=SCOPE, inputs=PIN, tracks={k:tracks for k in ("B+POP","C","v5.3")},
                groups=dict(model["layer"]["groups"],posterior_deep=["tibialis_post",*tracks[-3:]]),
                order=["soleus",*HEADS], corrected=list(HEADS), units="m", poseClock="c06-R309",
                interpolation="key delta in tibia basis on the current C pose", hold=doc["hold"],
                count=doc["count"], activeIds={k:len(v["ids"]) for k,v in doc["tracks"].items()},
                referenceCuts="B+ versus B+POP at 0 seconds only",
                limitations=["schematic hulls", "residual intersections", "partial POP belly"],
                force=None, registeredMRI=None, sliding=None, activation=None, physicalContact=None,
                sourceFilesSHA256={name:sha((HERE/name).read_bytes()) for name in files},
                scriptsSHA256=list(map(sha,scripts(html))), htmlSha256=sha(html),
                membersSHA256={k:sha(v) for k,v in final.items()},
                expectedKeySHA256=receipt["final"], originalKeySHA256=receipt["C"])
    final["manifest.json"] = canonical(meta)+b"\n"
    return final


def package(root):
    files = assemble(root)
    out = BytesIO()
    with ZipFile(out, "w") as z:
        for name, raw in files.items():
            item = ZipInfo(name,(2026,12,19,0,0,0))
            item.create_system = 3
            item.external_attr = 0o100600 << 16
            z.writestr(item,raw,compress_type=ZIP_DEFLATED,compresslevel=6)
    with ZipFile(out) as z:
        require(z.testzip() is None and z.namelist() == list(files)
                and all(z.read(n) == f for n,f in files.items()), "read back")
    return out.getvalue()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--name", default=NAME)
    name = p.parse_args().name
    require(name.endswith(".zip") and "/" not in name and "\\" not in name, "output name")
    root = private()
    data = package(root)
    print(name, len(data), put(root/name, data))
