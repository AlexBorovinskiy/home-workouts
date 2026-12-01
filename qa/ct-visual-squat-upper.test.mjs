import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import * as THREE from '../opensim-lab/vendor/three-anatomy.mjs';
import {
  applyVisualSquatUpper, captureVisualSquatUpperAnchors, createVisualSquatUpper,
} from './ct-visual-squat-upper.mjs';

const read = path => JSON.parse(readFileSync(new URL(path, import.meta.url), 'utf8'));
const {joints} = read('../unified-rig/topology.json');
const {sequences, jointNames} = read('../unified-rig/sequences-head-neck.json');
const frame = sequences[0].frames[0];
const names = new Map(jointNames.map((name, i) => [name, i]));
const capture = (transform = new THREE.Matrix4()) =>
  captureVisualSquatUpperAnchors(THREE, joints, ({joint}) =>
    new THREE.Vector3().fromArray(frame.points[names.get(joint)]).applyMatrix4(transform).toArray());
const target = new THREE.Matrix4();
const standing = capture();
const solve = createVisualSquatUpper(THREE, standing, target);
const trunk = new THREE.Matrix4().makeRotationZ(-.64).setPosition(-.13, -.31, .018);

test('reaches horizontal bilateral chains and keeps the original joint pivots and lengths', () => {
  const anchors = capture(trunk);
  const {transforms, diagnostics} = solve({anchors, headRotation: trunk, progress: 1});
  for (const side of ['L', 'R']) {
    const {upperarm, forearm, hand} = transforms.arms[side];
    const current = anchors.arms[side];
    assert.ok(current[0].clone().applyMatrix4(upperarm).distanceTo(current[0]) < 1e-10);
    assert.ok(current[1].clone().applyMatrix4(upperarm).distanceTo(
      current[1].clone().applyMatrix4(forearm)) < 1e-10);
    assert.ok(current[2].clone().applyMatrix4(forearm).distanceTo(
      current[2].clone().applyMatrix4(hand)) < 1e-10);
    assert.ok(diagnostics.arms[side].forwardCosines.every(x => Math.abs(x - 1) < 1e-10));
    assert.ok(diagnostics.arms[side].lengthErrorMm < 1e-7);
  }
  const rest = solve({anchors: standing, headRotation: target, progress: 0}).transforms;
  for (const segments of Object.values(rest.arms)) {
    assert.ok(Object.values(segments).every(matrix =>
      matrix.elements.every((value, i) => Math.abs(value - target.elements[i]) < 1e-10)));
  }
});

test('corrects the sight line by distributing rotation along registered neck pivots', () => {
  const anchors = capture(trunk);
  const {transforms, diagnostics} = solve({anchors, headRotation: trunk, progress: .5});
  let previous = new THREE.Matrix4();
  for (const [body, matrix] of Object.entries(transforms.cervical)) {
    const point = anchors.cervical[body];
    assert.ok(point.clone().applyMatrix4(matrix).distanceTo(point.clone().applyMatrix4(previous)) < 1e-10);
    previous = matrix;
  }
  assert.ok(diagnostics.headOrientationErrorDeg < 1e-5);
  assert.ok(diagnostics.cervicalAnchorErrorMm < 1e-7);
  assert.ok(Math.abs(diagnostics.maxCervicalAddedRotationDeg - .64 * 180 / (8 * Math.PI)) < 1e-8);
});

test('applies each visual transform to its mesh group and leaves the scapula and trunk in place', () => {
  const {transforms} = solve({anchors: capture(trunk), headRotation: trunk, progress: 1});
  const expected = [
    ['CTShoulder', 'RA1H', transforms.arms.R.upperarm],
    ['CTShoulder', 'RA_scapula', target],
    ['AAH', 'LA2R', transforms.arms.L.forearm],
    ['AAH', 'LA5P2', transforms.arms.L.hand],
    ['CTNeck', 'cerv6', transforms.cervical.cerv6],
    ['CTSkull', 'jaw', transforms.head],
    ['CTThorax', 'sternum', target],
  ];
  const meshes = expected.map(([group, body]) => {
    const mesh = new THREE.Mesh();
    mesh.userData = {group, body};
    mesh.position.set(.13, .45, -.21);
    mesh.scale.setScalar(.001);
    return mesh;
  });
  const point = meshes[0].position.clone();
  applyVisualSquatUpper(meshes, transforms);
  meshes.forEach((mesh, i) => {
    assert.ok(mesh.position.distanceTo(point.clone().applyMatrix4(expected[i][2])) < 1e-10);
    assert.ok(Math.abs(mesh.scale.x - .001) < 1e-10);
  });
});
