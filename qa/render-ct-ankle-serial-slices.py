"""Reslice native donor CT in the five bilateral planes prescribed in Issue #3."""

import argparse
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import nibabel as nib
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import map_coordinates

from ct_donor_section_sources import (
    ATLAS_PREVIEW, ATLAS_SHA, DONOR_PREVIEW, DONOR_SHA, CROP_PREVIEW, CROP_SHA,
    atlas_inputs, checksum, donor_geometry, donor_registration, intersect_triangles,
)

ISSUE = "https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7409359879"
# Values as quoted in the anatomical prescription, in donor LPS mm.
PLANES = {
    "r": {
        "subCenter": (79.156661, 276.795810, 128.569651),
        "n": (-.298833, -.935418, .188922), "q": (.952572, -.304313, 0), "v": (.057491, .179962, .981992),
        "ankCenter": (76.074263, 272.377938, 141.039314),
        "c": (.072748, .997350, 0), "a": (-.997327, .072746, .006830),
    },
    "l": {
        "subCenter": (416.208274, 275.003031, 127.954870),
        "n": (.381186, -.886931, .260864), "q": (.918742, .394858, 0), "v": (-.103004, .239667, .965376),
        "ankCenter": (415.622181, 272.040755, 144.230581),
        "c": (-.132387, .991198, 0), "a": (-.984713, -.131521, .114205),
    },
}
COLORS = {"TIBIA": "#bca8f7", "FIBULA": "#8fd4f5", "TALUS": "#f5ba65", "CALCANEUS": "#a6deb3"}
BACKGROUND = "#263752"
WINDOW = (300, 1800)
PITCH_MM = .5
SUPERIOR = (0, 0, 1)
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def normalized(vector):
    return vector / np.linalg.norm(vector)


def basis(normal, horizontal, vertical):
    # The published direction vectors were rounded to six decimal places.
    # Preserve the signed plane normal and remove only rounding-level skew.
    n = normalized(np.array(normal, dtype=float))
    h = normalized(horizontal - np.dot(horizontal, n) * n)
    v = normalized(vertical - np.dot(vertical, n) * n - np.dot(vertical, h) * h)
    return n, h, v


def stacks(row):
    return (
        ("sub-cross", "Подтаранный · поперёк оси", row["subCenter"], row["n"], row["q"], row["v"], 30, 80),
        ("sub-long", "Подтаранный · вдоль оси", row["subCenter"], row["q"], row["n"], row["v"], 24, 80),
        ("ank-coronal", "Лодыжки · косые фронтальные", row["ankCenter"], row["c"], row["a"], SUPERIOR, 25, 100),
        ("ank-cross", "Лодыжки · поперёк оси", row["ankCenter"], row["a"], row["c"], SUPERIOR, 40, 100),
        ("ank-axial", "Лодыжки · аксиальные", row["ankCenter"], SUPERIOR, row["a"], row["c"], 25, 100),
    )


def frame_axes(pivot, n, h, v, s, size):
    center = pivot + s * n
    first = center - (size - 1) / 2 * PITCH_MM * (h - v)
    return center, first


def sample_frame(volume, lps_to_voxel, first, h, v, size):
    pixels = np.arange(size) * PITCH_MM
    physical = first + pixels[None, :, None] * h - pixels[:, None, None] * v
    voxel = physical @ lps_to_voxel[:3, :3].T + lps_to_voxel[:3, 3]
    covered = np.all((voxel >= 0) & (voxel <= np.array(volume.shape) - 1), axis=-1)
    signal = map_coordinates(volume, np.moveaxis(voxel, -1, 0), order=1, mode="constant", cval=np.nan)
    assert np.array_equal(np.isfinite(signal), covered)
    return signal, covered


