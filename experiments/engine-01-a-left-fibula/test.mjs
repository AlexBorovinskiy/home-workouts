// Requires the real, already permitted source inputs. No mock archive or private B.
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {mkdtempSync,readFileSync,rmSync,writeFileSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {tmpdir} from 'node:os';
import {test} from 'node:test';
import {bytesFor,sha} from '../engine-01-a-left-hip/input.mjs';
import {projectProfile} from '../engine-01-a-left-preview/profile.mjs';
import {sample} from '../engine-01-a-left-chain/timeline.mjs';
import {trackHash} from '../engine-01-a-left-knee/left.mjs';
import {attachment,connect,forecast,transferControl,verifyChild} from './source.mjs';
import {checkFixed,compareArchive,compareLower} from './check.mjs';
import {checkRoles} from './geometry.mjs';

const {LEFT_PROFILE,ATLAS_TRACK,PUBLIC_JSON}=process.env;
assert.ok(LEFT_PROFILE && ATLAS_TRACK && PUBLIC_JSON,'set LEFT_PROFILE, ATLAS_TRACK and PUBLIC_JSON');
const drivePath=resolve(LEFT_PROFILE), atlasPath=resolve(ATLAS_TRACK), folder=resolve(PUBLIC_JSON);
const src=await forecast(drivePath,atlasPath);
const {advance,parents,drive,keys,samples,report}=src;
const lower=await compareLower(src,folder);
const {frames}=JSON.parse(bytesFor('lower',folder));
const same=(a,b)=>a.every((x,i)=>Object.is(x,b[i]));

test('independent donor placement required, one computed 21, a separate core result for 22',async()=>{
  const raw=readFileSync(atlasPath);
  assert.equal(src.mount.equalDonorRecords,true);
  assert.equal(src.mount.mountSha256,'ccc7977ae7987f37c2235e57c320a5142d6b58413825b6457a4a1c9fe469ac1c');
  assert.throws(()=>attachment(),/atlas-required/);
  assert.throws(()=>attachment(raw.subarray(1)),/atlas-required/);
  raw[Math.floor(raw.length/2)]^=1;
  assert.throws(()=>attachment(raw),/atlas-identity/);
  assert.throws(()=>connect(drive),/attachment-required/);
  assert.throws(()=>connect(drive,{...src.mount}),/attachment-required/);
  assert.throws(()=>connect({...drive},src.mount),/profile-required/);
  const bad=readFileSync(drivePath);
  bad[bad.length-8]^=1;
  await assert.rejects(projectProfile(bad),/profile-identity/);
  assert.ok([src,src.report,src.mount,parents,keys,samples].every(Object.isFrozen));
  assert.equal(src.reportSha256,sha(JSON.stringify(report)));
  assert.equal(report.keySha256,trackHash(keys));
  assert.equal(report.keySha256,report.parentSha256);
  assert.equal(report.sampleSha256,trackHash(samples.slice(571).map(s=>s.world[0])));
  assert.equal(keys.length,571);
  for (const [i,row] of keys.entries()) {
    verifyChild(src,i,row);
    assert.ok(Object.isFrozen(row) && row!==parents[i] && same(row,parents[i]));
  }
  assert.throws(()=>{keys[0][0]=0;},TypeError);
  assert.throws(()=>{samples[571].world[0][0]=0;},TypeError);
});

test('reject foreign/stale/recorded parents, 23 and 40, and silent replay even at equal poses',async()=>{
  const other=await projectProfile(readFileSync(drivePath));
  for (const [i,k] of drive.frames.entries()) {
    const j=(i+570)%571, alt=other.frames[i].matrices[4], left=frames[i].bones_left;
    assert.ok(same(alt,parents[i]) && alt!==parents[i]);
    for (const wrong of [parents[j],alt,k.matrices[3],left.talus,left.femur,left.tibia,
      Object.freeze(parents[i].slice()),undefined]) {
      assert.throws(()=>advance(i,k.t,21,wrong),/computed-21/);
    }
    for (const role of [23,40,22,0]) assert.throws(()=>advance(i,k.t,role,parents[i]),/parent-role/);
    assert.throws(()=>advance(i,drive.frames[j].t,21,parents[i]),/key-time/);
    assert.throws(()=>advance(i,k.t,21,parents[i],left.fibula),/key-required/);
    for (const wrong of [left.fibula,parents[i],keys[j],Object.freeze(keys[i].slice())]) {
      assert.throws(()=>verifyChild(src,i,wrong),/computed-22/);
    }
  }
  assert.ok(same(parents[0],parents.at(-1)));
  assert.throws(()=>advance(285,2.5,21,parents[285]),/key-time/);
  assert.throws(()=>advance(571,4.5,21,parents[570]),/key-required/);
  await assert.rejects(compareLower({...src},folder),/forecast-required/);
  await assert.rejects(compareArchive(src,{...lower},'seek2','absent'),/lower-required/);
});

test('locked lower, distinct effective-term check, and isolated +10 mm at all keys',()=>{
  assert.equal(lower.effectiveFixed.count,571);
  assert.equal(lower.slot22.keys.count,571);
  assert.equal(lower.slot22.midpoints.count,570);
  assert.equal(lower.slot22.probes.count,8);
  assert.ok(['keys','midpoints','probes'].every(k=>lower.slot22[k].maxAbs<1e-8));
  assert.notEqual(report.keySha256,lower.slot22.referenceSha256);
  const t=frames.map(k=>k.bones_right.tibia), f=frames.map(k=>k.bones_right.fibula.slice());
  f[285][12]+=.001;
  assert.throws(()=>checkFixed(t,f),/producer-excursion/);
  const c=lower.control;
  assert.ok(c.count===571 && c.maxShiftErrorMm<1e-9 && c.minStaleMm>9.999999 && c.maxStaleMm<10.000001);
  const alsoShifted=keys.map(row=>{const moved=row.slice(); moved[12]+=.01; return moved;});
  assert.throws(()=>transferControl(src,alsoShifted),/stale-replay/);
  assert.equal(report.keySha256,trackHash(keys));
  assert.equal(report.parentSha256,trackHash(parents));
});

test('world playback only, 571 + 570 + 8, forward/reverse/permuted, inclusive hold, return',async()=>{
  assert.equal(report.seekQueries,3447);
  assert.equal(samples.length,1149);
  assert.equal(new Set(samples.map(s=>s.pose.time)).size,1149);
  assert.equal(report.intermediateFK,0);
  const probes=samples.slice(1141);
  assert.ok(same(samples[571+285].world[0],keys[285]));
  assert.ok(probes.every((s,i)=>same(s.world[0],keys[285])===(i>=1 && i<=4)));
  assert.ok(probes[4].pose.time===2.5 && probes[4].pose.held && probes[5].pose.u>0);
  assert.equal(samples.filter(s=>s.pose.held).length,6);
  assert.ok(same(samples[0].world[0],samples[570].world[0]));
  for (const [i,bad] of [[285,{holdUntil:undefined}],[286,{t:drive.frames[286].t+.0001}],
    [33,{phase:'other'}],[108,{pelvisDropMm:0}]]) {
    const clock=drive.frames.slice();
    clock[i]={...clock[i],...bad};
    await assert.rejects(sample(clock,keys.map(row=>[row])),/clock/);
  }
});

test('separate instance identities independent of coincident motion',()=>{
  const roles=Array(160);
  for (const [r,id] of [[0,'tibia'],[1,'fibula']]) for (const slot of [r,r+21]) {
    roles[slot]={id:id+(slot===r?'-r':'-l'),geometry:id,mirrorZ:slot!==r,group:'lower'};
  }
  checkRoles(roles);
  for (const patch of [{id:'tibia-l'},{id:'fibula-r'},{geometry:'talus'},{mirrorZ:false},{group:'foot'}]) {
    const wrong=roles.slice();
    wrong[22]={...wrong[22],...patch};
    assert.throws(()=>checkRoles(wrong),/slot-22/);
  }
  for (const slot of [21,23,40]) {
    const bad=roles.slice();
    [bad[slot],bad[22]]=[bad[22],bad[slot]];
    assert.throws(()=>checkRoles(bad),/slot-2[12]/);
  }
});

test('real CLI pins the source before lower and refuses absent/invalid inputs without fallback',()=>{
  const tmp=mkdtempSync(join(tmpdir(),'fibula-'));
  const run=args=>spawnSync(process.execPath,['check.mjs',...args],{cwd:import.meta.dirname,encoding:'utf8'});
  const input=['--drive',drivePath,'--atlas',atlasPath], ref=['--source-dir',folder];
  const missing=join(tmp,'absent');
  try {
    const source=run(['--source-only',...input]);
    assert.equal(source.status,0);
    const first=JSON.parse(source.stdout);
    assert.equal(first.reportSha256,src.reportSha256);
    assert.ok(first.lower===null && first.archive===null && first.seek2BKeys===0);
    const checked=run(['--lower',...input,...ref]);
    assert.equal(checked.status,0);
    const second=JSON.parse(checked.stdout);
    assert.equal(second.reportSha256,first.reportSha256);
    assert.equal(second.lower.slot22.referenceSha256,lower.slot22.referenceSha256);
    assert.ok(second.archive===null && second.seek2BKeys===0);
    const sealed=JSON.parse(checked.stderr);
    assert.equal(sealed.stage,'forecast-frozen');
    assert.equal(sealed.reportSha256,src.reportSha256);
    function blocked(args,reason,afterSeal) {
      const runBad=run(args), lines=runBad.stderr.trim().split('\n').map(s=>JSON.parse(s));
      assert.equal(runBad.status,1);
      assert.equal(runBad.stdout,'');
      assert.equal(lines.length,afterSeal?2:1);
      if (afterSeal) assert.deepEqual(lines[0],sealed);
      assert.deepEqual(lines.at(-1),{blocked:true,reason,verdict:null});
    }
    const fake=join(tmp,'invalid'), target=['--seek2',missing];
    writeFileSync(fake,Buffer.alloc(readFileSync(atlasPath).length));
    blocked([...target,'--drive',drivePath,...ref],'atlas-required',false);
    blocked([...target,'--drive',drivePath,'--atlas',fake,...ref],'atlas-identity',false);
    blocked([...target,'--drive',drivePath,'--atlas',join(tmp,'no-mount'),...ref],'atlas-unavailable',false);
    blocked([...target,'--drive',fake,'--atlas',atlasPath,...ref],'drive-unavailable',false);
    writeFileSync(join(tmp,'squat_frames_glideBs3par.json'),Buffer.alloc(2943105));
    blocked([...target,...input,'--source-dir',tmp],'lower-identity',true);
    blocked([...target,...input,...ref],'file-or-size',true);
    blocked(['--seek2',fake,...input,...ref],'file-or-size',true);
  } finally {
    rmSync(tmp,{recursive:true,force:true});
  }
});
