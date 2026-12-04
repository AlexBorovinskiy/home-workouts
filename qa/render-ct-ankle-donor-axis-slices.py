"""Orthogonal donor-zero slices with native CT mesh intersections and axis projections."""

import json
from pathlib import Path
import sys
from zipfile import ZIP_DEFLATED, ZipFile

import nibabel as nib
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import map_coordinates

from ct_donor_section_sources import (
    ATLAS_PREVIEW, ATLAS_SHA, DONOR_PREVIEW, DONOR_SHA, CROP_PREVIEW, CROP_SHA,
    atlas_inputs, checksum, donor_geometry, donor_registration, intersect_triangles,
)

BONE_COLORS = {"TIBIA": "#bca8f7", "FIBULA": "#8fd4f5", "TALUS": "#f5ba65", "CALCANEUS": "#a6deb3"}
AXIS_COLORS = {"ankle": "#fff06f", "subtalar": "#4dffd1"}
SIZE = 480
SPAN_MM = 72.0
WINDOW = (300, 1800)
FONT_ROOT = Path("/usr/share/fonts/truetype/dejavu")


def font(size, bold=False):
    return ImageFont.truetype(str(FONT_ROOT / ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")), size)


def project(points, center, horizontal, vertical):
    delta = points - center
    return (SIZE - 1) / 2 + np.stack((delta @ horizontal, -delta @ vertical), axis=-1) * (SIZE / (SPAN_MM / 1000))


def contour_segments(triangles, center, horizontal, vertical, normal):
    signed_distance = (triangles - center) @ normal
    points = intersect_triangles(triangles, signed_distance)
    return project(points, center, horizontal, vertical)


def render_slice(volume, rig_to_voxel, meshes, center, axis, normal, vertical, axis_color):
    horizontal = np.cross(vertical, normal)
    assert np.allclose(np.stack((horizontal, vertical, normal)) @ np.stack((horizontal, vertical, normal)).T,
                       np.eye(3), atol=1e-12)
    at = (np.arange(SIZE) - (SIZE - 1)/2) * (SPAN_MM / SIZE / 1000)
    xyz = center + at[None, :, None] * horizontal - at[:, None, None] * vertical
    ijk = xyz @ rig_to_voxel[:3, :3].T + rig_to_voxel[:3, 3]
    observed = np.all((ijk >= 0) & (ijk <= np.array(volume.shape) - 1), axis=-1)
    signal = map_coordinates(volume, np.moveaxis(ijk, -1, 0), order=1, mode="constant", cval=WINDOW[0])
    image = Image.fromarray(np.uint8(np.clip((signal-WINDOW[0])/(WINDOW[1]-WINDOW[0]), 0, 1)*255)).convert("RGB")
    draw = ImageDraw.Draw(image)
    draw.bitmap((0, 0), Image.fromarray(~observed), fill="#263752")
    contour_counts = {}
    for name, triangles in meshes.items():
        lines = contour_segments(triangles, center, horizontal, vertical, normal)
        in_view = np.any(np.all((lines >= 0) & (lines < SIZE), axis=-1), axis=-1)
        for line in lines[in_view]:
            draw.line(tuple(line.ravel()), fill=BONE_COLORS[name], width=1)
        contour_counts[name] = int(in_view.sum())
    points = project(np.stack((center-axis*.029, center+axis*.029)), center, horizontal, vertical)
    # Dashes identify the in-plane projection of a 3D line rather than a volumetric section of the axis.
    for i in range(0, 20, 2):
        line = points[0] + np.array([i, i+1])[:, None] / 20 * (points[1]-points[0])
        draw.line(tuple(line.ravel()), fill="#08101d", width=5)
        draw.line(tuple(line.ravel()), fill=axis_color, width=2)
    middle = (SIZE-1)/2
    draw.ellipse((middle-4, middle-4, middle+4, middle+4), fill=axis_color, outline="#111827", width=2)
    draw.line((16,SIZE-20,16+SIZE*10/SPAN_MM,SIZE-20), fill="#f3f5f8", width=3)
    draw.text((16,SIZE-44), "10 мм", font=font(17,True), fill="#f3f5f8", stroke_width=2, stroke_fill="#142032")
    return image, {
        "screenHorizontal":horizontal.tolist(), "screenVertical":vertical.tolist(), "normal":normal.tolist(),
        "observedFraction":float(observed.mean()), "meshContourSegments":contour_counts,
        "projectedAxisMagnitude":float(np.linalg.norm(axis - np.dot(axis, normal)*normal)),
    }


def main():
    atlas_zip, donor_zip, crop_file, crop_dir, output = map(Path, sys.argv[1:])
    assert checksum(crop_file) == CROP_SHA
    atlas, atlas_source = atlas_inputs(atlas_zip)
    rotation, translation, donor_source = donor_registration(donor_zip)
    crop_data = json.loads(crop_file.read_text())
    output.mkdir(parents=True, exist_ok=True)
    # STL coordinates are native donor LPS millimetres. Each crop supplies a direct map from that space to its voxels.
    rig_to_lps = np.eye(4)
    rig_to_lps[:3, :3] = 1000 * rotation.T
    rig_to_lps[:3, 3] = -1000 * rotation.T @ translation
    results = {
        "inputs":{
            "atlasPreview":ATLAS_PREVIEW, "atlasSha256":ATLAS_SHA, "atlasSource":atlas_source["sourceCommit"],
            "donorPosePreview":DONOR_PREVIEW, "donorPoseSha256":DONOR_SHA, "donorPoseSource":donor_source["sourceCommit"],
            "cropPreview":CROP_PREVIEW, "cropMetadataSha256":CROP_SHA, "donorVolume":crop_data["source"],
        },
        "volumeState":"Original donor CT acquisition",
        "meshState":"Atlas donor zero for both isolated motions",
        "voxelSpacingMm":crop_data["originalVoxelSpacingMm"],
        "viewWidthMm":SPAN_MM, "displayNativeIntensityWindow":list(WINDOW),
        "rigMetresToDonorLpsMm":rig_to_lps.tolist(),
        "sides":{},
    }
    for side, label, full, sign in (("r","Правая","RIGHT",1),("l","Левая","LEFT",-1)):
        meta = crop_data["crops"][full]
        crop_path = crop_dir / meta["file"]
        assert checksum(crop_path) == meta["sha256"]
        crop = nib.load(crop_path)
        assert list(crop.shape) == meta["shape"]
        assert np.allclose(crop.affine, meta["voxelToRasMm"], atol=1e-4)
        lps_to_voxel = np.array(meta["stlMmToCropVoxel"])
        rig_to_voxel = lps_to_voxel @ rig_to_lps
        volume = np.asarray(crop.dataobj,dtype=np.float32)
        row = atlas["sides"][side]
        geometry = donor_geometry(row)
        output_rows = []
        sheet = Image.new("RGB",(1512,1186),"#101a28")
        draw = ImageDraw.Draw(sheet)
        draw.text((20,17),label+" сторона · КТ-срезы через центры осей",font=font(30,True),fill="#eef5fb")
        draw.text((20,61),"Регистрационная поза донора 0° · пунктир показывает проекцию оси на срез",
                  font=font(22),fill="#a9bdd4")
        for i,(name,axis_label) in enumerate((("ankle","Голеностопная ось"),("subtalar","Подтаранная ось"))):
            active = row["axes"][name]
            center = np.array(active["pivotM"])
            axis = np.array(active["axis"])
            axis /= np.linalg.norm(axis)
            voxel = rig_to_voxel[:3, :3] @ center + rig_to_voxel[:3, 3]
            assert np.all((voxel > 0) & (voxel < np.array(volume.shape)-1))
            for j,(view,title,normal,up) in enumerate((
                ("front","Спереди (+X)",(1,0,0),(0,1,0)),
                ("side","С латеральной стороны",(0,0,sign),(0,1,0)),
                ("inferior","Снизу (−Y)",(0,-1,0),(1,0,0)),
            )):
                x, y = 20 + j*(SIZE+16), 143 + i*(SIZE+39)
                if i == 0:
                    draw.text((x,98),title,font=font(19,True),fill="#bfd1e7")
                draw.text((x,y-26),axis_label,font=font(18,True),fill=AXIS_COLORS[name])
                panel, info = render_slice(volume,rig_to_voxel,geometry,center,axis,np.array(normal),np.array(up),AXIS_COLORS[name])
                filename=f"{side}-{name}-{view}.png"
                panel.save(output/filename,optimize=True)
                output_rows.append({"axis":name, "view":view, "pivotRigM":center.tolist(), "pivotCropVoxel":voxel.tolist(),
                                    "axisDirectionRig":axis.tolist(), "file":filename, **info})
                sheet.paste(panel,(x,y))
        for j,(bone,title) in enumerate((
            ("TIBIA","Большеберцовая"), ("FIBULA","Малоберцовая"),
            ("TALUS","Таранная"), ("CALCANEUS","Пяточная"),
        )):
            draw.text((20+j*240,1155),title,font=font(18,True),fill=BONE_COLORS[bone])
        sheet_path = output / f"donor-axis-slices-{side}.png"
        sheet.save(sheet_path,optimize=True)
        results["sides"][side]={"cropFilename":meta["file"],"cropSha256":meta["sha256"],
                                "rigMetresToCropVoxel":rig_to_voxel.tolist(),"slices":output_rows}
    summary = output / "source.json"
    summary.write_text(json.dumps(results,indent=2)+"\n")
    with ZipFile(output/"ct-ankle-donor-axis-slices.zip","w",ZIP_DEFLATED) as archive:
        for path in [*sorted(output.glob("*.png")),summary]:
            archive.write(path,path.name)
        assert archive.testzip() is None
    print(json.dumps({side:[{"view":r["view"],"axis":r["axis"],"covered":r["observedFraction"],
                             "contours":r["meshContourSegments"]} for r in data["slices"]]
                      for side,data in results["sides"].items()}))


if __name__ == "__main__":
    main()
