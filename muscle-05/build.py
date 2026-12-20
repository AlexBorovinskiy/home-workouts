"""Build or reproduce a *private* offline right-side viewer from the exact seek2 ZIP.

No downloads and no compatibility mode for other replays. All fitted data and
geometry must stay outside Git. This builder does not provide a QA verdict.
"""
from __future__ import annotations

import argparse
import html
import io
import json
import os
from pathlib import Path
import tempfile
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile, ZipInfo

from fit import fit
from legend import legend, registry, REGISTRY_COMMIT, REGISTRY_SHA
from seek2 import B_REPLAY, SEEK2, SOURCE, InputError, Seek2, encode, require, sha


HERE = Path(__file__).resolve().parent
VERSION = "MUSCLE-05 · R1"
ARCHIVE_ALIASES = {"index.html":"seek2.html", "START-RU.txt":"seek2-START-RU.txt"}
SCRIPTS = ("section.js","path.js","panel.js","mount.js")
CODE = ("build.py","fit.py","legend.py","seek2.py","panel.css",*SCRIPTS)


def code_hashes():
    """Content identity for builds outside a checkout, with no machine-specific paths."""
    return {name:sha((HERE/name).read_bytes()) for name in CODE}


def once(src, marker, value):
    require(src.count(marker)==1, "unexpected seek2 entry structure")
    return src.replace(marker,value)


def viewer(src):
    """Add the display at the original final render boundary. Preserve all seek and play code."""
    old = "    let deferPresetSeek = false;"
    src = once(src,old,"    let drawM05;\n"+old)
    src = once(src,"if (!deferPresetSeek) renderer.render(scene, camera);",
               "if (!deferPresetSeek) renderer.render(scene, drawM05 ? drawM05(camera) : camera);")
    pos = src.find("    window.installShoulder(data, (track, flags) => {")
    require(pos>=0, "missing seek2 track switch")
    trailer = "      render();\n    });"
    end = src.find(trailer,pos)
    require(end>=0,"missing seek2 switch end")
    pos = end+len(trailer)
    return src[:pos]+"""
    // Select B through seek2's existing entry point and keep A in seek2.html only.
    document.getElementById('shoulder-other').click();
    document.getElementById('shoulder-base').disabled = true;
    document.getElementById('shoulder-other').disabled = true;
    drawM05 = window.mountM05(scene,objects,render);
    render();""" + src[pos:]


def names(projection):
    rows = projection["coverage"]
    display = [r for r in rows if r["coverage"]=="provisional_volume"]
    deferred = [r for r in rows if r["coverage"]=="deferred"]
    require(len(display)==3 and len(deferred)==11 and {r["id"] for r in display}=={"vl","vm","vi"},
            "unexpected display set")
    return (", ".join(r["name"]+" ("+r["display"]+")" for r in display),
            " · ".join(r["name"] for r in deferred))


def entry(src,projection):
    title="Приседание · плечевой пояс"
    require(src.count(title)==2,"seek2 entry title")
    src=src.replace(title,"Правое бедро · приседание")
    src=once(src,"B-s3soft-par + LP2 · Диагностика. Вариант B использует экспериментальные ориентиры.",
             VERSION+" · B · 571 ключ. Условные объёмы. Крепления UNKNOWN. Без расчёта сил и активации.")
    src=once(src,"Смена A/B останавливает движение и сохраняет время, ракурс и масштаб. "
             "В обеих версиях одинаковая пауза.",
             "Сравнивайте спуск и подъём по времени, фазе и углу колена. Удержание длится от 2 до 2,5 с.")
    src=once(src,'src="par-viewer.js"', 'src="m05-recipe.js"></script>\n'
             '    <script defer src="m05-layer.js"></script>\n    <script defer src="m05-viewer.js"')
    src=once(src,"</style>",(HERE/"panel.css").read_text(encoding="utf-8")+"\n</style>")
    shown, deferred = map(html.escape,names(projection))
    panel=f"""<div id="m05-panel" aria-label="Правое бедро"></div>
    <details class="m05-notes">
      <summary>Показанные мышцы, источник формы и ограничения</summary>
      <p><strong>Справа</strong> · {shown}.</p>
      <p>Форма построена по условным поперечным сечениям относительно бедренной кости.
      Основная часть каждой мышцы движется вместе с бедренной костью и сохраняет форму.
      Изгиб меняется у колена, где светлая часть следует за надколенником. Цвет постоянный.
      Условные объёмы могут пересекаться, особенно VL и VI. Для осмотра каждой мышцы нажмите «Соло».
      Форма донора, оба крепления и путь каждой мышцы имеют статус UNKNOWN.
      Зоны на надколеннике служат ориентирами для проверки. Разметки МРТ нет.</p>
      <p><strong>Отложены</strong> · {deferred}.</p>
      <p>Связка надколенника требует отдельного пути до большеберцовой кости.
      Прямая между кандидатными точками пересекает кость. Связка здесь не показана.
      Мышечные пучки, сила и активация не рассчитываются.</p>
    </details>
    """
    marker='<div id="shoulder-pair"'
    src=once(src,marker,panel+marker)
    marker='<div id="viewport" class="viewport">'
    return once(src,marker,marker+'<output id="m05-phase">Правая сторона</output>')


