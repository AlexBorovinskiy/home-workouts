import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import {join} from 'node:path';
import {MathUtils, Matrix4, Quaternion, Vector3} from '../opensim-lab/vendor/three-anatomy.mjs';

const [input, control, candidate] = process.argv.slice(2);
assert(input && control && candidate, 'Pass the r5 inputs, upper-body control and standing trial');
const json = (directory, file) => readFile(join(directory, file)).then(JSON.parse);
async function replay(directory) {
  const script = await readFile(join(directory, 'replay-data.js'), 'utf8');
  const prefix = 'window.CT_REPLAY = ';
  assert(script.startsWith(prefix) && script.endsWith(';\n'));
  return JSON.parse(script.slice(prefix.length, -2));
}
const [source, reference, assets, raw, before, after, report, topology] = await Promise.all([
  json(input, 'r5.json'), json(input, 'appendage-reference.json'), json(input, 'upper-assets.json'),
  json(control, 'spine-flexed.json'), replay(control), replay(candidate), json(candidate, 'mvp-report.json'),
  readFile(new URL('../unified-rig/topology.json', import.meta.url)).then(JSON.parse),
]);
assert.equal(before.sourceCommit, after.sourceCommit);
assert.equal(before.frames.length, 337);
assert.equal(after.frames.length, before.frames.length);
assert.deepEqual(before.meshes, after.meshes);
assert(report.standingPosture.maxPivotErrorMm < 1e-8);

const index = new Map(before.meshes.map(({id}, i) => [id, i]));
const body = name => {
  const row = assets.meshes.find(asset => asset.body === name);
  assert(row && index.has(row.id), 'Missing asset ' + name);
  return {...row, replayIndex: index.get(row.id)};
};
const matrix = (frame, i) => new Matrix4().fromArray(frame.matrices[i]);
const standingUpper = new Matrix4().fromArray(raw.frames[0].upperMove);
function bindArmPoint(side, segment, point) {
  const i = body(side + segment).replayIndex;
  const local = new Vector3().fromArray(reference.arms[side][point]).applyMatrix4(standingUpper)
    .applyMatrix4(matrix(before.frames[0], i).invert());
  return {i, local};
}
const sides = ['R', 'L'];
const shoulder = Object.fromEntries(sides.map(side => [side, bindArmPoint(side, 'A1H', 0)]));
const hand = Object.fromEntries(sides.map(side => [side, bindArmPoint(side, 'A3L', 3)]));
const worldPoint = (frame, {i, local}) => local.clone().applyMatrix4(matrix(frame, i));
const skull = body('skull');
const skullData = await readFile(join(input, skull.positionsFile));
assert.equal(createHash('sha256').update(skullData).digest('hex'), skull.positionsSha256);
const vertices = new Float32Array(skullData.buffer.slice(skullData.byteOffset, skullData.byteOffset + skullData.byteLength));
assert(!skull.indexCount && vertices.length % 9 === 0, 'Expected the original non-indexed skull surface');
const a = new Vector3(), b = new Vector3(), c = new Vector3(), ab = new Vector3(), ac = new Vector3();
const centroid = new Vector3();
let areaWeight = 0;
for (let i = 0; i < vertices.length; i += 9) {
  a.fromArray(vertices, i);
  b.fromArray(vertices, i + 3);
  c.fromArray(vertices, i + 6);
  const weight = ab.subVectors(b, a).cross(ac.subVectors(c, a)).length();
  centroid.addScaledVector(a.add(b).add(c), weight);
  areaWeight += weight;
}
assert(areaWeight > 0);
centroid.divideScalar(3 * areaWeight);

