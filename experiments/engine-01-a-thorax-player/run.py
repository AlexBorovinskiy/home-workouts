"""In-memory QA overlay for the pinned 45-view package. No output HTML on disk."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
PLAYER = {
    "preview.html": "f218bedb687b26c19e0a97f74a60a37980ff129389b61444d2f29366035abae7",
    "qa.mjs": "f6c8eae28414ea4a71699ee0c7d661328299eda8e503907fb8ff50b4a33bb0f7",
    "start.py": "d5191c02be8214ee2f20f8a4b1f77ead9159ab382bff9ccbdfdb6e0f1f8ce49d",
}
ADAPTER = {
    "thorax.mjs": "ba12bdf74620d70e1f2aaf8c038a651ab47e2bf4286263621be5e64831ceaf17",
    "coupled-world.mjs": "2714ceb1742e44b8227f39249f820b9e0fbcc769a004ff001aac71ecbe127493",
    "coupled.mjs": "d3e0d09aa1ccf1170e23772ec74a1d85a8d9cd4af89b737fa3582bd88bd969d5",
}


def checked(root, pins):
    files = {}
    for name, pin in pins.items():
        path = root / name
        if path.is_symlink() or not path.is_file():
            raise ValueError("dependency-missing")
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != pin:
            raise ValueError("dependency-hash")
        files[name] = raw.decode("utf8")
    return files


def once(src, before, after):
    if src.count(before) != 1:
        raise ValueError("template-mismatch")
    return src.replace(before, after)


def encoded(source):
    return "data:text/javascript;base64," + base64.b64encode(source.encode()).decode()


def decoded(url):
    return base64.b64decode(url.split(",", 1)[1], validate=True).decode()


def link_adapter(browser):
    folder = HERE / "adapter"
    adapter = checked(folder if folder.is_dir() else HERE.parent / "engine-01-a-thorax", ADAPTER)
    for name in adapter:
        adapter[name] = re.sub(r"from '(?:\.\.?/)+(?:[\w-]+/)*([\w-]+\.mjs)'",
                               lambda m: "from '" + ("three" if m[1] == "three-anatomy.mjs" else m[1]) + "'",
                               adapter[name])
    # Expose exactly the frozen forecast and ordered IDs used by the existing
    # authenticated comparison. All validation and matrix operations stay intact.
    entry = once(adapter["coupled.mjs"], "return Object.freeze({receipt,compareSeek2});",
                 "return Object.freeze({receipt,compareSeek2,forecast,ids:base.ids});")
    if browser:
        # The browser uses WebCrypto over the identical LE bytes. CLI retains
        # the original Node hash implementation. Compare both in --demo tests.
        mod = adapter["coupled-world.mjs"]
        mod = once(mod, "import {createHash} from 'node:crypto';", "import {hashRows} from 'chain-view.mjs';")
        mod = once(mod, "export function forecastWorld(", "export async function forecastWorld(")
        mod = once(mod, "  const hash = createHash('sha256');", "")
        i, j = mod.index("  for (const row of keys) for"), mod.index("\n}\n\n// The real caller")
        adapter["coupled-world.mjs"] = mod[:i] + """  const rows=keys.map(k=>k.matrices);
  const keySha256=await hashRows(rows);
  const allSha256=await hashRows(rows.concat(midpoints.map(k=>k.matrices),probes.map(k=>k.matrices)));
  return Object.freeze({batches,keySha256,allSha256});""" + mod[j:]
        entry = once(entry, "const forecast = forecastWorld(", "const forecast = await forecastWorld(")
        entry = once(entry, "import {inflateRawSync} from 'node:zlib';", "const inflateRawSync=undefined;")
    adapter["coupled.mjs"] = entry
    return adapter


def verify_runtime(old):
    # Pins used by e3f42fba/check-coupled.mjs. Undo only bare import names
    # in verification copies. The actual shared player modules are unchanged.
    pins = {
        "archive.mjs": "64a908b5290715dbe87f3d6559a663e13ca5dd916b83e333b576790192abb8f0",
        "importer.mjs": "3c52c974d92d147df28d64621563199cda345bdc5764d309b9ca1e705f11d9af",
        "kinematics.mjs": "a5f3b7394efb4d3a91ca58b4060ab7b768ec623483bf53b103f3715d6759442b",
        "three": "100a695a1f790c119eb782ba37f86ff3fa5aefedda4dfec4b601973b14ba5f66",
        "assert-true": "5c90a30cb2d440cd87a87c1c3194ad33a4c3de29ab8e3fe9c55ba7eb220890e4",
    }
    for name, pin in pins.items():
        src = decoded(old[name])
        if name == "importer.mjs":
            src = once(src, "from 'archive.mjs'", "from './archive.mjs'")
        if name == "kinematics.mjs":
            src = once(src, "from 'three'", "from '../opensim-lab/vendor/three-anatomy.mjs'")
            src = once(src, "from 'assert-true'", "from 'node:assert/strict'")
        if hashlib.sha256(src.encode()).hexdigest() != pin:
            raise ValueError("runtime-binding")


def view(original):
    # Separate copy in the transient module map. Keep openRecording's original
    # check-before-read, leg geometry checks and the post-draw verification.
    src = once(original, "import {slots,checkProfile,motion} from 'legs.mjs';",
               "import {slots,checkProfile,motion,verifyTarget} from 'feed.mjs';\n"
               "import {SLOTS} from 'thorax.mjs';")
    src = once(src, "import {bilateralRobot} from 'leg-robot.mjs';", "import {fixture} from 'fixture.mjs';")
    i, j = src.index("export async function openDemo"), src.index("// Each metatarsal")
    src = src[:i] + """export async function openDemo(variant='normal') {
  const {input,drive}=await fixture(variant);
  return pair(input,drive);
}
""" + src[j:]
    src = once(src, "const selectable=", "for (const n of SLOTS) tint.push(n<107?0xff964f:0x4fc8f5);\n"
               "need(tint.length===slots.length,'inlet-color');\nconst selectable=")
    src = once(src, "const data=await importReplay", "const comparison=verifyTarget(drive,input);\n"
               "  const data=await importReplay")
    src = once(src, "context.length===115", "context.length===73 && context.every(i=>!SLOTS.includes(i))")
    src = once(src, "Object.freeze({data,drive,scene,", "Object.freeze({data,drive,comparison,scene,")
    return src.replace("115 context", "73 context").replace("all 45 before", "all 87 before")


def mapping(stock, browser):
    old = json.loads(stock)["imports"]
    verify_runtime(old)
    imports = dict(old)
    extra = link_adapter(browser)
    original = decoded(old["leg-view.mjs"])
    extra["combined-view.mjs"] = view(original)
    files = ["fixture.mjs", "feed.mjs", "audit.mjs"]
    if browser:
        src = once(decoded(old["stage.mjs"]), "from 'legs.mjs'", "from 'feed.mjs'")
        extra["combined-stage.mjs"] = once(src, "addedLit:slots.slice(26).filter",
            "bodyLit:slots.slice(45).filter(i=>pair.left[i].material!==pair.right[i].material).length,\n"
            "      addedLit:slots.slice(26,45).filter")
    else:
        files += ["check.mjs", "controls.mjs"]
        extra["baseline.mjs"] = original + "\nexport {pair as baseline};\n"
    for name in files:
        extra[name] = (HERE/name).read_text(encoding="utf8")
    if set(extra) & old.keys():
        raise ValueError("module-collision")
    imports.update({k: encoded(v) for k, v in extra.items()})
    return json.dumps({"imports": imports}, separators=(",", ":"))


def csp(text):
    return "'sha256-" + base64.b64encode(hashlib.sha256(text.encode()).digest()).decode() + "'"


def page(header, old, main, tail):
    config = mapping(old, True)
    script = once(main, "from 'leg-view.mjs'", "from 'combined-view.mjs'")
    script = once(script, "from 'stage.mjs'", "from 'combined-stage.mjs'")
    script = once(script, "from 'leg-audit.mjs'", "from 'audit.mjs'")
    script = once(script, "{projectProfile,size} from 'legs.mjs'", "{projectProfile,sizes} from 'feed.mjs'")
    script = once(script, "const file=e.target.files[0];", "const files=Array.from(e.target.files);")
    script = once(script, "if (file) handler(file);", "if (files.length) handler(key==='pickDrive'?files:files[0]);")
    script = once(script, "async function chooseProfile(file)", "async function chooseProfile(files)")
    i, j = script.index("    need(file?.size===size"), script.index("  } catch (e) {fail('profile'")
    script = script[:i] + """    need(files.length===3 && sizes.every(n=>files.filter(f=>f.size===n).length===1),
      'three-sources-required');
    const inputs=await Promise.all(sizes.map(async n=>
      new Uint8Array(await files.find(f=>f.size===n).arrayBuffer())));
    profile=await projectProfile(...inputs);
    busy=false;
    message('Прогноз зафиксирован','45 + 42 · 571 ключ, 570 середин, 8 проб. SHA-256 ключей '+
      profile.keys.slice(0,16)+'… Теперь выберите исходный ZIP seek2 B.','pickZip');