def render_frame(signal, covered, projected, s, first, h, v):
    size = signal.shape[0]
    gray = np.uint8(np.clip((np.where(covered, signal, WINDOW[0]) - WINDOW[0]) / (WINDOW[1] - WINDOW[0]), 0, 1) * 255)
    scan = Image.fromarray(gray).convert("RGB")
    alpha = Image.fromarray(covered)
    scan = Image.composite(scan, Image.new("RGB", scan.size, BACKGROUND), alpha)
    contours = Image.new("RGBA", scan.size)
    draw = ImageDraw.Draw(contours)
    details = {}
    for name, (triangles, distances, low, high) in projected.items():
        active = (low < s) & (high >= s)
        points = intersect_triangles(triangles[active], distances[active] - s)
        relative = points - first
        lines = np.stack((relative @ h, relative @ -v), axis=-1) / PITCH_MM
        overlaps = np.all(lines.max(axis=1) >= 0, axis=-1) & np.all(lines.min(axis=1) < size, axis=-1)
        for line in lines[overlaps]:
            draw.line(tuple(line.ravel()), fill=COLORS[name], width=1)
        details[name] = int(overlaps.sum())
    contours.putalpha(Image.composite(contours.getchannel("A"), Image.new("L", scan.size), alpha))
    return scan, contours, details