function measure(frame, row) {
  const {hip_centre_right, hip_centre_left} = row.pelvis;
  const hips = new Vector3().fromArray(hip_centre_right).lerp(new Vector3().fromArray(hip_centre_left), .5);
  const r = worldPoint(frame, shoulder.R);
  const l = worldPoint(frame, shoulder.L);
  const shoulders = r.clone().lerp(l, .5);
  const head = centroid.clone().applyMatrix4(matrix(frame, skull.replayIndex));
  const mm = point => point.clone().multiplyScalar(1000).toArray();
  const armPitchDeg = Object.fromEntries(sides.map(side => {
    const reach = worldPoint(frame, hand[side]).sub(worldPoint(frame, shoulder[side]));
    return [side, MathUtils.radToDeg(Math.atan2(reach.y, Math.hypot(reach.x, reach.z)))];
  }));
  const handTargetsMm = Object.fromEntries(sides.map(side => [side, mm(worldPoint(frame, hand[side]))]));
  return {
    hipMidMm: mm(hips), rightShoulderMm: mm(r), leftShoulderMm: mm(l), shoulderMidMm: mm(shoulders),
    skullSurfaceCenterMm: mm(head), shoulderFromHipForwardMm: 1000 * (shoulders.x - hips.x),
    skullFromShoulderForwardMm: 1000 * (head.x - shoulders.x), handTargetsMm, armPitchDeg,
  };
}
const axialIndex = new Map(assets.meshes.filter(row => ['CTNeck', 'CTThorax', 'CTSkull'].includes(row.group))
  .map(row => [row.body, index.get(row.id)]));
const edges = topology.joints.filter(({parent, child}) => axialIndex.has(parent) && axialIndex.has(child));
const local = (frame, {parent, child}) =>
  matrix(frame, axialIndex.get(parent)).invert().multiply(matrix(frame, axialIndex.get(child)));
const localOffset = (i, edge) => local(after.frames[i], edge).multiply(local(before.frames[i], edge).invert());
const neutralOffsets = edges.map(edge => {
  const offset = localOffset(0, edge);
  const expected = Math.abs(report.standingPosture.offsetsDeg[edge.joint] ?? 0);
  const measured = MathUtils.radToDeg(new Quaternion().setFromRotationMatrix(offset).angleTo(new Quaternion()));
  assert(Math.abs(measured - expected) < 1e-4, 'Unexpected neutral offset at ' + edge.joint);
  return offset.elements;
});
let maxJointOffsetChange = 0;
const lowerIndices = before.meshes.flatMap((mesh, i) => {
  if (!mesh.id.startsWith('[')) return [i];
  const [group, , body] = JSON.parse(mesh.id);
  return group === 'CTPelvis' || body === 'sacrum' ? [i] : [];
});
const sequence = after.frames.map((frame, i) => {
  const {matrices: controlPose, ...controlState} = before.frames[i];
  const {matrices: candidatePose, ...candidateState} = frame;
  assert.deepEqual(candidateState, controlState);
  for (const index of lowerIndices) assert.deepEqual(candidatePose[index], controlPose[index]);
  for (const [j, edge] of edges.entries()) {
    for (const [k, value] of localOffset(i, edge).elements.entries()) {
      maxJointOffsetChange = Math.max(maxJointOffsetChange, Math.abs(value - neutralOffsets[j][k]));
    }
  }
  return {time: frame.t, before: measure(before.frames[i], source.frames[i]), after: measure(frame, source.frames[i])};
});
assert.deepEqual(after.frames[0].matrices, after.frames.at(-1).matrices);
assert(maxJointOffsetChange < 1e-10);
const bottom = after.frames.findIndex(frame => frame.holdUntil !== undefined);
assert.equal(bottom, 168);
const headDelta = matrix(after.frames[0], skull.replayIndex)
  .multiply(matrix(before.frames[0], skull.replayIndex).invert());
const stand = sequence[0];
console.log(JSON.stringify({
  sourceCommit: before.sourceCommit,
  posture: report.standingPosture,
  landmarks: {skull: 'Area-weighted centroid of the original skull surface, excluding the mandible',
    shoulder: 'Midpoint of the fitted glenohumeral centers', hip: 'Midpoint of the source hip joint centers'},
  skullStandingSagittalChangeDeg: MathUtils.radToDeg(Math.atan2(headDelta.elements[1], headDelta.elements[0])),
  standing: stand,
  bottom: sequence[bottom],
  meetsStandingPlumbTarget: Math.abs(stand.after.shoulderFromHipForwardMm) <= 20 &&
    Math.abs(stand.after.skullFromShoulderForwardMm) <= 20,
  lowerMeshesAndTimingExact: true,
  maxJointOffsetChange,
  exactReturn: true,
  sequence,
}, null, 2));
