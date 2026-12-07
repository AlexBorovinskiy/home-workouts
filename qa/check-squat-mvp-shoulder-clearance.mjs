import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import {join} from 'node:path';
import * as THREE from 'three';
import {MeshBVH} from 'three-mesh-bvh';

const [input, before, after] = process.argv.slice(2);
assert(input && before && after, 'Pass the upper asset directory and both completed replay directories');
const json = (directory, file) => readFile(join(directory, file)).then(JSON.parse);
const replay = async directory => {
  const script = await readFile(join(directory, 'replay-data.js'), 'utf8');
  const prefix = 'window.CT_REPLAY = ';
  assert(script.startsWith(prefix) && script.endsWith(';\n'));
  return JSON.parse(script.slice(prefix.length, -2));
};
const [assets, reference, source, baseline, candidate, report] = await Promise.all([
  json(input, 'upper-assets.json'), json(input, 'appendage-reference.json'), json(before, 'spine-flexed.json'),
  replay(before), replay(after), json(after, 'mvp-report.json'),
]);
const calibration = report.appendageMethod.rightArmSwivel;
assert(calibration, 'Candidate must enable the right arm swivel');
// For the mirrored trial the previous right-only build is the control.
// The only new motion is on the left.
const side = calibration.mirrored ? 'L' : 'R';
if (calibration.mirrored) {
  const control = await json(before, 'mvp-report.json');
  const {mirrored, ...rightOnly} = calibration;
  assert.deepEqual(control.appendageMethod.rightArmSwivel, rightOnly);
}
assert.equal(assets.rigReference, source.rigReference);
assert.equal(reference.rigReference, source.rigReference);
assert.deepEqual(candidate.meshes, baseline.meshes);
assert.equal(candidate.frames.length, source.frames.length);
assert.equal(candidate.frames.length, baseline.frames.length);
assert.equal(candidate.sourceCommit, baseline.sourceCommit);

const correctedArm = assets.meshes.filter(row => row.group === 'AAH' && row.body.startsWith(side));
const outside = assets.meshes.filter(row => (row.group === 'AAH' && !row.body.startsWith(side)) ||
  row.group === 'CTShoulder' || row.group === 'CTNeck' || row.group === 'CTSkull' || row.group === 'CTThorax');
assert(correctedArm.length && outside.length);
const diagnosticPairs = ['R', 'L'].flatMap(side => [
  [side + 'A_scapula', side + 'A1H'], [side + 'A_clavicle', side + 'A_scapula'],
  ['sternum', side + 'A_clavicle'], [side + 'A1H', side + 'A2R'], [side + 'A1H', side + 'A2U'],
]);
const pairs = new Map([...outside.flatMap(row => correctedArm.map(arm => [row.body, arm.body])), ...diagnosticPairs]
  .map(pair => [[...pair].sort().join('/'), pair]));
const bodies = new Set([...pairs.values()].flat());
const assetIndex = new Map(assets.meshes.map(row => [row.body, row]));
const indexById = new Map(candidate.meshes.map((row, i) => [row.id, i]));
const replayIndex = body => indexById.get(assetIndex.get(body).id);
const rawIndex = body => source.meshKeys.indexOf(assetIndex.get(body).id);
const correctedArmIndices = new Set(correctedArm.map(row => indexById.get(row.id)));
const shapeByBody = new Map(await Promise.all([...bodies].map(async body => {
  const row = assetIndex.get(body);
  const bytes = await readFile(join(input, row.positionsFile));
  assert.equal(createHash('sha256').update(bytes).digest('hex'), row.positionsSha256);
  const buffer = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength);
  const shape = new THREE.BufferGeometry().setAttribute('position', new THREE.BufferAttribute(new Float32Array(buffer), 3));
  if (row.indexCount) {
    const indices = await readFile(join(input, row.indicesFile));
    assert.equal(createHash('sha256').update(indices).digest('hex'), row.indicesSha256);
    const indicesBuffer = indices.buffer.slice(indices.byteOffset, indices.byteOffset + indices.byteLength);
    const Values = row.indexType === 'u16' ? Uint16Array : Uint32Array;
    shape.setIndex(new THREE.BufferAttribute(new Values(indicesBuffer), 1));
  }
  shape.computeBoundingBox();
  shape.boundsTree = new MeshBVH(shape, {indirect: true, maxLeafSize: 10});
  return [body, shape];
})));

