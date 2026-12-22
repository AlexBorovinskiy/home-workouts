// Local tests require the actual source profile and raw lower blob. No B input.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {join,resolve} from 'node:path';
import {tmpdir} from 'node:os';
import {mkdtempSync,writeFileSync,truncateSync,rmSync} from 'node:fs';
import {sample} from '../engine-01-a-left-chain/timeline.mjs';
import {bytesFor,CLOCK} from '../engine-01-a-left-hip/input.mjs';
import {residual} from '../engine-01-a-left-knee/left.mjs';
import {checkClock} from './inputs.mjs';
import {roles,links,fromRight,solve} from './chain.mjs';
import {forecast,verify} from './source.mjs';
import {compareLower,compareArchive} from './check.mjs';
import {checkRoles} from './geometry.mjs';
import {localControls} from './controls.mjs';

const paths=[process.env.DRIVE,process.env.PUBLIC_JSON];
assert.ok(paths.every(Boolean),'set DRIVE and PUBLIC_JSON');
const [drive,dir]=paths.map(p=>resolve(p));
const f=await forecast(drive,dir);
const report='30c17f00298ce6b0aa4036e50cd11bd2e9dc28c36a1d434fd2513a16728cd80a';
const keySha='33dd013a4bc9e2fe3462df3929b76db855f414561f17551ba444db5176fbbc2c';

test('pinned producer, computed parent and sealed prediction before any target',async()=>{
  verify(f);
  assert.equal(f.reportSha256,report);
  assert.equal(f.report.keySha256,keySha);
  assert.equal(f.report.sampleSha256,'0e032d9466c1d15858e2a1bd702ae6c39efd195c14bf63c4e6795bc2ea4653dd');
  assert.equal(f.report.keyMatrices,1713);
  assert.deepEqual(f.report.tracks.map(r=>r.states),[286,286,286]);
  assert.equal(f.report.seekQueries,3447);
  assert.equal(f.report.intermediateFK,0);
  assert.equal(f.report.registeredFK,0);
  assert.throws(()=>{f.keys[0][0][0]=0;},TypeError);
  assert.throws(()=>{f.factors[1][2][0]=0;},TypeError);
  assert.throws(()=>{f.samples[600].world[2][0]=0;},TypeError);
  await assert.rejects(compareLower({...f},dir),/forecast-required/);
  await assert.rejects(compareArchive(f,{},'seek2','unused'),/comparison-source/);
  await assert.rejects(forecast(drive,dir,'extra'),/source-arguments/);
});

test('hold inclusive through 2.5 s, actual release, forward/reverse/permuted',async()=>{
  const held=f.samples.filter(s=>s.pose.held);
  assert.equal(held.length,6);
  assert.ok(held.every(s=>s.pose.index===285 && s.pose.u===0 &&
    s.world.every((a,j)=>a.every((v,n)=>Object.is(v,f.keys[285][j][n])))));
  const at=t=>f.samples.find(s=>s.pose.time===t).pose;
  assert.ok(!at(1.999999).held && at(2).held && at(2.5).held && !at(2.500001).held);
  assert.equal(at(2.500001).u,(2.500001-2.5)/(f.clock[286].t-2.5));
  for (const [i,field,v] of [[285,'holdUntil',undefined],[1,'t',f.clock[1].t+.000001],
      [150,'phase','ascent'],[280,'pelvisDropMm',0]]) {
    const wrong=f.clock.slice();
    wrong[i]={...wrong[i],[field]:v};
    await assert.rejects(checkClock(wrong,{frames:f.clock,clock:CLOCK}),/source-clock/);
    await assert.rejects(sample(wrong,f.keys),/clock/);
  }
});

test('no missing channel, nonfinite, stale or alternative source',async()=>{
  const g=await forecast(drive,dir);
  const i=135, t=f.clock[i].t, p=f.parents[i], v=f.factors[i];
  for (let j=0;j<4;j++) {
    const broken=f.right[i].slice();
    broken[j]=undefined;
    assert.throws(()=>fromRight(broken),/source-matrix/);
    broken[j]=f.right[i][j].slice();
    broken[j][13]=NaN;
    assert.throws(()=>fromRight(broken),/source-matrix/);
  }
  assert.throws(()=>solve(p,v.slice(1)),/three-locals/);
  assert.throws(()=>f.advance(i,t+1e-6,21,p,v),/key-time/);
  for (const q of [g.parents[i],p.slice(),f.parents[i+1],f.parents[570-i]]) {
    assert.throws(()=>f.advance(i,t,21,q,v),/computed-21/);
  }
  for (const slot of [0,22,23,40]) assert.throws(()=>f.advance(i,t,slot,p,v),/computed-21/);
  for (const w of [g.factors[i],v.slice(),f.factors[i-1],f.factors[570-i]]) {
    assert.throws(()=>f.advance(i,t,21,p,w),/source-locals/);
  }
  for (const [j,r] of links.entries()) {
    const parent=j?f.keys[i][j-1]:p, child=f.keys[i][j];
    const use=(slot,previous,row)=>f.consume(i,r.left,slot,previous,row);
    assert.equal(use(r.parent,parent,child),child);
    assert.throws(()=>use(r.parent===21?22:21,parent,child),/computed-link/);
    assert.throws(()=>use(r.parent,p.slice(),child),/computed-link/);
    for (const row of [child.slice(),g.keys[i][j],f.keys[570-i][j],solve(p,v)[j]]) {
      assert.throws(()=>use(r.parent,parent,row),/computed-link/);
    }
  }
});

