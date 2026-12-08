import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {mkdir, mkdtemp, readFile, rename, rm, writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {dirname, join, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {Matrix4, Quaternion, Vector3} from '../opensim-lab/vendor/three-anatomy.mjs';
import {bindRig, composePose} from './kinematics.mjs';

function rotationVector(matrix) {
  const q = new Quaternion().setFromRotationMatrix(matrix).normalize();
  const v = new Vector3(q.x, q.y, q.z);
  const length = v.length();
  if (!length) return v;
  return v.multiplyScalar(2 * Math.atan2(length, Math.abs(q.w)) * (q.w < 0 ? -1 : 1) * 180 / Math.PI / length);
}

function compose(profile) {
  const links = Object.keys(profile.parents);
  const rig = bindRig(links.map(id => ({id, parentId: profile.parents[id], restWorld: profile.neutral[id]})));
  let maxSupportPositionMm = 0, maxSupportOrientationDeg = 0;
  const frames = profile.frames.map(({world, ...sample}) => {
    const compound = {};
    for (const node of rig.byId.values()) {
      const parentInverse = node.parent ? new Matrix4().fromArray(world[node.parent.id]).invert() : new Matrix4();
      const delta = parentInverse.multiply(new Matrix4().fromArray(world[node.id])).multiply(node.bind.clone().invert());
      compound[node.id] = {order: 'rotate-then-translate', pivotParentM: [0, 0, 0],
        rotvecParentDeg: rotationVector(delta).toArray(), translationParentM: delta.elements.slice(12, 15)};
    }
    const pose = composePose(rig, {}, compound);
    for (const id of profile.supports) {
      const relative = rig.byId.get(id).neutral.clone().invert().multiply(pose.world.get(id));
      maxSupportPositionMm = Math.max(maxSupportPositionMm, 1000 * new Vector3().setFromMatrixPosition(relative).length());
      maxSupportOrientationDeg = Math.max(maxSupportOrientationDeg, rotationVector(relative).length());
    }
    return {...sample, matrices: links.map(id => pose.world.get(id).toArray())};
  });
  const report = {status: 'solved', frames: frames.length, supports: profile.supports, maxSupportPositionMm,
    maxSupportOrientationDeg, maxStage2ClosureResidualMm: profile.maxStage2ClosureResidualMm,
    minFootPairGapMm: profile.minFootPairGapMm, peakDepthMm: Math.max(...frames.map(f => f.dropMm)),
    peakKneeDeg: Math.max(...frames.map(f => f.kneeDeg))};
  return {report, samples: {links, frames}};
}

export async function runProbe([data, excursion, destination, ...extra]) {
  assert(data && excursion && destination && !extra.length, 'Usage: solve.mjs --v5d DATA_ROOT FREE_TRUNK_KNEE_EXCURSION_DEG OUTPUT');
  const angle = Number(excursion);
  let result = {report: {status: 'infeasible', reason: 'free-trunk knee excursion must be between 1 and 16 degrees in this probe'}};
  const scratch = await mkdtemp(join(tmpdir(), 'v5d-'));
  const output = resolve(destination);
  await mkdir(dirname(output), {recursive: true});
  const staging = await mkdtemp(join(dirname(output), '.v5d-'));
  try {
    if (Number.isFinite(angle) && angle >= 1 && angle <= 16) {
      const worker = fileURLToPath(new URL('./v5d-profile.py', import.meta.url));
      execFileSync('python3', [worker, resolve(data), scratch, String(angle)], {
        cwd: dirname(dirname(worker)), stdio: ['ignore', 'inherit', 'inherit'],
        env: {PATH: process.env.PATH, HOME: process.env.HOME, OPENBLAS_NUM_THREADS: '1', OMP_NUM_THREADS: '1'},
      });
      const profile = JSON.parse(await readFile(join(scratch, 'profile.json')));
      result = profile.status === 'solved' ? compose(profile) : {report: profile};
    }
    if (result.samples) await writeFile(join(staging, 'world-samples.json'), JSON.stringify(result.samples));
    const report = JSON.stringify(result.report, null, 2);
    await writeFile(join(staging, 'run-report.json'), report + '\n');
    await rename(staging, output);
    console.log(report);
    if (result.report.status === 'infeasible') process.exitCode = 2;
  } finally {
    await rm(scratch, {recursive: true, force: true});
    await rm(staging, {recursive: true, force: true});
  }
}
