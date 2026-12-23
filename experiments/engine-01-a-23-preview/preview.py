"""Package the 23/160 local comparison. Only a source preflight may authorize a bundle."""
import argparse
import base64
from hashlib import sha256
import json
from pathlib import Path
import re
import runpy
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent / "engine-01-a-nine-preview"


def sha(b):
    return sha256(b).hexdigest()


def previous(name, pin):
    path = PREVIOUS / name
    if sha(path.read_bytes()) != pin:
        raise ValueError("previous source identity")
    return path


nine = runpy.run_path(str(previous("preview.py",
    "6453eef5341c8d04483061cf0f305414e75c5a9c2ec8d57c17564782f322a356")))
base, prior, data_url, once = (nine[k] for k in ("base", "prior", "data_url", "once"))


def module(path):
    return re.sub(r"from '\.\./engine-01-a-nine-preview/([a-z-]+\.mjs)'", r"from '\1'",
                  nine["module"](path))


def stage():
    # Keep the same camera, orbit, viewport split, grid and WebGL renderer.
    s = module(previous("stage.mjs",
        "c46080581cd25b441b7afc0934b3a22bd5fb1fff890813c40b33cab1ace6c183"))
    s = once(s, "from 'nine.mjs'", "from 'distal.mjs'")
    s = once(s, "function draw() {", """const picker=inspector(renderer.domElement,camera,draw,fail);
  function draw() {""")
    s = once(s, "drawnNine:", "drawnAll:")
    s = once(s, "[23,24,25].every", "[23,24,...pair.distal].every")
    s = once(s, "view=next;", "picker.select(next);\n    view=next;")
    s = once(s, "pair=next;", "pair=next;\n    picker.mount(next);")
    s = once(s, "pair=null; stats=null;", "picker.clear();\n    pair=null; stats=null;")
    s = once(s, "get stats(){return stats;}", "get stats(){return stats?{...stats,inspection:picker.state}:null;}")
    # Aim down enough to separate the five rays in both panels.
    s = once(s, "foot:[.53,.35,-1.5]", "foot:[.56,1.26,-1.08]")
    return "import {inspector} from 'inspect.mjs';\n"+s


def csp(code):
    return "'sha256-"+base64.b64encode(sha256(code.encode()).digest()).decode()+"'"


