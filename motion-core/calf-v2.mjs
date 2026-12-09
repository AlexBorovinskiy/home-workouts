import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {mkdtemp, readFile, writeFile, rename, rm, mkdir} from 'node:fs/promises';
import {join, resolve, dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import {tmpdir} from 'node:os';
import {Vector3} from '../opensim-lab/vendor/three-anatomy.mjs';
import {bindRig, composeWorldSample} from './kinematics.mjs';

const parents = {forefoot: null, calcaneus: 'forefoot', talus: 'calcaneus', tibia: 'talus',
  fibula: 'tibia', femur: 'tibia', phalanges: 'forefoot',
  toe_1: 'forefoot', toe_2: 'forefoot', toe_3: 'forefoot', toe_4: 'forefoot', toe_5: 'forefoot'};
const sides = ['right', 'left'];
const readJson = async path => JSON.parse(await readFile(path, 'utf8'));

export function checkPhase(row, i) {
  assert.equal(row.t, i / 40);
  const middle = i >= 10 && i < 150;
  assert.equal(row.phase, middle ? 'rise_hold_lower' : i < 10 ? 'stance' : 'return');
  assert.deepEqual([...row.expected].sort(), middle ? ['FL','FR'] : ['FL','FR','HL','HR']);
}

export async function runCalf([source, fixture, offset, dest, ...extra]) {
  assert(source && fixture && dest && !extra.length, 'Usage: --calf-v2 CLAUDE_EXPERIMENT TRAINER_JSON COM_AHEAD_MM NEW_OUTPUT');
  const ahead = Number(offset);
  if (!offset.trim() || !Number.isFinite(ahead) || ahead < 0 || ahead > 60) {
    console.log(JSON.stringify({status:'infeasible', reason:'v2 forefoot target outside 0..60 mm'}));
    process.exitCode = 2;
    return;
  }
  const scratch = await mkdtemp(join(tmpdir(), 'calf-v2-'));
  const output = resolve(dest);
  await mkdir(dirname(output), {recursive:true});
  const stage = await mkdtemp(join(dirname(output), '.calf-'));
  try {
    const rows = (await readJson(fixture)).rows;
    assert.equal(rows.length, 161);
    rows.forEach(checkPhase);
    const root = resolve(source);
    execFileSync('python3', [fileURLToPath(new URL('./calf-profile.py', import.meta.url)), root, scratch], {
      cwd:root, env:{PATH:process.env.PATH, HOME:process.env.HOME, OPENBLAS_NUM_THREADS:'1',
        FIXTURE:resolve(fixture), OUT:join(scratch,'profile.json'), MTP_MODE:'highgear', FOREFOOT_LEVEL:'1',
        COM_AHEAD_MM:String(ahead)}, stdio:['ignore','ignore','inherit']});
    const profile = await readJson(join(scratch,'profile.json'));
    const control = await readJson(join(root,'results/calf_raise_v2.json'));
    const heel = await readJson(join(scratch,'heel.json'));
    const fore = control.summary.mtp_axis_world.point;
    const links = [], rigs = {}, anchors = {};
    for (const side of sides) {
      const neutral = control.rows[0]['bones_' + side];
      rigs[side] = bindRig(Object.entries(parents).map(([id,parentId]) => ({id,parentId,restWorld:neutral[id]})));
      anchors[side] = {};
      for (const [id, p] of [['forefoot',fore],['calcaneus',heel]]) {
        const world = new Vector3(...p);
        if (side === 'left') world.z *= -1;
        anchors[side][id] = {world, local:world.clone().applyMatrix4(rigs[side].byId.get(id).neutral.clone().invert())};
      }
      links.push(...Object.keys(parents).map(id => side + '/' + id));
    }
    let maxSupportMm = 0, maxControlMatrixError = 0, peakHeelMm = 0;
    assert.equal(profile.rows.length, rows.length);
    const frames = profile.rows.map((row,i) => {
      checkPhase(row,i);
      const matrices = [];
      for (const side of sides) {
        const pose = composeWorldSample(rigs[side],row['bones_' + side]);
        for (const [id,matrix] of pose.world) {
          const values = matrix.toArray();
          matrices.push(values);
          const baseline = control.rows[i]['bones_' + side][id];
          maxControlMatrixError = Math.max(maxControlMatrixError,...values.map((v,j) => Math.abs(v-baseline[j])));
        }
        for (const [id,{local,world}] of Object.entries(anchors[side])) {
          const current = local.clone().applyMatrix4(pose.world.get(id));
          if (id === 'forefoot' || i < 10 || i >= 150) maxSupportMm = Math.max(maxSupportMm,1000*current.distanceTo(world));
          if (id === 'calcaneus') peakHeelMm = Math.max(peakHeelMm,1000*(current.y-world.y));
        }
      }
      return {t:row.t,phase:row.phase,expected:row.expected,anklePfDeg:row.ankle_pf_solved_deg,matrices};
    });
    assert.deepEqual(frames[0].matrices,frames.at(-1).matrices);
    assert(maxSupportMm < 1e-6, 'Required support landmark drift');
    if (ahead === 5) assert(maxControlMatrixError < 1e-6, 'v2 control mismatch');
    const peak = profile.rows.reduce((best,row) => row.fixture.pitch > best.fixture.pitch ? row : best);
    const report = {status:'solved',frames:frames.length,comAheadMm:ahead,peakHeelMm,
      peakPitchAnklePfDeg:peak.ankle_pf_solved_deg,maxSupportMm,maxControlMatrixError,upstreamTests:profile.tests};
    await writeFile(join(stage,'world-samples.json'),JSON.stringify({links,frames}));
    await writeFile(join(stage,'run-report.json'),JSON.stringify(report,null,2)+'\n');
    await rename(stage,output);
    console.log(JSON.stringify(report));
  } finally {
    await rm(stage,{recursive:true,force:true});
    await rm(scratch,{recursive:true,force:true});
  }
}
