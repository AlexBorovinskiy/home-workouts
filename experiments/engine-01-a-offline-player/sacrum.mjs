// Shared offline source for the CLI and the browser. No replay, scene or target parameters.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {bindRig, composeMatrixPose} from '../../motion-core/kinematics.mjs';
import {clockDigest, digest} from './archive.mjs';
import {worldPlayback, worldSampler} from './importer.mjs';
import {weldSolver} from './weld.mjs';

const pins = {
  seek2: {
    scope:'verified-subset', keys:571, bytes:95275,
    profile:'ae36661f5f94fc11c7a230f39c9a29539089a5323a8b2a5ce77fdb81ac551326',
    fields:'0add097311d036e8d9aec86ab71b3751bf322d04b35146beb6d51bae1a41abef',
    clock:'b77da7556469667d4b1221ef7d1b88c0cb2758b0534754010e0dd5ed893dfeb3'
  },
  c05: {
    scope:'public-c05', keys:337, bytes:61244,
    profile:'4aad2087e53aa67a40ce1ab7941650fd534f5587397b7de21219bf94b66a4dd6',
    fields:'551e9ba8c0c446cb4538a36056ad59c38b2dcdc16ef6327735ce3970236ef354',
    clock:'46ab3d38030415a06c77055b3ec3ba889055ee267c3a19b2e524a230600cbfae'
  }
};
const decode = bytes => JSON.parse(new TextDecoder('utf-8', {fatal:true}).decode(bytes));

function need(ok, code) {
  if (!ok) throw new Error(code);
}

async function checkedSource(bytes, pin, provenance) {
  need(await digest(bytes) === pin.fields, 'sacrum-fields');
  const f = decode(bytes);
  need(f.sequence === 'pronation' && f.units === 'm,deg,s' && f.layout === 'column-major' &&
    f.axes === '+X forward,+Y up,+Z right' && JSON.stringify(f.edges) === JSON.stringify([
      ['ground_sacrum','ground','sacrum'], ['pelvis_sacrum','sacrum','pelvis']
    ]), 'sacrum-frame');
  need(f.clock.length === pin.keys && f.drive.length === pin.keys &&
    await clockDigest(f.clock) === pin.clock, 'sacrum-clock');
  return driver(f, standing(f), await weldSolver(), pin.fields, provenance);
}

// Only the pinned source fields can cross the original Node loader boundary.
export function parSource(bytes, provenance) {
  return checkedSource(new Uint8Array(bytes), pins.seek2, provenance);
}

export async function profileSource(kind, bytes) {
  need((kind === 'seek2' || kind === 'c05') && bytes instanceof Uint8Array, 'profile-required');
  const pin = pins[kind];
  need(bytes.byteLength === pin.bytes, 'profile-kind');
  const raw = new Uint8Array(bytes);
  need(await digest(raw) === pin.profile, 'profile-identity');
  const end = raw.indexOf(10), h = decode(raw.subarray(0, end));
  need(h.schema === 'engine-01/sacrum-profile/1' && h.kind === kind && h.scope === pin.scope &&
    h.driver === 'bc1de484daf7e1b9b53d05a3b77394178df01e7d' && h.inputSha === pin.fields, 'profile-header');
  return checkedSource(raw.subarray(end+1), pin, Object.freeze({scope:h.scope, profileSha:pin.profile}));
}

function immutable(m) {
  need(m.elements.every(Number.isFinite), 'sacrum-matrix');
  Object.freeze(m.elements);
  return Object.freeze(m);
}

const vec = values => new T.Vector3().fromArray(values);
const matrix = values => new T.Matrix4().fromArray(values);
const shift = v => new T.Matrix4().makeTranslation(v.x, v.y, v.z);

