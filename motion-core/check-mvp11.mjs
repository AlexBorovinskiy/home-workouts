import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {readFileSync, writeFileSync, mkdtempSync, rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {Matrix4, Vector3} from '../opensim-lab/vendor/three-anatomy.mjs';
import {bindCtLumbar} from './ct-lumbar.mjs';

const baseline = 'efbbb27017bf62e658f18766b3cf7800718b36ae';
const claude = 'dd6087248d443ff7b0846c36aca2ac479dfb57b4';
function sourceText(rev, name) {
  return execFileSync('git', ['show', rev + ':experiments/ankle-recalibration/results/' + name],
    {encoding: 'utf8', maxBuffer: 8 * 1024 * 1024});
}
const read = path => JSON.parse(readFileSync(new URL(path, import.meta.url), 'utf8'));
const source = (rev, name) => JSON.parse(sourceText(rev, name));
const neutralText = sourceText(baseline, 'canonical_pose_v2.json');
const neutral = JSON.parse(neutralText);
const rows = source(claude, 'lumbopelvic_r5.json').rows.candidate;
const leg = source(claude, 'squat_frames_v5d_r5.json').frames;
assert.equal(rows.length, 337);
assert.deepEqual(rows.map(r => r.t), leg.map(f => f.t));
const {rig} = bindCtLumbar(neutral, read('./examples/ct-lumbar-registration-v1.json'), read('../unified-rig/topology.json'));
const levels = ['L5-S1', 'L4-L5', 'L3-L4', 'L2-L3', 'L1-L2'];
const chain = levels.map(level => rig.joints.get(level.replace('-', '_') + '_IVDjnt'));
const sacrum = chain[0].parent;
const vec = a => new Vector3().fromArray(a);
const hip = vec(neutral.landmarks.hip_centre_right);
const axis = vec(neutral.landmarks.hip_centre_left).sub(hip).normalize();
const initialHip = vec(leg[0].pelvis.hip_centre_right);
const radians = deg => deg * Math.PI / 180;
const translate = p => new Matrix4().makeTranslation(p.x, p.y, p.z);
function about(p, a, angle) {
  return translate(p).multiply(new Matrix4().makeRotationAxis(a, radians(angle)))
    .multiply(translate(p.clone().negate()));
}

// Reference carries neutral world points through nested rotations, distal first.
// The matrix adapter below instead walks proximal first using ENGINE bind matrices.
function reference(p, rotations, shift) {
  for (let i = rotations.length - 1; i >= 0; --i) {
    const {pivot, axis, deg} = rotations[i];
    p.sub(pivot).applyAxisAngle(axis, radians(deg)).add(pivot);
  }
  return p.add(shift);
}
let maxOriginMm = 0, maxBasisDeg = 0, maxWrongOrderMm = 0, maxTrunkPitchDeg = 0;
const basis = [[1,0,0], [0,1,0], [0,0,1]].map(vec);
const registration = fileURLToPath(new URL('./examples/ct-lumbar-registration-v1.json', import.meta.url));
const cli = fileURLToPath(new URL('./solve.mjs', import.meta.url));
const compound = (pivot, axis, degrees, shift = new Vector3()) => ({
  order: 'rotate-then-translate', pivotParentM: pivot.toArray(),
  rotvecParentDeg: axis.clone().multiplyScalar(degrees).toArray(), translationParentM: shift.toArray(),
});
const exercise = {schema: 'motion-core/exercise-v1', mechanism: 'parent-delta-samples-v1', supports: [],
  frames: rows.map((row, i) => {
    const compoundByLink = {[sacrum.id]: compound(hip, axis, row.pelvis_pitch_deg,
      vec(leg[i].pelvis.hip_centre_right).sub(initialHip))};
    for (const [j, node] of chain.entries()) {
      compoundByLink[node.id] = compound(node.hinge.pivot, node.hinge.axis, row.lumbar_levels_deg[levels[j]]);
    }
    return {t: row.t, compoundByLink, deltasDeg: {}};
  })};
const dir = mkdtempSync(join(tmpdir(), 'engine-mvp11-'));
const file = name => join(dir, name);
function run(spec, output) {
  writeFileSync(file('exercise.json'), JSON.stringify(spec));
  return spawnSync(process.execPath, [cli, file('neutral.json'), registration, file('exercise.json'), '-', file(output)],
    {encoding: 'utf8'});
}
try {
  writeFileSync(file('neutral.json'), neutralText);
  const result = run(exercise, 'solved');
  assert.equal(result.status, 0, result.stderr);
  const output = JSON.parse(readFileSync(file('solved/world-samples.json')));
  assert.deepEqual(output.frames.map(f => f.t), rows.map(r => r.t));
  let maxMatrixDifference = 0;
  function compare(i, id, expected) {
    const actual = output.frames[i].matrices[output.links.indexOf(id)];
    maxMatrixDifference = Math.max(maxMatrixDifference, ...actual.map((x, k) => Math.abs(x - expected.elements[k])));
  }
  for (const [i, row] of rows.entries()) {
    // Displacements preserve the precision of r5 while anchoring frame zero on v2.
    const totalPitch = levels.reduce((sum, level) => sum + row.lumbar_levels_deg[level], row.pelvis_pitch_deg);
    assert(Math.abs(totalPitch - row.trunk_up_deg) < 1e-10);
    const shift = vec(leg[i].pelvis.hip_centre_right).sub(initialHip);
    const hipAxis = vec(leg[i].pelvis.hip_centre_left).sub(vec(leg[i].pelvis.hip_centre_right)).normalize();
    assert(hipAxis.distanceTo(axis) < 1e-8);
    const turn = about(hip, axis, row.pelvis_pitch_deg);
    // The sacrum's root parent is world. Column vectors: rotate, then translate.
    const delta = translate(shift).multiply(turn);
    let pose = delta.multiply(sacrum.bind);
    compare(i, sacrum.id, pose);
    const wrong = turn.clone().multiply(translate(shift)).multiply(sacrum.bind);
    const rotations = [{pivot: hip, axis: hipAxis, deg: row.pelvis_pitch_deg}];
    const expectedSacrum = reference(new Vector3().setFromMatrixPosition(sacrum.neutral), rotations, shift);
    maxWrongOrderMm = Math.max(maxWrongOrderMm, 1000 * new Vector3().setFromMatrixPosition(wrong).distanceTo(expectedSacrum));
    maxOriginMm = Math.max(maxOriginMm, 1000 * new Vector3().setFromMatrixPosition(pose).distanceTo(expectedSacrum));
    let parent = sacrum;
    for (const [j, node] of chain.entries()) {
      assert.equal(node.parent, parent);
      const {pivot, axis: localAxis} = node.hinge;
      const deg = row.lumbar_levels_deg[levels[j]];
      pose = pose.clone().multiply(about(pivot, localAxis, deg)).multiply(node.bind);
      compare(i, node.id, pose);
      rotations.push({pivot: pivot.clone().applyMatrix4(parent.neutral),
        axis: localAxis.clone().transformDirection(parent.neutral), deg});
      const origin = reference(new Vector3().setFromMatrixPosition(node.neutral), rotations, shift);
      maxOriginMm = Math.max(maxOriginMm, 1000 * new Vector3().setFromMatrixPosition(pose).distanceTo(origin));
      for (const v of basis) {
        const expected = reference(v.clone().applyMatrix4(node.neutral), rotations, shift).sub(origin).normalize();
        const actual = v.clone().transformDirection(pose);
        const angle = Math.atan2(expected.clone().cross(actual).length(), expected.dot(actual));
        maxBasisDeg = Math.max(maxBasisDeg, angle * 180 / Math.PI);
      }
      parent = node;
    }
    const relative = pose.clone().multiply(parent.neutral.clone().invert()).elements;
    maxTrunkPitchDeg = Math.max(maxTrunkPitchDeg, Math.abs(-Math.atan2(relative[1], relative[0]) * 180 / Math.PI - row.trunk_up_deg));
  }
  console.log({frames: rows.length, maxOriginMm, maxBasisDeg, maxTrunkPitchDeg, maxWrongOrderMm});
  assert(maxOriginMm < 1e-4 && maxBasisDeg < 1e-5 && maxWrongOrderMm > 1, 'Matrix contract or negative control failed');
  assert(maxMatrixDifference < 1e-10);
  const sample = exercise.frames[0];
  const first = structuredClone(sample);
  first.compoundByLink[sacrum.id].order = 'translate-then-rotate';
  for (const [frame, reason] of [[first, 'rotate-then-translate'],
    [{...sample, deltasDeg: {[chain[0].hinge.id]: 0}}, 'Conflicting or unknown link']]) {
    const rejected = run({...exercise, frames: [frame]}, 'invalid');
    assert.equal(rejected.status, 1);
    assert(rejected.stderr.includes(reason), rejected.stderr);
  }
  const impossible = run({...exercise, frames: [{t: 0, compoundByLink: {}, deltasDeg: {[chain[0].hinge.id]: 100}}]}, 'infeasible');
  assert.equal(impossible.status, 2);
  assert.equal(JSON.parse(impossible.stdout).violations[0].code, 'angle-limit');
  console.log({cliFrames: output.frames.length, maxMatrixDifference, invalidInputs: 2, infeasibleExit: impossible.status});
} finally {
  rmSync(dir, {recursive: true, force: true});
}
