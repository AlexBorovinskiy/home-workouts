import assert from 'node:assert/strict';
import test from 'node:test';
import {Matrix4, Vector3, Quaternion} from '../opensim-lab/vendor/three-anatomy.mjs';
import {applySquatRoot, hipMotion, pelvisRotationTargets} from './ct-pelvis-motion.mjs';

const THREE = {Matrix4, Vector3};
const markerOrder = ['LASI', 'RASI', 'LPSI', 'RPSI'];
const point = (x, y, z) => new Vector3(x, y, z);
const assertMatrix = (actual, expected) =>
  assert.ok(actual.elements.every((x, i) => Math.abs(x - expected.elements[i]) < 1e-10));
const assertPoint = (actual, expected) => assert.ok(actual.distanceTo(expected) < 1e-10);

test('transfers all axes in the standing marker basis without copying translation', () => {
  const points = [point(-1,1,0), point(1,1,0), point(-1,-1,0), point(1,-1,0)];
  const sourceStanding = new Matrix4().makeRotationX(.3);
  const rigStanding = new Matrix4().makeRotationY(-.4);
  const local = new Matrix4().makeRotationZ(.2).multiply(new Matrix4().makeRotationX(-.1));
  const offsets = [point(1,2,3), point(-5,8,11)];
  const frames = [new Matrix4(), local].map((rotation, index) => ({
    markers: Object.fromEntries(markerOrder.map((name, j) => [
      name, {position: points[j].clone().applyMatrix4(rotation).applyMatrix4(sourceStanding)
        .add(offsets[index]).toArray()}
    ]))
  }));
  const degenerate = {markers: Object.fromEntries(markerOrder.map(name => [name, {position: [0,0,0]}]))};
  const rigPoints = points.map(p => p.clone().applyMatrix4(rigStanding).toArray());
  const rotations = pelvisRotationTargets(THREE, [...frames, {markers: {}}, degenerate], markerOrder, rigPoints);
  assertMatrix(rotations[0], new Matrix4());
  assertMatrix(rotations[1], rigStanding.clone().multiply(local).multiply(rigStanding.clone().invert()));
  assert.equal(rotations[2], null);
  assert.equal(rotations[3], null);
  assert.throws(() => pelvisRotationTargets(THREE, [degenerate], markerOrder, rigPoints), /standing pelvis/);
});

test('carries both hips and the spine with the pelvis and keeps trunk lean local to L5–S1', () => {
  const pelvisPivot = point(3, 4, 5);
  const spinePivot = pelvisPivot.clone().add(point(0, 1, 0));
  const hips = {r: pelvisPivot.clone().add(point(0, 0, 1)), l: pelvisPivot.clone().add(point(0, 0, -1))};
  const translation = [2, 5, 6];
  const rotation = new Matrix4().makeRotationX(Math.PI / 2);
  const pelvisPoint = p => p.clone().sub(pelvisPivot).applyMatrix4(rotation).add(pelvisPivot)
    .add(point(...translation));
  const spineRest = new Matrix4().makeTranslation(0, 0, .5);
  const localHip = new Quaternion().setFromAxisAngle(point(0,1,0), .3);
  const joints = [
    {child: 'femur_r', joint: 'hip_r'}, {child: 'femur_l', joint: 'hip_l'},
    {child: 'lumbar5', joint: 'L5_S1_IVDjnt'}
  ];
  const build = (lean, pelvisRotation = rotation, trunkPivot = spinePivot) => applySquatRoot(THREE, {
    moves: new Map([
      ['pelvis', new Matrix4()], ['sacrum', new Matrix4()], ['lumbar5', spineRest.clone()]
    ]),
    joints: new Map([
      ['hip_r', hips.r.clone()], ['hip_l', hips.l.clone()], ['L5_S1_IVDjnt', spinePivot.clone()]
    ]),
    upper: new Matrix4()
  }, joints, translation, pelvisPivot, lean, pelvisRotation, trunkPivot);
  const lean = Math.PI / 6;
  const rig = build(lean);
  const pelvis = rig.moves.get('pelvis');
  assertMatrix(pelvis, build(0).moves.get('pelvis'));
  assertMatrix(rig.moves.get('sacrum'), pelvis);
  assertPoint(pelvisPivot.clone().applyMatrix4(pelvis), pelvisPoint(pelvisPivot));
  for (const [side, anchor] of Object.entries(hips)) {
    const femur = hipMotion(THREE, pelvis, anchor, localHip);
    assertPoint(anchor.clone().applyMatrix4(femur), pelvisPoint(anchor));
    assertPoint(rig.joints.get('hip_' + side), pelvisPoint(anchor));
    const offset = point(0, -1, 0);
    assertPoint(anchor.clone().add(offset).applyMatrix4(femur),
      pelvisPoint(anchor.clone().add(offset.applyQuaternion(localHip))));
  }
  assertPoint(rig.joints.get('L5_S1_IVDjnt'), pelvisPoint(spinePivot));
  const spinePoint = spinePivot.clone().add(point(0, 1, 0));
  const expected = pelvisPoint(spinePivot.clone().add(point(Math.sin(lean), Math.cos(lean), 0)));
  assertPoint(spinePoint.clone().applyMatrix4(rig.upper), expected);
  assertPoint(spinePoint.clone().applyMatrix4(spineRest.clone().invert()).applyMatrix4(rig.moves.get('lumbar5')),
    expected);
  const legacy = build(lean, null, pelvisPivot);
  const legacyRoot = new Matrix4().makeTranslation(...translation);
  const legacyTrunk = legacyRoot.clone().multiply(new Matrix4().makeTranslation(...pelvisPivot.toArray()))
    .multiply(new Matrix4().makeRotationZ(-lean))
    .multiply(new Matrix4().makeTranslation(...pelvisPivot.clone().negate().toArray()));
  assertMatrix(legacy.moves.get('pelvis'), legacyRoot);
  assertMatrix(legacy.upper, legacyTrunk);
});