def instructions(projection):
    shown, deferred = names(projection)
    return f"""{VERSION} · Правое бедро · эксперимент для личного просмотра

Распакуйте архив полностью в новую личную папку. Все файлы должны остаться рядом.
Откройте index.html в настольном браузере с WebGL 2. Если локальные сценарии
запрещены, на личном компьютере откройте терминал в распакованной папке и выполните
python3 -m http.server 8765 --bind 127.0.0.1
Откройте http://127.0.0.1:8765/index.html. После просмотра нажмите Ctrl+C в терминале.
Не выкладывайте папку или архив в общий доступ.

Управление
• Дорожка B выбрана автоматически. Весь рост и крупный план правого бедра
  используют один и тот же момент. Для вращения перетащите модель, для масштаба
  используйте колесо. Кнопки ракурса возвращают исходное кадрирование.
• «Все широкие» включает три объёма. «VL + VM» скрывает промежуточную.
  Кнопка с названием меняет видимость. «Соло» оставляет одну мышцу.
  «Скелет» выключает слой. Включение и выключение сохраняет камеру и время.
• «Воспроизвести» запускает движение, «Пауза» останавливает его. Для перехода
  к нужному моменту переместите ползунок времени или кадра.
  Спуск 0–2 с, удержание 2–2,5 с, подъём 2,5–4,5 с. В конце исходная стойка.
  Для осмотра проверьте начало, обе границы паузы, 2,25 с и возврат 4,5 с.
  Сопоставляйте фазу, время и угол колена B, а не только глубину.
• Для сравнения исходный неизменённый вход seek2 хранится как seek2.html.
  В нём вручную выберите B. base.html относится к более ранней базе.

Показаны условные объёмы справа
{shown}.

Отложены
{deferred}.

Положение и форма
Это авторские сечения относительно исходных костей. Форма донора, проксимальные
и дистальные крепления, ход сухожилий каждой мышцы UNKNOWN. Независимой разметки
МРТ и границ энтезисов нет. Надколенник движется по своей матрице.
Основная часть каждой мышцы сохраняет форму относительно бедренной кости.
Меняется изгиб перехода к надколеннику. Светлые участки обозначают условный
переход к сухожилию. Цвет постоянный. Сила, активация и длина пучков не оцениваются.
При построении VL учитывается соседство с VI. Условные объёмы могут пересекаться.
Осмотрите их вместе и по отдельности, в том числе в стойке и нижней точке.
Связка надколенника остаётся отдельной задачей. Прямой путь пересекает кость,
а безопасный выход к поверхности не подтверждён. Фасции и тракт не достраивались.
Крестец и таз обозначены отдельно. Отдельных имён частей тазовой кости, копчика,
подвздошно-большеберцового тракта, пояснично-грудной фасции, крестцово-бугорной
связки и связки надколенника не найдено. Состав объединённых поверхностей не уточнён.
Крупные видимые складки и прохождение через кости требуют отдельной проверки.
Это не клиническая оценка или приёмка релиза.

Исходный код seek2 {SOURCE}
SHA-256 входа {SEEK2}
SHA-256 дорожки B {B_REPLAY}
Реестр Клавы {REGISTRY_COMMIT}
"""


def private_output(dest):
    require(dest.is_absolute() and dest.suffix==".zip" and not os.path.lexists(dest),
            "new absolute .zip output required")
    require(dest.parent.is_dir() and not any((p/".git").is_file() or (p/".git"/"HEAD").is_file()
                                             for p in dest.resolve().parents),
            "existing private output directory outside Git required")


