import assert from 'node:assert/strict';
import {test} from 'node:test';
import {Vector3, Matrix4} from '../opensim-lab/vendor/three-anatomy.mjs';
import {contact} from '../experiments/soft-contact/contact.mjs';
import {runSoftContactMotion, softCompressionAtProgress} from './ct-soft-contact-motion.mjs';

const sides = ['r', 'l'];
const zones = ['heel', 'mt1', 'mt5'];
const polygon = [[-.02, -.14], [.2, -.14], [.2, .14], [-.02, .14]];

function fixture({driftMm = 0, patellaAt = Infinity, availableLiftMm = 18, soleDropMm = 0} = {}) {
  const regions = sides.flatMap(side => zones.map((zone, i) => {
    const id = `${side}-${zone}`;
    return {id, bone: id, side, zone, normal: [0, -1, 0], thickness: .01,
      maxCompression: zone === 'heel' ? .5 : .45,
      vertices: [[i * .08, 0, side === 'r' ? .1 : -.1], [i * .08 + .005, 0, side === 'r' ? .12 : -.12]]};
  }));
  const compression = Object.fromEntries(regions.map(({id}) => [id, .2]));
  const point = p => new Vector3(...p);
  const initialQ = Array(13).fill(0);
  const poseVector = (q, knee, lean) => ({q, knee, lean, root: q.slice(0, 3).map(x => x / 1000),
    legs: {r: [], l: []}, r: {knee, liftMm: q[1] + knee.r}});
  const pose = poseVector(initialQ, {r: 0, l: 0}, 0);
  const allBoneTargets = () => [[.01, .01, .1], [.09, .01, .1], [.17, .01, .1]].map(point);
  const contexts = Object.fromEntries(sides.map(side => [side,
    {contact: allBoneTargets, targets: allBoneTargets(), subRange: [-15, 20]},
  ]));
  const getContact = (rig, fractions, floor) => contact(regions,
    Object.fromEntries(regions.map(({id}) => [id, new Matrix4().makeTranslation(
      rig.knee.r > 0 ? driftMm * .001 : 0,
      .008 + (rig.liftMm - (rig.knee.r > 0 ? soleDropMm : 0)) * .001, 0).toArray()])), fractions, floor);
  const inspect = rig => ({crossHits: [],
    balance: {supportPolygonXZ: polygon, proxies: [{point: [.08, .9, 0]}], worstMarginMm: 90},
    legs: Object.fromEntries(sides.map(side => [side, {hipAllowed: true, hits: [],
      maxLandmarkErrorMm: 1000 * Math.max(...contexts[side].contact(rig)
        .map((p, i) => p.distanceTo(contexts[side].targets[i]))),
      sampledBoneMinRelativeToLandmarkPlaneMm: 8}]))});
  const solveMotion = (knee, _seed, previous) => {
    const v = [...initialQ, 0];
    v[1] = -knee.r;
    return {v, bounds: v.map((x, i) => [-50, i === 1 ? previous[1] + availableLiftMm : 50])};
  };
  return {selected: {pose, floorY: 0, compression}, regions, getContact, contexts, point, solveMotion, poseVector,
    inspect, kneeCaps: rig => rig.knee.r >= patellaAt ? ['r'] : [], capture: (rig, index) => ({knee: rig.knee, index}),
    targetKneeDeg: 5};
}

test('compression is smooth, bounded, and repeatable on descent and ascent', () => {
  const {regions, selected: {compression}} = fixture();
  const profile = {heel: .5, mt1: -.5, mt5: .02};
  assert.deepEqual(softCompressionAtProgress(regions, compression, profile, 0), compression);
  const midpoint = softCompressionAtProgress(regions, compression, profile, .5);
  const end = softCompressionAtProgress(regions, compression, profile, 1);
  assert.equal(midpoint['r-heel'], .35);
  assert.equal(end['r-heel'], .5);
  assert.equal(end['r-mt1'], 0);
  assert.ok(Math.abs(end['r-mt5'] - .22) < 1e-10);
});

test('qualified contact can drive a shallow round trip while preserving the original rig context', async () => {
  const input = fixture();
  const originals = Object.fromEntries(sides.map(side => [side, {...input.contexts[side]}]));
  const motion = await runSoftContactMotion(input);
  assert.equal(motion.status, 'shallow-round-trip');
  assert.equal(motion.depthMm, 5);
  assert.equal(motion.peakKneeDeg, 5);
  assert.equal(motion.profile.id, 'constant');
  assert.deepEqual(motion.frames.map(frame => frame.kneeExcursionDeg), [0, 2.5, 5, 2.5, 0]);
  assert.deepEqual(motion.frames.at(-1).variables, motion.frames[0].variables);
  assert.deepEqual(motion.frames.at(-1).track.knee, motion.frames[0].track.knee);
  assert.ok(motion.frames.every(frame => frame.regionChecks.every(row => row.driftMm === 0)));
  assert.ok(motion.frames.every(frame => frame.activeSupportIds.length === 6 && frame.activeWorstMarginMm > 0));
  assert.deepEqual(input.contexts, originals);
});

test('a failed independent ascent can use an exactly retraced, rechecked return', async () => {
  const input = fixture();
  const solveDescent = input.solveMotion;
  input.solveMotion = (knee, seed, previous, _balance, _initial, _target, _step, direction) =>
    direction < 0 ? null : solveDescent(knee, seed, previous);
  const motion = await runSoftContactMotion(input);
  assert.equal(motion.returnedToStanding, true);
  assert.equal(motion.returnMethod, 'checked-kinematic-retrace');
  assert.deepEqual(motion.frames.map(frame => frame.kneeExcursionDeg), [0, 2.5, 5, 2.5, 0]);
  assert.deepEqual(motion.frames[3].variables, motion.frames[1].variables);
  assert.deepEqual(motion.frames[3].regionChecks, motion.frames[1].regionChecks);
  assert(motion.trials[0].attempts.every(row => row.phase !== 'retrace' || row.accepted));
});

test('retries classify drift, floor penetration, and patella crossing before accepting motion', async () => {
  for (const [fixtureOptions, gate] of [[{driftMm: 6}, 'support'],
    [{availableLiftMm: -2.5, soleDropMm: 4}, 'softFloor'], [{patellaAt: .1}, 'joints'],
    [{soleDropMm: -1.5}, 'activeSupport']]) {
    const motion = await runSoftContactMotion(fixture(fixtureOptions));
    assert.equal(motion.status, 'standing-only', gate);
    assert.equal(motion.frames.length, 1, gate);
    assert.ok(motion.trials.flatMap(trial => trial.attempts).every(({alternatives}) =>
      alternatives.length > 0 && alternatives.every(candidate => !candidate.gates[gate])), gate);
  }
});

test('search skips motion when no existing standing fit qualified', async () => {
  assert.deepEqual(await runSoftContactMotion({selected: null}),
    {status: 'no-qualified-standing-fit', frames: [], attempts: []});
});