def overview(path, side, previews):
    sheet = Image.new("RGB", (850, 1206), "#101a28")
    draw = ImageDraw.Draw(sheet)
    draw.text((20, 12), f"Донорские КТ-срезы · {side}", font=ImageFont.truetype(BOLD, 26), fill="#edf5fd")
    draw.text((20, 48), "По три среза из каждой серии · шаг полного стека 1 мм",
              font=ImageFont.truetype(FONT, 18), fill="#b3c9dd")
    for row, (title, images) in enumerate(previews):
        y = 81 + row * 221
        draw.text((20, y), title, font=ImageFont.truetype(BOLD, 18), fill="#e0edf8")
        for col, (offset, image) in enumerate(images):
            x = 20 + 274 * col
            image.thumbnail((175, 175))
            sheet.paste(image, (x, y + 26))
            draw.text((x + image.width + 10, y + 26), f"{offset:+d} мм",
                      font=ImageFont.truetype(FONT, 16), fill="#b3c9dd")
    sheet.save(path, optimize=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("atlas_zip", type=Path)
    parser.add_argument("donor_zip", type=Path)
    parser.add_argument("crop_metadata", type=Path)
    parser.add_argument("crop_dir", type=Path)
    parser.add_argument("out", type=Path)
    options = parser.parse_args()
    assert checksum(options.crop_metadata) == CROP_SHA
    crop_metadata = json.loads(options.crop_metadata.read_text())
    atlas, atlas_source = atlas_inputs(options.atlas_zip)
    rotation, translation, donor_source = donor_registration(options.donor_zip)
    template = Path(__file__).with_name("ct-ankle-serial-slices.html").read_text()
    options.out.mkdir(parents=True, exist_ok=True)
    public = {}
    for side, source_side, title in (("r", "RIGHT", "Правая сторона"), ("l", "LEFT", "Левая сторона")):
        folder = options.out / side
        folder.mkdir(parents=True, exist_ok=True)
        meta = crop_metadata["crops"][source_side]
        filename = options.crop_dir / meta["file"]
        assert checksum(filename) == meta["sha256"]
        crop = nib.load(filename)
        assert list(crop.shape) == meta["shape"]
        assert np.allclose(crop.affine, meta["voxelToRasMm"], atol=1e-4)
        lps_to_voxel = np.array(meta["stlMmToCropVoxel"])
        volume = np.asarray(crop.dataobj, dtype=np.float32)
        geometry = {name: 1000 * (triangles - translation) @ rotation
                    for name, triangles in donor_geometry(atlas["sides"][side]).items()}
        previews, manifest = [], []
        for key, label, pivot, normal, horizontal, vertical, reach, width in stacks(PLANES[side]):
            n, h, v = basis(normal, horizontal, vertical)
            pivot = np.array(pivot)
            size = int(width/PITCH_MM)
            destination = folder/key
            destination.mkdir()
            projected = {}
            for name, triangles in geometry.items():
                distances = (triangles - pivot) @ n
                projected[name] = (triangles, distances, distances.min(axis=1), distances.max(axis=1))
            records, preview_images = [], []
            offsets = list(range(-reach, reach+1))
            raw = np.empty((len(offsets),size,size), dtype=np.float32)
            for i, s in enumerate(offsets):
                center, first = frame_axes(pivot, n, h, v, s, size)
                signal, covered = sample_frame(volume, lps_to_voxel, first, h, v, size)
                raw[i] = signal
                scan, contours, counts = render_frame(signal, covered, projected, s, first, h, v)
                identifier = f"{side}-{key}-{s:+03d}"
                file, overlay = f"{key}/{identifier}.png", f"{key}/{identifier}-contours.png"
                scan.save(folder/file)
                contours.save(folder/overlay)
                if s in (-12, 0, 12):
                    preview_images.append((s, Image.alpha_composite(scan.convert("RGBA"), contours).convert("RGB")))
                records.append({
                    "id":identifier, "offsetMm":s, "centerLpsMm":center.tolist(), "firstPixelLpsMm":first.tolist(),
                    "coveredPixels":int(covered.sum()), "pixels":int(covered.size),
                    "meshSegmentsInFieldBeforeMask":counts, "scan":file, "contours":overlay,
                })
            raw_file = f"{key}/native-signal.npz"
            np.savez_compressed(folder/raw_file, signal=raw, offsetsMm=np.array(offsets), coverage=np.isfinite(raw))
            previews.append((label, preview_images))
            manifest.append({
                "id":key, "label":label, "pivotLpsMm":pivot.tolist(), "normalLps":n.tolist(),
                "horizontalLps":h.tolist(), "verticalLps":v.tolist(), "imageWidthMm":width, "sliceSpacingMm":1,
                "size":size, "pixelSpacingMm":PITCH_MM, "samples":records, "nativeSignal":raw_file,
            })
        result = {
            "schema":"ct-donor-ankle-serial-v1", "side":side, "label":title, "planesSource":ISSUE,
            "originalCt":crop_metadata["source"], "originalSpacingMm":crop_metadata["originalVoxelSpacingMm"],
            "atlasPreview":ATLAS_PREVIEW, "atlasSha256":ATLAS_SHA, "atlasSource":atlas_source["sourceCommit"],
            "donorPosePreview":DONOR_PREVIEW, "donorPoseSha256":DONOR_SHA, "donorPoseSource":donor_source["sourceCommit"],
            "cropPreview":CROP_PREVIEW, "cropMetadataSha256":CROP_SHA, "cropSha256":meta["sha256"],
            "cropShape":meta["shape"], "lpsMmToCropVoxel":lps_to_voxel.tolist(),
            "intensityWindow":list(WINDOW), "stacks":manifest,
        }
        (folder/"source.json").write_text(json.dumps(result, indent=2, ensure_ascii=False)+"\n")
        inline = json.dumps(result, ensure_ascii=False).replace("<", "\\u003c")
        (folder/"index.html").write_text(template.replace("{{SECTION_DATA}}", inline))
        overview(options.out/f"serial-{side}.png", title, previews)
        archive_file = options.out/f"ct-ankle-serial-{side}.zip"
        with ZipFile(archive_file,"w",ZIP_DEFLATED, compresslevel=3) as archive:
            for path in sorted(folder.rglob("*")):
                if path.is_file():
                    archive.write(path, path.relative_to(folder))
            assert archive.testzip() is None
        public[side] = {
            "archive":archive_file.name, "archiveSha256":checksum(archive_file),
            "sideManifestSha256":checksum(folder/"source.json"),
            "sampleCount":sum(len(stack["samples"]) for stack in manifest),
            "stacks":[{
                "id":stack["id"], "centerFieldFullyAcquired":stack["samples"][len(stack["samples"])//2]["coveredPixels"] == stack["size"]**2,
                "croppedSamples":sum(row["coveredPixels"] < row["pixels"] for row in stack["samples"]),
                "minAcquiredFraction":min(row["coveredPixels"]/row["pixels"] for row in stack["samples"]),
            } for stack in manifest],
        }
    (options.out/"summary.json").write_text(json.dumps({
        "prescription":ISSUE, "scope":"Actual donor CT reslices. Anatomical landmark localization awaits review.",
        "sides":public,
    }, indent=2)+"\n")
    print(json.dumps(public))


if __name__ == "__main__":
    main()
