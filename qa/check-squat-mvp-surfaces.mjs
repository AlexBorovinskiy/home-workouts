import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {join} from 'node:path';
import * as THREE from 'three';
import {MeshBVH} from 'three-mesh-bvh';
import {auditCtBilateralAxialSurfaces} from './ct-bilateral-axial-surface.mjs';

const [input, output, mode] = process.argv.slice(2);
assert(input && output, 'Pass the upper asset directory and completed replay directory');
const get = (folder, file) => readFile(join(folder, file)).then(JSON.parse);
const [assets, rigid, flexed] = await Promise.all([get(input, 'upper-assets.json'),
  get(output, 'spine-rigid.json'), get(output, 'spine-flexed.json')]);
const bones = ['sacrum', 'lumbar5', 'lumbar4', 'lumbar3', 'lumbar2', 'lumbar1', 'thoracic12'];
const cervical = ['thoracic1', 'cerv7', 'cerv6', 'cerv5', 'cerv4', 'cerv3', 'cerv2', 'cerv1'];
const pairs = [
  ...cervical.slice(1).map((child, i) => [['CTNeck', cervical[i]], ['CTNeck', child]]),
  [['CTNeck', 'cerv1'], ['CTSkull', 'skull']],
  ...['R', 'L'].flatMap(side => [
    [['CTThorax', 'sternum'], ['CTShoulder', `${side}A_clavicle`]],
    [['CTShoulder', `${side}A_clavicle`], ['CTShoulder', `${side}A_scapula`]],
    [['CTShoulder', `${side}A_scapula`], ['AAH', `${side}A1H`]],
  ]),
];
const required = new Set(pairs.flat().map(([group, body]) => group + '/' + body));
const sources = assets.meshes.filter(row => row.group === 'CTPelvis' ||
  row.group === 'CTNeck' && bones.includes(row.body) || required.has(row.group + '/' + row.body));
const meshes = await Promise.all(sources.map(async row => {
  const buffer = await readFile(join(input, row.positionsFile));
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(buffer.buffer.slice(buffer.byteOffset,
    buffer.byteOffset + buffer.byteLength)), 3));
  if (row.indexCount) {
    const bytes = await readFile(join(input, row.indicesFile));
    const Indices = row.indexType === 'u16' ? Uint16Array : Uint32Array;
    g.setIndex(new THREE.BufferAttribute(new Indices(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength)), 1));
  }
  const mesh = new THREE.Mesh(g);
  mesh.userData = {group: row.group, module: row.module, body: row.body, side: row.side, file: row.sourceFile};
  return mesh;
}));

function tree(mesh) {
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', mesh.geometry.getAttribute('position'));
  if (mesh.geometry.index) geometry.setIndex(mesh.geometry.index);
  geometry.boundsTree = new MeshBVH(geometry, {indirect: true, maxLeafSize: 10});
  return geometry;
}
function overlap(a, b, parent, child) {
  return a.boundsTree.intersectsGeometry(b, parent.clone().invert().multiply(child));
}
function intersectionSegments(a, b, relative, world) {
  const line = new THREE.Line3(), segments = [];
  let hits = 0, coplanar = 0;
  a.boundsTree.bvhcast(b.boundsTree, relative, {intersectsTriangles(first, second) {
    line.start.set(NaN, NaN, NaN); line.end.set(NaN, NaN, NaN);
    if (!first.intersectsTriangle(second, line, true)) return false;
    hits++;
    if ([...line.start.toArray(), ...line.end.toArray()].every(Number.isFinite) && line.start.distanceToSquared(line.end) > 1e-18) {
      segments.push(line.start.clone().applyMatrix4(world), line.end.clone().applyMatrix4(world));
    } else coplanar++;
    return false;
  }});
  return {hits, coplanar, segments, truncated: false};
}
const axial = mode === '--appendages-only' ? null : await auditCtBilateralAxialSurfaces({THREE, meshes,
  tracks: {rigid, flexed}, buildTree: tree, testPair: overlap, locateDepth: intersectionSegments});
const bottom = flexed.frames.findIndex(frame => frame.holdUntil !== undefined);
const added = axial?.tracks.flexed.flatMap((row, i) => row.relativeToRigid.added.map(pair => ({i, t: row.t, pair})));
const cleared = new Map(), growing = new Map();
for (const row of axial?.tracks.flexed ?? []) {
  for (const pair of row.relativeToRigid.cleared) cleared.set(pair, 1 + (cleared.get(pair) ?? 0));
  for (const {pair, before, after} of row.relativeToRigid.changedIntersectingTriangleCounts) {
    if (after > before) growing.set(pair, 1 + (growing.get(pair) ?? 0));
  }
}

const raw = await readFile(join(output, 'replay-data.js'), 'utf8');
const replay = JSON.parse(raw.slice('window.CT_REPLAY = '.length, -2));
const spineSampleIndices = [0, 42, 84, 126, bottom, 210, 252, 294, replay.frames.length - 1];
const checked = pairs.map(pair => {
  const selected = pair.map(([group, body]) => {
    const i = sources.findIndex(row => row.group === group && row.body === body);
    assert(i >= 0, `Missing surface ${group}/${body}`);
    const key = sources[i].id;
    return {shape: tree(meshes[i]), index: replay.meshes.findIndex(mesh => mesh.id === key)};
  });
  try {
    const [a, b] = selected;
    return {pair: pair.map(([, body]) => body).join('–'), samples: spineSampleIndices.map(index => {
      const {t, matrices} = replay.frames[index];
      const x = new THREE.Matrix4().fromArray(matrices[a.index]);
      const y = new THREE.Matrix4().fromArray(matrices[b.index]);
      const forward = overlap(a.shape, b.shape, x, y), reverse = overlap(b.shape, a.shape, y, x);
      const trianglePairs = forward ? intersectionSegments(a.shape, b.shape, x.clone().invert().multiply(y), x).hits : 0;
      return {index, t, hit: forward || reverse, directionDisagrees: forward !== reverse, trianglePairs};
    })};
  } finally { selected.forEach(({shape}) => shape.dispose()); }
});
meshes.forEach(mesh => {mesh.geometry.dispose(); mesh.material.dispose();});
const report = {scope: 'Registered bone triangles at recorded frames. Crossings describe mesh geometry.',
  axial: axial && {pairsPerFrame: axial.pairTestsPerFrame, posesPerVariant: flexed.frames.length, added,
    cleared: Object.fromEntries(cleared), growing: Object.fromEntries(growing),
    bottom: {index: bottom, rigid: axial.tracks.rigid[bottom].pairs, flexed: axial.tracks.flexed[bottom].pairs},
    directionDisagreements: Object.values(axial.tracks).flatMap(rows => rows.flatMap(row => row.pairs))
      .filter(pair => pair.directionDisagrees).length},
  cervicalShoulder: checked};
console.log(JSON.stringify(report, null, 2));
