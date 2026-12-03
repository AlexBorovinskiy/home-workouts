"""Sample plantar bone-to-exterior distances from registered donor CT crops."""

import argparse
import json
from pathlib import Path
import runpy

import nibabel as nib
import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import map_coordinates
from scipy.spatial import cKDTree

CROP_TOOLS = runpy.run_path(str(Path(__file__).with_name("crop-vhm-feet.py")))
sha256, load_stl, download = (CROP_TOOLS[key] for key in ("sha256", "load_stl", "download"))

SIDES = {"r": "RIGHT", "l": "LEFT"}
REGIONS = {"heel": "CALCANEUS", "mt1": "METATARSAL_1", "mt5": "METATARSAL_5"}
OFFSET_MM = np.arange(-3, 35.01, .25)
EXTERIOR_THRESHOLDS_NATIVE = (350, 500, 650)
PRIMARY_EXTERIOR_NATIVE = 500
EXTERIOR_MIN_RUN_MM = 2.5
MIN_CORTICAL_NATIVE = 1100
MAX_MESH_RESIDUAL_MM = .15
PATCH_PREVIEW_SHA = "e8867d74c05354fd6b894cea3dfc66e724b2c7fa87bddbb191d83985fc3b3216"
INTENSITY_BASELINE_PREVIEW = "384654e4c3e5fc21020c2d415ece71f612bab093"


def as_matrix(values):
    matrix = np.asarray(values, dtype=float).reshape((4, 4), order="F")
    if not np.isfinite(matrix).all() or not np.allclose(matrix[3], [0, 0, 0, 1], atol=1e-10):
        raise ValueError("Invalid column-major affine")
    return matrix


def patch_in_donor(region, donor_to_reference):
    rest = as_matrix(region["restToWorld"])
    original_rest = as_matrix(region["originalRestToWorld"])
    scale = np.asarray(region["meshScale"], dtype=float)
    if np.any(~np.isfinite(scale)) or np.any(scale <= 0):
        raise ValueError("Invalid patch mesh scale")
    if not np.allclose(rest, original_rest @ np.diag([*(1/scale), 1.]), atol=1e-8, rtol=0):
        raise ValueError("Material patch coordinates disagree with the original scale")
    local_to_donor = np.linalg.solve(donor_to_reference, rest)
    points = 1000 * nib.affines.apply_affine(local_to_donor, region["vertices"])
    direction = local_to_donor[:3, :3] @ region["normal"]
    norm = np.linalg.norm(direction)
    if not np.isfinite(points).all() or not np.isfinite(norm) or norm < 1e-5:
        raise ValueError("Invalid plantar patch")
    return points, direction/norm


def matching_vertices(points, triangles, original_triangles):
    raw = original_triangles.reshape((-1, 3))
    # Keep one exact index per original STL position, including repeated face vertices.
    unique, original_ids = np.unique(raw, axis=0, return_inverse=True)
    distances, patch_ids = cKDTree(unique).query(points)
    native_faces = {tuple(sorted(face)) for face in original_ids.reshape((-1, 3))}
    fraction = np.mean([tuple(sorted(patch_ids[triangle])) in native_faces for triangle in triangles])
    row = {
        "patchVertices": len(points), "patchTriangles": len(triangles),
        "nativeTriangleVertexCount": len(raw), "maxResidualMm": float(np.max(distances)),
        "rmsResidualMm": float(np.sqrt(np.mean(distances**2))),
        "medianResidualMm": float(np.median(distances)),
        "matchingFaceFraction": float(fraction),
        "qualified": bool(np.max(distances) <= MAX_MESH_RESIDUAL_MM and fraction >= .99),
    }
    return row


