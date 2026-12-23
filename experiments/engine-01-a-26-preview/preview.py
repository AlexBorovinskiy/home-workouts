"""Build only the 26/160 preview. The old preview and input files stay unchanged."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import runpy
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / "engine-01-a-24-preview"
RIGHT = HERE.parent / "engine-01-a-right-proximal"


def sha(data):
    return sha256(data).hexdigest()


def checked(path, expected):
    if sha(path.read_bytes()) != expected:
        raise ValueError("dependency identity")
    return path


old = runpy.run_path(str(checked(PRIOR / "preview.py",
    "6823274ebd6b8df5983a89ef169ad1b2024b9b3189c0b47e8cdb99be70c5afa7")))
once, data_url, csp = (old[k] for k in ("once", "data_url", "csp"))


def module(path):
    return re.sub(r"from '\.\./engine-01-a-(?:24-preview|pelvis-femur|right-proximal)/([a-z-]+\.mjs)'",
                  r"from '\1'", old["module"](path))


def span(src, begin, end):
    i = src.index(begin)
    return src[i:src.index(end, i)]


def verify_wire():
    # Private closures in the accepted Node command. Keep its rig and both
    # single-use key operations literally identical without loading Node in a browser.
    original = checked(RIGHT / "chain.mjs",
        "c91c1ff886a674ebd484765411a1ff4a766356cefad04b131b5f5166aba80c91").read_text(encoding="utf-8")
    current = (HERE / "joints.mjs").read_text(encoding="utf-8")
    if (span(original, "const eye=", "function rowsFor") != span(current, "const eye=", "function wire(")
            or span(original, "function wire(", "  const links=") !=
            span(current, "function wire(", "  return {hip,knee}")):
        raise ValueError("right chain differs")


def stage():
    code = once(old["stage"](), "from 'patella.mjs'", "from 'proximal.mjs'")
    # pair.verify checks the unmodified world bases before and after both draws.
    return once(code, "stats={linked,view,", """stats={linked,view,
      canonicalWorld:true,
      proximalDrawn:drawn.every(s=>s.has(19) && s.has(0)),
      proximalLit:[19,0].filter(i=>pair.left[i].material!==pair.right[i].material).length,
      untouched:[1,20,...pair.supports.filter(i=>!pair.left[i].geometry.userData.localReflectionZ)]
        .filter(i=>pair.left[i].material===pair.right[i].material &&
          pair.left[i].matrixWorld.equals(pair.right[i].matrixWorld)).length,""")


def build():
    verify_wire()
    src = old["build"]()
    if sha(src) != "94b021b0b9d4000730446f3570a3301c1077a3f7a6c9957abe3e39d5712824b0":
        raise ValueError("24/160 page identity")
    app, scripts = src.decode().split('<script type="importmap">')
    mapping, script = scripts.split('</script>\n<script type="module">')
    script, tail = script.split('</script>')
    imports = json.loads(mapping)["imports"]
    body = checked(HERE.parent / "engine-01-a-pelvis-femur" / "body.mjs",
                   "10feccfc7840a8d43bce38b3208a55f8d09b0d1566f9077f3fc3abc1c7efedcf")
    imports["body.mjs"] = data_url(module(body).encode())
    for name in ("chain-format", "joints", "proximal", "right-robot", "assembly", "audit"):
        imports[name+".mjs"] = data_url(module(HERE / (name+".mjs")).encode())
    imports["stage.mjs"] = data_url(stage().encode())
    new_map = json.dumps({"imports": imports}, separators=(",", ":"))
    original = csp(mapping)+" "+csp(script)

    script = once(script, "from 'patella.mjs'", "from 'proximal.mjs'")
    script = once(script, "left24.profile", "chain26.profile")
    script = once(script, "previousKeys:profile?.previousKeys??null,", """keptKeys:profile?.keptKeys??null,keptSamples:profile?.keptSamples??null,
  rightKeys:profile?.rightKeys??null,rightSamples:profile?.rightSamples??null,
  previousKeys:profile?.previousKeys??null,""")
    script = script.replace("Прогноз для 24 объектов готов", "Прогноз для 26 объектов готов")
    script = once(script, "label('note',demo?", """label('rightShin',demo?'Правый щиток':'Правая большеберцовая');
  label('note',demo?""")
    script = once(script, "«Левое колено» приближает накладку 41. Демо на роботе, без расчёта сил.",
                  "Выберите «Спереди» и «Удержание», чтобы рассмотреть правое бедро 19 и щиток 0.")
    script = once(script, "Надколенник 41 следует за бедром 40. Эталон P0 — исходная B при 1×.",
                  "Правое бедро 19 и голень 0 используют внешний lower. Эталон P0 — исходная B при 1×.")
    if "</script" in script.lower():
        raise ValueError("script close")
    app = once(app, original, csp(new_map)+" "+csp(script))
    app = once(app, "</style>", (HERE/"right.css").read_text(encoding="utf-8")+"\n</style>")
    app = app.replace("24/160", "26/160")
    app = once(app, "24 по расчёту · 136 из записи", "26 по расчёту · 134 из записи")
    app = once(app, '<em>127 / 128</em></span>', """<em>127 / 128</em></span>
          <span class="right-set">
            <span><i class="thigh-r"></i>Правое бедро <em>19</em></span>
            <span><i class="shin-r"></i><span id="rightShin">Правый щиток</span> <em>0</em></span>
          </span>""")
    app = once(app, 'aria-label="Новые объекты левой стопы"', 'aria-label="Объекты левой стопы"')
    app = once(app, "left24.profile", "chain26.profile")
    app = once(app, "Браузер проверит 24 объекта", "Браузер проверит 26 объектов")
    app = once(app, "Ещё 136 объектов идут из записи.", "Ещё 134 объекта идут из записи.")
    app = once(app, '<p id="details"></p>', """<p id="details"></p>
  <p><b>Правая нога · 128 → 19 → 0.</b> Выберите «Спереди», затем «Удержание».
  В правом окне оранжевым выделено правое бедро 19, салатовым — большеберцовая кость 0.
  На ключах бедро следует за правой ролью таза 128 и получает мировую ориентацию из lower.
  Положение голени определяется текущей позой 19, поворотом и смещением из того же источника.
  Правые надколенник 20, малоберцовая кость 1 и стопа 2–18 остаются в записи.
  В демо у робота свои движения. Ракурс меняет только камеру.</p>""")
    app = once(app, "Справа на ключах рассчитываются крестец", "Также справа на ключах рассчитываются крестец")
    return (app+'<script type="importmap">'+new_map+'</script>\n<script type="module">'+script+'</script>'+tail).encode()


def qa(app):
    # Only QA needs the producer byte reader. Copy the pinned reader,
    # command reducer and dependencies directly, without solver duplication.
    src = module(checked(HERE.parent / "engine-01-a-left-hip" / "input.mjs",
        "1c9756873b8bee055e346d3abd3115ec1fa65b4c1936c48357402bb705075718"))
    reader = ("""import {createHash} from 'node:crypto';
import {lstatSync,readFileSync} from 'node:fs';
import {need} from 'basis.mjs';
""" + span(src, "export const CLOCK", "const series") +
              span(src, "export const sha =", "export function git("))
    edge = module(checked(RIGHT / "inputs.mjs",
        "77eb774118c853cd9af3fb0fe1c50855123570a9be904120ec07d879c71e439e"))
    reducer = ("""import {createHash} from 'node:crypto';
import {Matrix4,Vector3} from 'three';
import {inverse,need} from 'basis.mjs';
import {read,CLOCK,doubles,sha} from 'input.mjs';
""" + span(edge, "export const pins=", "function checked(") +
               span(edge, "export function lowerBytes(", "async function lower("))
    entry = checked(HERE.parent / "engine-01-a-six-preview" / "qa-entry.mjs",
                    "b27d6dbe5ac13346fce93f0a4b72f138b486cf77c539bf77e4c16cda920d287e")
    s = once(entry.read_text(encoding="utf-8"), "HTML_PIN", sha(app))
    s = once(s, "imports['controls.mjs']=", f"""imports['input.mjs']='{data_url(reader.encode())}';
  imports['inputs.mjs']='{data_url(reducer.encode())}';
  imports['controls.mjs']=""")
    s = once(s, "CONTROLS_DATA_URL", data_url(module(HERE / "controls.mjs").encode()))
    return once(s, "CLI_DATA_URL", data_url(module(HERE / "check.mjs").encode())).encode()


def bundle(out, app, profile_path, lower):
    # Preflight on the raw right producer before packaging. Only ship the
    # authenticated compact local commands, never the producer file or B.
    result = subprocess.run(["node", "check.mjs", "--drive", str(profile_path.absolute()),
                             "--lower", str(lower.absolute())], capture_output=True, cwd=HERE)
    if result.returncode:
        raise ValueError("run check.mjs --drive PROFILE --lower LOWER to diagnose the source")
    receipt = json.loads(result.stdout)
    profile = profile_path.read_bytes()
    if (profile_path.is_symlink() or len(profile) != 652077 or sha(profile) != receipt["sha"]
            or receipt["stage"] != "forecast-frozen" or receipt["commands"] != 571
            or receipt["calculatedKeys"] != 14846 or receipt["seek2BKeys"] != 0):
        raise ValueError("source seal")
    files = {"START-RU.txt": (HERE/"START-RU.txt").read_bytes(), "preview.html": app,
             "start.py": old["old"]["prior"]["launcher"](app), "chain26.profile": profile,
             "qa.mjs": qa(app), "browser_test.py": (HERE/"browser_test.py").read_bytes(),
             "THREE-MIT-LICENSE.txt": (old["old"]["base"]["VENDOR"]/"THREE-MIT-LICENSE.txt").read_bytes()}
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
        old["old"]["base"]["serve"](app, 0)
    elif args.html:
        with args.html.open("xb") as f:
            f.write(app)
    else:
        bundle(args.bundle, app, args.drive, args.lower)
    print("HTML", len(app), sha(app))
