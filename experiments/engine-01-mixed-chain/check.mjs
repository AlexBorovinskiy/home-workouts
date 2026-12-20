// Opt-in synthetic compatibility check. Run from the repository root with Node.
import assert from 'node:assert/strict';
import {bindRig, composeMatrixPose, composePose, composeWorldSample} from '../../motion-core/kinematics.mjs';

// Each group is a column. Translation is in metres. See README for the point maps
// used to derive the constants independently of bindRig and forward kinematics.
const rest = {
  base: [0,1,0,0, -1,0,0,0, 0,0,1,0, .25,-.5,1,1],
  arm:  [0,0,-1,0, -1,0,0,0, 0,1,0,0, 0,.25,.75,1],
  tip:  [0,0,-1,0, 0,-1,0,0, -1,0,0,0, -.5,1,.625,1],
};
const recorded = {
  base: [1,0,0,0, 0,0,1,0, 0,-1,0,0, 1,.25,-.5,1],
  arm:  [0,1,0,0, -1,0,0,0, 0,0,1,0, .5,.5,-.5,1],
  tip:  [1,0,0,0, 0,0,-1,0, 0,1,0,0, .375,.5,.375,1],
};
const zero = {
  base: recorded.base,
  arm: [0,1,0,0, 0,0,1,0, 1,0,0,0, 1.75,.5,-.25,1],
  tip: [0,0,-1,0, -1,0,0,0, 0,1,0,0, 2.625,.5,-.125,1],
};
const negative = { // cos(q) = 4/5, sin(q) = -3/5
  base: recorded.base,
  arm: [0,1,0,0, .6,0,.8,0, .8,0,-.6,0, 2.1,.5,-.7,1],
  tip: [-.6,0,-.8,0, -.8,0,.6,0, 0,1,0,0, 2.875,.5,-1.125,1],
};
const links = [
  {id: 'base', restWorld: rest.base},
  {id: 'arm', parentId: 'base', restWorld: rest.arm},
  {id: 'tip', parentId: 'arm', restWorld: rest.tip},
];
const hinge = {id: 'turn', pivotParentM: [.25,-.5,.125], axisParent: [0,0,1], limitsDeg: [-90,90]};
const replay = bindRig(links);
const articulated = bindRig([links[0], {...links[1], hinge}, links[2]]);

function close(label, actual, expected) {
  assert.equal(actual.length, expected.length, label);
  const error = Math.max(...expected.map((v, i) => Math.abs(v - actual[i])));
  assert(error < 1e-12, `${label} max absolute error ${error}`);
  return error;
}

function checkWorld(label, pose, expected) {
  assert.equal(pose.status, 'solved', label);
  assert.deepEqual([...pose.world.keys()], Object.keys(expected), label);
  const error = Math.max(...Object.entries(expected).map(([id, matrix]) =>
    close(`${label} / ${id}`, pose.world.get(id).elements, matrix)));
  console.log(`solved  ${label}  max |Δelement| = ${error}`);
}

function rejects(label, run, reason) {
  const detail = reason instanceof RegExp ? {message: reason} : reason;
  assert.throws(run, {code: 'ERR_ASSERTION', ...detail}, label);
  console.log(`reject  ${label}`);
}

// Always use the parent from the same world sample as the child.
function delta(node, world) {
  const local = world.get(node.id).clone();
  if (node.parent) local.premultiply(world.get(node.parent.id).clone().invert());
  return local.multiply(node.bind.clone().invert()).toArray();
}