def ray_origins(points, triangle_indices, direction, count=36):
    faces = points[triangle_indices]
    winds = np.cross(faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0])
    area2 = np.linalg.norm(winds, axis=1)
    aligned = area2 > 1e-8
    aligned[aligned] = (winds[aligned] @ direction) / area2[aligned] >= .5
    faces, area2 = faces[aligned], area2[aligned]
    if len(faces) < 3:
        raise ValueError("Insufficient outward-facing patch triangles")
    edge = np.cumsum(area2)
    indices = np.searchsorted(edge, (np.arange(count) + .5) * edge[-1] / count)
    # Area-uniform, deterministic barycentric samples on the verified STL faces.
    sequence = np.arange(1, count+1)
    u, v = np.sqrt((sequence*.618033988749895) % 1), (sequence*.414213562373095) % 1
    weights = np.column_stack((1-u, u*(1-v), u*v))
    origins = np.einsum("ni,nij->nj", weights, faces[indices])
    return origins, float(edge[-1]*.5)


def sample_ct(data, mesh_to_crop, points):
    coords = nib.affines.apply_affine(mesh_to_crop, points)
    return map_coordinates(data, coords.reshape((-1, 3)).T,
                           mode="constant", cval=np.nan, order=1, prefilter=False).reshape(coords.shape[:-1])


def skin_edge(profile, threshold_native):
    finite = np.isfinite(profile)
    inner = (OFFSET_MM >= -2.5) & (OFFSET_MM <= 1) & finite
    if not inner.any() or np.max(profile[inner]) < MIN_CORTICAL_NATIVE:
        return None, "no-cortical-evidence"
    run = int(np.ceil(EXTERIOR_MIN_RUN_MM/(OFFSET_MM[1] - OFFSET_MM[0]))) + 1
    for i in np.flatnonzero((OFFSET_MM >= 1) & (profile < threshold_native)):
        if not finite[i-1] or profile[i-1] < threshold_native or i+run > len(profile):
            continue
        if not np.all(profile[i:i+run] < threshold_native):
            continue
        weight = (profile[i-1] - threshold_native) / (profile[i-1] - profile[i])
        return float(OFFSET_MM[i-1] + weight*(OFFSET_MM[i] - OFFSET_MM[i-1])), "sampled"
    if not finite[-1]:
        return None, "no-sustained-exterior-before-crop-boundary"
    return None, "no-sustained-exterior-within-ray"


def quantiles(values):
    if not len(values):
        return None
    lo, median, hi = np.percentile(values, [10, 50, 90])
    return {"p10Mm": float(lo), "medianMm": float(median), "p90Mm": float(hi)}


def describe_intensity(values):
    values = np.asarray(values)
    if not values.size:
        return None
    percentiles = (0, 1, 5, 10, 25, 50, 75, 90, 95, 99, 100)
    return {str(p): float(v) for p, v in zip(percentiles, np.percentile(values, percentiles))}


def draw_review(data, mesh_to_crop, direction, sample, region_id, outfile):
    anchor = np.asarray(sample["bonePointLpsMm"])
    axis = np.cross(direction, [1., 0, 0])
    if np.linalg.norm(axis) < .1:
        axis = np.cross(direction, [0., 1, 0])
    axis /= np.linalg.norm(axis)
    width, height = 510, 330
    horizontal = np.linspace(-18, 18, width)
    distance = np.linspace(-8, 30, height)
    plane = anchor + horizontal[None, :, None]*axis + distance[:, None, None]*direction
    gray = sample_ct(data, mesh_to_crop, plane)
    image = Image.new("RGB", (width, height+75), "#111927")
    finite = gray[np.isfinite(gray)]
    low, high = np.percentile(finite, [5, 98])
    scaled = (np.nan_to_num(gray, nan=low).clip(low, high) - low)*(255/max(high-low, 1))
    image.paste(Image.fromarray(scaled.astype(np.uint8)).convert("RGB"), (0, 45))
    draw = ImageDraw.Draw(image)
    draw.text((10, 9), f"{region_id} | donor CT outward ray", fill="#edf6ff")
    draw.text((10, 26), "Lime: bone mesh. Blue: tissue boundary estimate.", fill="#b9c9dd")
    x = width//2
    y0 = 45 + int(np.interp(0, distance, np.arange(height)))
    depth = sample["thicknessMm"]
    end = 45 + int(np.interp(depth, distance, np.arange(height))) if depth is not None else y0
    draw.line((x, y0, x, end), fill="#eaff74", width=2)
    draw.ellipse((x-3, y0-3, x+3, y0+3), outline="#d9ff6b", width=2)
    if depth is not None:
        draw.ellipse((x-4, end-4, x+4, end+4), outline="#65e5ff", width=2)
        draw.text((x+12, end-4), f"{depth:.1f} mm (one ray)", fill="#65e5ff")
    draw.text((10, height+53), f"Native window {low:.0f} to {high:.0f}. Voxel spacing: about 1 mm.", fill="#b9c9dd")
    image.save(outfile, quality=91)


