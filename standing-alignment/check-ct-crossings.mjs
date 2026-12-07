import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile, readdir} from 'node:fs/promises';
import {join} from 'node:path';
import * as THREE from 'three';
import {MeshBVH} from 'three-mesh-bvh';

const [input, originalFolder, candidateFolder] = process.argv.slice(2);
assert(input && originalFolder, 'Pass the exact asset directory and original full replay; candidate is optional.');
const hash = data => createHash('sha256').update(data).digest('hex');
const assetsBytes = await readFile(join(input, 'upper-assets.json'));
const assets = JSON.parse(assetsBytes);
const matrix = m => new THREE.Matrix4().fromArray(m);
const order = [
  ['thoracic1', 'cerv7'], ['thoracic2', 'thoracic1'], ['lumbar1', 'thoracic12'], ['thoracic12', 'thoracic11'],
  ['lumbar5', 'lumbar4'], ['lumbar4', 'lumbar3'], ['lumbar3', 'lumbar2'], ['lumbar2', 'lumbar1'],
  ['cerv7', 'cerv6'], ['cerv6', 'cerv5'],
  ['cerv5', 'cerv4'], ['cerv4', 'cerv3'], ['cerv3', 'cerv2'], ['cerv2', 'cerv1'], ['cerv1', 'skull'],
];
const vertebralPairs = new Set(order.map(pair => pair.join('/')));
for (const [upper, lower, external] of (process.env.CT_MVP12_PRIMARY_ONLY ? [] : [[1, 2, 'cerv7'], [12, 11, 'lumbar1']])) {
  const a = 'thoracic' + upper;
  const b = 'thoracic' + lower;
  for (const side of ['L', 'R']) {
    const aroundA = 'rib' + upper + '_' + side;
    const aroundB = 'rib' + lower + '_' + side;
    order.push([a, aroundA], [b, aroundB], [a, aroundB], [b, aroundA], [aroundA, aroundB], [external, aroundA]);
  }
}
if (process.env.CT_MVP12_EXTRA_PAIRS) {
  order.push(...JSON.parse(await readFile(process.env.CT_MVP12_EXTRA_PAIRS)));
}
const bodies = new Set(order.flat());
const rows = new Map(assets.meshes.filter(row => bodies.has(row.body)).map(row => [row.body, row]));
assert.equal(rows.size, bodies.size);
const exactBuffers = bytes => bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset+bytes.byteLength);
const shapes = new Map(await Promise.all([...rows].map(async ([body, row]) => {
  const bytes = await readFile(join(input, row.positionsFile));
  assert.equal(bytes.length, row.positionCount * 12);
  assert.equal(hash(bytes), row.positionsSha256, 'Position hash ' + body);
  const positions = new Float32Array(exactBuffers(bytes));
  assert(positions.every(Number.isFinite));
  const geometry = new THREE.BufferGeometry().setAttribute('position', new THREE.BufferAttribute(positions, 3));
  if (row.indexCount) {
    const indices = await readFile(join(input, row.indicesFile));
    assert.equal(hash(indices), row.indicesSha256, 'Index hash ' + body);
    geometry.setIndex(new THREE.BufferAttribute(row.indexType === 'u16' ?
      new Uint16Array(exactBuffers(indices)) : new Uint32Array(exactBuffers(indices)), 1));
  }
  const bvh = new MeshBVH(geometry, {indirect:true,maxLeafSize:10});
  geometry.boundsTree = bvh;
  return [body,{geometry,bvh,triangles:(row.indexCount || row.positionCount)/3}];
})));

