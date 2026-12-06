import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {copyFile, mkdir, readdir, readFile, writeFile} from 'node:fs/promises';
import {createRequire} from 'node:module';
import {join, resolve} from 'node:path';
import {gzipSync} from 'node:zlib';

const require = createRequire(import.meta.url);
const [input, output, modules] = process.argv.slice(2);
assert(input && output && resolve(input) !== resolve(output),
  'Usage: node qa/build-squat-mvp-phone-geometry.mjs INPUT OUTPUT [DIRECTORY_CONTAINING_MESHOPTIMIZER]');
const meshoptPath = modules ? require.resolve('meshoptimizer', {paths: [resolve(modules)]}) : require.resolve('meshoptimizer');
const {version} = require(join(meshoptPath, '..', 'package.json'));
assert.equal(version, '0.25.0', 'Use meshoptimizer@0.25.0 for a reproducible build');
assert.equal(new Uint8Array(new Uint16Array([1]).buffer)[0], 1, 'CT buffers use little-endian floats');
const {MeshoptSimplifier} = require(meshoptPath);
await MeshoptSimplifier.ready;

const motionPrefix = 'window.CT_REPLAY = ';
const geometryPrefix = 'window.CT_REPLAY.geometry.push(';
const sha256 = bytes => createHash('sha256').update(bytes).digest('hex');
const motionBytes = await readFile(join(input, 'replay-data.js'));
const motionHash = sha256(motionBytes);
const inputReport = JSON.parse(await readFile(join(input, 'source.json'), 'utf8'));
assert.equal(motionHash, inputReport.dataSha256, 'The input motion differs from the published build');
const motion = motionBytes.toString('utf8');
assert(motion.startsWith(motionPrefix) && motion.endsWith(';\n'));
const source = JSON.parse(motion.slice(motionPrefix.length, -2));
assert.equal(source.sourceCommit, 'cc7d6f65a1d58d902d168050c1b3f79180124bbf');
assert.equal(source.frames.length, 337);
assert.equal(source.meshes.length, 160);
assert.equal(source.geometry.length, 0);

const budgets = {
  lower: 1800, foot: 300, femur: 2300, patella: 600, arm: 1500,
  hand: 350, spine: 1000, pelvis: 2400, shoulder: 1500, skull: 6200, thorax: 850,
};
const geometryUses = new Map();
for (const mesh of source.meshes) {
  const uses = geometryUses.get(mesh.geometry) ?? [];
  uses.push(mesh);
  geometryUses.set(mesh.geometry, uses);
}

function fromBase64(encoded, ArrayType) {
  const bytes = Buffer.from(encoded, 'base64');
  if (bytes.byteOffset % ArrayType.BYTES_PER_ELEMENT === 0) {
    return new ArrayType(bytes.buffer, bytes.byteOffset, bytes.byteLength / ArrayType.BYTES_PER_ELEMENT);
  }
  return new ArrayType(Uint8Array.from(bytes).buffer);
}

function bytesOf(values) {
  return Buffer.from(values.buffer, values.byteOffset, values.byteLength);
}

function weldPositions(positions, indices) {
  // Exact position weld turns the STL triangle soup into a connected index buffer.
  const count = positions.length / 3;
  const remap = new Uint32Array(count);
  const welded = new Float32Array(positions.length);
  const unique = new Map();
  let newCount = 0;
  for (let i = 0; i < count; i++) {
    const offset = i * 3;
    const x = positions[offset], y = positions[offset + 1], z = positions[offset + 2];
    const key = `${x},${y},${z}`;
    let target = unique.get(key);
    if (target === undefined) {
      target = newCount++;
      unique.set(key, target);
      welded.set(positions.subarray(offset, offset + 3), target * 3);
    }
    remap[i] = target;
  }
  const result = new Uint32Array(indices.length);
  let indexCount = 0;
  for (let i = 0; i < indices.length; i += 3) {
    const a = remap[indices[i]], b = remap[indices[i + 1]], c = remap[indices[i + 2]];
    if (a === b || b === c || a === c) continue;
    result[indexCount++] = a;
    result[indexCount++] = b;
    result[indexCount++] = c;
  }
  return [welded.subarray(0, newCount * 3), result.subarray(0, indexCount)];
}