const matrix = values => new THREE.Matrix4().fromArray(values);
const point = values => new THREE.Vector3().fromArray(values);
const bodyNames = [...bodies];
const apex = source.frames.findIndex(frame => frame.holdUntil !== undefined);
assert(apex > 0);
const centerNames = ['GH', 'elbow', 'wrist', 'MCP'];
const centerBones = ['A1H', 'A1H', 'A2U', 'A3L'].map(bone => side + bone);
const centerShiftMm = Object.fromEntries(centerNames.map(name => [name, 0]));
let maxCommonArmTransformError = 0;
const maxElementsDiff = (a, b) => Math.max(...a.elements.map((n, k) => Math.abs(n - b.elements[k])));
for (const [i, frame] of candidate.frames.entries()) {
  const {matrices: oldMatrices, ...oldState} = baseline.frames[i];
  const {matrices, ...state} = frame;
  assert.deepEqual(state, oldState);
  const upperArm = replayIndex(centerBones[0]);
  const swivel = matrix(matrices[upperArm]).multiply(matrix(oldMatrices[upperArm]).invert());
  for (const [j, old] of oldMatrices.entries()) {
    if (correctedArmIndices.has(j)) {
      maxCommonArmTransformError = Math.max(maxCommonArmTransformError,
        maxElementsDiff(matrix(matrices[j]), swivel.clone().multiply(matrix(old))));
    } else assert.deepEqual(matrices[j], old);
  }
  const raw = source.frames[i], move = matrix(raw.upperMove);
  for (const [j, name] of centerNames.entries()) {
    const body = centerBones[j], rawPose = matrix(raw.matrices[rawIndex(body)]);
    const local = point(reference.arms[side][j]).applyMatrix4(move).applyMatrix4(rawPose.invert());
    const old = local.clone().applyMatrix4(matrix(oldMatrices[replayIndex(body)]));
    const next = local.applyMatrix4(matrix(matrices[replayIndex(body)]));
    centerShiftMm[name] = Math.max(centerShiftMm[name], 1000 * old.distanceTo(next));
  }
}
assert.deepEqual(candidate.frames[0].matrices, baseline.frames[0].matrices);
assert.deepEqual(candidate.frames.at(-1).matrices, baseline.frames.at(-1).matrices);
assert(maxCommonArmTransformError < 1e-12 && centerShiftMm.GH < 1e-9 && centerShiftMm.MCP < 1e-9);

function bvhContacts(a, b, am, bm) {
  const ab = am.clone().invert().multiply(bm);
  return a.boundsTree.intersectsGeometry(b, ab) || b.boundsTree.intersectsGeometry(a, ab.clone().invert());
}

function trianglePairs(a, b, am, bm) {
  let total = 0;
  a.boundsTree.bvhcast(b.boundsTree, am.clone().invert().multiply(bm), {
    intersectsTriangles(first, second) {
      if (first.intersectsTriangle(second, null, true)) total++;
      return false;
    },
  });
  return total;
}

function interp(a, b, alpha) {
  if (!alpha || a.every((value, i) => value === b[i])) return matrix(a);
  const p = new THREE.Vector3(), q = new THREE.Quaternion(), s = new THREE.Vector3();
  const nextP = new THREE.Vector3(), nextQ = new THREE.Quaternion(), nextS = new THREE.Vector3();
  matrix(a).decompose(p, q, s);
  matrix(b).decompose(nextP, nextQ, nextS);
  return new THREE.Matrix4().compose(p.lerp(nextP, alpha), q.slerp(nextQ, alpha), s.lerp(nextS, alpha));
}

