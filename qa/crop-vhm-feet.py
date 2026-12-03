"""Extract aligned foot CT crops from a pinned BoneHub Visible Human Male input."""

import argparse
import concurrent.futures
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess

import nibabel as nib
import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import map_coordinates

REPOSITORY = 'BoneHub/visible-human-3d-models'
DATASET_ROOT = 'visible_human_3d_models/CT'
IMAGE_PATH = f'{DATASET_ROOT}/Image/01_Male.nii.gz'
SIDES = ('RIGHT', 'LEFT')
CHECK_BONES = ('CALCANEUS', 'METATARSAL_1', 'METATARSAL_5')
FOOT_BONES = (
    'CALCANEUS', 'CUBOID', 'INTERMEDIATE_CUNEIFORM', 'LATERAL_CUNEIFORM',
    'MEDIAL_CUNEIFORM', 'NAVICULAR', 'TALUS',
    *(f'METATARSAL_{i}' for i in range(1, 6)),
    *(f'PHALANGE_FOOT_{i}' for i in range(1, 6)),
)
STL_RECORD = np.dtype([('normal', '<f4', 3), ('vertices', '<f4', (3, 3)), ('flags', '<u2')])
EDGE_OFFSETS_MM = np.arange(-3, 3.01, .5)


def sha256(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def mesh_dataset_path(side, bone):
    return f'{DATASET_ROOT}/Mesh/01_Male/FOOT_{side}/{bone}_{side}.stl'


def download(url, output):
    output.parent.mkdir(parents=True, exist_ok=True)
    partial = output.with_name(output.name + '.part')
    subprocess.run([
        'curl', '--fail', '--location', '--retry', '3', '--connect-timeout', '30',
        '--max-time', '600', '--silent', '--show-error', url, '-o', str(partial),
    ], check=True)
    partial.replace(output)


def fetch_sources(directory):
    info_path = directory / 'dataset.json'
    download(f'https://huggingface.co/api/datasets/{REPOSITORY}/revision/main', info_path)
    info = json.loads(info_path.read_bytes())
    revision = info['sha']
    license_name = info.get('cardData', {}).get('license')
    if license_name != 'cc-by-4.0' or len(revision) != 40:
        raise ValueError(f'Unexpected source license or revision: {license_name}, {revision}')
    files = [IMAGE_PATH, *(mesh_dataset_path(side, bone) for side in SIDES for bone in FOOT_BONES)]
    base = f'https://huggingface.co/datasets/{REPOSITORY}/resolve/{revision}/'
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        for _ in pool.map(lambda path: download(base + path, directory / path), files):
            pass
    return {'repository': REPOSITORY, 'revision': revision, 'license': license_name}


def load_stl(path):
    data = path.read_bytes()
    count, = struct.unpack_from('<I', data, 80)
    if not count or len(data) != 84 + count * STL_RECORD.itemsize:
        raise ValueError(f'Invalid binary STL: {path.name}')
    vertices = np.frombuffer(data, dtype=STL_RECORD, offset=84)['vertices'].astype(float)
    if not np.isfinite(vertices).all():
        raise ValueError(f'Invalid STL coordinates: {path.name}')
    return vertices


def mesh_surface(vertices, count=640):
    """Use deterministic area-uniform triangle centroids and outward normals."""
    edge_normals = np.cross(vertices[:, 1] - vertices[:, 0], vertices[:, 2] - vertices[:, 0])
    areas2 = np.linalg.norm(edge_normals, axis=1)
    centers = vertices.mean(axis=1)
    winding = np.sum((centers - centers.mean(axis=0)) * edge_normals)
    if abs(winding) < 1e-8:
        raise ValueError('STL surface has no consistent enclosed volume')
    idx = np.searchsorted(np.cumsum(areas2), (np.arange(count) + .5) * areas2.sum() / count)
    return centers[idx], np.sign(winding) * edge_normals[idx] / areas2[idx, None]


def padded_voxel_bounds(vertices, voxel_spacing, shape, padding_mm, clip_padding=False):
    shape = np.array(shape)
    lower = np.floor(vertices.min(axis=0) - padding_mm / voxel_spacing).astype(int)
    upper = np.ceil(vertices.max(axis=0) + padding_mm / voxel_spacing).astype(int) + 1
    if clip_padding and np.all(vertices >= 0) and np.all(vertices < shape):
        return np.maximum(lower, 0), np.minimum(upper, shape)
    if np.any(lower < 0) or np.any(upper > shape):
        raise ValueError('Requested crop or sample bounds exceed the native CT volume')
    return lower, upper


def volume_slice(image, lower, upper):
    return np.asarray(image.dataobj[tuple(slice(a, b) for a, b in zip(lower, upper))], dtype=np.float32)


def alignment_sample(image, mesh_to_voxel, surface, spacing):
    centers, normals = surface
    points = centers[:, None, :] + normals[:, None, :] * EDGE_OFFSETS_MM[None, :, None]
    voxels = nib.affines.apply_affine(mesh_to_voxel, points)
    try:
        lower, upper = padded_voxel_bounds(voxels.reshape(-1, 3), spacing, image.shape, 2.)
    except ValueError:
        return {'validSampleBounds': False, 'passed': False}
    region = volume_slice(image, lower, upper)
    values = map_coordinates(region, (voxels - lower).reshape(-1, 3).T,
                             order=1, mode='constant', cval=np.nan, prefilter=False).reshape(voxels.shape[:2])
    center = len(EDGE_OFFSETS_MM) // 2
    inner_peak = np.max(values[:, :center + 1], axis=1)
    outer_mean = np.mean(values[:, -3:], axis=1)
    contrast = inner_peak - outer_mean
    edge_strength = values[:, :-1] - values[:, 1:]
    edge_index = np.argmax(edge_strength, axis=1)
    cut_distance = .5 * (EDGE_OFFSETS_MM[edge_index] + EDGE_OFFSETS_MM[edge_index + 1])
    cortical_rows = np.isfinite(contrast) & (inner_peak >= 240) & (contrast >= 85)
    cortical_fraction = float(cortical_rows.mean())
    distances = cut_distance[cortical_rows]
    edge_error = float(np.median(np.abs(distances))) if distances.size else None
    contrast_hu = float(np.median(contrast))
    return {
        'validSampleBounds': True, 'samples': len(centers),
        'corticalEdgeFraction': cortical_fraction, 'medianInnerOuterContrastHu': contrast_hu,
        'medianAbsoluteCorticalEdgeOffsetMm': edge_error,
        'passed': cortical_fraction >= .52 and contrast_hu >= 100 and edge_error <= 2.25,
    }


def alignment_candidates(image, meshes, spacing):
    """Compare coordinate conventions without fitting offsets to the scanned feet."""
    inverse = np.linalg.inv(image.affine)
    conventions = {
        'STL-world-RAS-mm': inverse,
        'STL-world-LPS-mm': inverse @ np.diag([-1., -1., 1., 1.]),
        'STL-volume-axis-mm': np.diag([*(1/spacing), 1.]),
    }
    rows = {}
    for name, matrix in conventions.items():
        aliases = [key for key, row in rows.items() if np.allclose(row['matrix'], matrix, atol=1e-7, rtol=0)]
        if aliases:
            rows[aliases[0]]['equivalentConventions'].append(name)
            continue
        mesh_checks = {}
        for side in SIDES:
            for bone in CHECK_BONES:
                mesh_checks[f'{bone}_{side}'] = alignment_sample(image, matrix, mesh_surface(meshes[side][bone]), spacing)
        mesh_to_ras = image.affine @ matrix
        heels = [meshes[side]['CALCANEUS'].reshape(-1, 3).mean(axis=0) for side in SIDES]
        side_order = bool(nib.affines.apply_affine(mesh_to_ras, heels)[0, 0] >
                          nib.affines.apply_affine(mesh_to_ras, heels)[1, 0])
        rows[name] = {
            'matrix': matrix.tolist(), 'equivalentConventions': [], 'sideOrderRAS': side_order,
            'meshChecks': mesh_checks, 'passed': side_order and all(check['passed'] for check in mesh_checks.values()),
        }
    return rows


def crop_geometry(image, mesh_to_voxel, meshes, spacing):
    vertices = np.concatenate([mesh.reshape(-1, 3) for mesh in meshes.values()])
    voxels = nib.affines.apply_affine(mesh_to_voxel, vertices)
    lower, upper = padded_voxel_bounds(voxels, spacing, image.shape, 24., clip_padding=True)
    shift = np.eye(4)
    shift[:3, 3] = lower
    return lower, upper, shift


def save_crop(image, lower, upper, shift, file):
    data = volume_slice(image, lower, upper)
    header = image.header.copy()
    header.set_data_dtype(np.float32)
    crop = nib.Nifti1Image(data, image.affine @ shift, header)
    for getter, setter in ((image.get_qform, crop.set_qform), (image.get_sform, crop.set_sform)):
        transform, code = getter(coded=True)
        if code:
            setter(transform @ shift, code=int(code))
    nib.save(crop, file)
    checked = nib.load(file)
    if not np.allclose(checked.affine, image.affine @ shift, atol=1e-4, rtol=0):
        raise ValueError('Written crop affine is not equivalent to the original voxel grid')
    return data, checked.affine.tolist()


def draw_slices(data, mesh_to_crop, meshes, side, file):
    tile = 256
    canvas = Image.new('RGB', (3 * tile, 3 * (tile + 23)), '#172139')
    for row, name in enumerate(CHECK_BONES):
        voxels = nib.affines.apply_affine(mesh_to_crop, meshes[name].reshape(-1, 3))
        center = np.rint(voxels.mean(axis=0)).astype(int)
        for axis in range(3):
            intensity = np.take(data, center[axis], axis=axis)
            screen = ((np.clip(intensity, -180, 650) + 180) * (255/830)).astype(np.uint8)
            picture = Image.fromarray(screen.T[::-1]).convert('RGB')
            draw = ImageDraw.Draw(picture)
            tangential = [i for i in range(3) if i != axis]
            cut = voxels[np.abs(voxels[:, axis] - center[axis]) <= 1.0][:, tangential]
            for x, y in cut:
                draw.point((int(x), picture.height - 1 - int(y)), fill='#ffd546')
            picture.thumbnail((tile, tile), Image.Resampling.BILINEAR)
            left, top = axis * tile, row * (tile + 23)
            canvas.paste(picture, (left + (tile - picture.width)//2, top))
            ImageDraw.Draw(canvas).text((left + 6, top + tile + 2), f'{side} {name} | {"IJK"[axis]}={center[axis]}', fill='white')
    canvas.save(file, quality=91)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('inputs', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--fetch', action='store_true')
    args = parser.parse_args()
    if args.fetch:
        provenance = fetch_sources(args.inputs)
    else:
        info = json.loads((args.inputs / 'dataset.json').read_bytes())
        provenance = {'repository': REPOSITORY, 'revision': info['sha'], 'license': info['cardData']['license']}
    args.output.mkdir(parents=True, exist_ok=True)
    image_file = args.inputs / IMAGE_PATH
    image_raw = args.inputs / 'vhm-ct-memory-map.nii'
    with gzip.open(image_file, 'rb') as src, image_raw.open('wb') as out:
        shutil.copyfileobj(src, out, length=4 * 1024 * 1024)
    image = nib.load(image_raw, mmap='r')
    spacing = np.array(nib.affines.voxel_sizes(image.affine))
    if len(image.shape) != 3 or not np.isfinite(spacing).all() or np.any(spacing < .1) or np.any(spacing > 5):
        raise ValueError(f'Unexpected CT dimensions or affine: {image.shape}, {spacing.tolist()}')
    spatial_unit = image.header.get_xyzt_units()[0]
    if spatial_unit not in ('mm', 'unknown'):
        raise ValueError(f'Unexpected spatial unit: {spatial_unit}')
    provenance.update({'imageDatasetPath': IMAGE_PATH, 'imageSha256': sha256(image_file),
                       'datasetCitation': 'BoneHub Educational Atlas, Visible Human Male, CC BY 4.0'})
    meshes = {side:{bone:load_stl(args.inputs / mesh_dataset_path(side, bone)) for bone in FOOT_BONES} for side in SIDES}
    candidates = alignment_candidates(image, meshes, spacing)
    report = {
        'source': provenance, 'originalShape': image.shape, 'originalVoxelToRasMm': image.affine.tolist(),
        'originalVoxelAxisCodes': nib.aff2axcodes(image.affine), 'originalVoxelSpacingMm': spacing.tolist(),
        'headerSpatialUnit': spatial_unit, 'coordinateConventions': candidates,
        'method': 'Six-bone CT cortical checkpoint at unadjusted STL poses. Coordinates are in the donor frame.',
    }
    verified = [name for name, result in candidates.items() if result['passed']]
    if len(verified) != 1:
        report['status'] = 'ambiguous-or-unverified-registration'
        (args.output / 'registration.json').write_text(json.dumps(report, indent=2) + '\n')
        print(json.dumps(report, indent=2))
        raise SystemExit('No unique native CT alignment; foot crops withheld.')
    chosen = verified[0]
    report.update({'status': 'verified-native-cortical-alignment', 'selectedConvention': chosen, 'crops': {}})
    mesh_to_voxel = np.array(candidates[chosen]['matrix'])
    report['stlMmToOriginalVoxel'] = mesh_to_voxel.tolist()
    report['stlMmToNiftiRasMm'] = (image.affine @ mesh_to_voxel).tolist()
    for side in SIDES:
        lower, upper, shift = crop_geometry(image, mesh_to_voxel, meshes[side], spacing)
        folder_name = f'foot_{side.lower()}'
        crop_file = args.output / f'{folder_name}.nii.gz'
        data, crop_affine = save_crop(image, lower, upper, shift, crop_file)
        mesh_to_crop = np.linalg.inv(shift) @ mesh_to_voxel
        review_file = args.output / f'{folder_name}_registration.jpg'
        draw_slices(data, mesh_to_crop, meshes[side], side, review_file)
        report['crops'][side] = {
            'file': crop_file.name, 'sha256': sha256(crop_file), 'registrationView': review_file.name,
            'originalVoxelStart': lower.tolist(), 'originalVoxelStopExclusive': upper.tolist(),
            'requestedMarginMm': 24, 'touchesImageBoundary': bool(np.any(lower == 0) or np.any(upper == image.shape)),
            'shape': data.shape, 'voxelToRasMm': crop_affine, 'stlMmToCropVoxel': mesh_to_crop.tolist(),
            'meshSources': {bone: {'path': mesh_dataset_path(side, bone),
                                   'sha256': sha256(args.inputs / mesh_dataset_path(side, bone))} for bone in FOOT_BONES},
        }
    (args.output / 'registration.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({
        'source': report['source'], 'status': report['status'], 'selectedConvention': chosen,
        'meshChecks': candidates[chosen]['meshChecks'],
        'cropShapes': {side: crop['shape'] for side, crop in report['crops'].items()},
    }, indent=2))


if __name__ == '__main__':
    main()
