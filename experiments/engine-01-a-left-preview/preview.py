"""Build a local-only comparison page, optionally bundle it with a verified drive."""
import argparse
import hashlib
from inspect import getsource
import json
from pathlib import Path
import re
import runpy
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
PLAYER = HERE.parent / "engine-01-a-offline-player"
PROFILE = "a3fe5746e3c12bb54064949a31cc00021b290155294716f740250a41c95b28af"


def sha(b):
    return hashlib.sha256(b).hexdigest()


def base_modules():
    # Reuse the old bundler's immutable vendor, rig inputs and browser adaptations.
    # Discard its UI, demo, sync, old profile and knee modules.
    if sha((PLAYER / "preview.py").read_bytes()) != "2f4f606439a72bf326c750b7a130442e4d9e8be54a1637238244a1f575cbe59f":
        raise ValueError("unexpected bundler")
    old = runpy.run_path(str(PLAYER / "preview.py"))
    for name, pin in {
        "archive.mjs": "64a908b5290715dbe87f3d6559a663e13ca5dd916b83e333b576790192abb8f0",
        "importer.mjs": "3c52c974d92d147df28d64621563199cda345bdc5764d309b9ca1e705f11d9af",
        "weld.mjs": "392dcfc485b1513c14e153ffe91f25a49a5a1f13f8195aacd7455cd65cc0290d",
    }.items():
        old["verified"](name, pin, PLAYER)
    old["verified"]("basis.mjs", "3993f10dff6d840f949f8840d72b25076f6fb6115690117df73a95a7de7c7c1e",
                    HERE.parent / "engine-01-a-left-hip")
    page = old["build"]().decode()
    data = page.split('<script type="importmap">', 1)[1].split('</script>', 1)[0]
    all_modules = json.loads(data)["imports"]
    keep = ("three", "assert-true", "kinematics.mjs", "rigfiles.mjs", "archive.mjs", "importer.mjs",
            "weld.mjs")
    return {name: all_modules[name] for name in keep}, old


def module(path):
    source = path.read_text(encoding="utf-8")
    source = source.replace("from '../../opensim-lab/vendor/three-anatomy.mjs'", "from 'three'")
    source = source.replace("from '../../motion-core/kinematics.mjs'", "from 'kinematics.mjs'")
    return re.sub(r"from '(?:\./|\.\./engine-01-a-(?:left-hip|offline-player)/)([a-z-]+\.mjs)'",
                  r"from '\1'", source)


def build():
    import base64
    modules, base = base_modules()
    paths = [HERE.parent / "engine-01-a-left-hip/basis.mjs"]
    paths.extend(HERE / (name+".mjs") for name in ("chain-view", "profile", "comparison", "audit", "robot", "stage"))
    for path in paths:
        modules[path.name] = base["data_url"](module(path).encode())
    mapping = json.dumps({"imports": modules}, separators=(",", ":"))
    license_text = (base["VENDOR"] / "THREE-MIT-LICENSE.txt").read_text(encoding="utf-8")
    js = "/*\n" + license_text + "*/\n" + module(HERE / "player.mjs")
    page = (HERE / "index.html").read_text(encoding="utf-8")
    style = (HERE / "style.css").read_text(encoding="utf-8")
    tags = ("APP_HASHES", "/* STYLE */", "<!-- SCRIPTS -->")
    if any(page.count(t) != 1 for t in tags) or "</script" in js.lower():
        raise ValueError("unexpected template")
    hashes = " ".join("'sha256-" + base64.b64encode(hashlib.sha256(v.encode()).digest()).decode() + "'"
                      for v in (mapping, js))
    scripts = f'<script type="importmap">{mapping}</script>\n<script type="module">{js}</script>'
    return page.replace(tags[0], hashes).replace(tags[1], style).replace(tags[2], scripts).encode()


def launcher(app):
    _, previous = base_modules()
    return f"""from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

{getsource(previous["serve"])}
app = Path(__file__).with_name("preview.html").read_bytes()
if sha256(app).hexdigest() != "{sha(app)}":
    raise SystemExit("Unexpected preview.html")
serve(app, 0)
""".encode()


def bundle(out, app, path):
    if not path.is_file() or path.is_symlink() or path.stat().st_size != 212667:
        raise ValueError("drive size")
    profile = path.read_bytes()
    if sha(profile) != PROFILE:
        raise ValueError("drive identity")
    files = {"START-RU.txt": (HERE / "START-RU.txt").read_bytes(), "preview.html": app,
             "start.py": launcher(app), "left.profile": profile,
             "browser_test.py": (HERE / "browser_test.py").read_bytes(),
             "THREE-MIT-LICENSE.txt": (HERE.parents[1] / "opensim-lab/vendor/THREE-MIT-LICENSE.txt").read_bytes()}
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
        base_modules()[1]["serve"](app, 0)
    elif args.html:
        with args.html.open("xb") as f:
            f.write(app)
    else:
        bundle(args.bundle, app, args.drive)
    print("HTML", len(app), sha(app))
