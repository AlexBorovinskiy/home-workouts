import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import {BufferAttribute, BufferGeometry, Matrix4} from 'three';
import {MeshBVH} from 'three-mesh-bvh';

const pairs = [
  ['tibia', 'talus'], ['fibula', 'talus'], ['talus', 'calcaneus'], ['talus', 'navicular'],
  ['calcaneus', 'cuboid'], ['calcaneus', 'navicular'], ['calcaneus', 'fibula'],
  ['femur', 'tibia'], ['femur', 'pelvis'], ['tibia', 'fibula'],
];

async function openReplay(file, variant) {
  const raw = await readFile(file);
  const text = raw.toString('utf8');
  const prefix = 'window.CT_REPLAY = ';
  assert(text.startsWith(prefix) && text.endsWith(';\n'));
  const input = JSON.parse(text.slice(prefix.length, -2));
  assert.equal(input.schema, 'claude-v5d-ct-replay-v1');
  assert.equal(input.variant ?? 'symmetric', variant);
  return {input, sha256: createHash('sha256').update(raw).digest('hex')};
}

function tree(row, mirrorZ) {
  const bytes = Buffer.from(row.positionsF32LE, 'base64');
  assert.equal(bytes.length, row.positionCount * 12);
  assert.equal(createHash('sha256').update(bytes).digest('hex'), row.positionsSha256);
  const original = new Float32Array(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength));
  const positions = mirrorZ ? new Float32Array(original.length) : original;
  if (mirrorZ) {
    for (let offset = 0; offset < positions.length; offset += 9) {
      for (let corner = 0; corner < 3; corner++) {
        const from = offset + ((3 - corner) % 3) * 3;
        const to = offset + corner * 3;
        positions.set([original[from], original[from + 1], -original[from + 2]], to);
      }
    }
  }
  const geometry = new BufferGeometry();
  geometry.setAttribute('position', new BufferAttribute(positions, 3));
  const bvh = new MeshBVH(geometry, {indirect: true, maxLeafSize: 10});
  geometry.boundsTree = bvh;
  return {geometry, bvh};
}

function inspect(input, last) {
  const shapes = new Map([...new Set(pairs.flat())].map(name => {
    const index = input.meshes.findIndex(mesh => mesh.id === `${name}-l`);
    assert(index >= 0, `Missing mesh ${name}-l`);
    const {geometry, mirrorZ} = input.meshes[index];
    return [name, {index, ...tree(input.geometry.find(row => row.id === geometry), mirrorZ)}];
  }));
  try {
    return pairs.map(([first, second]) => {
      const a = shapes.get(first), b = shapes.get(second);
      const hitFrames = [], endpoints = [];
      for (let index = 0; index <= last; index++) {
        const {matrices} = input.frames[index];
        const wa = new Matrix4().fromArray(matrices[a.index]);
        const wb = new Matrix4().fromArray(matrices[b.index]);
        const relative = wa.clone().invert().multiply(wb);
        const forward = a.bvh.intersectsGeometry(b.geometry, relative);
        const reverse = b.bvh.intersectsGeometry(a.geometry, wb.clone().invert().multiply(wa));
        assert.equal(forward, reverse, `${first}–${second} disagreement at ${index}`);
        if (forward) hitFrames.push(index);
        if (index === 0 || index === last) {
          let trianglePairs = 0;
          if (forward) a.bvh.bvhcast(b.bvh, relative, {intersectsTriangles(left, right) {
            if (left.intersectsTriangle(right, null, true)) trianglePairs++;
            return false;
          }});
          assert.equal(trianglePairs > 0, forward);
          endpoints.push({index, trianglePairs});
        }
      }
      return {pair: `${first}–${second}`, hitFrames, endpoints};
    });
  } finally {
    for (const {geometry} of shapes.values()) geometry.dispose();
  }
}

const [controlFile, nativeFile] = process.argv.slice(2);
assert(controlFile && nativeFile, 'Pass the symmetric and native-left replay-data.js files');
const control = await openReplay(controlFile, 'symmetric');
const native = await openReplay(nativeFile, 'native-left');
assert.equal(control.input.sourceCommit, native.input.sourceCommit);
assert.deepEqual(control.input.frames.map(frame => frame.t), native.input.frames.map(frame => frame.t));
const bottom = native.input.frames.findIndex(frame => frame.phase === 'return') - 1;
assert.equal(bottom, 43);
const controlPairs = inspect(control.input, bottom);
const nativePairs = inspect(native.input, bottom);
assert(controlPairs.every(pair => pair.hitFrames.length === 0), 'Symmetric replay control changed');
console.log(JSON.stringify({schema: 'claude-v5d-native-left-surfaces-v1',
  sourceCommit: native.input.sourceCommit, sampleCount: bottom + 1, pairCount: pairs.length,
  control: {dataSha256: control.sha256, pairs: controlPairs},
  nativeLeft: {dataSha256: native.sha256, pairs: nativePairs}}, null, 2));
