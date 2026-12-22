// Opt-in Node driver. Neither a seek2 input nor an interactive player module.
import {execFileSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {clockDigest, digest} from './archive.mjs';
import {worldPlayback, worldSampler} from './importer.mjs';
import {weldSolver} from './weld.mjs';

const inputSha = '0add097311d036e8d9aec86ab71b3751bf322d04b35146beb6d51bae1a41abef';
const clockSha = 'b77da7556469667d4b1221ef7d1b88c0cb2758b0534754010e0dd5ed893dfeb3';
const pins = {
  './sacrum_input.py': '17b8ee31b68439a25f654280579a99e056d70f711b8f01ceeeaba742adfd2f52',
  '../engine-01-a-c05-witness/donor.py': 'bb6d8d741a0194527d4bf2360a8891fd4deb8e2cedb72b62738b33a7d642fff2',
  '../engine-01-a-c05-witness/witness.py': '5919d3f6c8d4e13b12f08f89bbf780e0b15ef0b285a0043d078aa852cbb0ae1d',
  '../engine-01-a-buffer-binding/binding.py': 'e616fd382aba9006b6c28f8449faa26b0bfa9fd25dc6019f03cdef016adddc85',
  '../../motion-core/kinematics.mjs': 'a5f3b7394efb4d3a91ca58b4060ab7b768ec623483bf53b103f3715d6759442b',
  '../../opensim-lab/vendor/three-anatomy.mjs': '100a695a1f790c119eb782ba37f86ff3fa5aefedda4dfec4b601973b14ba5f66',
  './weld.mjs': 'd250fba0c38f0d59cde1a5b32442fb4ef5ec23060e09f89dea4d8f14fa73a0fb',
  './importer.mjs': '3c52c974d92d147df28d64621563199cda345bdc5764d309b9ca1e705f11d9af',
  './archive.mjs': '64a908b5290715dbe87f3d6559a663e13ca5dd916b83e333b576790192abb8f0',
  './check.mjs': '585ab408ed0016705243a4e26b6644dec0e66edbff4f5477c7859e46ccd86ded',
  './rigfiles.mjs': '00fc10afcd7f42fc0aa30846cffc8f1816a4ad4596ce4f06e18e303040247737'
};

function need(ok, code) {
  if (!ok) throw new Error(code);
}

// The subprocess sees only the source paths. Its first line must match the
// *original* 08b5395 field digest in both modes. Never forward file/parse errors.
const readFields = `
import runpy, sys
m = runpy.run_path('sacrum_input.py')
try:
    if len(sys.argv) == 1:
        data = m['source_fields']()
    else:
        data = b'\\n'.join(m['subset_fields'](*sys.argv[1:]))
except m['w'].Reject as exc:
    sys.exit(str(exc).lower())
sys.stdout.buffer.write(data)
`;

async function fields(paths) {
  for (const [file, sha] of Object.entries(pins)) {
    need(await digest(readFileSync(new URL(file, import.meta.url))) === sha, 'sacrum-version');
  }
  let output;
  try {
    output = execFileSync('python3', ['-I','-B','-c', readFields, ...paths.map(p => resolve(p))],
      {cwd:import.meta.dirname, stdio:['ignore','pipe','pipe'], maxBuffer:160000});
  } catch (err) {
    const reason = err.stderr?.toString().trim();
    throw new Error(paths.length && /^[a-z0-9-]{1,48}$/.test(reason) ? reason : 'sacrum-input-unavailable');
  }
  const end = output.indexOf(10);
  need(paths.length ? end > 0 : end === -1, 'sacrum-input-mode');
  const bytes = paths.length ? output.subarray(0, end) : output;
  need(await digest(bytes) === inputSha, 'sacrum-fields');
  const provenance = paths.length ? JSON.parse(output.subarray(end+1)) : null;
  const f = JSON.parse(bytes);
  need(f.sequence === 'pronation' && f.units === 'm,deg,s' && f.layout === 'column-major' &&
    f.axes === '+X forward,+Y up,+Z right' && JSON.stringify(f.edges) === JSON.stringify([
      ['ground_sacrum','ground','sacrum'], ['pelvis_sacrum','sacrum','pelvis']
    ]), 'sacrum-frame');
  need(f.clock.length === 571 && f.drive.length === 571 && await clockDigest(f.clock) === clockSha,
    'sacrum-clock');
  return {f, provenance};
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

export async function createSacrumSource(mode, ...paths) {
  need(arguments.length === 0 || (mode === 'verified-subset' && [1,2].includes(paths.length) &&
    paths.every(p => typeof p === 'string' && p.length)), 'sacrum-no-override');
  const {f, provenance} = await fields(paths);
  const reference = standing(f);
  const clock = Object.freeze(f.clock.map(Object.freeze));
  const timeline = worldPlayback(T, [], clock); // Locate/hold only. Clock rows have no matrices.
  const interpolate = worldSampler(T), solveWeld = await weldSolver();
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