console.log('Pinned motion-core APIs');
const sample = composeWorldSample(replay, recorded);
checkWorld('composeWorldSample / hinge-free', sample, recorded);
const deltas = new Map([...replay.byId].map(([id, node]) => [id, delta(node, sample.world)]));
const base = deltas.get('base'), tip = deltas.get('tip');
close('base Δ', base, [0,0,-1,0, 1,0,0,0, 0,-1,0,0, 1.5,1.25,-.25,1]);
close('arm Δ', deltas.get('arm'), [0,1,0,0, -1,0,0,0, 0,0,1,0, -.25,-.75,0,1]);
close('tip Δ', tip, [0,-1,0,0, 1,0,0,0, 0,0,1,0, -.5,.25,.125,1]);
const outer = new Map([['base', base], ['tip', tip]]);
const turn = {turn: 90};
checkWorld('composeMatrixPose / all matrices', composeMatrixPose(replay, deltas), recorded);
checkWorld('composeMatrixPose / omitted arm defaults to identity', composeMatrixPose(replay, outer), zero);
checkWorld('composeMatrixPose / extra JS angle argument ignored', composeMatrixPose(replay, outer, turn), zero);
checkWorld('composeMatrixPose / duplicate pairs keep last', composeMatrixPose(replay, [['arm', tip], ...deltas]), recorded);
const noHinges = /Matrix samples require a rig without scalar hinges/;
rejects('composeMatrixPose / hinge even with disjoint matrices', () => composeMatrixPose(articulated, outer), noHinges);
rejects('composeMatrixPose / hinge even with no matrices', () => composeMatrixPose(articulated, []), noHinges);
rejects('composeWorldSample / hinge', () => composeWorldSample(articulated, recorded), noHinges);

const scalar = composePose(articulated, turn);
assert.equal(scalar.status, 'solved');
close('scalar Δ', delta(articulated.byId.get('arm'), scalar.world), deltas.get('arm'));
// Explicit rotation vectors only for this native API control. No matrix fitting.
const a = 120 / Math.sqrt(3);
const compound = (rotvecParentDeg, translationParentM) => ({
  order: 'rotate-then-translate', pivotParentM: [0,0,0], rotvecParentDeg, translationParentM,
});
const ends = {base: compound([a,a,-a], [1.5,1.25,-.25]), tip: compound([0,0,-90], [-.5,.25,.125])};
checkWorld('composePose / scalar + disjoint compounds', composePose(articulated, turn, ends), recorded);
checkWorld('composePose / omitted scalar defaults to zero', composePose(articulated, {}, ends), zero);
checkWorld('composePose / compound instead of scalar', composePose(articulated, {},
  {...ends, arm: {...compound([0,0,90], [0,0,0]), pivotParentM: hinge.pivotParentM}}), recorded);
rejects('composePose / zero scalar + compound on same link',
  () => composePose(articulated, {turn: 0}, {arm: ends.tip}), /Conflicting or unknown link: arm/);
rejects('composePose / scalar without registered hinge', () => composePose(replay, turn), /Invalid joint delta: turn/);
rejects('composePose / raw array as compound', () => composePose(articulated, turn, {base}),
  {operator: 'deepStrictEqual', expected: ['order', 'pivotParentM', 'rotvecParentDeg', 'translationParentM']});
// A Map has no enumerable string entries here. A solved status alone is insufficient.
assert.deepEqual(composePose(articulated, turn, outer).world, scalar.world);
assert.notDeepEqual(scalar.world.get('base').elements, recorded.base);
console.log('solved  composePose / scalar alone and scalar + matrix Map coincide (Map ignored)');
const impossible = composePose(articulated, {turn: 180});
assert.deepEqual(impossible, {status: 'infeasible', violations: [
  {code: 'angle-limit', jointId: 'turn', requestedDeg: 180, excessDeg: 90},
]});
console.log('infeasible  composePose / scalar outside limits, no world');

// Test-only handoff for exactly this chain. Check each ID before inserting it.
// The final FK pass receives one explicit Δ for every link.
function mixed(rows) {
  const sources = new Map();
  for (const row of rows) {
    const [id] = row;
    assert(replay.byId.has(id), `Unknown link: ${id}`);
    assert(!sources.has(id), `Duplicate source: ${id}`);
    sources.set(id, row);
  }
  function read(id, kind) {
    const row = sources.get(id);
    assert(row, `Missing source: ${id}`);
    assert(row.length === 3 && row[1] === kind, `Expected ${kind} only: ${id}`);
    return row[2];
  }
  const rootDelta = read('base', 'matrix'), tipDelta = read('tip', 'matrix'), qRad = read('arm', 'qRad');
  assert(Number.isFinite(qRad), 'Invalid qRad: arm');
  // SI → legacy m/deg/s once, only at composePose. Preserve its limit failure.
  const joint = composePose(articulated, {turn: qRad * 180 / Math.PI});
  if (joint.status !== 'solved') return joint;
  const arm = delta(articulated.byId.get('arm'), joint.world);
  return composeMatrixPose(replay, [['base', rootDelta], ['arm', arm], ['tip', tipDelta]]);
}

