"""Build a separate 24/160 page. The package needs a verified profile and lower, never B."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import runpy
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / "engine-01-a-23-preview"
EDGE = HERE.parent / "engine-01-a-left-patella"


def sha(data):
    return sha256(data).hexdigest()


def checked(path, expected):
    if sha(path.read_bytes()) != expected:
        raise ValueError("dependency identity")
    return path


old = runpy.run_path(str(checked(PRIOR/"preview.py",
    "d0cf8a76772ab8356ba02cf4c4cfbd4695c68533cc86151ccba5abca5c29471b")))
once, data_url, csp = (old[k] for k in ("once", "data_url", "csp"))


def module(path):
    return re.sub(r"from '\.\./engine-01-a-(?:23-preview|left-patella)/([a-z-]+\.mjs)'",
                  r"from '\1'", old["module"](path))


def geometry():
    # Use the verified four-role check in both runtimes. Only the digest
    # API changes in a browser. No Node code or archive comparison helper.
    source = module(checked(EDGE/"compare.mjs",
        "51c765e76ff753a63579ae3fed8e4732bf55f1c1c1fdfc3c21f5650fa4669200"))
    code = source[source.index("export const roles="):source.index("function stats(")]
    code = once(code, "export function checkGeometry", "export async function checkGeometry")
    code = once(code, "sha(new Uint8Array", "await digest(new Uint8Array")
    return "import {need} from 'basis.mjs';\nimport {digest} from 'archive.mjs';\n" + code


def stage():
    code = old["stage"]()
    code = once(code, "from 'distal.mjs'", "from 'patella.mjs'")
    code = once(code, "foot:[.56,1.26,-1.08]", "foot:[.56,1.26,-1.08],knee:[1,.11,-1.03]")
    code = once(code, "const picker=inspector", "const knee=closeup(camera,orbit);\n  const picker=inspector")
    code = once(code, "renderer.setViewport(0,0,w,height);",
                "if (view==='knee') knee.track(pair);\n    renderer.setViewport(0,0,w,height);")
    code = once(code, "stats={linked,view,", """stats={linked,view,
      kneeInFrame:view==='knee' && drawn.every(s=>s.has(41)) && knee.visible(pair),
      coverLit:pair.left[41].material!==pair.right[41].material,
      control20:pair.left[20].material===pair.right[20].material,""")
    code = once(code, "if (view==='foot') camera.zoom=footZoom();",
                "if (view==='foot') camera.zoom=footZoom();\n    if (view==='knee') camera.zoom=knee.zoom();")
    code = once(code, "picker.select(next);", "picker.select(next);\n    const close=knee.select(next,pair);")
    code = once(code, "const focus=next==='foot'?", "const focus=close?close:next==='foot'?")
    code = once(code, "camera.zoom=next==='foot'?", "camera.zoom=close?knee.zoom():next==='foot'?")
    code = once(code, "picker.clear();", "knee.clear();\n    picker.clear();")
    return "import {closeup} from 'closeup.mjs';\n"+code


def build():
    src = old["build"]()
    if sha(src) != "a89e23c9b93af601f967cbba24a1a91ff1db09765799be45997018f358b6f930":
        raise ValueError("prior page identity")
    app, scripts = src.decode().split('<script type="importmap">')
    mapping, script = scripts.split('</script>\n<script type="module">')
    script, tail = script.split('</script>')
    imports = json.loads(mapping)["imports"]
    imports["pair.mjs"] = data_url(module(checked(EDGE/"pair.mjs",
        "cc2312f7462822485b3da143c8dd974524e51da6fa1f700e08d382f676814ad0")).encode())
    imports["compare.mjs"] = data_url(geometry().encode())
    for name in ("patella-format", "patella", "knee-robot", "assembly", "audit", "closeup"):
        imports[name+".mjs"] = data_url(module(HERE/(name+".mjs")).encode())
    imports["stage.mjs"] = data_url(stage().encode())
    new_map = json.dumps({"imports": imports}, separators=(",", ":"))
    original = csp(mapping)+" "+csp(script)

    script = once(script, "from 'scenes.mjs'", "from 'assembly.mjs'")
    script = once(script, "from 'distal.mjs'", "from 'patella.mjs'")
    script = once(script, "nine.profile", "left24.profile")
    script = once(script, "nineKeys:profile?.nineKeys??null,", """previousKeys:profile?.previousKeys??null,previousSamples:profile?.previousSamples??null,
  patellaKeys:profile?.patellaKeys??null,patellaSamples:profile?.patellaSamples??null,
  nineKeys:profile?.nineKeys??null,""")
    script = script.replace("Прогноз для 23 объектов готов", "Прогноз для 24 объектов готов")
    script = once(script, "label('note',demo?", """label('cover',demo?'Накладка':'Надколенник');
  label('note',demo?""")
    script = once(script, "«Левая стопа» открывает выбор деталей 25–39. Демо на роботе, без расчёта сил.",
                  "«Левое колено» приближает накладку 41. Демо на роботе, без расчёта сил.")
    script = once(script, "Поза 25 управляет группой 26–39. Пол из записи. Эталон P0 — исходная B при 1×.",
                  "Надколенник 41 следует за бедром 40. Эталон P0 — исходная B при 1×.")
    if "</script" in script.lower():
        raise ValueError("script close")
    app = once(app, original, csp(new_map)+" "+csp(script))
    app = once(app, "</style>", (HERE/"knee.css").read_text(encoding="utf-8")+"\n</style>")
    app = app.replace("23/160", "24/160")
    app = once(app, "23 по расчёту · 137 из записи", "24 по расчёту · 136 из записи")
    foot_button = '<button data-view="foot"'
    app = once(app, foot_button,
               '<button data-view="knee" aria-pressed="false" '
               'title="Приблизить левое колено в обоих окнах">Левое колено</button>\n          ' +
               foot_button)
    app = once(app, '<div class="seam">', """<div id="kneeNote" hidden><span>Левое колено</span><i></i><strong id="kneeName"></strong><em>40 → 41</em></div>
        <div class="seam">""")
    app = once(app, '<em>40</em></span>', """<em>40</em></span>
          <span><i class="knee"></i><span id="cover">Накладка</span> <em>41</em></span>""")
    app = once(app, "<b>nine.profile</b>", "<b>left24.profile</b>")
    app = once(app, "Здесь подходит тот же профиль 9/160. Браузер проверит 23 объекта",
               "Нужен профиль из комплекта 24/160. Браузер проверит 24 объекта")
    app = once(app, "Ещё 137 объектов идут из записи.", "Ещё 136 объектов идут из записи.")
    app = once(app, '<p id="details"></p>', """<p id="details"></p>
  <p><b>Левое колено · 40 → 41.</b> Выберите этот ракурс и нажмите «Удержание».
  Справа розовым показан левый надколенник 41. Его положение и поворот на ключах
  вычисляются от левого бедра 40 с полным преобразованием из отдельного источника lower.
  Правый надколенник 20 воспроизводится из записи. В демо эти роли выполняют накладки робота.
  Кнопка сброса возвращает вид ¾.</p>""")
    return (app+'<script type="importmap">'+new_map+'</script>\n<script type="module">'+script+'</script>'+tail).encode()


def qa(app):
    # Loader checks the whole page before reading its embedded import map.
    entry = checked(old["nine"]["PRIOR"]/"qa-entry.mjs",
                    "b27d6dbe5ac13346fce93f0a4b72f138b486cf77c539bf77e4c16cda920d287e")
    s = once(entry.read_text(encoding="utf-8"), "HTML_PIN", sha(app))
    extras = [checked(EDGE/"source.mjs",
               "26aadd054d335d074216ce92a30157c5821159c4f65c97539f97ddb9f52fba3d"),
              checked(EDGE/"timeline.mjs",
               "d707acdae7a9a1e473578e1e0d42eb31e1950b1db4996feb8ab8fe9a20dbc588")]
    s = once(s, "imports['controls.mjs']=", "".join(
        f"imports['{path.name}']='{data_url(module(path).encode())}';\n  " for path in extras) +
        "imports['controls.mjs']=")
    s = once(s, "CONTROLS_DATA_URL", data_url(module(HERE/"controls.mjs").encode()))
    return once(s, "CLI_DATA_URL", data_url(module(HERE/"check.mjs").encode())).encode()


def bundle(out, app, profile_path, lower):
    # Preflight on the raw right producer before packaging. Only ship the
    # authenticated compact local commands, never the producer file or B.
    result = subprocess.run(["node", "check.mjs", "--drive", str(profile_path.absolute()),
                             "--lower", str(lower.absolute())], capture_output=True, cwd=HERE)
    if result.returncode:
        raise ValueError("run check.mjs --drive PROFILE --lower LOWER to diagnose the source")
    receipt = json.loads(result.stdout)
    profile = profile_path.read_bytes()
    if (profile_path.is_symlink() or len(profile) != 508296 or sha(profile) != receipt["sha"]
            or receipt["stage"] != "forecast-frozen" or receipt["commands"] != 571
            or receipt["calculatedKeys"] != 13704 or receipt["seek2BKeys"] != 0):
        raise ValueError("source seal")
    files = {"START-RU.txt": (HERE/"START-RU.txt").read_bytes(), "preview.html": app,
             "start.py": old["prior"]["launcher"](app), "left24.profile": profile,
             "qa.mjs": qa(app), "browser_test.py": (HERE/"browser_test.py").read_bytes(),
             "THREE-MIT-LICENSE.txt": (old["base"]["VENDOR"]/"THREE-MIT-LICENSE.txt").read_bytes()}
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
        old["base"]["serve"](app, 0)
    elif args.html:
        with args.html.open("xb") as f:
            f.write(app)
    else:
        bundle(args.bundle, app, args.drive, args.lower)
    print("HTML", len(app), sha(app))
