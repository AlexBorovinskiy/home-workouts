"""Assemble matched orthographic CT captures without adjusting the views."""

from hashlib import sha256
import json
from pathlib import Path
import sys
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image, ImageDraw, ImageFont

folder = Path(sys.argv[1])
manifest = json.loads((folder / "source.json").read_text())
montages = []
font_root = Path("/usr/share/fonts/truetype/dejavu")


def font(size, bold=False):
    return ImageFont.truetype(str(font_root / ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")), size)


stages = {
    "donor-zero": "Регистрационная поза донора",
    "ankle-min": "Подошвенное сгибание",
    "ankle-max": "Тыльное сгибание",
    "subtalar-min": "Эверсия",
    "subtalar-max": "Инверсия",
}
view_labels = {"front": "Спереди (+X)", "inferior": "Снизу (−Y)"}
label_color = "#e9f0fa"
muted = "#a8bad2"
source_digests = set()

for side, name, lateral in [("r", "Правая сторона", "+Z"), ("l", "Левая сторона", "−Z")]:
    row_images = {(row["poseId"], row["view"]): row for row in manifest["renders"] if row["side"] == side}
    assert len(row_images) == 15
    cell, step = 438, 462
    width, header, row_height = 1410, 174, 491
    im = Image.new("RGB", (width, header + len(stages) * row_height + 24), "#0e1726")
    draw = ImageDraw.Draw(im)
    draw.text((24, 19), name + " · оси голеностопа на КТ-сетках", fill=label_color, font=font(31, True))
    draw.text((24, 65), "Ортогональные виды · одинаковый масштаб и центр камеры", fill=muted, font=font(22))
    draw.text((24, 103), "Голеностопная ось", fill="#f9dd79", font=font(20, True))
    draw.text((276, 103), "Подтаранная ось", fill="#65e8c1", font=font(20, True))
    for j, view in enumerate(manifest["views"]):
        draw.text((24 + j * step, 142), view_labels.get(view, f"С латеральной стороны ({lateral})"),
                  fill=muted, font=font(20, True))
    for i, (stage, caption) in enumerate(stages.items()):
        y = header + i * row_height
        angle = row_images[stage, "front"]["angleDeg"]
        angle_text = (f"+{angle:g}" if angle > 0 else f"{angle:g}").replace("-", "−") + "°"
        draw.text((24, y + 3), angle_text + " · " + caption, fill=label_color, font=font(22, True))
        for j, view in enumerate(manifest["views"]):
            row = row_images[stage, view]
            path = folder / row["file"]
            digest = sha256(path.read_bytes()).hexdigest()
            assert digest == row["sha256"]
            source_digests.add(digest)
            with Image.open(path) as tile:
                assert tile.size == (520, 520)
                im.paste(tile.convert("RGB").resize((cell, cell), Image.Resampling.LANCZOS),
                         (24 + j * step, y + 36))
    file = folder / f"axis-orthographic-{side}.png"
    im.save(file, optimize=True)
    montages.append(file)
assert len(source_digests) == 30
with ZipFile(folder / "ct-ankle-axis-views.zip", "w", compression=ZIP_DEFLATED) as archive:
    for name in sorted(row["file"] for row in manifest["renders"]):
        archive.write(folder / name, name)
    for path in [*montages, folder / "source.json", folder / "CT-SOURCE.txt"]:
        archive.write(path, path.name)
    assert archive.testzip() is None