async function loadReplay(folder) {
  const raw = await readFile(join(folder, 'replay-data.js'));
  const prefix = 'window.CT_REPLAY = ';
  const script = raw.toString('utf8');
  assert(script.startsWith(prefix) && script.endsWith(';\n'));
  const replay = JSON.parse(script.slice(prefix.length,-2));
  assert.equal(replay.frames.length,337);
  const byId = new Map(replay.meshes.map((row, i) => [row.id, {row,i}]));
  const slots = new Map([...rows].map(([body, {id}]) => {
    const {row, i} = byId.get(id);
    assert.equal(row.geometry,id);
    assert(!row.mirrorZ);
    return [body,i];
  }));
  assert.equal(slots.size, bodies.size);
  const remaining = new Map([...rows.values()].map(row => [row.id,row]));
  const shards = (await readdir(folder)).filter(name => /^ct-geometry-\d\d\.js$/.test(name)).sort();
  for (const shard of shards) {
    const payload = (await readFile(join(folder, shard), 'utf8')).trimEnd();
    const prefix = 'window.CT_REPLAY.geometry.push(';
    assert(payload.startsWith(prefix) && payload.endsWith(');'), 'Invalid CT shard format');
    const entries = JSON.parse('[' + payload.slice(prefix.length,-2) + ']');
    for (const geo of entries) {
      const row = remaining.get(geo.id);
      if (!row) continue;
      assert.equal(geo.positionCount,row.positionCount);
      assert.equal(hash(Buffer.from(geo.positionsF32LE,'base64')),row.positionsSha256,'Embedded original buffer ' + geo.id);
      if (row.indexCount) {
        const embedded = geo.indicesLE ?? geo.indicesU16LE ?? geo.indicesU32LE;
        assert(embedded);
        assert.equal(hash(Buffer.from(embedded,'base64')),row.indicesSha256,'Embedded original index buffer ' + geo.id);
      }
      remaining.delete(geo.id);
    }
  }
  assert.equal(remaining.size,0,'Missing checked full-poly viewer asset');
  const times = replay.frames.map(frame => frame.t);
  assert(times.every((t,i) => Number.isFinite(t) && (!i || t > times[i-1])));
  const checked = replay.frames.map(frame => Object.fromEntries([...slots].map(([body, i]) => {
    const m = frame.matrices[i];
    assert(m.length === 16 && m.every(Number.isFinite));
    const world = matrix(m);
    assert(world.determinant() > .99 && world.determinant() < 1.01, 'Proper rigid CT world transform');
    return [body,world];
  })));
  const metadata = JSON.parse(await readFile(join(folder, 'mvp-report.json')));
  const bottomIndex = metadata.bent.bottomIndex;
  assert(bottomIndex > 0 && bottomIndex < times.length - 1);
  return {folder, digest:hash(raw), source:replay.sourceCommit, revision:replay.modelRevision, times, checked, bottomIndex,
    duration:times.at(-1), inventory:replay.meshes, floorY:replay.floorY};
}

const controlA = new THREE.BoxGeometry(1,1,1);
const controlB = new THREE.BoxGeometry(1,1,1);
const controlTree = new MeshBVH(controlA, {indirect:true,maxLeafSize:10});
assert(!controlTree.intersectsGeometry(controlB, new THREE.Matrix4().makeTranslation(3,0,0)));
assert(controlTree.intersectsGeometry(controlB, new THREE.Matrix4().makeTranslation(.65,.2,.1)));
controlA.dispose();
controlB.dispose();

function auditRelative([a,b], rel) {
  const first = shapes.get(a), second = shapes.get(b);
  const forward = first.bvh.intersectsGeometry(second.geometry, rel);
  const reverse = second.bvh.intersectsGeometry(first.geometry, rel.clone().invert());
  const line = new THREE.Line3(), box = new THREE.Box3();
  const ids = new Set();
  let noSegments = 0;
  if (forward || reverse) {
    first.bvh.bvhcast(second.bvh, rel, {intersectsTriangles(left,right,i,j) {
      line.start.set(NaN, NaN, NaN); line.end.set(NaN, NaN, NaN);
      if (!left.intersectsTriangle(right,line,true)) return false;
      ids.add(first.bvh.resolveTriangleIndex(i) * second.triangles + second.bvh.resolveTriangleIndex(j));
      if ([...line.start.toArray(),...line.end.toArray()].every(Number.isFinite) &&
          line.start.distanceToSquared(line.end)>1e-18) {
        box.expandByPoint(line.start).expandByPoint(line.end);
      } else noSegments++;
      return false;
    }});
  }
  return {forward, reverse, ids, noSegments, box};
}