// c5c5f33 and 0dc44430. The common translation of the symmetry transform
// cancels around the archived right socket. At zero drop r5 adds no pitch.
function standing(f) {
  const socket = vec(f.socketM).applyMatrix4(matrix(f.pelvisRest).invert())
    .applyMatrix4(matrix(f.pelvisPlaced));
  const alignment = new T.Quaternion().setFromUnitVectors(vec(f.planeNormal).normalize(), new T.Vector3(0,0,1));
  return immutable(shift(vec(f.r5RightM)).multiply(new T.Matrix4().makeRotationFromQuaternion(alignment))
    .multiply(shift(socket.negate())).multiply(matrix(f.donorSacrum)));
}

function driver(f, reference, solveWeld, inputSha, provenance) {
  const clock = Object.freeze(f.clock.map(Object.freeze));
  const timeline = worldPlayback(T, [], clock); // Locate/hold only. Clock rows have no matrices.
  const interpolate = worldSampler(T);
  const issued = new WeakSet();
  const fromMid = shift(vec(f.r5MidM).negate());

  // c07s/build.py:73-79. Evaluate the adjacent producer keys on demand.
  function key(index) {
    const {midM, pitchDeg} = f.drive[index];
    const z = T.MathUtils.degToRad(f.r5PitchDeg - pitchDeg);
    return shift(vec(midM)).multiply(new T.Matrix4().makeRotationZ(z))
      .multiply(fromMid).multiply(reference).elements;
  }

  function sample(time) {
    need(arguments.length === 1, 'sacrum-no-override');
    need(Number.isFinite(time) && time >= 0 && time <= timeline.end, 'sacrum-time');
    const pose = Object.freeze(timeline.seek(time));
    const a = key(pose.index), b = pose.u ? key(pose.index + 1) : a;
    const world = immutable(interpolate(new T.Matrix4(), a, b, pose.u));
    const frame = Object.freeze({pose, world});
    issued.add(frame);
    return frame;
  }

  // A raw or copied matrix (including a numerically identical replay row) is not an input.
  function solve(frame, time) {
    need(arguments.length === 2 && issued.has(frame), 'sacrum-source');
    need(frame.pose.time === time, 'sacrum-desync');
    const {anchor, world} = solveWeld(frame.world);
    need(anchor !== frame.world && anchor.equals(frame.world) && world !== anchor, 'sacrum-core');
    return Object.freeze({pose:frame.pose, sacrum:immutable(anchor), pelvis:world});
  }
  return Object.freeze({sequence:f.sequence, reference, clock, inputSha, provenance, sample, solve});
}

// Isolated robot analogue. The analytic clock and commands use the constants of
// demo.mjs. No archive or donor profile is accepted for this rig.
export function robotSource() {
  const clock = [], drive = [];
  for (let i=0; i<=32; i++) {
    const elapsed = 2 * (Math.min(i,32-i)/16)**1.16;
    const d = (1 - Math.cos(Math.PI*elapsed/2))/2;
    const row = {t:i <= 16 ? elapsed : 4.5-elapsed, phase:i <= 16 ? 'descent' : 'ascent', pelvisDropMm:422*d};
    if (i === 16) row.holdUntil = 2.5;
    clock.push(row);
    drive.push({midM:[-.02-.292*d, 1.001-.422*d, 0], pitchDeg:T.MathUtils.radToDeg((.065+.62*d)*.35)});
  }
  const rig = bindRig([
    {id:'chassis', restWorld:new T.Matrix4().toArray()},
    {id:'pelvis', parentId:'chassis', restWorld:new T.Matrix4().makeTranslation(.014,-.008,0).toArray()}
  ]);
  function solve(world) {
    const solved = composeMatrixPose(rig, new Map([['chassis',world.toArray()]]));
    need(solved.status === 'solved' && solved.world.size === 2, 'robot-core');
    return {anchor:solved.world.get('chassis'), world:immutable(solved.world.get('pelvis'))};
  }
  return driver({sequence:'robot', clock, drive, r5MidM:[0,0,0], r5PitchDeg:0}, new T.Matrix4(),
    solve, null, Object.freeze({scope:'synthetic', profileSha:null}));
}