function simplify(row, uses) {
  const positions = fromBase64(row.positionsF32LE, Float32Array);
  assert.equal(positions.length, row.positionCount * 3, row.id);
  assert.equal(sha256(bytesOf(positions)), row.positionsSha256, `Changed input positions: ${row.id}`);
  const indices = row.indicesLE ? Uint32Array.from(fromBase64(row.indicesLE,
    row.indexBits === 16 ? Uint16Array : Uint32Array)) : Uint32Array.from({length: row.positionCount}, (_, i) => i);
  assert.equal(indices.length % 3, 0, row.id);
  const [welded, weldedIndices] = weldPositions(positions, indices);
  const {group} = uses[0];
  const target = row.id === 'talus' || row.id === 'calcaneus' ? 1000 : budgets[group];
  assert(target, `Missing triangle budget for ${group}`);

  let result = weldedIndices, error = 0;
  if (weldedIndices.length > target * 3) {
    [result, error] = MeshoptSimplifier.simplify(weldedIndices, welded, 3, target * 3, 0.0025, ['ErrorAbsolute']);
  }
  assert(result.length >= 3 && result.length % 3 === 0, `Empty simplification for ${row.id}`);
  const triangles = result.length / 3;
  let indicesLE, indexBits, indexCount, finalPositions;
  if (uses.some(mesh => mesh.mirrorZ)) {
    // The existing viewer mirrors triangle soup and reverses its vertex order.
    finalPositions = new Float32Array(result.length * 3);
    for (let i = 0; i < result.length; i++) {
      finalPositions.set(welded.subarray(result[i] * 3, result[i] * 3 + 3), i * 3);
    }
  } else {
    const [remap, count] = MeshoptSimplifier.compactMesh(result);
    finalPositions = new Float32Array(count * 3);
    for (let i = 0; i < remap.length; i++) {
      if (remap[i] < count) finalPositions.set(welded.subarray(i * 3, i * 3 + 3), remap[i] * 3);
    }
    const compact = count <= 65536 ? Uint16Array.from(result) : result;
    indexBits = compact.BYTES_PER_ELEMENT * 8;
    indexCount = compact.length;
    indicesLE = bytesOf(compact).toString('base64');
  }
  const bytes = bytesOf(finalPositions);
  return {row: {id: row.id, positionCount: finalPositions.length / 3,
    positionsF32LE: bytes.toString('base64'), positionsSha256: sha256(bytes), indicesLE, indexBits, indexCount},
  report: {id: row.id, group, uses: uses.length, beforeTriangles: indices.length / 3,
    afterTriangles: triangles, simplifierEstimatedErrorMm: error * 1000}};
}

await mkdir(output, {recursive: true});
const geometryFiles = (await readdir(input)).filter(file => /^ct-geometry-\d+\.js$/.test(file)).sort();
assert(geometryFiles.length > 0);
const rows = [];
const reports = [];
const seen = new Set();
for (const file of geometryFiles) {
  const text = await readFile(join(input, file), 'utf8');
  assert(text.startsWith(geometryPrefix) && text.endsWith(');\n'), file);
  for (const row of JSON.parse(`[${text.slice(geometryPrefix.length, -3)}]`)) {
    const uses = geometryUses.get(row.id);
    assert(uses?.length && !seen.has(row.id), row.id);
    seen.add(row.id);
    const reduced = simplify(row, uses);
    rows.push(reduced.row);
    reports.push(reduced.report);
  }
}
assert.equal(seen.size, geometryUses.size);

const mobileGeometry = `${geometryPrefix}${rows.map(row => JSON.stringify(row)).join(',')});\n`;
const mobileGeometryFile = 'ct-geometry-phone.js';
const originalHtml = await readFile(join(input, 'index.html'), 'utf8');
const tags = originalHtml.match(/<script defer src="ct-geometry-\d+\.js"><\/script>/g) ?? [];
assert.equal(tags.length, geometryFiles.length);
const html = originalHtml.replace(/(?:<script defer src="ct-geometry-\d+\.js"><\/script>\s*)+/,
  `<script defer src="${mobileGeometryFile}"></script>\n`);
await Promise.all([
  writeFile(join(output, 'index.html'), html),
  writeFile(join(output, mobileGeometryFile), mobileGeometry),
  copyFile(join(input, 'replay-data.js'), join(output, 'replay-data.js')),
  copyFile(join(input, 'viewer.js'), join(output, 'viewer.js')),
  copyFile(join(input, 'three-offline.js'), join(output, 'three-offline.js')),
  copyFile(join(input, 'THREE-MIT-LICENSE.txt'), join(output, 'THREE-MIT-LICENSE.txt')),
]);

const rendered = (key) => reports.reduce((sum, row) => sum + row[key] * row.uses, 0);
const report = {sourceCommit: source.sourceCommit, fullBuildCommit: inputReport.sourceCommit,
  motionSha256: motionHash, geometrySha256: sha256(mobileGeometry),
  frames: source.frames.length, meshCount: source.meshes.length, geometryCount: rows.length, meshoptimizer: version,
  renderedTrianglesBefore: rendered('beforeTriangles'), renderedTrianglesAfter: rendered('afterTriangles'),
  rawMotionBytes: motionBytes.length, rawGeometryBytes: Buffer.byteLength(mobileGeometry),
  gzipMotionBytes: gzipSync(motionBytes).length, gzipGeometryBytes: gzipSync(mobileGeometry).length,
  maxSimplifierEstimatedErrorMm: Math.max(...reports.map(row => row.simplifierEstimatedErrorMm)),
  scope: 'Simplified visualization geometry. Full CT diagnostic geometry stays in the source build.', meshes: reports};
await writeFile(join(output, 'phone-build-report.json'), JSON.stringify(report, null, 2) + '\n');
const {meshes, ...summary} = report;
console.log(JSON.stringify(summary, null, 2));
