import assert from 'node:assert/strict';
import test from 'node:test';
import * as THREE from '../opensim-lab/vendor/three-anatomy.mjs';
import {frameIsolatedPelvisCamera, pickPelvisSurface, raycastIsolatedPelvisPixel} from './ct-pelvis-landmark-picker.mjs';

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

test('frames one registered bone closely and maps saved image pixels to the same mesh surface', () => {
  const geometry = new THREE.BoxGeometry(.2, .4, .1);
  const bone = new THREE.Mesh(geometry);
  bone.position.set(.3, .9, -.15);
  bone.rotation.z = .28;
  bone.updateMatrixWorld(true);
  const source = {sha256: 'a'.repeat(64), stlMillimetresToMeshLocalColumnMajor: new THREE.Matrix4().toArray()};
  const meshId = 'CTPelvis/HIP_LEFT.stl';
  const reference = {bones: [{side: 'L', meshId, geometry, matrix: bone.matrixWorld, source}]};
  const viewportPx = {left: 0, top: 0, width: 901, height: 901};
  for (const direction of [[0, 0, -1], [-.55, .2, 1]]) {
    const {camera} = frameIsolatedPelvisCamera(THREE, bone, direction, 1);
    const projected = new THREE.Box3();
    for (let i = 0; i < geometry.attributes.position.count; i++) {
      projected.expandByPoint(new THREE.Vector3().fromBufferAttribute(geometry.attributes.position, i)
        .applyMatrix4(bone.matrixWorld).project(camera));
    }
    const span = projected.getSize(new THREE.Vector3());
    assert.ok(Math.max(span.x, span.y) / 2 > .85);
    assert.ok(projected.min.x > -1 && projected.min.y > -1 && projected.max.x < 1 && projected.max.y < 1);
    const view = {
      side: 'L', meshId, source, viewportPx, meshLocalToRestColumnMajor: bone.matrixWorld.toArray(),
      camera: {nearM: camera.near, farM: camera.far, cameraToRestColumnMajor: camera.matrixWorld.toArray(),
        projectionColumnMajor: camera.projectionMatrix.toArray()}
    };
    const center = {x: 450, y: 450};
    const hit = raycastIsolatedPelvisPixel(THREE, reference, view, center, 'LPSI');
    assert.equal(hit.meshId, meshId);
    const recovered = new THREE.Vector3(...hit.restPointM).project(camera);
    assert.ok(Math.abs(recovered.x) < 1e-10 && Math.abs(recovered.y) < 1e-10);
    assert.equal(raycastIsolatedPelvisPixel(THREE, reference, view, {x: 450, y: 901}, 'LPSI'), null);
    assert.equal(raycastIsolatedPelvisPixel(THREE, reference, view, center, 'RPSI'), null);
    assert.throws(() => raycastIsolatedPelvisPixel(THREE, reference, {...view, source: {sha256: 'different'}}, center, 'LPSI'),
      /does not match the registered mesh/);
  }
});