""" + script[j:]
    script = script.replace("Сменить профиль", "Сменить входы").replace("1. Профиль", "1. Три файла")
    script = script.replace("Нет профиля", "Нет входов").replace("Выбрать профиль", "Выбрать три файла")
    script = script.replace("Синтетическое демо · не приёмка", "Синтетика · без B")
    script = script.replace("Профиль проверен", "Входы проверены").replace("Профиль не прошёл проверку",
                        "Входы не прошли проверку")
    script = script.replace("Выберите неизменённый legs45.profile из этого комплекта.",
                            "Выберите профиль ног, проекцию par A и исходный coupled вместе.")
    script = script.replace("Прогноз для 45 объектов готов.", "Прогноз для 45 + 42 объектов готов.")
    script = script.replace("Выберите локальный профиль этого комплекта.",
                            "Выберите три локальных файла одновременно.")
    script = once(script, "Выберите «Правая стопа» и наведите курсор на номер детали.",
                  "Робот · 37 голубых деталей корпуса и 5 оранжевых звеньев поясницы.")
    script = once(script, "Обе ноги используют внешний lower. Эталон P0 — исходная B при 1×.",
                  "Диагностика · ноги из lower, корпус из par A и шести мировых поправок.")
    i, j = script.index("  oldKeys:profile?"), script.index("  time:pair?.pose.time")
    script = script[:i] + """  legKeys:profile?.legKeys??null,legSamples:profile?.legSamples??null,
  bodyKeys:profile?.bodyKeys??null,bodyAll:profile?.bodyAll??null,
  scope:profile?.receipt.scope??null,
