import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import {join} from 'node:path';
import {Box3, BufferAttribute, BufferGeometry, Matrix4, Vector3} from 'three';
import {MeshBVH} from 'three-mesh-bvh';

const [input, proxyFile, mode, ...inputs] = process.argv.slice(2);
assert(input && proxyFile && ['probe', 'full', 'distance'].includes(mode) && inputs.length);
const sha = bytes => createHash('sha256').update(bytes).digest('hex');
const json = path => readFile(path, 'utf8').then(JSON.parse);
const [manifest, proxySource] = await Promise.all([json(join(input, 'upper-assets.json')), json(proxyFile)]);
const assets = new Map(manifest.meshes.map(row => [row.id, row]));
const prefix = 'window.CT_REPLAY = ';
const variants = await Promise.all(inputs.map(async input => {
  const split = input.indexOf('=');
  assert(split > 0, 'Use label=directory for each variant');
  const label = input.slice(0, split);
  const bytes = await readFile(join(input.slice(split + 1), 'replay-data.js'));
  const text = bytes.toString('utf8');
  assert(text.startsWith(prefix) && text.trimEnd().endsWith(';'));
  const replay = JSON.parse(text.trimEnd().slice(prefix.length, -1));
  assert.equal(replay.frames.length, 337);
  assert(replay.frames.every((frame, i) => frame.matrices.length === replay.meshes.length &&
    (i > 0 ? frame.t > replay.frames[i - 1].t : frame.t === 0)));
  const bodyMesh = new Map();
  replay.meshes.forEach((mesh, index) => {
    if (assets.has(mesh.id)) {
      const row = assets.get(mesh.id);
      if (row.body === 'pelvis') return;
      assert(!bodyMesh.has(row.body), 'Repeated active body ' + row.body);
      bodyMesh.set(row.body, {index, geometry: mesh.geometry, mirror: Boolean(mesh.mirrorZ)});
    }
  });
  return {label, sha256: sha(bytes), replay, bodyMesh};
}));
const control = variants[0];
assert(variants.every(({replay}) => replay.sourceCommit === control.replay.sourceCommit &&
  replay.frames.every((frame, i) => frame.t === control.replay.frames[i].t)));
const phases = new Map([[0, 'standing'], [84, 'mid-descent'], [168, 'bottom'], [252, 'mid-ascent'], [336, 'return']]);
const sampleRows = mode === 'full' ? [...control.replay.frames.keys()] : [...phases.keys()];
assert.equal(control.replay.frames[168].holdUntil, 2.5);
const ribs = manifest.meshes.filter(row => /^rib([1-9]|1[0-2])_[RL]$/.test(row.body)).map(row => row.body);
assert.equal(ribs.length, 24);
const pairs = ['R', 'L'].flatMap(side => [
  [side + 'A_scapula', side + 'A1H', 'GH'],
  [side + 'A1H', side + 'A2R', 'elbow'],
  [side + 'A1H', side + 'A2U', 'elbow'],
  [side + 'A_clavicle', side + 'A_scapula', 'AC'],
  ['sternum', side + 'A_clavicle', 'SC'],
  ...ribs.flatMap(rib => [[side + 'A_scapula', rib, 'scapula-rib'],
    [side + 'A_clavicle', rib, 'clavicle-rib']]),
]);
const bodies = new Set(pairs.flatMap(([a, b]) => [a, b]));
const key = (id, mirror) => JSON.stringify([id, mirror]);
const specs = new Map(variants.flatMap(({bodyMesh}) => [...bodies].map(body => {
  const {geometry, mirror} = bodyMesh.get(body);
  return [key(geometry, mirror), {geometry, mirror}];
})));
const unpack = bytes => bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength);
const geometryCache = new Map(await Promise.all([...specs].map(async ([name, {geometry: id, mirror}]) => {
  const row = assets.get(id);
  assert(row, 'Expected a registered source geometry for ' + id);
  const bytes = await readFile(join(input, row.positionsFile));
  assert.equal(sha(bytes), row.positionsSha256);
  const positions = new Float32Array(unpack(bytes));
  assert.equal(positions.length, 3 * row.positionCount);
  let index;
  if (row.indexCount) {
    const indices = await readFile(join(input, row.indicesFile));
    assert.equal(sha(indices), row.indicesSha256);
    index = row.indexType === 'u16' ? new Uint16Array(unpack(indices)) : new Uint32Array(unpack(indices));
    assert.equal(index.length, row.indexCount);
  }
  if (mirror) {
    for (let i = 2; i < positions.length; i += 3) positions[i] = -positions[i];
    if (index) {
      for (let i = 0; i < index.length; i += 3) [index[i + 1], index[i + 2]] = [index[i + 2], index[i + 1]];
    } else {
      for (let i = 0; i < positions.length; i += 9) {
        for (let axis = 0; axis < 3; axis++) {
          const a = i + 3 + axis, b = i + 6 + axis;
          [positions[a], positions[b]] = [positions[b], positions[a]];
        }
      }
    }
  }
  const geometry = new BufferGeometry().setAttribute('position', new BufferAttribute(positions, 3));
  if (index) geometry.setIndex(new BufferAttribute(index, 1));
  geometry.computeBoundingBox();
  geometry.boundsTree = new MeshBVH(geometry, {indirect: true, maxLeafSize: 10});
  return [name, geometry];
})));

