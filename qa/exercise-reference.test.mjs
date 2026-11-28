import assert from 'node:assert/strict';
import test from 'node:test';
import {createMotionTargets, motionResidual, readReference, shankInclinationChanges} from './exercise-reference.mjs';

const marker = position => ({position, confidence: null, occluded: false});
const document = {
  schemaVersion: '0.1',
  coordinates: {
    units: 'm', timeUnits: 's', handedness: 'right', axes: {x: 'forward', y: 'up', z: 'right'},
    sourceToCanonical: {rotationRowMajor: [1,0,0,0,1,0,0,0,1], translationM: [1,0,2]},
    calibration: {scaleKnown: true}
  },
  frames: [
    {t: .3, phase: 'standing', markers: {
      pelvis: marker([0, 2, 0]), hip: marker([0, 2, 0]), knee: marker([0, 1, 0]),
      ankle: marker([0, 0, 0]), heel: marker([0, 0, 0]), toe: marker([1, 0, 0])
    }},
    {t: .7, phase: 'bottom', markers: {
      pelvis: marker([0, 1.5, 0]), hip: marker([0, 1.5, 0]), knee: marker([1, 1, 0]), ankle: marker([0, 0, 0])
    }},
    {t: 1.2, phase: 'ascent', markers: {knee: {...marker([1, 1, 0]), occluded: true}}}
  ]
};
const map = Object.fromEntries(['pelvis','hip','knee','ankle','heel','toe'].map(role => [role, role]));

test('preserves timing and masks occluded samples in a single canonical frame', () => {
  const frames = readReference(document, map);
  assert.deepEqual(frames[0].markers.knee.position, [1,1,2]);
  assert.deepEqual(shankInclinationChanges(frames), [
    {t: .3, changeDeg: 0}, {t: .7, changeDeg: 45}, {t: 1.2, changeDeg: null}
  ]);
  const unknown = structuredClone(document);
  unknown.coordinates.calibration.scaleKnown = false;
  assert.throws(() => readReference(unknown, map), /Unknown scale/);
  const duplicate = structuredClone(document);
  duplicate.frames[1].t = duplicate.frames[0].t;
  assert.throws(() => readReference(duplicate, map), /Timestamps/);
});

test('retargets directions at fixed rig lengths and scales root displacement once', () => {
  const frames = readReference(document, map);
  const targets = createMotionTargets(frames, {
    root: 'pelvis', segments: [['hip', 'knee'], ['knee', 'ankle']],
    standingRigPoints: {pelvis:[0,1,0], hip:[0,1,0], knee:[0,.5,0], ankle:[0,0,0]},
    displacementScale: .5
  });
  assert.deepEqual(targets[1].rootTarget, [0,.75,0]);
  assert.equal(targets[1].segments[0].length, .5);
  assert.deepEqual(motionResidual(targets[0], {
    pelvis:[0,1,0], hip:[0,1,0], knee:[0,.5,0], ankle:[0,0,0]
  }).residual, Array(9).fill(0));
  assert.deepEqual(motionResidual(targets[2], {}).residual, []);
});
