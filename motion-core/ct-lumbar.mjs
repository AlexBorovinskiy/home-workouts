import assert from 'node:assert/strict';
import {buildCtV5dR4JointOrder} from '../qa/ct-v5d-r4-spine.mjs';
import {ctBilateralLumbarJointOrder} from '../qa/ct-bilateral-lumbar-flex.mjs';
import {visualLumbarFlexionShares as shares} from '../qa/ct-visual-squat-lumbar.mjs';
import {bindRig, composePose, point} from './kinematics.mjs';

export const lumbarMechanism = {id: 'CT-lumbar-flexion-v1', maxTotalFlexionDeg: 15};

export function bindCtLumbar(neutral, registration, topology) {
  assert.equal(neutral.schema, 'claude-canonical-pose/1');
  assert.equal(neutral.frame, 'symmetric world: metres, +X anterior, +Y up, +Z right; pelvic midline z = 0');
  assert.equal(registration.schema, 'motion-core/ct-lumbar-registration-v1');
  assert(Number.isFinite(neutral.floorY) && neutral.meshes.length);
  const byBody = new Map(), pending = new Map();
  for (const mesh of neutral.meshes) {
    assert(!pending.has(mesh.id), `Duplicate CT mesh: ${mesh.id}`);
    pending.set(mesh.id, mesh);
    if (!mesh.id.startsWith('[')) continue;
    const [group, , body] = JSON.parse(mesh.id);
    if (['CTNeck', 'CTThorax', 'CTSkull'].includes(group)) {
      assert(!byBody.has(body), `Duplicate axial body: ${body}`);
      byBody.set(body, mesh.id);
    }
  }
  const links = [];
  function add(id, parentId, hinge) {
    const mesh = pending.get(id);
    assert(mesh, `Missing CT mesh: ${id}`);
    links.push({id, parentId, hinge, restWorld: mesh.rest});
    pending.delete(id);
  }
  const sacrum = byBody.get('sacrum');
  const sternum = byBody.get('sternum');
  add(sacrum);
  const mountedByBody = new Map([['sacrum', sacrum]]);
  const weights = new Map();
  for (const {parent, child, joint} of ctBilateralLumbarJointOrder(buildCtV5dR4JointOrder(topology))) {
    const parentId = mountedByBody.get(parent);
    assert(parentId, `No mounted axial ancestor: ${parent}`);
    const id = byBody.get(child);
    mountedByBody.set(child, id ?? parentId);
    const share = shares[child];
    if (share !== undefined) {
      assert(id && registration.joints[joint], `Missing lumbar registration: ${joint}`);
      const {pivotParentM, axisParent} = registration.joints[joint];
      add(id, parentId, {id: joint, pivotParentM, axisParent, limitsDeg: [0, share * lumbarMechanism.maxTotalFlexionDeg]});
      weights.set(joint, share);
    } else if (id) add(id, parentId);
  }
  assert.equal(weights.size, 5);
  assert(!pending.has(sternum) && !pending.has(byBody.get('skull')));
  for (const id of pending.keys()) {
    const group = id.startsWith('[') ? JSON.parse(id)[0] : null;
    add(id, group === 'CTShoulder' || group === 'AAH' ? sternum : null);
  }
  return {rig: bindRig(links), weights, supports: registration.supports};
}

const smootherstep = x => x ** 3 * (10 + x * (-15 + 6 * x));