console.log('Synthetic matrix → scalar → matrix handoff');
const root = ['base', 'matrix', base], end = ['tip', 'matrix', tip];
const angle = qRad => ['arm', 'qRad', qRad];
const rows = qRad => [root, angle(qRad), end];
for (const [qRad, expected] of [[Math.PI / 2, recorded], [0, zero], [Math.atan2(-3,4), negative]]) {
  const pose = mixed(rows(qRad));
  checkWorld(`q = ${qRad} rad`, pose, expected);
  // The final rig has no hinge, so its reported residual cannot test closure.
  const arm = pose.world.get('arm').elements;
  const pivot = [0,1,2].map(i => arm[12+i] - .375*arm[i] - .75*arm[4+i] - .5*arm[8+i]);
  close('pivot in world (m)', pivot, [1.25,.125,-1]);
}
const identity = [1,0,0,0, 0,1,0,0, 0,0,1,0, 0,0,0,1];
checkWorld('changed base only / explicit identity Δ', mixed([end, angle(Math.PI / 2), ['base','matrix',identity]]), {
  base: rest.base,
  arm: [0,0,-1,0, 0,-1,0,0, -1,0,0,0, .25,-1,.75,1],
  tip: [0,1,0,0, 1,0,0,0, 0,0,-1,0, -.625,-1.125,.75,1],
});
// Inside the pinned rigidity tolerance. A fit to a rotation vector would lose this term.
const epsilon = 2 ** -26;
const measured = [...tip];
measured[1] -= epsilon;
checkWorld('changed tip only / near-rigid Δ preserved', mixed([root, angle(Math.PI / 2), ['tip','matrix',measured]]), {
  ...recorded, tip: [1+epsilon,0,0,0, 0,0,-1,0, 0,1,0,0, .375+epsilon/8,.5,.375,1],
});
assert.deepEqual(mixed(rows(Math.PI)), impossible);
console.log('infeasible  out-of-range q, no fallback');
rejects('two matrices on tip', () => mixed([...rows(0), end]), /Duplicate source: tip/);
rejects('matrix and zero scalar on arm', () => mixed([...rows(0), ['arm','matrix',deltas.get('arm')]]),
  /Duplicate source: arm/);
rejects('two scalars on arm', () => mixed([...rows(0), angle(1)]), /Duplicate source: arm/);
rejects('missing base', () => mixed([angle(0), end]), /Missing source: base/);
rejects('missing arm', () => mixed([root, end]), /Missing source: arm/);
rejects('missing tip', () => mixed([root, angle(0)]), /Missing source: tip/);
rejects('wrong arm source', () => mixed([root, ['arm','matrix',deltas.get('arm')], end]), /Expected qRad only: arm/);
rejects('extra value in scalar row', () => mixed([root, [...angle(0), tip], end]), /Expected qRad only: arm/);
rejects('unknown link', () => mixed([...rows(0), ['extra','matrix',tip]]), /Unknown link: extra/);
rejects('null angle', () => mixed(rows(null)), /Invalid qRad: arm/);
rejects('non-finite angle', () => mixed(rows(NaN)), /Invalid qRad: arm/);
rejects('missing matrix payload', () => mixed([root, angle(0), ['tip','matrix',null]]), /Invalid matrix: tip/);
rejects('non-rigid replay', () => mixed([root, angle(0), ['tip','matrix',tip.map(x => x * 2)]]),
  /Expected proper rigid matrix: tip/);
console.log('PASS synthetic mixed chain');
