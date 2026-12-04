import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile, writeFile} from 'node:fs/promises';
import {BoxGeometry, BufferAttribute, BufferGeometry, Matrix4, REVISION, Vector3} from 'three';
import {MeshBVH} from 'three-mesh-bvh';

const atlasSource = {
  previewCommit: '89238d8e1c87b0c94fe23db3c7b277b44e0b4265',
  sourceCommit: 'a95cfbb52624b94b3d7b365146665fa5660944e3',
  htmlSha256: 'e0d2b051537015a19a0f986f1b2cff87e5d74da9c550fc7c7b0740f0d0a3d559',
};
const boneNames = ['TIBIA', 'FIBULA', 'TALUS', 'CALCANEUS'];
const ranges = {
  r: {ankle: [-25, 23], subtalar: [-15, 9]},
  l: {ankle: [-16, 21], subtalar: [-15, 8]},
};
const stepDeg = 0.25;
const matrixTolerance = 1e-8;
const coordinates = 'Metres; +X anterior, +Y superior, +Z right; column-major local-to-world';
const pairs = boneNames.flatMap((first, i) => boneNames.slice(i + 1).map(
  (second, j) => ({first: i, second: i + j + 1, id: first + '–' + second})
));
const hash = data => createHash('sha256').update(data).digest('hex');

function loadAtlas(html) {
  assert.equal(hash(html), atlasSource.htmlSha256, 'Pinned ankle atlas HTML SHA256');
  const opening = '<script type="application/json" id="atlas-data">';
  const text = html.toString('utf8');
  const start = text.indexOf(opening);
  assert(start >= 0, 'Embedded atlas data is missing');
  const from = start + opening.length;
  const to = text.indexOf('</script>', from);
  assert(to > from, 'Embedded atlas data is incomplete');
  const atlas = JSON.parse(text.slice(from, to));
  assert.equal(atlas.version, 1, 'Atlas data version');
  assert.equal(atlas.referenceSequence, 'pronation', 'Donor registration sequence');
  assert.equal(atlas.coordinates, coordinates, 'CT coordinate convention');
  assert.equal(atlas.stepDeg, stepDeg, 'Pose grid step');
  assert.deepEqual(Object.keys(atlas.sides).sort(), ['l', 'r'], 'Side table');
  return atlas;
}

function treeFor(geometry) {
  const tree = new MeshBVH(geometry, {indirect: true, maxLeafSize: 10});
  return {geometry, tree};
}

function nativeBones(side, meshes) {
  assert.equal(meshes.length, boneNames.length, 'Bone count');
  return meshes.map(({id, name, triangles, positionsSha256, positionsF32LE}, i) => {
    assert.equal(name, boneNames[i], 'Ordered bone name');
    assert.equal(id, name + (side === 'r' ? '_RIGHT.stl' : '_LEFT.stl'), 'Side-specific bone ID');
    const raw = Buffer.from(positionsF32LE, 'base64');
    assert(Number.isSafeInteger(triangles) && triangles > 0, id + ' triangle count');
    assert.equal(raw.length, triangles * 9 * 4, id + ' position buffer length');
    assert.equal(hash(raw), positionsSha256, id + ' position buffer SHA256');

    const positions = new Float32Array(raw.length / 4);
    for (let j = 0; j < positions.length; j++) {
      const value = raw.readFloatLE(j * 4);
      assert(Number.isFinite(value), id + ' finite position');
      positions[j] = value;
    }
    const geometry = new BufferGeometry();
    geometry.setAttribute('position', new BufferAttribute(positions, 3));
    return {id, triangles, positionsSha256, ...treeFor(geometry)};
  });
}

function worldMatrix(values, label) {
  assert.equal(values.length, 16, label);
  assert(values.every(Number.isFinite), label + ' finite transform');
  assert([values[3], values[7], values[11], values[15] - 1].every(
    value => Math.abs(value) <= matrixTolerance
  ), label + ' affine row');

  const matrix = new Matrix4().fromArray(values);
  const x = new Vector3(), y = new Vector3(), z = new Vector3();
  matrix.extractBasis(x, y, z);
  assert([x.lengthSq() - 1, y.lengthSq() - 1, z.lengthSq() - 1, x.dot(y), x.dot(z), y.dot(z)]
    .every(value => Math.abs(value) <= matrixTolerance), label + ' rigid basis');
  assert(Math.abs(matrix.determinant() - 1) <= matrixTolerance, label + ' proper rotation');
  return matrix;
}

const triangleCallbacks = {
  intersectsTriangles: (first, second) => first.intersectsTriangle(second),
};

function surfaceIntersects(first, second, firstFromWorld, secondToWorld) {
  const secondToFirst = firstFromWorld.clone().multiply(secondToWorld);
  return first.tree.bvhcast(second.tree, secondToFirst, triangleCallbacks);
}