def build():
    src = nine["build"]()
    if sha(src) != "588aa6a8f0655326e540649163527983bfa86309592a69b0b0500d624ad2300e":
        raise ValueError("9/160 page identity")
    app, scripts = src.decode().split('<script type="importmap">')
    mapping, script = scripts.split('</script>\n<script type="module">')
    script, tail = script.split('</script>')
    imports = json.loads(mapping)["imports"]
    for name in ("roles", "distal", "robot-foot", "scenes", "audit", "inspect"):
        imports[name+".mjs"] = data_url(module(HERE/(name+".mjs")).encode())
    imports["stage.mjs"] = data_url(stage().encode())
    new_map = json.dumps({"imports": imports}, separators=(",", ":"))

    original = csp(mapping)+" "+csp(script)
    script = once(script, "from 'comparison.mjs'", "from 'scenes.mjs'")
    script = once(script, "from 'nine.mjs'", "from 'distal.mjs'")
    script = once(script, "sixKeys:profile?.sixKeys??null,", """nineKeys:profile?.nineKeys??null,nineSamples:profile?.nineSamples??null,
  binding:profile?.binding??null,sixKeys:profile?.sixKeys??null,""")
    if script.count("Девять дорожек готовы") != 2:
        raise ValueError("source status")
    script = script.replace("Девять дорожек готовы", "Прогноз для 23 объектов готов")
    script = once(script, "В демо выделены три новые детали левой стопы. Физика опоры не рассчитывается.",
                  "«Левая стопа» открывает выбор деталей 25–39. Демо на роботе, без расчёта сил.")
    script = once(script, "Новые расчёты — три кости левой стопы. Пол из записи. Эталон P0 — исходная B при 1×.",
                  "Поза 25 управляет группой 26–39. Пол из записи. Эталон P0 — исходная B при 1×.")
    if "</script" in script.lower():
        raise ValueError("script close")
    app = once(app, original, csp(new_map)+" "+csp(script))
    app = once(app, "</style>", (HERE/"foot.css").read_text(encoding="utf-8")+"\n</style>")
    app = once(app, "Приседание · 9/160", "Приседание · 23/160")
    app = once(app, "</b>9/160", "</b>23/160")
    app = once(app, "9 рассчитано · 151 из записи", "23 по расчёту · 137 из записи")
    app = once(app, '<div id="port"></div>', '<div id="port"></div><div id="partHint" hidden></div>')
    app = once(app, '<em>25</em></span>', """<em>25</em></span>
            <span><i class="rays"></i>Группа <em>26–39</em></span>""")
    app = once(app, '<div class="legend">', """<div id="inspector" hidden aria-label="Выбор объекта левой стопы">
        <div id="readout" role="status"><b id="partTitle"></b><span id="partName"></span></div>
        <div id="ids0" class="ids"></div><div id="ids1" class="ids"></div><div id="ids2" class="ids"></div>
      </div>
      <div class="legend">""")
    app = once(app, "Кнопка «Левая стопа» приближает их в обоих окнах. Ещё 151 объект воспроизводится из записи.",
               "Слот 25 представляет общую позу группы 25–39 у производителя. "
               "Каждая из 14 дополнительных деталей имеет свой ID и геометрию. "
               "Это не анатомическая связь и не модель движений пальцев. Ещё 137 объектов идут из записи.")
    app = once(app, "<p>Профиль содержит",
               "<p>Выберите «Левая стопа». Наведите курсор на видимую деталь в любом окне или на её номер. "
               "Подсветка выделяет один ID справа. Щелчок по номеру закрепляет выбор, повторный щелчок снимает его. "
               "Два ряда по пять номеров соответствуют лучам 1–5.</p>\n  <p>Профиль содержит")
    app = once(app, "Браузер рассчитает и проверит 571 ключ без B.",
               "Здесь подходит тот же профиль 9/160. Браузер проверит 23 объекта на 571 ключе до открытия B.")
    return (app+'<script type="importmap">'+new_map+'</script>\n<script type="module">'+script+'</script>'+tail).encode()


def qa(app):
    path = nine["checked"](nine["PRIOR"]/"qa-entry.mjs",
        "b27d6dbe5ac13346fce93f0a4b72f138b486cf77c539bf77e4c16cda920d287e")
    text = once(path.read_text(encoding="utf-8"), "HTML_PIN", sha(app))
    text = once(text, "CONTROLS_DATA_URL", data_url(module(HERE/"controls.mjs").encode()))
    return once(text, "CLI_DATA_URL", data_url(module(HERE/"check.mjs").encode())).encode()


def bundle(out, app, drive, lower):
    # No target argument. Only include the unchanged authenticated nine.profile.
    p = subprocess.run(["node", "check.mjs", "--drive", str(drive.absolute()),
                        "--lower", str(lower.absolute())], cwd=HERE, capture_output=True)
    if p.returncode:
        raise ValueError("source preflight failed, run check.mjs with --drive and --lower")
    proof = json.loads(p.stdout)
    profile = drive.read_bytes()
    if (drive.is_symlink() or len(profile) != nine["SIZE"] or sha(profile) != nine["PROFILE"]
            or proof["sha"] != sha(profile) or proof["stage"] != "forecast-frozen"
            or proof["receipt"]["checkedPlacements"] != 8565 or proof["seek2BKeys"]):
        raise ValueError("source proof")
    files = {"START-RU.txt": (HERE/"START-RU.txt").read_bytes(), "preview.html": app,
             "start.py": prior["launcher"](app), "nine.profile": profile, "qa.mjs": qa(app),
             "browser_test.py": (HERE/"browser_test.py").read_bytes(),
             "THREE-MIT-LICENSE.txt": (base["VENDOR"]/"THREE-MIT-LICENSE.txt").read_bytes()}
    files["SHA256SUMS"] = "".join(f"{sha(b)}  {n}\n" for n, b in files.items()).encode()
    with ZipFile(out, "x") as z:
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
        base["serve"](app, 0)
    elif args.html:
        with args.html.open("xb") as f:
            f.write(app)
    else:
        bundle(args.bundle, app, args.drive, args.lower)
    print("HTML", len(app), sha(app))