def components(source, registry_path):
    recipe=fit(source)
    proposal=legend(registry(registry_path),[m["id"] for m in recipe["members"]])
    with ZipFile(io.BytesIO(source.raw)) as src:
        page=entry(src.read("index.html").decode(),proposal)
        js=viewer(src.read("par-viewer.js").decode())
    layer=b"\n".join((HERE/name).read_bytes() for name in SCRIPTS)
    packed=encode(dict(side="right",fit=recipe,legend=proposal))
    parts={"index.html":page.encode(),"START-RU.txt":instructions(proposal).encode(),
           "m05-layer.js":layer,"m05-recipe.js":b"window.M05_PRIVATE = "+packed+b";\n",
           "m05-viewer.js":js.encode()}
    manifest=dict(version=VERSION,sourceCommit=SOURCE,sourceSha256=SEEK2,sourceReplayB=B_REPLAY,
                  builderFilesSha256=code_hashes(),
                  registry=REGISTRY_COMMIT,registrySha256=REGISTRY_SHA,
                  sourceNames=ARCHIVE_ALIASES,sourceFormats=source.inventory,
                  newMembers={k:sha(v) for k,v in parts.items()}, side="right",keys=571,
                  supportLabels=proposal["supportLabels"],
                  deformation="fixed main sections in femur coordinates, bending distal transition",
                  visible=["VL","VM","VI"],donorAttachments="UNKNOWN",force="not_available",
                  activation="not_available",patellarLigament="deferred",
                  status="private procedural experiment, no release verdict")
    parts["m05-manifest.json"]=encode(manifest)+b"\n"
    return parts


def archive(source, parts):
    """Copy the 25 original members without rewriting their contents."""
    out=io.BytesIO()
    with ZipFile(io.BytesIO(source.raw)) as base, ZipFile(out,"w") as built:
        def add(name,payload):
            require(Path(name).name==name and name not in built.namelist(),"ZIP name collision")
            info=ZipInfo(name,(2026,12,20,0,0,0))
            info.create_system=3
            info.external_attr=0o100600<<16
            built.writestr(info,payload,compress_type=ZIP_DEFLATED,compresslevel=6)
        for k in base.namelist():
            add(ARCHIVE_ALIASES.get(k,k),base.read(k))
        for k,v in parts.items():
            add(k,v)
    return out.getvalue()


def verify(raw,source,parts):
    with ZipFile(io.BytesIO(source.raw)) as base, ZipFile(io.BytesIO(raw)) as built:
        names=[ARCHIVE_ALIASES.get(k,k) for k in base.namelist()]+list(parts)
        require(len(names)==len(set(names)) and built.namelist()==names and built.testzip() is None,
                "candidate ZIP membership or CRC")
        for k in base.namelist():
            require(base.read(k)==built.read(ARCHIVE_ALIASES.get(k,k)),"changed source bytes")
        require(all(built.read(k)==v for k,v in parts.items()),"unexpected display bytes")
    return dict(bytes=len(raw),sha256=sha(raw),originalMembers=25,keys=571,
                entry="index.html",viewerCheck="not part of packaging")


def _install_verified_bytes(out,raw):
    """Private, exclusive write after verification. Never replace an existing target."""
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        candidate=Path(tmp)/"checked"
        # The opener keyword belongs to the built-in open, not pathlib.Path.open.
        with open(candidate,"xb",opener=lambda path,flags: os.open(path,flags,0o600)) as f:
            f.write(raw)
        require(candidate.read_bytes()==raw,"ZIP readback")
        os.link(candidate,out)


def create(path,registry_path,out=None,existing=None):
    require((out is None)!=(existing is None), "select build or verification")
    if out is not None:
        private_output(out)
    source=Seek2(path)
    parts=components(source,registry_path)
    raw=existing.read_bytes() if existing is not None else archive(source,parts)
    result=verify(raw,source,parts)
    if out is not None:
        _install_verified_bytes(out,raw)
    return result


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    cli.add_argument("seek2",type=Path)
    cli.add_argument("registry",type=Path)
    mode=cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out",type=Path)
    mode.add_argument("--verify",type=Path)
    args=cli.parse_args()
    try:
        print(json.dumps(create(args.seek2,args.registry,args.out,args.verify),sort_keys=True))
    except InputError as exc:
        cli.error(str(exc))
    except (OSError,ValueError,TypeError,KeyError,IndexError,BadZipFile) as exc:
        cli.error("private build failed ("+type(exc).__name__+")")
