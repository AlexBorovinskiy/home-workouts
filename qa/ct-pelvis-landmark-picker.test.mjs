import assert from 'node:assert/strict';
import test from 'node:test';
import * as THREE from '../opensim-lab/vendor/three-anatomy.mjs';
import {pickPelvisSurface} from './ct-pelvis-landmark-picker.mjs';

test('picks the visible CT side and records a reproducible triangle in resting coordinates', () => {
  const geometry = new THREE.BoxGeometry(.2, .4, .1);
  const material = new THREE.MeshBasicMaterial({side: THREE.DoubleSide});
  const bones = [['L', -.15], ['R', .15]].map(([side, z]) => {
    const bone = new THREE.Mesh(geometry, material);
    bone.userData = {side, meshId: side === 'L' ? 'CTPelvis/HIP_LEFT.stl' : 'CTPelvis/HIP_RIGHT.stl'};
    bone.position.set(.3, .9, z);
    bone.rotation.z = .28;
    bone.updateMatrixWorld(true);
    return bone;
  });
  const ray = new THREE.Raycaster(new THREE.Vector3(.29, .91, -1), new THREE.Vector3(0, 0, 1));
  assert.equal(pickPelvisSurface(THREE, ray, bones, 'RASI'), null);
  const hit = pickPelvisSurface(THREE, ray, bones, 'LASI');
  assert.equal(hit.meshId, 'CTPelvis/HIP_LEFT.stl');
  assert.ok(Math.abs(hit.restPointM[2] - (-.2)) < 1e-8);
  assert.deepEqual(hit.vertexIndices, [0, 1, 2].map(i => geometry.index.getX(hit.triangleIndex * 3 + i)));
  const trianglePoint = new THREE.Vector3();
  for (const [i, index] of hit.vertexIndices.entries()) {
    const vertex = new THREE.Vector3().fromBufferAttribute(geometry.attributes.position, index);
    trianglePoint.addScaledVector(vertex, hit.barycentric[i]);
  }
  assert.ok(trianglePoint.distanceTo(new THREE.Vector3(...hit.meshLocalPointM)) < 1e-9);
  assert.ok(bones[0].localToWorld(trianglePoint).distanceTo(new THREE.Vector3(...hit.restPointM)) < 1e-9);
});
