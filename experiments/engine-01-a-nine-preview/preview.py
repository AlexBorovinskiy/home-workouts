"""Build a separate offline 9/160 comparison from the immutable six-track page."""
import argparse
import base64
from hashlib import sha256
import json
from pathlib import Path
import re
import runpy
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / "engine-01-a-six-preview"
SIZE = 433809
PROFILE = "11689cdc72129e25503bd971bc517785ca763cb4454cf460bc1de0bc3fa165d6"


def sha(b):
    return sha256(b).hexdigest()


def checked(path, pin):
    if sha(path.read_bytes()) != pin:
        raise ValueError("dependency identity")
    return path


six = runpy.run_path(str(checked(PRIOR/"preview.py",
    "c16a101466a99a6c1cf40c757e325630b3b8c4632a9234ed90666b35f55a037e")))
base, prior, data_url, once = (six[k] for k in ("base", "prior", "data_url", "once"))


def module(path):
    code = six["module"](path)
    return re.sub(r"from '\.\./engine-01-a-(?:six-preview|left-hindfoot|left-knee)/([a-z-]+\.mjs)'",
                  r"from '\1'", code)


def build():
    original = six["build"]()
    if sha(original) != "aae1b29109012aa48c4b3c7a62ffdeb713a32fc0015db7cf16f13cbb9a72f909":
        raise ValueError("six-track page identity")
    app, scripts = original.decode().split('<script type="importmap">')
    mapping, script = scripts.split('</script>\n<script type="module">')
    script, tail = script.split('</script>')
    modules = json.loads(mapping)["imports"]
    # Include the exact three-link implementation. Only its pure reflection
    # dependency is needed. No Node filesystem, raw tracks or QA controls.
    chain = checked(HERE.parent/"engine-01-a-left-hindfoot/chain.mjs",
                    "016ecc3312aa170b4665b950f4473df84dcf6b3fdd3e2c6785180bc0ea8c5dce")
    left = module(checked(HERE.parent/"engine-01-a-left-knee/left.mjs",
                          "22c754a976f15d7de3d73c2a6817d120003f8eb6fd2a90235b16492d1ba9edfb"))
    reflected = [re.search(pattern, left, re.M).group() for pattern in
                 (r"^import \* as T from 'three';", r"^const S = [^\n]+;",
                  r"^export function mirror\(matrix\) \{\n[^\n]+\n\}")]
    modules["left.mjs"] = data_url("\n".join(reflected).encode())
    modules["chain.mjs"] = data_url(module(chain).encode())
    for name in ("nine-format", "nine", "demo", "comparison", "floor", "audit", "stage"):
        modules[name+".mjs"] = data_url(module(HERE/(name+".mjs")).encode())
    new_map = json.dumps({"imports": modules}, separators=(",", ":"))

    def csp(code):
        return "'sha256-"+base64.b64encode(sha256(code.encode()).digest()).decode()+"'"

    old_hash = csp(mapping)+" "+csp(script)
    script = once(script, "from 'six.mjs'", "from 'nine.mjs'")
    script = once(script, "six.profile", "nine.profile")
    if script.count("Шесть дорожек готовы") != 2:
        raise ValueError("profile labels")
    script = script.replace("Шесть дорожек готовы", "Девять дорожек готовы")
    script = once(script, "label('fibula',demo?'Стойка':'Малоберцовая');",
                  """label('fibula',demo?'Стойка':'Малоберцовая');
  label('talus',demo?'Ботинок':'Таранная');
  label('heel',demo?'Пятка':'Пяточная');
  label('navicular',demo?'Носок':'Ладьевидная');""")
    script = once(script, "Демо на роботе. Стопы следуют записи. Полной FK нет.",
                  "В демо выделены три новые детали левой стопы. Физика опоры не рассчитывается.")
    script = once(script, "Стопы и пол из записи. Полной FK нет. Эталон P0 — исходная B при 1×.",
                  "Новые расчёты — три кости левой стопы. Пол из записи. Эталон P0 — исходная B при 1×.")
    for old, new in (("priorKeys","sixKeys"), ("priorSamples","sixSamples"),
                     ("childKeys","footKeys"), ("childSamples","footSamples")):
        if script.count(old) != 2:
            raise ValueError("hash labels")
        script = script.replace(old,new)
    if "</script" in script.lower():
        raise ValueError("script close")

    app = once(app, old_hash, csp(new_map)+" "+csp(script))
    app = once(app, "</style>", (HERE/"nine.css").read_text(encoding="utf-8")+"\n</style>")
    app = once(app, "Приседание · 6/160", "Приседание · 9/160")
    app = once(app, 'ПРЕДПРОСМОТР А</span>', '<b>ПРЕДПРОСМОТР А · </b>9/160</span>')
    app = once(app, "6 рассчитано · 154 из записи", "9 рассчитано · 151 из записи")
    app = once(app, "six.profile", "nine.profile")
    app = once(app, "Сзади</button>", 'Сзади</button>\n          <button data-view="foot" aria-pressed="false">Левая стопа</button>')
    app = once(app, '<em>22</em></span>', """<em>22</em></span>
          <span class="foot-set" aria-label="Новые объекты левой стопы">
            <span><i class="talus"></i><span id="talus">Ботинок</span> <em>23</em></span>
            <span><i class="heel"></i><span id="heel">Пятка</span> <em>24</em></span>
            <span><i class="navicular"></i><span id="navicular">Носок</span> <em>25</em></span>
          </span>""")
    app = once(app, "Остальные 154 объекта, включая стопы, идут из записи.",
               "От 21 также рассчитываются таранная 23, пяточная 24 и ладьевидная 25. "
               "Кнопка «Левая стопа» приближает их в обоих окнах. Ещё 151 объект воспроизводится из записи.")
    app = once(app, "Ориентация правого бедра и относительная поза правого колена получены из отдельного lower.",
               "Профиль содержит команды из отдельного источника lower для правого бедра, колена и трёх переходов стопы. "
               "Отдельно сверяются высоты пятки и передней части стопы относительно видимого пола.")
    return (app+'<script type="importmap">'+new_map+'</script>\n<script type="module">'+script+'</script>'+tail).encode()


def qa(app):
    text = checked(PRIOR/"qa-entry.mjs","b27d6dbe5ac13346fce93f0a4b72f138b486cf77c539bf77e4c16cda920d287e").read_text(encoding="utf-8")
    text = once(text, "HTML_PIN", sha(app))
    text = once(text, "CONTROLS_DATA_URL", data_url(module(HERE/"controls.mjs").encode()))
    return once(text, "CLI_DATA_URL", data_url(module(HERE/"check.mjs").encode())).encode()


def bundle(out, app, path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size != SIZE:
        raise ValueError("expected nine.profile")
    profile = path.read_bytes()
    if sha(profile) != PROFILE:
        raise ValueError("profile identity")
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
    args = parser.parse_args()
    if bool(args.drive) != bool(args.bundle):
        parser.error("--bundle requires --drive, --html takes no inputs")
    app = build()
    if args.serve:
        base["serve"](app, 0)
    elif args.html:
        with args.html.open("xb") as f:
            f.write(app)
    else:
        bundle(args.bundle, app, args.drive)
    print("HTML", len(app), sha(app))
