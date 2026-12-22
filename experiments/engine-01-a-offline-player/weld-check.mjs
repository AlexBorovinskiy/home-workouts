// Diagnostics for sync-check.mjs only. No generated data are bundled in the player.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {clockDigest, digest} from './archive.mjs';
import {clockFixture} from './check.mjs';
import {worldPlayback} from './importer.mjs';
import {checkSampleClock} from './sync.mjs';
import {weldSolver} from './weld.mjs';

const samples = [1.999999,2,2.000001,2.25,2.499999,2.5,2.500001,2.55];
const fit = JSON.parse(readFileSync(new URL('../../unified-rig/pelvis-block.json',import.meta.url))).surfaceFit;

// Direct scalar arithmetic using the original rows, independent of Matrix4.set, bindRig and FK.
function forward(parent) {
  const h = fit.rotation.map((row,i) => [...row,fit.translationM[i]]);
  return Array.from({length:16}, (_, k) => {
    const c = k >> 2, i = k % 4;
    return parent[i]*h[0][c] + parent[4+i]*h[1][c] + parent[8+i]*h[2][c] + (c === 3 ? parent[12+i] : 0);
  });
}

// Reference time selection uses a linear scan. Re-evaluate the viewer's TRS independently.
function reference(a, b, u) {
  const left = new T.Matrix4().fromArray(a);
  if (!u || a.every((v,i) => v === b[i])) return left;
  const args = () => [new T.Vector3(),new T.Quaternion(),new T.Vector3()];
  const [p,q,s] = args(), [x,r,y] = args();
  left.decompose(p,q,s);
  new T.Matrix4().fromArray(b).decompose(x,r,y);
  return new T.Matrix4().compose(p.lerp(x,u),q.slerp(r,u),s.lerp(y,u));
}

function numericalAudit(frames, slots, at) {
  const metrics = {};
  function check(time, group) {
    const i = frames.findLastIndex(f => f.t <= time);
    const a = frames[i], b = frames[i+1] ?? a;
    const start = a.holdUntil ?? a.t;
    const u = time <= start ? 0 : (time-start)/(b.t-start);
    const {pose, live, outputs, stamp} = at(time);
    assert.ok(pose.time === time && pose.index === i && pose.u === u &&
      pose.held === (a.holdUntil !== undefined && time <= a.holdUntil), 'weld-clock');
    slots.forEach((slot,j) => {
      assert.ok(live[j].equals(reference(a.matrices[slot], b.matrices[slot], u)), 'weld-original');
    });
    const expected = forward(live[0].elements);
    const m = metrics[group] ??= {times:0, comparisons:0, translationMm:0, rotationMaxAbs:0, scalarMaxAbs:0};
    m.times++;
    for (const [j,output] of outputs.entries()) {
      const diff = output.elements.map((v,k) => v-live[j+1].elements[k]);
      const translationMm = 1000*Math.hypot(...diff.slice(12,15));
      const rotationMaxAbs = Math.max(...diff.slice(0,11).map(Math.abs));
      const scalarMaxAbs = Math.max(...expected.map((v,k) => Math.abs(v-output.elements[k])));
      // Numeric diagnostics from #7931480388 only, never an anatomical tolerance.
      assert.ok(translationMm < .01 && rotationMaxAbs < 1e-6 && scalarMaxAbs < 1e-12, 'weld-residual');
      if (stamp) {
        const error = stamp.errors[j];
        assert.ok(error.slot === 127+j && error.translationMm === translationMm &&
          error.rotationMaxAbs === rotationMaxAbs, 'weld-per-side');
      }
      m.comparisons++;
      m.translationMm = Math.max(m.translationMm,translationMm);
      m.rotationMaxAbs = Math.max(m.rotationMaxAbs,rotationMaxAbs);
      m.scalarMaxAbs = Math.max(m.scalarMaxAbs,scalarMaxAbs);
    }
  }
  frames.forEach((f,i) => {
    check(f.t,'keys');
    if (i+1 < frames.length) check((f.t + frames[i+1].t)/2,'temporalMidpoints');
  });
  for (const t of samples) check(t,'boundary');
  const bottom = frames.findIndex(f => f.holdUntil !== undefined);
  assert.ok(bottom > 0 && frames[bottom].holdUntil === 2.5, 'weld-hold');
  check((frames[bottom].holdUntil + frames[bottom+1].t)/2,'additionalMovingHalf');
  return metrics;
}

