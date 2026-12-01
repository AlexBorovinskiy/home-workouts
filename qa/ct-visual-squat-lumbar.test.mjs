import assert from 'node:assert/strict';
import test from 'node:test';
import * as THREE from '../opensim-lab/vendor/three-anatomy.mjs';
import {applySquatRoot} from './ct-pelvis-motion.mjs';
import {applyVisualLumbarFlexion} from './ct-visual-squat-lumbar.mjs';

test('articulates the lumbar anchors and preserves the previous sternum and head orientation', () => {
  const edges = [
    ['ground', 'sacrum', -.02],
    ['sacrum', 'lumbar5', 0],
    ['lumbar5', 'lumbar4', .025],
    ['lumbar4', 'lumbar3', .055],
    ['lumbar3', 'lumbar2', .08],
    ['lumbar2', 'lumbar1', .115],
    ['lumbar1', 'thoracic12', .15],
    ['thoracic12', 'sternum', .3],
    ['thoracic12', 'skull', .65],
    ['sacrum', 'femur_r', -.10]
  ];
  const jointOrder = edges.map(([parent, child]) => ({parent, child, joint: 'joint-' + child}));
  const rest = new Map(edges.map(([, child, y]) => ['joint-' + child, new THREE.Vector3(y * .06, y, 0)]));
  const pose = lean => applySquatRoot(THREE, {
    moves: new Map(edges.map(([, name]) => [name, new THREE.Matrix4()])),
    joints: new Map([...rest].map(([name, p]) => [name, p.clone()])),
    upper: new THREE.Matrix4()
  }, jointOrder, [-.12, -.5, .02], new THREE.Vector3(0, -.1, 0), lean,
  new THREE.Matrix4().makeRotationY(.15).multiply(new THREE.Matrix4().makeRotationZ(-.2)),
  rest.get('joint-lumbar5'));
  const standingLean = .17;
  const extraLean = .4;
  const baseline = pose(standingLean);
  const baselineLumbar = baseline.moves.get('lumbar3').toArray();
  const oldPose = pose(standingLean + extraLean);
  const angle = matrix => new THREE.Quaternion().setFromRotationMatrix(matrix);
  const sameRotation = (first, second) => assert.ok(angle(first).angleTo(angle(second)) < 1e-7);

  assert.equal(applyVisualLumbarFlexion(THREE, baseline, jointOrder, 0), baseline);
  const articulated = applyVisualLumbarFlexion(THREE, baseline, jointOrder, extraLean);
  assert.equal(articulated.moves.get('sacrum'), baseline.moves.get('sacrum'));
  assert.equal(articulated.moves.get('femur_r'), baseline.moves.get('femur_r'));
  sameRotation(articulated.upper, oldPose.upper);
  for (const name of ['lumbar1', 'thoracic12', 'sternum', 'skull']) {
    sameRotation(articulated.moves.get(name), oldPose.moves.get(name));
  }
  assert.ok(angle(articulated.moves.get('lumbar5')).angleTo(angle(oldPose.moves.get('lumbar5'))) > .2);
  assert.deepEqual(baseline.moves.get('lumbar3').toArray(), baselineLumbar);

  for (const {joint, parent, child} of jointOrder.filter(({child}) => /^lumbar[1-5]$/.test(child))) {
    const byParent = rest.get(joint).clone().applyMatrix4(articulated.moves.get(parent));
    const byChild = rest.get(joint).clone().applyMatrix4(articulated.moves.get(child));
    assert.ok(byParent.distanceTo(byChild) < 1e-12, joint);
    assert.ok(byChild.distanceTo(articulated.joints.get(joint)) < 1e-12, joint);
  }
});