test('role/side are independent of pose equality',()=>{
  const table=Array(160);
  for (const r of roles) for (const slot of [r.left,r.right]) {
    table[slot]={id:r.name+(slot===r.left?'-l':'-r'),geometry:r.name,
      group:r.left===21?'lower':'foot',mirrorZ:slot===r.left};
  }
  checkRoles(table);
  for (const slot of [0,2,3,4,21,23,24,25]) {
    for (const patch of [{mirrorZ:!table[slot].mirrorZ},{id:'x'},{geometry:'x'},{group:'x'}]) {
      const modified=table.slice();
      modified[slot]={...table[slot],...patch};
      assert.throws(()=>checkRoles(modified),/role-/);
    }
  }
  [table[23],table[24]]=[table[24],table[23]];
  assert.throws(()=>checkRoles(table),/role-/);
});

test('each local matters, including translation and single reflection',()=>{
  const stats=localControls(f);
  for (const r of links) {
    const s=stats[r.left];
    assert.ok(s.noMirror.maxAbs>1e-8 && s.fixedTranslation.maxOriginMm>0 && s.frozen.maxOriginMm>0);
    if (r.left!==23) assert.ok(s.bypass.maxOriginMm>0);
  }
  // A fixed local matches both ends, while the cycle must reject it.
  for (const [j] of links.entries()) for (const i of [0,570]) {
    const row=f.factors[i].slice();
    row[j]=f.factors[0][j];
    assert.equal(residual(solve(f.parents[i],row),f.keys[i]).maxAbs,0);
  }
});

test('lower comparison only after forecast, replay substitution and shifted 21',async()=>{
  const result=await compareLower(f,dir);
  assert.equal(result.referenceUnchanged,true);
  const {frames}=JSON.parse(bytesFor('lower',dir));
  let rejected=0;
  for (const [j,r] of links.entries()) {
    const s=result.bySlot[r.left];
    assert.deepEqual([s.keys.count,s.midpoints.count,s.probes.count],[571,570,8]);
    assert.equal(result.shift[r.left].count,1149);
    assert.ok(result.shift[r.left].minReplayGapMm>9.999999);
    for (const [i,k] of frames.entries()) {
      const parent=j?f.keys[i][j-1]:f.parents[i];
      assert.throws(()=>f.consume(i,r.left,r.parent,parent,k.bones_left[r.channel]),/computed-link/);
      rejected++;
    }
  }
  assert.equal(rejected,1713);
  for (const [i,k] of frames.entries()) {
    assert.throws(()=>f.advance(i,k.t,21,k.bones_left.tibia,f.factors[i]),/computed-21/);
  }
});

test('CLI refuses absent or substituted sources before any optional target',()=>{
  const tmp=mkdtempSync(join(tmpdir(),'engine01-foot-'));
  try {
    function failure(profile,folder,reason,afterSeal=false) {
      const args=['check.mjs','--seek2',join(tmp,'absent.zip'),'--drive',profile,'--source-dir',folder];
      const proc=spawnSync(process.execPath,args,{cwd:import.meta.dirname,encoding:'utf8'});
      assert.equal(proc.status,1);
      assert.equal(proc.stdout,'');
      const stages=proc.stderr.trim().split('\n').map(s=>JSON.parse(s));
      assert.deepEqual(stages.pop(),{blocked:true,reason,verdict:null});
      assert.equal(stages.length,afterSeal?1:0);
      if (afterSeal) {
        assert.equal(stages[0].stage,'forecast-frozen');
        assert.equal(stages[0].reportSha256,report);
        assert.equal(stages[0].keySha256,keySha);
      }
    }
    const bad=join(tmp,'bad.profile'), lower=join(tmp,'squat_frames_glideBs3par.json');
    failure(bad,dir,'profile-file-or-size');
    failure(drive,tmp,'lower-file-or-identity');
    writeFileSync(bad,'');
    truncateSync(bad,213463);
    writeFileSync(lower,'');
    truncateSync(lower,2943105);
    failure(bad,dir,'profile-identity');
    failure(drive,tmp,'lower-file-or-identity');
    failure(drive,dir,'file-or-size',true);
  } finally {
    rmSync(tmp,{recursive:true,force:true});
  }
});