def analyze(data, mesh_to_crop, points, faces, direction):
    origins, area = ray_origins(points, faces, direction)
    volume_points = origins[:, None, :] + OFFSET_MM[None, :, None]*direction
    profiles = sample_ct(data, mesh_to_crop, volume_points)
    rows = []
    for anchor, profile in zip(origins, profiles):
        measured = {str(threshold): skin_edge(profile, threshold) for threshold in EXTERIOR_THRESHOLDS_NATIVE}
        primary, status = measured[str(PRIMARY_EXTERIOR_NATIVE)]
        rows.append({
            "bonePointLpsMm": anchor.tolist(), "status": status, "thicknessMm": primary,
            "skinPointLpsMm": (anchor + primary*direction).tolist() if primary is not None else None,
            "byExteriorThresholdNativeMm": {key: value for key, (value, _) in measured.items()},
            "nativeIntensity": [round(float(value), 2) if np.isfinite(value) else None for value in profile],
        })
    usable = [row for row in rows if row["thicknessMm"] is not None]
    nominal = quantiles([row["thicknessMm"] for row in usable])
    summary = {
        "areaSampledMm2": area, "rays": len(rows), "usableRays": len(usable),
        "nativeIntensityAtOffsetsMm": {
            str(offset): describe_intensity(profiles[:, i][np.isfinite(profiles[:, i])])
            for i, offset in enumerate(OFFSET_MM) if offset % 2 == 0
        },
        "thickness": nominal,
        "thresholdSensitivity": {str(t): quantiles([
            row["byExteriorThresholdNativeMm"][str(t)] for row in rows if row["byExteriorThresholdNativeMm"][str(t)] is not None
        ]) for t in EXTERIOR_THRESHOLDS_NATIVE},
        "rayValidityCounts": {status: sum(row["status"] == status for row in rows)
                              for status in sorted({row["status"] for row in rows})},
    }
    representative = min(usable, key=lambda row: abs(row["thicknessMm"] - nominal["medianMm"])) if usable else rows[0]
    return summary, rows, representative


