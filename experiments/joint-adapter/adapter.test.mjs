import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import {Matrix4, Quaternion, Vector3} from './.inputs/baseline/opensim-lab/vendor/three-anatomy.mjs';
import {
  ctCalibratedSubtalarMotion, ctTalocruralMotion,
} from './.inputs/baseline/qa/ct-ankle-motion.mjs';
import {anatomicalFootChain} from './.inputs/claude/experiments/ankle-recalibration/module/ct-ankle-anatomical.mjs';
import {createMechanisms, symmetricReferenceMatrix} from './adapter.mjs';

const atlas = JSON.parse(readFileSync(new URL(
  './.inputs/claude/experiments/ankle-recalibration/data/atlas-data.json', import.meta.url), 'utf8'));
const model = createMechanisms(atlas);
const THREE = {Matrix4, Quaternion, Vector3};
const matrix = values => new Matrix4().fromArray(values);
const sides = ['r', 'l'];
const joints = ['talus', 'calcaneus', 'forefoot', 'fibula'];
const limit = 1e-9;
const samples = ([lo, hi], n = 13) => Array.from({length: n}, (_, i) =>
  i === n - 1 ? hi : lo + i * (hi - lo) / (n - 1));
const error = (a, b) => Math.max(...a.map((value, i) => Math.abs(value - b[i])));

for (const side of sides) {
  test('baseline ' + side + ' preserves the native talocrural and subtalar matrices', t => {
    const baseline = model.baseline;
    let maxError = 0;
    for (const talocrural of samples(baseline.range(side, 'talocrural'))) {
      for (const subtalar of samples(baseline.range(side, 'subtalar'))) {
        const pose = baseline.pose({side, talocrural, subtalar});
        const expectedTalus = ctTalocruralMotion(THREE, side, talocrural).delta;
        const expectedSubtalar = ctCalibratedSubtalarMotion(THREE, side, subtalar);
        const relative = matrix(pose.talus).invert().multiply(matrix(pose.calcaneus));
        maxError = Math.max(maxError, error(pose.talus, expectedTalus.elements),
          error(relative.elements, expectedSubtalar.elements));
      }
    }
    assert(maxError <= limit);
    t.diagnostic('13 distinct angles per native joint (169 combinations); maximum matrix error: ' + maxError);
  });

  test('baseline ' + side + ' places the isolated fibula as in the pinned atlas', t => {
    const baseline = model.baseline;
    const motion = atlas.sides[side].motions.ankle;
    const fibulaIndex = atlas.sides[side].meshes.findIndex(mesh => mesh.name === 'FIBULA');
    const rest = matrix(motion.frames.find(frame => frame.angle === 0).matrices[fibulaIndex]);
    let maxError = 0;
    for (const frame of motion.frames) {
      const pose = baseline.pose({side, talocrural: frame.angle});
      maxError = Math.max(maxError, error(matrix(pose.fibula).multiply(rest).elements, frame.matrices[fibulaIndex]));
    }
    assert(maxError <= limit, 'Isolated atlas fibula matrix mismatch ' + maxError);
    t.diagnostic(motion.frames.length + ' archived angles; maximum matrix error: ' + maxError);
  });

  test('Claude donor ' + side + ' preserves all four native open-chain matrices', t => {
    const donor = model['claude-donor'];
    const talocrural = samples(donor.range(side, 'talocrural'));
    const subtalar = samples(donor.range(side, 'subtalar'));
    const midtarsal = samples(donor.range(side, 'midtarsal'));
    let maxError = 0;
    for (let i = 0; i < talocrural.length; i++) {
      for (const mortise of [false, true]) {
        const parameters = {side, talocrural: talocrural[i], subtalar: subtalar[i], midtarsal: midtarsal[i], mortise};
        const pose = donor.pose(parameters);
        const expected = anatomicalFootChain(THREE, side, {
          talocruralRotationDeg: parameters.talocrural, subtalarDeg: parameters.subtalar,
          midtarsalDeg: parameters.midtarsal, mortise,
        });
        maxError = Math.max(maxError, ...joints.map(bone => error(pose[bone], expected[bone].elements)));
      }
    }
    assert(maxError <= limit);
    t.diagnostic('13 distinct angles per joint in each mortise mode; maximum matrix error: ' + maxError);
  });
}

