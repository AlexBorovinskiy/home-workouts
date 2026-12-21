// Synthetic controls by default. Optional controls mutate only local CPU objects from public c05.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {openArchive} from './archive.mjs';
import {QA160, importReplay, snapshotScene} from './importer.mjs';
import {checkPlayback, loadInput, publicBytes} from './check.mjs';

const options = process.argv.slice(2);
assert.ok(options.length === 0 || (options.length === 1 && options[0] === '--public-c05'));
const sha = a => createHash('sha256').update(a).digest('hex');
const encoded = a => Buffer.from(a.buffer, a.byteOffset, a.byteLength).toString('base64');
const rejected = [];
async function refuse(action, code, label = code) {
  await assert.rejects(action, e => e.message === code, label);
  rejected.push(label);
}

function exchange(a,b,key) {
  [a[key], b[key]] = [b[key], a[key]];
}

async function exchangeFault(data, a, b, code, label) {
  const [left, right] = [data.objects[a], data.objects[b]];
  exchange(left, right, 'geometry');
  try {
    await refuse(data.capture, code, label);
  } finally {
    exchange(left, right, 'geometry');
  }
}

async function byteFault(data, array, code, label) {
  const bytes = new Uint8Array(array.buffer, array.byteOffset, array.byteLength);
  bytes[0] ^= 1;
  try {
    await refuse(data.capture, code, label);
  } finally {
    bytes[0] ^= 1;
  }
}

// The expected triangles here are hand specified, independent of the mirror implementation.
// Test both index widths, nonindexed winding and a nonzero view offset on the real THREE attributes.
async function tiny() {
  const input = await loadInput('demo');
  const src = new Float32Array([1,2,3, 4,5,-6, 7,8,9]);
  const geom = {positionCount: 3, positionsF32LE: encoded(src), positionsSha256: sha(src)};
  const indices = [new Uint16Array([0,1,2]), new Uint32Array([0,1,2])];
  input.geometry = [{id: 'plain', ...geom}, ...indices.map((array, i) => ({
    id: 'indexed' + i, ...geom, indexBits: array.BYTES_PER_ELEMENT * 8, indexCount: 3, indicesLE: encoded(array)
  }))];
  input.meshes = input.geometry.flatMap(({id}) => [false,true].map(mirrorZ => ({
    id: 'тест·' + id + (mirrorZ ? '-l' : '-r'), geometry: id, mirrorZ, group: 'shell'
  })));
  for (const f of input.frames) f.matrices = f.matrices.slice(0, input.meshes.length);
  const data = await importReplay(T, input);
  const rows = data.initial.records;
  assert.equal(rows.length, 6);
  assert.equal(rows[0].positionHash, sha(src));
  assert.equal(rows[1].positionHash, sha(new Float32Array([1,2,-3, 7,8,-9, 4,5,6])));
  assert.equal(rows[1].indexHash, null);
  assert.equal(rows[1].nameHash, sha(input.meshes[1].id));
  for (const [i, type] of [Uint16Array, Uint32Array].entries()) {
    assert.equal(rows[2+2*i].indexHash, sha(indices[i]));
    assert.equal(rows[3+2*i].indexHash, sha(new type([0,2,1])));
    assert.equal(rows[3+2*i].positionHash, sha(new Float32Array([1,2,-3, 4,5,6, 7,8,-9])));
  }
  const g = data.objects[3].geometry;
  function padded(a) {
    const array = new a.constructor(a.length + 5).fill(37);
    array.set(a, 2);
    return array.subarray(2, 2 + a.length);
  }
  g.setIndex(new T.BufferAttribute(padded(g.index.array), 1));
  g.setAttribute('position', new T.BufferAttribute(padded(g.attributes.position.array), 3));
  assert.deepEqual((await data.capture()).records, rows);
  await byteFault(data, g.index.array, 'changed-objects', 'index-view-byte');
  await byteFault(data, g.attributes.position.array, 'changed-objects', 'position-view-byte');
  await exchangeFault(data, 0, 1, 'changed-objects', 'mirror-side');
  data.dispose();
  return input;
}