""" + script[j:]
    script = once(script, "Профиль '+profile.sha.slice(0,12)+'… проверен до открытия B.",
                  "Все три входа проверены. Прогноз '+profile.keys.slice(0,16)+'… зафиксирован до открытия B.")
    header = once(header, 'id="drive" type="file" accept=".profile"', 'id="drive" type="file" multiple')
    header = header.replace("45/160", "45 + 42").replace("ПРЕДПРОСМОТР А", "ЛАБОРАТОРИЯ А")
    header = header.replace("1. Профиль", "1. Три файла")
    header = once(header, "45 по расчёту · 115 из записи", "45 + 42 по расчёту · 73 из записи")
    header = once(header, "Как открыть запись B", "Проверка корпуса · только для QA")
    i, j = header.index("    <li>В папке"), header.index("    <li>Нажмите «2.")
    header = header[:i] + """    <li>Для синтетики ничего не требуется. Для проверки B выберите вместе
    <b>legs45.profile</b>, точную проекцию par A и <b>shoulder01_coupled_par_gain1.0.json</b>.
    Кнопка архива доступна только после проверки входов и расчёта прогноза.</li>
""" + header[j:]
    header = once(header, "две половины таза и обе ноги. Ещё 115 объектов идут из записи.",
                  "обе половины таза, ноги, 37 объектов грудной клетки и 5 поясничных звеньев. "
                  "Плечи, руки и голова входят в 73 объекта из записи.")
    header = once(header, csp(old)+" "+csp(main), csp(config)+" "+csp(script))
    return (header+'<script type="importmap">'+config+'</script>\n<script type="module">'+script+
            '</script>'+tail).encode()


def run(args):
    if len(args) < 3 or args[0] != "--player" or args[1].startswith("--"):
        raise ValueError("arguments")
    folder = Path(args[1]).resolve()
    files = checked(folder, PLAYER)
    shell, scripts = files["preview.html"].split('<script type="importmap">')
    old, scripts = scripts.split('</script>\n<script type="module">')
    main, tail = scripts.split("</script>")
    flags = args[2:]
    if flags in (["--lab"], ["--stock"]):
        app = page(shell, old, main, tail) if flags == ["--lab"] else files["preview.html"].encode()
        # Pinned localhost-only handler. It serves exactly the app, never a directory.
        space = {}
        exec(files["start.py"].split("\napp = Path(")[0], space)
        space["serve"](app, 0)
        return 0
    cmd = [os.environ.get("NODE", "node"), str(HERE/"runner.mjs"), str(folder), *flags]
    return subprocess.run(cmd, input=mapping(old, False).encode()).returncode


if __name__ == "__main__":
    try:
        sys.exit(run(sys.argv[1:]))
    except (OSError, ValueError, KeyError) as e:
        code = str(e) if re.fullmatch("[a-z-]{2,40}", str(e)) else "dependencies"
        print(json.dumps(dict(blocked=True, reason=code)), file=sys.stderr)
        sys.exit(1)
