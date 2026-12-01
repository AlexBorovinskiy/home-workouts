import assert from 'node:assert/strict';
import test from 'node:test';
import * as THREE from '../opensim-lab/vendor/three-anatomy.mjs';
import {plantedPelvisTranslation, visualSquatDuration, visualSquatFps, visualSquatSample} from './ct-visual-squat.mjs';

test('samples a held bottom and a symmetric return to the standing pose', () => {
  const total = visualSquatDuration * visualSquatFps;
  const cycle = Array.from({length:total + 1}, (_, i) => visualSquatSample(i / visualSquatFps));
  const phases = cycle.map(({phase}) => phase).filter((phase, i, all) => phase !== all[i - 1]);
  assert.deepEqual(phases, ['standing', 'descent', 'bottom', 'ascent', 'return']);
  assert.equal(cycle[0].progress, 0);
  assert.equal(cycle.at(-1).progress, 0);
  assert.ok(cycle.filter(({phase}) => phase === 'bottom').every(({progress}) => progress === 1));
  assert.ok(cycle.every(({progress}, i) => Math.abs(progress - cycle[total - i].progress) < 1e-12));
});

test('preserves both planted anchors when the legs shorten during flexion', () => {
  const left = new THREE.Vector3(.07, -.88, -.13);
  const right = new THREE.Vector3(.08, -.87, .14);
  const legs = [{center:left, length:.44}, {center:right, length:.45}];
  const preferred = new THREE.Vector3(-.09, -.48, 0);
  const pelvis = plantedPelvisTranslation(THREE, legs, preferred, new THREE.Vector3(-.085, -.46, 0));
  assert.ok(pelvis);
  assert.equal(pelvis.x, preferred.x);
  for (const {center, length} of legs) assert.ok(Math.abs(pelvis.distanceTo(center) - length) < 1e-12);
});
