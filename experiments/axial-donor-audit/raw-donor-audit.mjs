import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import {endianness} from 'node:os';
import {join} from 'node:path';
import {Box3, BoxGeometry, Line3, Matrix4, Vector3} from 'three';
import {STLLoader} from 'three/addons/loaders/STLLoader.js';
import {MeshBVH} from 'three-mesh-bvh';

const spine = ['SACRUM', 'VERTEBRA_L5', 'VERTEBRA_L4', 'VERTEBRA_L3', 'VERTEBRA_L2', 'VERTEBRA_L1', 'VERTEBRA_T12'];
const labels = ['S1', 'L5', 'L4', 'L3', 'L2', 'L1', 'T12'];
const identity = new Matrix4();
const sha256 = value => createHash('sha256').update(value).digest('hex');
const metresToMm = vector => vector.toArray().map(coordinate => coordinate * 1000);

function buildTree(geometry) {
  geometry.boundsTree = new MeshBVH(geometry, {indirect: true, maxLeafSize: 10});
  return geometry;
}

function adjacentSurfaces(a, b, transform = identity) {
  const box = new Box3();
  const line = new Line3();
  let trianglePairs = 0;
  let nonSegmentPairs = 0;
  a.boundsTree.bvhcast(b.boundsTree, transform, {intersectsTriangles(t1, t2) {
    line.start.set(NaN, NaN, NaN);
    line.end.set(NaN, NaN, NaN);
    if (!t1.intersectsTriangle(t2, line, true)) return false;
    trianglePairs++;
    if (line.start.toArray().every(Number.isFinite) && line.end.toArray().every(Number.isFinite) &&
        line.start.distanceToSquared(line.end) > 1e-18) {
      box.expandByPoint(line.start).expandByPoint(line.end);
    } else {
      nonSegmentPairs++;
    }
    return false;
  }});
  return {trianglePairs, nonSegmentPairs, segmentBoundsDonorMm: box.isEmpty() ? null : {
    min: metresToMm(box.min), max: metresToMm(box.max),
  }};
}

function selfTest() {
  const a = buildTree(new BoxGeometry(1, 1, 1));
  const b = buildTree(new BoxGeometry(1, 1, 1));
  try {
    assert.equal(adjacentSurfaces(a, b, new Matrix4().makeTranslation(3, 0, 0)).trianglePairs, 0);
    const offset = new Matrix4().makeTranslation(.7, .2, .1);
    const forward = adjacentSurfaces(a, b, offset).trianglePairs;
    const reverse = adjacentSurfaces(b, a, offset.clone().invert()).trianglePairs;
    assert(forward > 0);
    assert.equal(forward, reverse);
    return {separatedTrianglePairs: 0, intersectingTrianglePairs: forward};
  } finally {
    a.dispose();
    b.dispose();
  }
}

async function loadDonorBone(directory, stem) {
  const file = stem + '.stl';
  const bytes = await readFile(join(directory, file));
  const stl = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength);
  const geometry = new STLLoader().parse(stl);
  const position = geometry.getAttribute('position');
  assert(!geometry.index && position.count > 0 && position.count % 3 === 0 &&
    position.array.every(Number.isFinite), 'Expected original unindexed STL triangles for ' + file);
  const shaPosition = () => sha256(new Uint8Array(position.array.buffer,
    position.array.byteOffset, position.array.byteLength));
  const source = {
    file, rawSTLSha256: sha256(bytes), rawSTLBytes: bytes.length,
    rawPositionSha256: shaPosition(), triangleCount: position.count / 3,
  };
  geometry.scale(.001, .001, .001);
  geometry.computeBoundingBox();
  const diagonal = geometry.boundingBox.getSize(new Vector3()).length();
  assert(diagonal >= .015 && diagonal <= (stem === 'SACRUM' ? .28 : .18),
    'Unexpected source scale for ' + file);
  source.scaledPositionSha256 = shaPosition();
  source.donorBoundsMm = {min: metresToMm(geometry.boundingBox.min),
    max: metresToMm(geometry.boundingBox.max)};
  return {geometry: buildTree(geometry), source};
}

const controls = selfTest();
if (process.argv[2] === '--self-test') {
  console.log(JSON.stringify(controls, null, 2));
} else {
  assert.equal(endianness(), 'LE', 'The position hashes record little-endian Float32 bytes');
  const [folder, donorRevision] = process.argv.slice(2);
  assert(folder && /^[0-9a-f]{40}$/.test(donorRevision ?? ''), 'Pass a data directory and exact donor revision SHA');
  const bones = await Promise.all(spine.map(stem => loadDonorBone(folder, stem)));
  try {
    const pairs = bones.slice(1).map(({geometry: b}, i) => {
      const {geometry: a} = bones[i];
      const forward = adjacentSurfaces(a, b);
      const reverse = adjacentSurfaces(b, a);
      const closestSurfaceMm = forward.trianglePairs || reverse.trianglePairs ? 0 :
        a.boundsTree.closestPointToGeometry(b, identity, {})?.distance * 1000;
      assert(Number.isFinite(closestSurfaceMm), 'Could not measure the donor surface distance');
      return {pair: labels[i] + '–' + labels[i + 1], forward, reverse,
        directedCountsAgree: forward.trianglePairs === reverse.trianglePairs, closestSurfaceMm};
    });
    console.log(JSON.stringify({
      schema: 'bonehub-raw-axial-v1',
      source: {dataset: 'BoneHub/visible-human-3d-models', revision: donorRevision,
        subtree: 'visible_human_3d_models/CT/Mesh/01_Male/SPINAL_COLUMN', license: 'CC BY 4.0'},
      priorLoader: 'f8d9cd80f2c02fc5b5e5d49de425c3c06c47f8cc:unified-rig/ankle-qa-ct.html',
      frame: 'Original common donor STL coordinates with uniform millimetre-to-metre conversion.',
      method: 'All original triangles, two directed MeshBVH casts, nearest triangle-surface distance for separated pairs.',
      scope: 'Sampled mesh geometry at the acquired donor pose.',
      libraries: {three: '0.186.1', meshBVH: '0.9.5'},
      controls, bones: bones.map(({source}) => source), pairs,
    }, null, 2));
  } finally {
    bones.forEach(({geometry}) => geometry.dispose());
  }
}
