// The original replay supplies the external parent. Child deltas never use its world pose.
import {Matrix4, Vector3} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {clockDigest, digest, verifySource} from './archive.mjs';
import {QA160} from './importer.mjs';

const pins = {
  replay: '69deacda28a168d7d07e015e8d9882bb394ceaee33ac492a90e56aadc2840cae',
  clock: 'b77da7556469667d4b1221ef7d1b88c0cb2758b0534754010e0dd5ed893dfeb3',
  parent: 'eb8f73bab265c291bdc90ff49e2f969e373a1760d161242df72b3dac65421513',
  lower: 'faeaa581dd84ad8caebdfa7d514c1320e2cf4888076027dd8aaae10220191443',
  track: '3ad867c883b9e204d2612fe5b0e8061a47fc35e32deb63e060b43b9acf30e6fa',
  knee: '7fcacc9b0aaebb137390912db7d271d368662bdd2ac13ab1d29abe5ecab42406',
  tibia: 'cd6de060469c62fd8e71b2f5a04a543f43a6f2bb9a2c3af929a96e0d2bee2d4d'
};

function requirePair(ok, reason) {
  if (!ok) throw new Error(reason);
}

async function original(bytes, kind) {
  requirePair(bytes instanceof Uint8Array && await digest(bytes) === pins[kind], 'identity-' + kind);
  return JSON.parse(new TextDecoder('utf-8', {fatal:true}).decode(bytes));
}

// Authenticated producer 52660aa. Retain the clock and the two joint channels only.
export async function readProducer(bytes) {
  const lower = await original(bytes, 'lower');
  requirePair(lower.schema.name === 'claude-squat-frames/1' && lower.schema.timing_mode === 'path' &&
    lower.frames.length === 571, 'producer');
  const rows = lower.frames.map(f => {
    const flex = f.joints.knee_flex_deg, twist = f.joints.tibial_rotation_deg;
    requirePair(Number.isFinite(flex) && Number.isFinite(twist), 'joint-angles');
    return {t: f.t, phase: f.direction, pelvisDropMm: f.pelvis_drop_mm, holdUntil: f.hold_until, flex, twist};
  });
  requirePair(await clockDigest(rows) === pins.clock, 'producer-clock');
  return rows;
}

function vector(a) {
  requirePair(a?.length === 3 && a.every(Number.isFinite), 'producer-vector');
  return new Vector3().fromArray(a);
}

function unit(v) {
  requirePair(Number.isFinite(v.lengthSq()) && v.lengthSq() > 0, 'producer-axis');
  return v.normalize();
}

function rotateAt(axis, pivot, radians) {
  const m = new Matrix4().makeRotationAxis(axis, radians);
  return m.setPosition(pivot.clone().sub(pivot.clone().applyMatrix4(m)));
}

// #7898570620 and pair.py axial_direction. A version-specific producer direction,
// not an anatomical axis. Only the original ordered local Float32LE bytes qualify.
async function producerDirection(mesh) {
  const g = mesh.geometry, p = g.getAttribute('position'), xyz = p.array;
  requirePair(g.getIndex() === null && !g.userData.localReflectionZ && xyz instanceof Float32Array &&
    p.count === 459408 && p.itemSize === 3 &&
    await digest(new Uint8Array(xyz.buffer, xyz.byteOffset, xyz.byteLength)) === pins.tibia, 'donor-buffer');
  let min = Infinity, max = -Infinity;
  for (let i = 1; i < xyz.length; i += 3) {
    min = Math.min(min, xyz[i]);
    max = Math.max(max, xyz[i]);
  }
  const top = new Vector3(), bottom = new Vector3(), point = new Vector3();
  let nt = 0, nb = 0;
  for (let i = 0; i < xyz.length; i += 3) {
    if (xyz[i+1] > max - .03) { top.add(point.fromArray(xyz, i)); nt++; }
    if (xyz[i+1] < min + .03) { bottom.add(point.fromArray(xyz, i)); nb++; }
  }
  requirePair(nt && nb, 'donor-bands');
  return unit(unit(top.divideScalar(nt).sub(bottom.divideScalar(nb))));
}