export function auditWeld(data, pair) {
  const slots = [107,127,128];
  return numericalAudit(data.frames, slots, time => {
    const pose = data.playback.seek(time);
    const stamp = pair.sample(pose,time);
    const w = stamp.pelvis;
    const exact = time === data.frames[pose.index].t;
    const knee = Boolean(pair.output && exact);
    assert.ok(pair.verify(pose) === stamp && w.external === 107 && w.body === 'pelvis' &&
      w.method === 'composeMatrixPose' && w.sampling === (exact ? 'key' : pose.held ? 'hold' : 'interpolated') &&
      stamp.bodyCount === 1 + Number(knee) && stamp.engineCount === 2 + Number(knee) &&
      stamp.sourceCount === 158 - Number(!!pair.output) && !!stamp.knee?.method === knee, 'weld-coverage');
    const [left,right] = pair.pelvisOutputs;
    assert.ok(left === pair.scene.children[127] && right === pair.scene.children[128] &&
      left.geometry !== right.geometry && left.matrix === right.matrix && Object.isFrozen(left.matrix.elements) &&
      left.visible && right.visible && left.matrix !== data.objects[127].matrix &&
      right.matrix !== data.objects[128].matrix, 'weld-single-body');
    return {pose, live:slots.map(slot => data.objects[slot].matrixWorld),
      outputs:[left.matrixWorld,right.matrixWorld], stamp:w};
  });
}

// Only run destructive controls on in-memory public objects. Never modify a source file.
export async function weldControls(data, pair) {
  const denied = [];
  function reject(name, fn, reason) {
    assert.throws(fn, e => e.message === reason, name);
    denied.push(name);
  }
  const solve = t => pair.sample(data.playback.seek(t),t);
  const t = 2.25, pose = data.playback.seek(t);
  const external = data.objects[107], target = data.objects[127];
  const [left,right] = pair.pelvisOutputs;
  solve(t);
  assert.ok(target.matrix.equals(data.objects[128].matrix) && left.matrix.equals(right.matrix));
  const actual = left.matrix.clone();
  // Check that the settled screen catches each counterfactual independently.
  const h = new T.Matrix4().set(...fit.rotation[0],fit.translationM[0], ...fit.rotation[1],fit.translationM[1],
    ...fit.rotation[2],fit.translationM[2], 0,0,0,1);
  const mm = h.clone();
  for (const i of [12,13,14]) mm.elements[i] *= 1000;
  for (const [label,wrong] of [
    ['translation-x1000', external.matrix.clone().multiply(mm)],
    ['reversed-order', h.clone().multiply(external.matrix)],
    ['inverse-mount', external.matrix.clone().multiply(h.clone().invert())],
    ['no-mount', external.matrix]
  ]) {
    const dp = wrong.elements.slice(12,15).map((v,k) => v - target.matrix.elements[k+12]);
    assert.ok(1000*Math.hypot(...dp) > .01, label);
    denied.push(label);
  }
  reject('hold-alpha', () => pair.sample({...pose,u:.1},t), 'time-desync');
  const shorter = clockFixture(data.frames);
  shorter[pose.index].holdUntil -= .1;
  reject('changed-hold', () => checkSampleClock(data.frames, shorter, pose, t), 'time-desync');
  const released = worldPlayback(T, [], shorter).seek(2.45);
  assert.ok(!released.held && released.u > 0);
  reject('early-release', () => pair.sample(released, released.time), 'time-desync');
  const recorded = external.matrix;
  external.matrix = data.objects[19].matrix;
  reject('parent-alias', () => pair.sample(pose,t), 'weld-binding-107');
  external.matrix = recorded;
  external.matrix.copy(data.objects[19].matrix);
  reject('parent-19', () => pair.sample(pose,t), 'weld-external-107');
  assert.ok(!left.visible && !right.visible);
  solve(t);
  const swap = key => { [left[key],right[key]] = [right[key],left[key]]; };
  for (const key of ['name','geometry']) {
    swap(key);
    reject('swapped-' + key, () => pair.verify(pose), 'weld-binding-127');
    swap(key);
  }
  const lp = left.geometry.getAttribute('position'), rp = right.geometry.getAttribute('position');
  const array = lp.array;
  lp.array = rp.array;
  reject('swapped-array', () => pair.verify(pose), 'weld-binding-127');
  lp.array = array;
  left.geometry.userData.localReflectionZ = true;
  reject('reflected-side', () => pair.verify(pose), 'weld-binding-127');
  left.geometry.userData.localReflectionZ = false;
  left.matrix = target.matrix;
  reject('target-fallback', () => pair.verify(pose), 'engine-substitution');
  solve(t);
  right.matrix = left.matrix.clone();
  reject('identical-clone', () => pair.verify(pose), 'engine-substitution');
  solve(t);
  // Deliberate local target-only error. Prediction and opposite side must not follow it.
  target.matrix.elements[12] += .01;
  const errors = pair.sample(pose,t).pelvis.errors;
  assert.ok(left.matrix.equals(actual) && right.matrix.equals(actual) &&
    Math.abs(errors[0].translationMm - 10) < .01 && errors[1].translationMm < .01, 'weld-target-leak');
  solve(0);
  await data.capture();
  return {denied, perturbedLeftMm:errors[0].translationMm, unchangedRightMm:errors[1].translationMm};
}