function surfaces(clip, i, alpha) {
  return new Map(bodyNames.map(body => {
    const j = replayIndex(body), a = clip.frames[i], b = clip.frames[i + 1] ?? a;
    const pose = interp(a.matrices[j], b.matrices[j], alpha);
    return [body, {pose, box: shapeByBody.get(body).boundingBox.clone().applyMatrix4(pose)}];
  }));
}

function shoulderGapMm(atBottom, side) {
  const scapula = side + 'A_scapula';
  const humerus = side + 'A1H';
  const a = shapeByBody.get(scapula), b = shapeByBody.get(humerus);
  const am = atBottom.get(scapula).pose, bm = atBottom.get(humerus).pose;
  if (bvhContacts(a, b, am, bm)) return 0;
  const nearest = a.boundsTree.closestPointToGeometry(b, am.clone().invert().multiply(bm));
  assert(nearest, 'Shoulder meshes must have a nearest surface point');
  return nearest.distance * 1000;
}

function scan(alpha, limit) {
  const contacts = {};
  for (let i = 0; i < limit; i++) {
    const poses = [surfaces(baseline, i, alpha), surfaces(candidate, i, alpha)];
    for (const [key, [a, b]] of pairs) {
      const first = shapeByBody.get(a), second = shapeByBody.get(b);
      const hit = poses.map(byBody => {
        const {box: ab, pose: am} = byBody.get(a), {box: bb, pose: bm} = byBody.get(b);
        return ab.intersectsBox(bb) && bvhContacts(first, second, am, bm);
      });
      if (!hit[0] && !hit[1]) continue;
      const row = contacts[key] ??= {before: 0, after: 0, new: 0};
      row.before += Number(hit[0]);
      row.after += Number(hit[1]);
      row.new += Number(!hit[0] && hit[1]);
      if (i === apex && !alpha) {
        row.apexTrianglePairs = poses.map((byBody, j) => hit[j] ?
          trianglePairs(first, second, byBody.get(a).pose, byBody.get(b).pose) : 0);
      }
    }
  }
  return contacts;
}

const recorded = scan(0, candidate.frames.length);
const midpoints = scan(.5, candidate.frames.length - 1);
const newRecorded = Object.entries(recorded).filter(([, value]) => value.new);
const newMidpoints = Object.entries(midpoints).filter(([, value]) => value.new);
const bottomSurfaces = [surfaces(baseline, apex, 0), surfaces(candidate, apex, 0)];
const shoulderGapAtBottomMm = Object.fromEntries(['R', 'L'].map(side => [
  side, bottomSurfaces.map(pose => shoulderGapMm(pose, side)),
]));
const result = {
  sourceCommit: candidate.sourceCommit,
  data: 'Registered CT triangles, paired r5 visual replay',
  calibration, testedSide: side, recordedFrames: candidate.frames.length, interpolationMidpoints: candidate.frames.length - 1,
  comparedPairsPerSample: pairs.size, apex: {frame: apex, time: candidate.frames[apex].t, holdUntil: candidate.frames[apex].holdUntil},
  centerShiftMm, maxCommonArmTransformError, shoulderGapAtBottomMm, recorded, midpoints, newRecorded, newMidpoints,
};
console.log(JSON.stringify(result, null, 2));
if (!calibration.mirrored) assert.deepEqual(recorded['RA1H/RA_scapula']?.apexTrianglePairs, [52, 0]);
assert.equal(recorded['RA1H/RA_scapula']?.after ?? 0, 0);
assert.equal(midpoints['RA1H/RA_scapula']?.after ?? 0, 0);
assert.equal(recorded['LA1H/LA_scapula']?.after ?? 0, 0);
assert.equal(midpoints['LA1H/LA_scapula']?.after ?? 0, 0);
assert.equal(newRecorded.length, 0);
assert.equal(newMidpoints.length, 0);
