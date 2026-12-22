"""Create an offline 6/160 page, or a new private package with one authenticated profile."""
import argparse
import base64
from hashlib import sha256
import json
from pathlib import Path
import re
import runpy
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / "engine-01-a-left-preview"
PROFILE = "cd73ee5a4ffd4d2b7182da9562262db782c85347d55a51aac92ece10c31c64c0"
SIZE = 213463


def sha(b):
    return sha256(b).hexdigest()


def checked(name, pin):
    path = PRIOR/name
    if sha(path.read_bytes()) != pin:
        raise ValueError("changed dependency "+name)
    return path


def once(source, old, new):
    if source.count(old) != 1:
        raise ValueError("unexpected source marker")
    return source.replace(old, new)


# Reuse the previous bundler, vendor, core, clock, input checks, camera and controls.
prior = runpy.run_path(str(checked("preview.py", "885630239573c6440fb3032e07ac6665cd00367e17381fe9cac31f7ba48d0ad9")))
base_modules, base = prior["base_modules"]()
data_url = base["data_url"]


def module(path):
    code = prior["module"](path)
    return re.sub(r"from '\.\./engine-01-a-left-preview/([a-z-]+\.mjs)'", r"from '\1'", code)


def build():
    modules = dict(base_modules)
    for name, pin in {
        "profile.mjs": "494c2970301853696efdd404b4cd976aa8ab8dcc01515287d2efab85c580d77e",
        "chain-view.mjs": "d407d84189b7efc0dc021ad0ed4dbd83b25b511e2a13f9274dabbeaef338d439",
        "robot.mjs": "b7b07a2ae45bcdd25555a0735b275970da144cca08df099f722dde8791ebaed4"
    }.items():
        modules[name] = data_url(module(checked(name, pin)).encode())
    for name in ("format.mjs", "six.mjs", "comparison.mjs", "audit.mjs"):
        modules[name] = data_url(module(HERE/name).encode())
    modules["basis.mjs"] = data_url(module(HERE.parent/"engine-01-a-left-hip/basis.mjs").encode())
    stage = module(checked("stage.mjs", "3fbf8c515de907c122f452aed38eaa3c086c3aab6a96b32ead38d251c2904dfe"))
    stage = once(stage, "from 'chain-view.mjs'", "from 'six.mjs'")
    modules["stage.mjs"] = data_url(once(stage, "drawnFive:", "drawnSix:").encode())
    mapping = json.dumps({"imports": modules}, separators=(",", ":"))

    player = module(checked("player.mjs", "ef06cebe651543d652df185230c269eb4f3cb84743dcc7e87ede9fd25340ccf6"))
    player = once(player, "from 'profile.mjs'", "from 'six.mjs'")
    player = once(player, "left.profile", "six.profile")
    player = once(player, "label('pelvis',demo?'Пояс':'Таз');",
                  """label('pelvis',demo?'Пояс':'Таз');
  label('tibia',demo?'Щиток':'Большеберцовая');
  label('fibula',demo?'Стойка':'Малоберцовая');""")
    if player.count("Пять дорожек готовы") != 2:
        raise ValueError("unexpected profile label")
    player = player.replace("Пять дорожек готовы", "Шесть дорожек готовы")
    player = once(player, "samples:profile?.samples??null,",
                  """samples:profile?.samples??null,
  priorKeys:profile?.priorKeys??null,priorSamples:profile?.priorSamples??null,
  childKeys:profile?.childKeys??null,childSamples:profile?.childSamples??null,""")
    license_text = (base["VENDOR"]/"THREE-MIT-LICENSE.txt").read_text(encoding="utf-8")
    script = "/*\n"+license_text+"*/\n"+player
    if "</script" in script.lower():
        raise ValueError("unexpected script")
    app = checked("index.html", "7fb7c46df4f3b37b2dc5002c0fefc62d7c570b0e477aefa216809b7a10607104").read_text(encoding="utf-8")
    styles = checked("style.css", "eede3f224bbd355a00b5518a1c786d7f77000fa94371a9b79a54513c52c2eda1").read_text(encoding="utf-8")
    styles += (HERE/"six.css").read_text(encoding="utf-8")
    app = once(app, "Приседание · Сравнение", "Приседание · 6/160")
    app = once(app, "5 рассчитано · 155 из записи", "6 рассчитано · 154 из записи")
    app = once(app, "Левая голень <em>21</em>",
               '<span id="tibia">Щиток</span> <em>21</em></span>\n'
               '          <span><i class="fibula"></i><span id="fibula">Стойка</span> <em>22</em>')
    app = once(app, "left.profile", "six.profile")
    app = once(app, "левое бедро и левая большеберцовая кость. Остальные 155 объектов",
               "левое бедро и обе кости левой голени. Малоберцовая кость 22 показана сиреневым. "
               "Её поза следует за рассчитанной большеберцовой костью 21. Остальные 154 объекта")
    app = once(app, "Между ключами интерполируются мировые позы.",
               "Между ключами интерполируются мировые позы. Крепление 21 → 22 проверено для этого движения.")
    hashes = " ".join("'sha256-"+base64.b64encode(sha256(s.encode()).digest()).decode()+"'" for s in (mapping, script))
    app = once(once(app, "APP_HASHES", hashes), "/* STYLE */", styles)
    return once(app, "<!-- SCRIPTS -->",
                f'<script type="importmap">{mapping}</script>\n<script type="module">{script}</script>').encode()


def qa(app):
    text = (HERE/"qa-entry.mjs").read_text(encoding="utf-8")
    text = once(text, "HTML_PIN", sha(app))
    text = once(text, "CONTROLS_DATA_URL", data_url(module(HERE/"controls.mjs").encode()))
    return once(text, "CLI_DATA_URL", data_url(module(HERE/"check.mjs").encode())).encode()


def bundle(out, app, path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size != SIZE:
        raise ValueError("expected six.profile")
    profile = path.read_bytes()
    if sha(profile) != PROFILE:
        raise ValueError("profile identity")
    files = {"START-RU.txt": (HERE/"START-RU.txt").read_bytes(), "preview.html": app,
             "start.py": prior["launcher"](app), "six.profile": profile, "qa.mjs": qa(app),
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