function reportTrack(replay, pairs) {
  const audits = [];
  for (const pair of pairs) {
    const [a,b] = pair;
    const poses = replay.checked.map(frame => frame[a].clone().invert().multiply(frame[b]));
    const hits = poses.map(rel => auditRelative(pair,rel));
    const edges = new Set([0,replay.bottomIndex,replay.times.length-1]);
    const samples = hits.map(({forward, reverse, ids, noSegments, box},i) => ({
      index: i, t: replay.times[i],
      hit:forward || reverse, forwardReverseDisagreement:forward !== reverse,
      trianglePairs:ids.size, coplanarOrDegenerate:noSegments,
      ...edges.has(i) && !box.isEmpty() && {segmentsInFirstBoneLocalMm:{
        min:box.min.toArray().map(value=>value*1000),max:box.max.toArray().map(value=>value*1000)}},
    }));
    const byHit = samples.filter(row=>row.hit);
    const max = samples.reduce((best,row)=>row.trianglePairs>best.trianglePairs?row:best);
    audits.push({pair, poses, hits, samples, first:byHit[0],
      hitFrames:byHit.length, standing:samples[0], bottom:samples[replay.bottomIndex], return:samples.at(-1), max,
      directionDisagreements:samples.filter(row=>row.forwardReverseDisagreement).length,
      classificationDisagreements:samples.filter(row=>row.hit !== Boolean(row.trianglePairs)).length,
    });
  }
  return audits;
}
function rowDifference(before, after) {
  const [a,b] = before.pair;
  const maxRelativeMatrixDifference = Math.max(...before.poses.map((prev,i) =>
    Math.max(...prev.elements.map((n,j)=>Math.abs(n-after.poses[i].elements[j])))));
  const changes = before.hits.map(({ids},i) => {
    const older=before.samples[i], newer=after.samples[i], afterIds=after.hits[i].ids;
    return {
      index:i, t:older.t, newCrossing:!older.hit && newer.hit, clearedCrossing:older.hit && !newer.hit,
      additionalTrianglePairs:[...afterIds].filter(id=>!ids.has(id)).length,
      clearedTrianglePairs:[...ids].filter(id=>!afterIds.has(id)).length,
      trianglePairCountDelta:newer.trianglePairs-older.trianglePairs,
    };
  });
  const newFrames = changes.filter(row=>row.newCrossing), clearedFrames = changes.filter(row=>row.clearedCrossing);
  return {pair:[a,b], relativeMotionChanged:maxRelativeMatrixDifference>1e-10, maxRelativeMatrixDifference,
    newPairCrossingFrames:newFrames.length, firstNewPairCrossing:newFrames[0], clearedPairCrossingFrames:clearedFrames.length,
    growingFrames:changes.filter(row=>row.trianglePairCountDelta>0).length,
    reducedFrames:changes.filter(row=>row.trianglePairCountDelta<0).length,
    triangleMembershipIncreasedFrames:changes.filter(row=>row.additionalTrianglePairs>0).length,
    triangleMembershipReducedFrames:changes.filter(row=>row.clearedTrianglePairs>0).length,
    standing:changes[before.standing.index], bottom:changes[before.bottom.index], return:changes[before.return.index],
    maxTrianglePairCountIncrease:Math.max(...changes.map(row=>row.trianglePairCountDelta)),
    maxTrianglePairCountReduction:Math.min(...changes.map(row=>row.trianglePairCountDelta)),
    changes};
}
const original = await loadReplay(originalFolder);
const before = reportTrack(original, order);
let candidate, after, comparison;
if (candidateFolder) {
  candidate = await loadReplay(candidateFolder);
  assert.deepEqual(candidate.inventory, original.inventory);
  assert.equal(candidate.floorY, original.floorY);
  assert.equal(candidate.source, original.source);
  assert.equal(candidate.bottomIndex, original.bottomIndex);
  assert.deepEqual(candidate.times, original.times);
  after = reportTrack(candidate, order);
  comparison = before.map((row,i)=>rowDifference(row,after[i]));
}
const withoutInternal = audits => audits.map(({poses,hits,...rest})=>rest);
function provenance({folder,digest,source,revision,bottomIndex,times,duration}) {
  return {folder,replaySha256:digest,source,revision,bottomIndex,frames:times.length,duration};
}
console.log(JSON.stringify({
  schema:'ct-mvp12-independent-axial-triangle-comparison-v1',
  scope:'Full-resolution registered CT triangle crossings at recorded frames only. Both BVH cast orders used. Coplanar or point contact and source intersections are retained. Counts are intersecting triangle pairs, not contact pressure or penetration depth.',
  assetsManifestSha256:hash(assetsBytes), nativeMeshes:Object.fromEntries([...rows].map(([id,row])=>[id,{
    positionsSha256:row.positionsSha256, triangles:shapes.get(id).triangles, source:row.id,
  }])),
  baseline:provenance(original), ...candidate && {candidate:provenance(candidate)},
  primaryPairs:order.filter(pair=>vertebralPairs.has(pair.join('/'))),
  ribPairs:order.filter(pair=>!vertebralPairs.has(pair.join('/'))),
  checkedPairsPerFrame:order.length,
  checkedFramesPerVariant:original.times.length,
  results:{baseline:withoutInternal(before), ...after && {candidate:withoutInternal(after)}},
  ...comparison && {comparison},
}, null, 2));