export function solveLumbarExercise(model, exercise) {
  assert.equal(exercise.schema, 'motion-core/exercise-v1');
  assert.equal(exercise.mechanism, lumbarMechanism.id);
  assert(!Object.hasOwn(exercise, 'frames'), 'Sampled frames require the sampled mechanism');
  const {peakFlexionDeg, sampleHz, phases, supports} = exercise;
  const {bendSeconds, holdSeconds, returnSeconds} = phases;
  assert([peakFlexionDeg, sampleHz, bendSeconds, holdSeconds, returnSeconds].every(Number.isFinite) &&
    sampleHz > 0 && bendSeconds > 0 && holdSeconds >= 0 && returnSeconds > 0, 'Invalid exercise timeline');
  const pins = supportPins(model, supports);
  const maxShape = Object.fromEntries([...model.weights].map(([id, weight]) => [id, weight * peakFlexionDeg]));
  const peak = composePose(model.rig, maxShape);
  if (peak.status === 'infeasible') return {...peak, timeS: bendSeconds};

  const frames = [];
  function append(t, flexionDeg) {
    const deltas = Object.fromEntries([...model.weights].map(([id, weight]) => [id, weight * flexionDeg]));
    const poses = composePose(model.rig, deltas);
    const checked = checkSupports(pins, poses, t);
    if (checked.status) return checked;
    frames.push({t, flexionDeg, world: poses.world, maxPivotResidualMm: poses.maxPivotResidualMm, ...checked});
  }
  function phase(start, duration, from, to, includeFirst) {
    const intervals = Math.ceil(duration * sampleHz);
    for (let i = includeFirst ? 0 : 1; i <= intervals; i++) {
      const weight = i / intervals;
      const failure = append(start + duration * weight, from + (to - from) * smootherstep(weight));
      if (failure) return failure;
    }
  }
  const bendFailure = phase(0, bendSeconds, 0, peakFlexionDeg, true);
  if (bendFailure) return bendFailure;
  const peakIndex = frames.length - 1;
  const holdUntil = bendSeconds + holdSeconds;
  if (holdSeconds > 0) frames[peakIndex].holdUntil = holdUntil;
  const returnFailure = phase(holdUntil, returnSeconds, peakFlexionDeg, 0, false);
  if (returnFailure) return returnFailure;
  return {status: 'solved', peakIndex, frames,
    supports: pins.map(({id, linkId, goal, toleranceMm}) => ({id, linkId, targetWorldM: goal.toArray(), toleranceMm}))};
}

function supportPins(model, supports) {
  assert(Array.isArray(supports) && new Set(supports.map(support => support.id)).size === supports.length);
  return supports.map(request => {
    const spec = model.supports[request.id];
    assert(spec, `Unknown support: ${request.id}`);
    const neutral = model.rig.byId.get(spec.linkId)?.neutral;
    assert(neutral && Number.isFinite(spec.toleranceMm) && spec.toleranceMm >= 0, `Invalid support registration: ${request.id}`);
    const local = point(spec.pointLocalM, request.id);
    const goal = request.targetWorldM === undefined ? local.clone().applyMatrix4(neutral) : point(request.targetWorldM, request.id);
    return {id: request.id, linkId: spec.linkId, local, goal, toleranceMm: spec.toleranceMm};
  });
}

function checkSupports(pins, poses, t) {
  let maxSupportResidualMm = 0;
  for (const pin of pins) {
    const actual = pin.local.clone().applyMatrix4(poses.world.get(pin.linkId));
    const residualMm = 1000 * actual.distanceTo(pin.goal);
    maxSupportResidualMm = Math.max(maxSupportResidualMm, residualMm);
    if (residualMm > pin.toleranceMm) return {status: 'infeasible', timeS: t, violations: [{code: 'support-position',
      supportId: pin.id, linkId: pin.linkId, residualMm, toleranceMm: pin.toleranceMm}]};
  }
  return {maxSupportResidualMm};
}

export const sampledMechanism = 'parent-delta-samples-v1';

export function solveSampledExercise(model, exercise) {
  assert.equal(exercise.schema, 'motion-core/exercise-v1');
  assert.equal(exercise.mechanism, sampledMechanism);
  assert.deepEqual(Object.keys(exercise).sort(), ['frames', 'mechanism', 'schema', 'supports']);
  const pins = supportPins(model, exercise.supports);
  assert(Array.isArray(exercise.frames) && exercise.frames.length);
  const frames = [];
  for (const sample of exercise.frames) {
    assert.deepEqual(Object.keys(sample).sort(), ['compoundByLink', 'deltasDeg', 't']);
    const {t, compoundByLink, deltasDeg} = sample;
    assert(Number.isFinite(t) && (frames.length ? t > frames.at(-1).t : t === 0), 'Invalid sample time');
    for (const map of [compoundByLink, deltasDeg]) assert(map && typeof map === 'object' && !Array.isArray(map));
    const poses = composePose(model.rig, deltasDeg, compoundByLink);
    if (poses.status === 'infeasible') return {...poses, timeS: t};
    const checked = checkSupports(pins, poses, t);
    if (checked.status) return checked;
    frames.push({t, world: poses.world, ...checked});
  }
  return {status: 'solved', frames};
}