async function recordedPair(input, data, files) {
  requirePair(input.sourceHash === pins.replay && data.sourceHash === pins.replay &&
    data.clockHash === pins.clock && data.initial.sha256 === QA160 && data.frames.length === 571 &&
    data.objects.length === 160, 'pair-source');
  for (const [slot, bone] of [[19,'femur'], [0,'tibia']]) {
    const m = input.meshes[slot];
    requirePair(m.id === bone + '-r' && m.geometry === bone && m.mirrorZ === false &&
      data.objects[slot].name === m.id, 'pair-slot');
  }
  requirePair(files?.track && files.knee && files.lower, 'donors-required');
  const track = await original(files.track, 'track');
  const report = await original(files.knee, 'knee');
  const rows = await readProducer(files.lower);
  const right = track.sides.r, first = right.meshes[0];
  requirePair(first.name === 'TIBIA' && first.id === 'TIBIA_RIGHT.stl' &&
    first.positionsSha256 === pins.tibia && first.triangles * 3 === 459408, 'atlas-slot');
  const zeros = right.motions.ankle.frames.filter(f => Math.abs(f.angle) < 1e-9);
  requirePair(zeros.length === 1 && zeros[0].angle === 0, 'atlas-zero');
  const bind = zeros[0].matrices[0]; // unique atlas zero, never a squat key
  const pivot = vector(report.sides.r.centerM), axis = unit(vector(report.sides.r.axis));
  const tax = await producerDirection(data.objects[0]);
  const packed = new Float64Array(571 * 16);
  const deltas = rows.map((key, index) => {
    const frame = data.frames[index];
    requirePair(key.t === frame.t && key.phase === frame.phase && key.holdUntil === frame.holdUntil &&
      key.pelvisDropMm === frame.pelvisDropMm && key.flex === frame.kneeFlexDeg, 'pair-clock');
    packed.set(frame.matrices[19], index * 16);
    const rf = rotateAt(tax, pivot, key.twist * Math.PI / 180)
      .multiply(rotateAt(axis, pivot, -key.flex * Math.PI / 180));
    return rf.invert().toArray();
  });
  requirePair(await digest(new Uint8Array(packed.buffer)) === pins.parent, 'parent-track');
  return {parent: 19, child: 0, parentId: 'femur-r', childId: 'tibia-r', bind, deltas, rows};
}

// Explicit straight reference for the robot's right thigh and shin cover.
// demo.mjs constructs the source by intersecting circles. Here use the cosine rule
// on the two declared link lengths and the scripted hip-to-ankle distance.
function demoPair(input, data) {
  const parent = input.meshes.findIndex(m => m.id === 'thigh-r');
  const child = input.meshes.findIndex(m => m.id === 'shin-r');
  requirePair(parent >= 0 && child >= 0 && data.frames.length === 33 && data.objects.length === 88,
    'demo-pair');
  const a = .454, b = .433;
  const pivot = new Vector3(0, -a/2, 0), axis = new Vector3(0, 0, 1);
  const bind = new Matrix4().makeTranslation(.04, -(a+b)/2 + .006, 0).toArray();
  const rows = data.frames.map(({t, holdUntil}) => ({t, holdUntil}));
  const deltas = rows.map(({t}) => {
    const elapsed = Math.min(t, 4.5 - t);
    const d = (1 - Math.cos(Math.PI * elapsed/2))/2;
    const length = Math.hypot(-.02 - .292*d, 1.001 - .422*d - .138);
    const angle = -Math.acos((length*length - a*a - b*b) / (2*a*b));
    return rotateAt(axis, pivot, angle).toArray();
  });
  return {parent, child, parentId:'thigh-r', childId:'shin-r', bind, deltas, rows};
}

export async function preparePair(input, data, files) {
  verifySource(input);
  requirePair(input.frames === data.frames && input.kind === data.kind &&
    await clockDigest(data.frames) === data.clockHash, 'pair-origin');
  if (input.kind === 'demo' && !files) return demoPair(input, data);
  requirePair(input.kind === 'seek2', 'unsupported-pair');
  return recordedPair(input, data, files);
}