def get_crop(folder, crops, side):
    meta = crops["crops"][side]
    path = folder / meta["file"]
    if sha256(path) != meta["sha256"]:
        raise ValueError("Foot CT crop checksum mismatch for " + side)
    image = nib.load(path)
    affine = np.asarray(meta["stlMmToCropVoxel"])
    if tuple(image.shape) != tuple(meta["shape"]) or not np.allclose(image.affine, meta["voxelToRasMm"], atol=1e-4):
        raise ValueError("Foot CT crop geometry mismatch for " + side)
    if not np.allclose(image.affine @ affine, crops["stlMmToNiftiRasMm"], atol=1e-4):
        raise ValueError("Crop donor-affine composition mismatch for " + side)
    return image.get_fdata(dtype=np.float32), affine, meta


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("patches", type=Path)
    parser.add_argument("crops", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    if sha256(args.patches) != PATCH_PREVIEW_SHA:
        raise SystemExit("Plantar patch release hash failed")
    patches = json.loads(args.patches.read_bytes())
    crops = json.loads((args.crops/"registration.json").read_bytes())
    if (crops["status"], crops["selectedConvention"]) != ("verified-native-cortical-alignment", "STL-world-LPS-mm"):
        raise SystemExit("Need verified native donor CT and the STL LPS convention")
    # The reference transform acts on donor metres and the region rest maps
    # already-scaled mesh-local metres. Convert back to native LPS mm once.
    donor_reference = patches["registration"]["donorToReferenceM"]
    donor_to_reference = as_matrix(donor_reference["axes"])
    donor_to_reference[:3, 3] = donor_reference["commonTranslationM"]
    native = crops["source"]
    base = f"https://huggingface.co/datasets/{native['repository']}/resolve/{native['revision']}/"
    bilateral = {side: get_crop(args.crops, crops, side) for side in SIDES.values()}
    report = {
        "kind": "preliminary-ct-bone-to-exterior-rays",
        "scope": "Single donor acquisition with unknown loading. The transition to low native intensity estimates the skin boundary and remains subject to manual anatomical review. No rig calibration or applied force inferred.",
        "source": native, "cropRun": "47047674131", "patchRelease": "3d331ad07d204045381f5e3b96334b278df00db7",
        "patchSourceCommit": patches["sourceCommit"], "patchSha256": PATCH_PREVIEW_SHA,
        "voxelSpacingMm": crops["originalVoxelSpacingMm"], "voxelCoordinates": "Donor STL native LPS millimetres.",
        "intensityCalibration": {
            "units": "native voxel intensity; no HU conversion",
            "baselinePreview": INTENSITY_BASELINE_PREVIEW,
            "observations": "The original 216 profiles show exterior intensities mostly under 150 and near-mesh soft-tissue medians around 950–1050. Both crops were observed before choosing a common intensity cutoff.",
            "primaryExteriorThreshold": PRIMARY_EXTERIOR_NATIVE,
            "exteriorThresholdSensitivity": EXTERIOR_THRESHOLDS_NATIVE,
            "minimumCorticalIntensity": MIN_CORTICAL_NATIVE,
        },
        "exteriorPersistenceMm": EXTERIOR_MIN_RUN_MM, "rayPitchMm": float(OFFSET_MM[1] - OFFSET_MM[0]),
        "nativeIntensityOffsetsMm": OFFSET_MM.tolist(),
        "cropNativeIntensity": {side: describe_intensity(data[::3, ::3, ::3]) for side, (data, _, _) in bilateral.items()},
        "meshResidualLimitMm": MAX_MESH_RESIDUAL_MM, "regions": {},
    }
    for region in patches["regions"]:
        key, side, bone = region["id"], SIDES[region["side"]], REGIONS[region["region"]]
        data, mesh_to_crop, meta = bilateral[side]
        source = meta["meshSources"][bone]
        path = args.output.parent / "native-meshes" / region["meshFile"]
        if not path.is_file():
            download(base + source["path"], path)
        if sha256(path) != source["sha256"]:
            raise ValueError("Native bone mesh hash mismatch for " + key)
        original = load_stl(path)
        points, direction = patch_in_donor(region, donor_to_reference)
        faces = np.asarray(region["triangles"], dtype=int)
        fit = matching_vertices(points, faces, original)
        fit["vertexCountMatches"] = fit["nativeTriangleVertexCount"] == region["sourceMeshVertexCount"]
        fit["qualified"] = fit["qualified"] and fit["vertexCountMatches"]
        entry = {
            "side": side, "bone": bone, "nativeMesh": source, "cropSha256": meta["sha256"],
            "registration": fit, "directionLps": direction.tolist(),
        }
        report["regions"][key] = entry
        if not fit["qualified"]:
            continue
        summary, rows, example = analyze(data, mesh_to_crop, points, faces, direction)
        entry.update(summary=summary, rays=rows, reviewImage=f"{key}-ray-review.jpg")
        draw_review(data, mesh_to_crop, direction, example, key, args.output/entry["reviewImage"])
    expected = {side+"-"+zone for side in SIDES for zone in REGIONS}
    if set(report["regions"]) != expected:
        raise SystemExit("Six bilateral plantar regions required")
    fully_aligned = all(row["registration"]["qualified"] for row in report["regions"].values())
    report["status"] = "native-patch-rays-sampled" if fully_aligned else "incomplete-native-patch-alignment"
    target = args.output / "plantar-rays.json"
    target.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(json.dumps({key: {"registration": row["registration"], "summary": row.get("summary")}
                      for key, row in report["regions"].items()}, indent=2))


if __name__ == "__main__":
    main()