function checkFixture() {
  const first = treeFor(new BoxGeometry(1, 1, 1));
  const second = treeFor(new BoxGeometry(1, 1, 1));
  const identity = new Matrix4();
  const disjoint = new Matrix4().makeTranslation(3, 0, 0);
  const overlapping = new Matrix4().makeTranslation(0.7, 0.2, 0.1);
  assert(!surfaceIntersects(first, second, identity, disjoint), 'Disjoint box control');
  assert(surfaceIntersects(first, second, identity, overlapping), 'Intersecting box control');
  assert(surfaceIntersects(second, first, overlapping.clone().invert(), identity), 'Reverse box control');
  assert.throws(() => worldMatrix(new Matrix4().makeScale(-1, 1, 1).toArray(), 'Fixture'),
    /proper rotation/);
  first.geometry.dispose();
  second.geometry.dispose();
  return {disjointBoxes: 'clear', intersectingBoxes: 'hit in both orders', reflectedPose: 'rejected'};
}

function replayMotion(side, joint, boneTrees, motion) {
  const [firstAngle, lastAngle] = ranges[side][joint];
  assert.deepEqual(motion.range, [firstAngle, lastAngle], side + ' ' + joint + ' approved grid');
  assert.equal(motion.frames.length, (lastAngle - firstAngle) / stepDeg + 1, side + ' ' + joint + ' grid length');
  const row = {
    rangeDeg: motion.range,
    frames: motion.frames.length,
    pairTests: 0,
    directedCasts: 0,
    hitsByPair: Object.fromEntries(pairs.map(({id}) => [id, 0])),
    framesWithHits: 0,
    discrepancies: [],
  };

  for (const [i, frame] of motion.frames.entries()) {
    assert.equal(frame.angle, firstAngle + stepDeg * i, side + ' ' + joint + ' exact angle');
    assert.equal(frame.matrices.length, boneTrees.length, 'Pose mesh count');
    const world = frame.matrices.map((matrix, j) => worldMatrix(
      matrix, side + ' ' + joint + ' ' + frame.angle + '° ' + boneTrees[j].id
    ));
    const inverse = world.map(matrix => matrix.clone().invert());
    const recomputed = [];
    for (const {first, second, id} of pairs) {
      const forward = surfaceIntersects(boneTrees[first], boneTrees[second], inverse[first], world[second]);
      const reverse = surfaceIntersects(boneTrees[second], boneTrees[first], inverse[second], world[first]);
      row.pairTests++;
      row.directedCasts += 2;
      if (forward !== reverse) row.discrepancies.push({angleDeg: frame.angle, pair: id, forward, reverse});
      if (forward || reverse) {
        recomputed.push(id);
        row.hitsByPair[id]++;
      }
    }
    if (recomputed.length) row.framesWithHits++;
    const exported = frame.intersections;
    assert(Array.isArray(exported), 'Exported pair flags');
    if (JSON.stringify(recomputed) !== JSON.stringify(exported)) {
      row.discrepancies.push({angleDeg: frame.angle, recomputed, exported});
    }
  }
  return row;
}

const [atlasFile, reportFile] = process.argv.slice(2);
assert(atlasFile, 'Usage: node verify-ct-ankle-atlas-collisions.mjs ct-ankle-atlas.html [report.json]');
assert.equal(REVISION, '186', 'Three.js revision');
const atlas = loadAtlas(await readFile(atlasFile));
const report = {
  kind: 'CT ankle atlas surface intersection replay',
  atlas: atlasSource,
  coordinates,
  stepDeg,
  method: 'Fresh BVHs and triangle intersection casts in both direction orders on the embedded meshes',
  dependencies: {three: '0.186.1', 'three-mesh-bvh': '0.9.5'},
  scope: 'Six pairs of four CT bone meshes per side at each isolated sampled pose. A surface intersection test supplies discrete geometric evidence. Other bones, intermediate poses, load-bearing contact and physiological ranges require separate evaluation.',
  controls: checkFixture(),
  sides: {},
  totals: {meshes: 0, frames: 0, pairTests: 0, directedCasts: 0, framesWithHits: 0, discrepancies: 0},
};

for (const [side, motions] of Object.entries(ranges)) {
  const native = nativeBones(side, atlas.sides[side].meshes);
  const sideReport = {
    meshes: native.map(({id, triangles, positionsSha256}) => ({id, triangles, positionsSha256})),
    motions: {},
  };
  report.totals.meshes += native.length;
  for (const joint of Object.keys(motions)) {
    const result = replayMotion(side, joint, native, atlas.sides[side].motions[joint]);
    sideReport.motions[joint] = result;
    for (const name of ['frames', 'pairTests', 'directedCasts', 'framesWithHits']) {
      report.totals[name] += result[name];
    }
    report.totals.discrepancies += result.discrepancies.length;
  }
  native.forEach(({geometry}) => geometry.dispose());
  report.sides[side] = sideReport;
}
assert.equal(report.totals.frames, 532, 'Published atlas sample count');
assert.equal(report.totals.pairTests, 3192, 'Six pairs per published frame');
const output = JSON.stringify(report, null, 2) + '\n';
if (reportFile) {
  await writeFile(reportFile, output);
} else {
  process.stdout.write(output);
}
if (report.totals.discrepancies) process.exitCode = 1;
