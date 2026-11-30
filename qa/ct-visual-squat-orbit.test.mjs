import assert from 'node:assert/strict';
import test from 'node:test';
import * as THREE from '../opensim-lab/vendor/three-anatomy.mjs';
import {bindVisualSquatTrack, captureVisualSquatMeshTransforms} from './ct-visual-squat-orbit.mjs';

test('replays the captured pose on the same mesh with an independent camera', () => {
  const mesh = new THREE.Mesh(new THREE.BoxGeometry(), new THREE.MeshBasicMaterial());
  mesh.userData = {group:'CT', body:'test', file:'fixture.stl'};
  const alternate = new THREE.LineSegments(new THREE.BufferGeometry(), new THREE.LineBasicMaterial());
  alternate.userData = {...mesh.userData};
  alternate.visible = false;
  const start = captureVisualSquatMeshTransforms([mesh]);
  mesh.position.set(.1,.2,.3);
  const end = captureVisualSquatMeshTransforms([mesh]);
  const track = {version:1, rigReference:'fixture', meshKeys:start.meshKeys, frames:[
    {t:0, matrices:start.matrices}, {t:1.5, matrices:end.matrices}
  ]};
  const draw = bindVisualSquatTrack(track,'fixture',[mesh,alternate]);
  draw(0);
  assert.deepEqual(mesh.position.toArray(),[0,0,0]);
  draw(1);
  assert.deepEqual(mesh.position.toArray(),[.1,.2,.3]);
  assert.equal(alternate.visible,false);
  assert.throws(()=>bindVisualSquatTrack(track,'other',[mesh]),/КТ-рига/);
  assert.throws(()=>bindVisualSquatTrack(track,'fixture',[]),/КТ-сетки/);
});