const small = await tiny();
async function badInput(change, code) {
  const input = structuredClone(small);
  change(input);
  await refuse(() => importReplay(T, input), code);
}
await badInput(x => { x.kind = 'seek2'; }, 'source-origin');
await badInput(x => { x.frames[1].t += .001; }, 'import-clock');
await badInput(x => { x.frames[16].holdUntil = 3; }, 'hold');
await badInput(x => { x.meshes[1].id = x.meshes[0].id; }, 'duplicate-id');
await badInput(x => { x.meshes[0].geometry = 'absent'; }, 'missing-geometry');
await badInput(x => { x.meshes[0].mirrorZ = 'false'; }, 'mesh-mapping');
await badInput(x => { x.geometry[0].positionsSha256 = '0'.repeat(64); }, 'source-positions');
await badInput(x => { x.geometry[1].indexBits = 8; }, 'index-format');
await badInput(x => { x.geometry[2].indicesLE = encoded(new Uint32Array([0,1,3])); }, 'index-range');
await badInput(x => { x.geometry[0].positionCount = 4; }, 'byte-length');
await badInput(x => { x.frames[0].matrices[0][3] = 1; }, 'frame-matrix');
await refuse(() => openArchive(new Uint8Array(3)), 'archive-size');

const demo = await importReplay(T, await loadInput('demo'));
assert.equal(checkPlayback(demo).sourceKeyCopies, 33 * 88);
assert.ok(demo.objects.every(m => m instanceof T.Mesh && !m.matrixAutoUpdate && m.parent === demo.scene));
const grid = new T.GridHelper();
demo.scene.add(grid);
assert.equal((await snapshotScene(demo.scene)).count, 88);
grid.dispose();
await exchangeFault(demo, 19, 0, 'changed-objects', 'demo-slot19');
demo.frames[1].t += .001;
await refuse(demo.capture, 'changed-clock');
demo.dispose();
console.log('Synthetic controls OK ' + rejected.length + ' rejected · ' + rejected.join(', '));

if (options.length) {
  const raw = publicBytes();
  await refuse(() => openArchive(raw, 'seek2'), 'wrong-source');
  raw[0] ^= 1;
  await refuse(() => openArchive(raw, 'c05'), 'archive-identity');
  const input = await loadInput('c05');
  const data = await importReplay(T, input);
  const {objects, scene, initial} = data;
  assert.equal(initial.sha256, QA160);
  assert.equal(initial.vertices, 12985094);
  assert.equal(initial.triangles, 4523166);
  assert.equal(initial.positionBytes, 155821128);
  assert.equal(initial.indexed, 60);
  assert.equal(initial.reflected, 53);
  assert.equal(checkPlayback(data).sourceKeyCopies, 337 * 160);
  const start = rejected.length;
  await exchangeFault(data, 127, 128, 'position-slot-127', 'pelvis-side-127-128');
  await exchangeFault(data, 19, 0, 'position-slot-19', 'femur-substitution-19');
  const indexed = objects.find(m => m.geometry.index !== null && m.geometry.userData.localReflectionZ);
  const ix = indexed.geometry.index.array;
  [ix[1], ix[2]] = [ix[2], ix[1]];
  await refuse(data.capture, 'object-digest', 'mirrored-index-winding');
  [ix[1], ix[2]] = [ix[2], ix[1]];
  const pelvis = objects[128].geometry.attributes.position.array;
  for (let k = 2; k < pelvis.length; k += 3) pelvis[k] = -pelvis[k];
  await refuse(data.capture, 'position-slot-128', 'right-pelvis-mirror');
  for (let k = 2; k < pelvis.length; k += 3) pelvis[k] = -pelvis[k];
  await byteFault(data, pelvis, 'position-slot-128', 'stale-position-byte');
  const name = objects[128].name;
  objects[128].name += '-changed';
  await refuse(data.capture, 'object-digest', 'id-suffix');
  objects[128].name = name;
  [scene.children[0], scene.children[1]] = [scene.children[1], scene.children[0]];
  await refuse(data.capture, 'scene-order', 'scene-order');
  [scene.children[0], scene.children[1]] = [scene.children[1], scene.children[0]];
  const original = scene.children[19];
  scene.children[19] = original.clone();
  await refuse(data.capture, 'scene-order', 'detached-replacement');
  scene.children[19] = original;
  assert.equal((await data.capture()).sha256, QA160);
  data.dispose();
  console.log('c05 source guards OK · wrong source and changed ZIP refused');
  console.log('c05 live controls OK ' + (rejected.length - start) + ' rejected · ' +
    rejected.slice(start).join(', ') + ' · restored ' + QA160);
}