const matrix = (variant, body, t) => new Matrix4().fromArray(variant.replay.frames[t].matrices[variant.bodyMesh.get(body).index]);
const reflectVector = new Vector3(1,1,-1);
const proxyLocals = Object.fromEntries(['R', 'L'].map(side => {
  const landmarks = proxySource.sides[side].info.landmarks_thorax_mm;
  const fromThorax = field => new Vector3().fromArray(landmarks[field]).multiplyScalar(.001).applyMatrix4(matrix(control, 'sternum', 0));
  const local = (field, body) => fromThorax(field).applyMatrix4(matrix(control, body, 0).invert());
  return [side, {humerus: local('GH0', side + 'A1H'), scapula: local('GH0', side + 'A_scapula'),
    clavicleAC: local('AC', side + 'A_clavicle'), scapulaAC: local('AC', side + 'A_scapula'),
    clavicleSC: local('SC', side + 'A_clavicle'), sternumSC: local('SC', 'sternum')}];
}));
function proxyMm(variant, side, i, socket) {
  function landmark(body, type) {
    const {mirror} = variant.bodyMesh.get(body);
    const point = proxyLocals[mirror ? 'R' : side][type].clone();
    if (mirror) point.multiply(reflectVector);
    return point.applyMatrix4(matrix(variant, body, i));
  }
  const result = socket === 'GH' ?
    landmark(side + 'A1H', 'humerus').distanceTo(landmark(side + 'A_scapula', 'scapula')) :
    socket === 'AC' ?
    landmark(side + 'A_clavicle', 'clavicleAC').distanceTo(landmark(side + 'A_scapula', 'scapulaAC')) :
    landmark(side + 'A_clavicle', 'clavicleSC').distanceTo(landmark('sternum', 'sternumSC'));
  return result * 1000;
}
function bodyPoses(variant, i) {
  return new Map([...bodies].map(body => {
    const info = variant.bodyMesh.get(body);
    const mesh = geometryCache.get(key(info.geometry, info.mirror));
    const pose = matrix(variant, body, i);
    const box = new Box3().copy(mesh.boundingBox).applyMatrix4(pose);
    return [body, {mesh, pose, box}];
  }));
}
function triangleCrossing(first, second, needDistance) {
  const a = first.mesh, b = second.mesh;
  const relative = first.pose.clone().invert().multiply(second.pose);
  let count = 0;
  let boolean = false;
  let booleanReverse = false;
  if (first.box.intersectsBox(second.box)) {
    boolean = a.boundsTree.intersectsGeometry(b, relative);
    booleanReverse = b.boundsTree.intersectsGeometry(a, relative.clone().invert());
    if (boolean || booleanReverse) {
      a.boundsTree.bvhcast(b.boundsTree, relative, {
        intersectsTriangles(firstTriangle, secondTriangle) {
          if (firstTriangle.intersectsTriangle(secondTriangle, null, true)) count++;
          return false;
        },
      });
    }
  }
  const distanceMm = needDistance ? (boolean || booleanReverse ? 0 :
    (a.boundsTree.closestPointToGeometry(b, relative)?.distance ?? Infinity) * 1000) : undefined;
  return {count, hit: boolean || booleanReverse || count !== 0, directionDisagrees: boolean !== booleanReverse, distanceMm};
}
function scan(variant) {
  const records = pairs.map(([a, b, joint]) => ({a, b, joint, hitFrames: [], triangleCounts: {}, phases: {}, mismatches: []}));
  const proxy = Object.fromEntries(['R', 'L'].map(side => [side,
    Object.fromEntries(['GH','AC','SC'].map(joint => [joint, {maxMm: 0, maxFrame: null, phases: {}}]))]));
  for (const i of sampleRows) {
    const at = bodyPoses(variant, i);
    for (const side of ['R', 'L']) {
      for (const joint of ['GH', 'AC', 'SC']) {
        const measure = proxy[side][joint];
        const distance = proxyMm(variant, side, i, joint);
        if (distance > measure.maxMm) {
          measure.maxMm = distance;
          measure.maxFrame = i;
        }
        if (phases.has(i)) measure.phases[phases.get(i)] = distance;
      }
    }
    for (const record of records) {
      const shouldMeasureDistance = mode === 'distance' && record.joint === 'GH';
      const result = triangleCrossing(at.get(record.a), at.get(record.b), shouldMeasureDistance);
      if (result.hit) record.hitFrames.push(i);
      if (result.count) record.triangleCounts[i] = result.count;
      if (result.directionDisagrees) record.mismatches.push(i);
      if (phases.has(i) && (result.hit || shouldMeasureDistance)) record.phases[phases.get(i)] = result;
    }
  }
  return {label: variant.label, sha256: variant.sha256, proxy, records};
}
const results = variants.map(scan);
const comparisons = results.slice(1).map(variant => ({label: variant.label, differences: variant.records.flatMap((pair, i) => {
  const baseline = results[0].records[i];
  const baseHits = new Set(baseline.hitFrames), nextHits = new Set(pair.hitFrames);
  const newFrames = pair.hitFrames.filter(row => !baseHits.has(row));
  const clearedFrames = baseline.hitFrames.filter(row => !nextHits.has(row));
  const increasingFrames = sampleRows.filter(row => (pair.triangleCounts[row] ?? 0) > (baseline.triangleCounts[row] ?? 0));
  if (!newFrames.length && !clearedFrames.length && !increasingFrames.length && !pair.hitFrames.length &&
      !baseline.hitFrames.length) return [];
  return [{pair: [pair.a, pair.b], joint: pair.joint, originalHitCount: baseline.hitFrames.length,
    candidateHitCount: pair.hitFrames.length, newFrames, clearedFrames, increasingFrames,
    maxBefore: Math.max(0, ...Object.values(baseline.triangleCounts)),
    maxAfter: Math.max(0, ...Object.values(pair.triangleCounts)), phasesBefore: baseline.phases, phasesAfter: pair.phases}];
})}));
console.log(JSON.stringify({schema:'mvp08b-independent-contact-audit/1', mode, modeRows: sampleRows.length,
  pairs: pairs.length, phases: Object.fromEntries(phases), sourceCommit: control.replay.sourceCommit,
  sourceGeometry: 'SHA256-verified original local CT/AAH geometry with replay mirrorZ and winding reversal',
  surfaceMetric: 'BVH triangle crossing and unsigned closest surface gap; unsigned zero on crossing',
  jointsProxy: 'Distances between rounded GH/SC/AC landmark proxies from Claude thorax row-0 export transported by replay bone matrices. GH proxy originates at sphere fit, not directly independent articular contact.',
  results, comparisons}, null, 2));