// A separate three-track arithmetic check. It never constructs, authenticates or opens a seek2 archive.
export async function publicTracks() {
  const url = new URL('../engine-01-a-c05-witness/witness.py',import.meta.url);
  assert.equal(await digest(readFileSync(url)), '5919d3f6c8d4e13b12f08f89bbf780e0b15ef0b285a0043d078aa852cbb0ae1d');
  const frames = JSON.parse(execFileSync('python3',['-I','-B','-c',`
import runpy, json
w = runpy.run_path('../engine-01-a-c05-witness/witness.py')
e = w['evidence']()
ref, motion, clock, *_ = w['tracks'](e, None)
world = w['forward'](w['standing'](e, None), ref, motion)
for f, m in zip(clock, world, strict=True):
    f['matrices'] = m.swapaxes(1, 2).reshape(3, 16).tolist()
print(json.dumps(clock, allow_nan=False))
`], {cwd:import.meta.dirname, stdio:['ignore','pipe','ignore'], maxBuffer:2000000}));
  const series = await digest(new Float64Array(frames.flatMap(f => f.matrices.flat())));
  const clock = await clockDigest(frames);
  assert.ok(frames.length === 571 && series === 'ce2067020b875f848947c874e0b6832d35d4d14e43dfecffed89331479a496db'
    && clock === 'b77da7556469667d4b1221ef7d1b88c0cb2758b0534754010e0dd5ed893dfeb3', 'public-tracks');
  const objects = [0,1,2].map(() => ({matrix:new T.Matrix4()}));
  const playback = worldPlayback(T,objects,frames), solve = await weldSolver();
  const weld = numericalAudit(frames,[0,1,2], time => {
    const pose = playback.seek(time);
    const live = objects.map(o => o.matrix);
    const {world} = solve(live[0]);
    return {pose, live, outputs:[world,world]};
  });
  return {scope:'public-c05-plus-producer-three-tracks-only', clock, series, weld, seek2Archives:0,
    renderedMeshes:0, fullRegisteredFK:0, verdict:null};
}
