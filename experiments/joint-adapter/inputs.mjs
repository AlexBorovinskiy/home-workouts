import {readFile} from 'node:fs/promises';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {Matrix4, Vector3} from 'three';
import {
  mirrorPoseRightToLeft, mirrorPositionsRightToLeft,
} from './.inputs/claude/experiments/ankle-recalibration/module/ct-ankle-anatomical.mjs';

export const claudeRoot = fileURLToPath(new URL('./.inputs/claude/experiments/ankle-recalibration/', import.meta.url));
const json = async file => JSON.parse(await readFile(file, 'utf8'));
const ankleBones = ['tibia', 'fibula', 'talus', 'calcaneus'];
const forefootBones = ['navicular', 'cuboid', 'metatarsal_1', 'metatarsal_5'];
const suffixes = {r: 'RIGHT', l: 'LEFT'};
const filename = (bone, side) => bone.toUpperCase() + '_' + suffixes[side] + '.stl';
const matrix = elements => new Matrix4().fromArray(elements);
const point = (p, m) => new Vector3(...p).applyMatrix4(m).toArray();

async function loadNpy(file) {
  const data = await readFile(file);
  if (data.subarray(0, 6).toString('latin1') !== '\x93NUMPY') throw Error('Invalid NPY file ' + file);
  const version = data[6];
  if (version !== 1 && version !== 2) throw Error('Unsupported NPY version ' + version);
  const prefix = version === 1 ? 10 : 12;
  const headerSize = version === 1 ? data.readUInt16LE(8) : data.readUInt32LE(8);
  const start = prefix + headerSize;
  const header = data.subarray(prefix, start).toString('ascii');
  const shape = /'shape':\s*\((\d+),\s*3\)/.exec(header);
  if (!shape || !/'fortran_order':\s*False/.test(header) || !/'descr':\s*'<f4'/.test(header) ||
      Number(shape[1]) % 3 || data.length - start !== Number(shape[1]) * 12) {
    throw Error('Expected contiguous little-endian triangle positions ' + file);
  }
  return new Float32Array(data.buffer.slice(data.byteOffset + start, data.byteOffset + data.length));
}

export async function loadAdapterInputs(root = claudeRoot) {
  const folder = join(root, 'data');
  const [atlas, axial, plantar, knee, footManifest, worldManifest, benchmark] = await Promise.all([
    ...['atlas-data', 'axial-track', 'plantar', 'ct-knee'].map(file => json(join(folder, file + '.json'))),
    json(join(folder, 'foot/manifest.json')), json(join(folder, 'foot/manifest-world.json')),
    json(join(root, 'results/symmetric-chain.json')),
  ]);
  if (axial.rigReference !== knee.referenceSequence || axial.frames[0].t !== 0 ||
      !Number.isFinite(axial.floorY)) throw Error('Pinned reference or standing frame mismatch');
  const standingKeys = axial.meshKeys.map(JSON.parse);
  const sides = Object.fromEntries(await Promise.all(['r', 'l'].map(async side => {
    const source = atlas.sides[side];
    const zero = source.motions.ankle.frames.find(row => row.angle === 0);
    if (!zero || source.meshes.length !== 4) throw Error('Missing atlas zero for ' + side);
    const donorZero = Object.fromEntries(source.meshes.map((mesh, i) => [mesh.name.toLowerCase(), zero.matrices[i]]));
    const standing = {};
    for (const bone of [...ankleBones, ...forefootBones]) {
      const file = filename(bone, side);
      const index = standingKeys.findIndex(key => key[4] === file);
      if (index < 0) throw Error('Missing standing mesh ' + file);
      standing[bone] = axial.frames[0].matrices[index];
      if (!donorZero[bone]) donorZero[bone] = donorZero.calcaneus;
    }
    const positions = Object.fromEntries(await Promise.all([...ankleBones, ...forefootBones].map(async bone => {
      const sourceFile = ankleBones.includes(bone) ? join(folder, bone + '_' + side + '.npy') :
        join(folder, 'foot', footManifest.sides[side].files[bone.toUpperCase()].file);
      const values = await loadNpy(sourceFile);
      if (!values.every(Number.isFinite)) throw Error('Nonfinite mesh positions ' + sourceFile);
      return [bone, values];
    })));
    const landmarks = {};
    const landmarksWorld = {};
    for (const [region, bone] of [['heel', 'calcaneus'], ['mt1', 'metatarsal_1'], ['mt5', 'metatarsal_5']]) {
      const matches = plantar.regions.filter(row => row.side === side && row.region === region);
      if (matches.length !== 1 || matches[0].meshFile !== filename(bone, side)) {
        throw Error('Missing registered plantar landmark ' + side + ' ' + region);
      }
      landmarks[region] = {bone, local: matches[0].centerLocalM};
      landmarksWorld[region] = point(landmarks[region].local, matrix(standing[bone]));
    }
    const inverseTibia = matrix(donorZero.tibia).invert();
    return [side, {
      side, donorZero, standing, positions, landmarks, landmarksWorld, floorY: axial.floorY,
      tibiaLandmarks: {
        distal: point(source.axes.ankle.pivotM, inverseTibia),
        proximal: point(knee.sides[side].centerM, inverseTibia),
      },
    }];
  })));
  return {atlas, sides, benchmark, footManifest, worldManifest, rigReference: axial.rigReference};
}

/** Build the right-derived mirror control in the same frame used by the symmetric adapter. */
export function symmetricAnatomy(right, referenceTransform) {
  const alignment = matrix(referenceTransform);
  const remap = (entries, map) => Object.fromEntries(Object.entries(entries).map(([name, value]) => [name, map(value)]));
  const transform = values => matrix(values).premultiply(alignment).toArray();
  const donorZero = remap(right.donorZero, transform);
  const standing = remap(right.standing, transform);
  const landmarksWorld = remap(right.landmarksWorld, p => point(p, alignment));
  const mirroredPoint = ([x, y, z]) => [x, y, -z];
  const floorAdjustment = landmarksWorld.heel[1] - right.landmarksWorld.heel[1];
  return {
    r: {...right, donorZero, standing, landmarksWorld, floorY: right.floorY + floorAdjustment},
    l: {
      side: 'l',
      donorZero: remap(donorZero, mirrorPoseRightToLeft),
      standing: remap(standing, mirrorPoseRightToLeft),
      positions: remap(right.positions, mirrorPositionsRightToLeft),
      landmarks: remap(right.landmarks, row => ({...row, local: mirroredPoint(row.local)})),
      landmarksWorld: remap(landmarksWorld, mirroredPoint),
      tibiaLandmarks: remap(right.tibiaLandmarks, mirroredPoint),
      floorY: right.floorY + floorAdjustment,
    },
  };
}