test('symmetric Claude chain mirrors poses with proper rotations', t => {
  const symmetric = model['claude-symmetric'];
  const reflection = new Matrix4().makeScale(1, 1, -1);
  const toFrame = matrix(symmetricReferenceMatrix);
  const fromFrame = toFrame.clone().invert();
  for (const joint of ['talocrural', 'subtalar', 'midtarsal']) {
    assert.deepEqual(symmetric.range('r', joint), symmetric.range('l', joint));
  }
  let maxMirrorError = 0;
  let maxDetError = 0;
  const size = 25;
  for (let i = 0; i < size; i++) {
    const angles = {talocrural: -19 + i * 2.4, subtalar: i / size * 27, midtarsal: 17 - i};
    const right = symmetric.pose({side: 'r', ...angles});
    const left = symmetric.pose({side: 'l', ...angles});
    const original = model['claude-donor'].pose({side: 'r', ...angles});
    for (const bone of joints) {
      const expectedRight = toFrame.clone().multiply(matrix(original[bone])).multiply(fromFrame);
      const expectedLeft = reflection.clone().multiply(expectedRight).multiply(reflection);
      maxMirrorError = Math.max(maxMirrorError, error(right[bone], expectedRight.elements), error(left[bone], expectedLeft.elements));
      for (const placement of [right[bone], left[bone]]) {
        maxDetError = Math.max(maxDetError, Math.abs(matrix(placement).determinant() - 1));
      }
    }
  }
  assert(maxMirrorError <= limit);
  assert(maxDetError <= limit);
  t.diagnostic(size + ' poses per side; maximum mirror error: ' + maxMirrorError +
    '; maximum determinant residual: ' + maxDetError);
});

test('native limits and baseline missing degrees of freedom remain explicit', () => {
  assert.equal(model.baseline.pose({side: 'r', talocrural: 24}), null);
  assert.equal(model.baseline.pose({side: 'r', midtarsal: 1}), null);
  assert.equal(model.baseline.pose({side: 'r', mortise: true}), null);
  assert.equal(model['claude-donor'].pose({side: 'r', subtalar: -1.5035363494012344}), null);
  assert.equal(model['claude-symmetric'].pose({side: 'l', subtalar: -1.5035363494012344}), null);
  assert.throws(() => model.baseline.pose({side: 'up'}), /side/);
  assert.throws(() => model.baseline.pose({side: 'r', talocrural: Number.NaN}), /finite/);
  assert.throws(() => model.baseline.range('r', 'knee'), /joint/);
});

test('baseline forefoot retains the original right coupling and rigid left inheritance', () => {
  const baseline = model.baseline;
  for (const side of sides) {
    const pose = baseline.pose({side, talocrural: 10, subtalar: -10});
    const calcaneus = matrix(pose.calcaneus);
    const relative = calcaneus.clone().invert().multiply(matrix(pose.forefoot));
    const rotation = new Quaternion().setFromRotationMatrix(relative);
    const angle = rotation.angleTo(new Quaternion()) * 180 / Math.PI;
    assert(Math.abs(angle - (side === 'r' ? 3 : 0)) < 1e-9);
    if (side === 'r') {
      const pivot = new Vector3(.04131828902952476, -.912664275637475, .18689142116181065);
      assert(pivot.clone().applyMatrix4(relative).distanceTo(pivot) < 1e-9);
    } else {
      assert.deepEqual(pose.forefoot, pose.calcaneus);
    }
  }
});
