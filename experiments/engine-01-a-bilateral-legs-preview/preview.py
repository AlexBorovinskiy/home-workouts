"""Separate private 45/160 comparison from the pinned, unchanged 26/160 shell."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import runpy
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / "engine-01-a-26-preview"
if sha256((PRIOR / "preview.py").read_bytes()).hexdigest() != \
        "c935a1291569ce914707079e18761d00a9ff864b42cf02f00578a61db258653d":
    raise ValueError("26/160 builder")
old = runpy.run_path(str(PRIOR / "preview.py"))
once, data_url, csp, span, sha = (old[k] for k in ("once", "data_url", "csp", "span", "sha"))


def module(path):
    return re.sub(r"from '\.\./engine-01-a-26-preview/([a-z-]+\.mjs)'", r"from '\1'", old["module"](path))


def stage():
    # Extend the two existing close-ups. Neither the camera nor any draw
    # statistic can supply a pose to the solver.
    s = once(old["stage"](), "from 'proximal.mjs'", "from 'legs.mjs'")
    s = once(s, "const directions = {", """const isFoot=v=>v==='foot'||v==='rFoot', isKnee=v=>v==='knee'||v==='rKnee';
const directions = {rFoot:[.56,1.26,1.08],rKnee:[1,.11,1.03],""")
    s = s.replace("view==='knee'", "isKnee(view)").replace("view==='foot'", "isFoot(view)")
    s = s.replace("next==='foot'", "isFoot(next)")
    s = once(s, "let pair,bounds,footBounds,", "let pair,bounds,feet,footBounds,")
    s = once(s, "    view=next;", """    if (isFoot(next)) footBounds=feet[next];
    view=next;""")
    s = once(s, span(s, "    footBounds=new", "    grids="), """    feet={};
    for (const [key,ids] of [['foot',[23,24,...pair.distal]],['rFoot',[2,3,...pair.rightDistal]]]) {
      const box=new T.Box3();
      for (const i of ids) {
        const o=pair.left[i];
        box.union(o.geometry.boundingBox.clone().applyMatrix4(o.matrixWorld));
      }
      need(!box.isEmpty(),'foot-extents');
      feet[key]=box;
    }
""")
    s = once(s, span(s, "      untouched:", "      triangles,floorMatched"), """      untouched:pair.left.filter((o,i)=>!slots.includes(i) && o.material===pair.right[i].material &&
        o.matrixWorld.equals(pair.right[i].matrixWorld)).length,
      addedLit:slots.slice(26).filter(i=>pair.left[i].material!==pair.right[i].material).length,
      kneeInFrame:isKnee(view) && drawn.every(s=>s.has(view==='rKnee'?20:41)) && knee.visible(pair),
      coverLit:[20,41].every(i=>pair.left[i].material!==pair.right[i].material),
      zoom:camera.zoom,cameraChanges,leftDrawn:drawn[0].size,rightDrawn:drawn[1].size,
      highlighted:slots.filter(i=>pair.left[i].material!==pair.right[i].material).length,
      drawnAll:slots.every(i=>drawn[1].has(i)),
      drawnFoot:drawn.every(seen=>(view==='rFoot'?[2,3,...pair.rightDistal]:[23,24,...pair.distal]).every(i=>seen.has(i))),
""")
    return s


def build():
    src = old["build"]()
    if sha(src) != "69ec3abbfdd43d0d1e44f2f407a37a65b571ef899662b033a821193086c422e0":
        raise ValueError("26/160 page")
    app, scripts = src.decode().split('<script type="importmap">')
    mapping, script = scripts.split('</script>\n<script type="module">')
    script, tail = script.split('</script>')
    imports = json.loads(mapping)["imports"]
    for name in ("legs-format", "leg-roles", "right-links", "legs", "leg-robot", "leg-view", "leg-audit"):
        imports[name+".mjs"] = data_url(module(HERE / (name+".mjs")).encode())
    for key, src in (("inspect", "leg-inspector"), ("closeup", "leg-closeup")):
        imports[key+".mjs"] = data_url(module(HERE / (src+".mjs")).encode())
    imports["stage.mjs"] = data_url(stage().encode())
    del imports["audit.mjs"]
    new_map = json.dumps({"imports": imports}, separators=(",", ":"))
    original = csp(mapping)+" "+csp(script)
    for prior, name in [("assembly", "leg-view"), ("proximal", "legs"), ("audit", "leg-audit")]:
        script = once(script, "from '"+prior+".mjs'", "from '"+name+".mjs'")
    script = once(script, "chain26.profile", "legs45.profile")
    script = once(script, "keptKeys:profile?.keptKeys??null,", """oldKeys:profile?.oldKeys??null,oldSamples:profile?.oldSamples??null,
  addedKeys:profile?.addedKeys??null,addedSamples:profile?.addedSamples??null,
  keptKeys:profile?.keptKeys??null,""")
    script = script.replace("Прогноз для 26 объектов готов", "Прогноз для 45 объектов готов")
    script = once(script, span(script, "  label('rightShin'", "  el('workspace').hidden=false;"), """  label('note',demo?'Выберите «Правая стопа» и наведите курсор на номер детали.':
    'Обе ноги используют внешний lower. Эталон P0 — исходная B при 1×.');
""")
    if "</script" in script.lower():
        raise ValueError("script close")
    app = once(app, original, csp(new_map)+" "+csp(script))
    app = once(app, "</style>", (HERE/"bilateral.css").read_text(encoding="utf-8")+"\n</style>")
    app = app.replace("26/160", "45/160")
    app = once(app, "26 по расчёту · 134 из записи", "45 по расчёту · 115 из записи")
    for view, label in (("knee", "Правое колено"), ("foot", "Правая стопа")):
        existing = f'<button data-view="{view}"'
        extra = f'<button data-view="r{view.title()}" aria-pressed="false">{label}</button>'
        app = once(app, existing, extra+'\n          '+existing)
    app = once(app, 'aria-label="Выбор объекта левой стопы"', 'aria-label="Выбор объекта стопы"')
    app = once(app, span(app, '          <span class="right-set">', '        </div>\n      </div>\n    </section>'), """
          <span class="order" title="Порядок номеров для парных деталей">ПР / ЛЕВ</span>
          <span><i class="thigh"></i>Бедро <em>19 / 40</em></span>
          <span><i class="knee"></i><span id="cover">Накладка</span> <em>20 / 41</em></span>
          <span><i class="shin"></i><span id="tibia">Щиток</span> <em>0 / 21</em></span>
          <span><i class="fibula"></i><span id="fibula">Стойка</span> <em>1 / 22</em></span>
          <span class="foot-set" aria-label="Правая и левая стопа">
            <span><i class="talus"></i><span id="talus">Ботинок</span> <em>2 / 23</em></span>
            <span><i class="heel"></i><span id="heel">Пятка</span> <em>3 / 24</em></span>
            <span><i class="navicular"></i><span id="navicular">Носок</span> <em>4 / 25</em></span>
            <span><i class="rays"></i>Группа <em>5–18 / 26–39</em></span>
          </span>
""")
    app = once(app, "chain26.profile", "legs45.profile")
    app = once(app, "Браузер проверит 26 объектов", "Браузер проверит 45 объектов")
    app = once(app, span(app, "  <p><b>Правая нога", "  <p>Пробел"), """  <p>Слева воспроизводятся 160 объектов исходной записи. Справа на ключах рассчитаны крестец,
  две половины таза и обе ноги. Ещё 115 объектов идут из записи. В парных подписях ног первым указан
  номер правой детали. В демонстрации у робота свои движения.</p>
  <p><b>Правая нога · 128 → 19 → 0.</b> Из отдельного источника lower взяты ориентация правого бедра
  и относительные положения с поворотами. На ключах от голени 0 следуют малоберцовая кость 1
  и стопа 2–18. Надколенник 20 следует за бедром 19. Для сравнения выберите «Правое колено»
  и «Удержание». Ракурс «Левое колено» показывает связь 40 → 41.</p>
  <p><b>Стопы.</b> Выберите «Правая стопа» или «Левая стопа». Наведите курсор на деталь в любом
  окне или на номер под сценой. Нажмите номер для закрепления, ещё раз для снятия выбора.
  Подсветка меняет только цвет справа. Пять номеров в каждом из двух последних рядов соответствуют
  лучам 1–5. У деталей 4–18 одна общая поза, у 25–39 другая. У каждой свой ID и своя геометрия.</p>
  <p>Между ключами интерполируются готовые мировые позы. Крепления 0 → 1 и 21 → 22 проверены для
  этого движения. Пол служит визуальным ориентиром. Движение отдельных пальцев и силы опоры
  не моделируются. Регистрация корня, анатомическая привязка и полная FK остаются открытыми.</p>
""")
    return (app+'<script type="importmap">'+new_map+'</script>\n<script type="module">'+script+'</script>'+tail).encode()


def qa(app):
    # Keep the pinned lower reader, import hook and core from the previous CLI.
    src = old["qa"](app).decode()
    for prev, name in (("controls", "leg-controls"), ("check", "check")):
        src = once(src, data_url(old["module"](PRIOR/(prev+".mjs")).encode()),
                   data_url(module(HERE/(name+".mjs")).encode()))
    src = once(src, "imports['controls.mjs']=", f"""imports['producer.mjs']='{data_url(module(HERE/"producer.mjs").encode())}';
  imports['leg-controls.mjs']=""")
    return src.encode()


def bundle(out, app, profile_path, lower):
    # Preflight on the raw right producer before packaging. Only ship the
    # authenticated compact local commands, never the producer file or B.
    result = subprocess.run(["node", "check.mjs", "--drive", str(profile_path.absolute()),
                             "--lower", str(lower.absolute())], capture_output=True, cwd=HERE)
    if result.returncode:
        raise ValueError("run check.mjs --drive PROFILE --lower LOWER to diagnose the source")
    receipt = json.loads(result.stdout)
    profile = profile_path.read_bytes()
    if (profile_path.is_symlink() or len(profile) != 946256 or sha(profile) != receipt["sha"]
            or receipt["stage"] != "forecast-frozen" or receipt["commands"] != 571
            or receipt["calculatedKeys"] != 25695 or receipt["seek2BKeys"] != 0):
        raise ValueError("source seal")
    files = {"START-RU.txt": (HERE/"START-RU.txt").read_bytes(), "preview.html": app,
             "start.py": old["old"]["old"]["prior"]["launcher"](app), "legs45.profile": profile,
             "qa.mjs": qa(app), "browser_test.py": (HERE/"browser_test.py").read_bytes(),
             "THREE-MIT-LICENSE.txt": (old["old"]["old"]["base"]["VENDOR"]/"THREE-MIT-LICENSE.txt").read_bytes()}
    files["SHA256SUMS"] = "".join(f"{sha(data)}  {name}\n" for name, data in files.items()).encode()
    with ZipFile(out, "x", allowZip64=False) as z:
        for name, data in files.items():
            entry = ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = 0o100600 << 16
            z.writestr(entry, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    with ZipFile(out) as z:
        if z.namelist() != list(files) or z.testzip() or any(z.read(n) != b for n,b in files.items()):
            raise ValueError("zip verification")
    print("ZIP", out.stat().st_size, sha(out.read_bytes()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    output = parser.add_mutually_exclusive_group(required=True)
    output.add_argument("--html", type=Path)
    output.add_argument("--serve", action="store_true")
    output.add_argument("--bundle", type=Path)
    parser.add_argument("--drive", type=Path)
    parser.add_argument("--lower", type=Path)
    args = parser.parse_args()
    if not (bool(args.drive) == bool(args.lower) == bool(args.bundle)):
        parser.error("--bundle requires --drive and --lower, --html and --serve take no inputs")
    app = build()
    if args.serve:
        old["old"]["old"]["base"]["serve"](app, 0)
    elif args.html:
        with args.html.open("xb") as f:
            f.write(app)
    else:
        bundle(args.bundle, app, args.drive, args.lower)
    print("HTML", len(app), sha(app))
