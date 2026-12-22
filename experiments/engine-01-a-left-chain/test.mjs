import {test} from 'node:test';
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {Matrix4} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {bytesFor,sha} from '../engine-01-a-left-hip/input.mjs';
import {fixed} from '../engine-01-a-left-hip/basis.mjs';
import {solveKey,trackHash} from '../engine-01-a-left-knee/left.mjs';
import {forecast,diagnostics} from './chain.mjs';
import {compareLower,compareB} from './check.mjs';
import {sample,slots} from './timeline.mjs';

const {LOCAL_PROFILE:profile,PUBLIC_JSON:folder} = process.env;
assert.ok(profile && folder,'Set and export LOCAL_PROFILE and PUBLIC_JSON (including r5) before invoking the tests.');
const args = ['--profile',profile,'--source-dir',folder];
const equal = (a,b)=>a.every((x,j)=>Object.is(x,b[j]));
let chain,second;
const parse = JSON.parse;
try {
  // The authenticated JSON blobs include both sides. No original table may reach the decoder.
  JSON.parse = function(data,...rest) {
    if (/"bones_(left|right)"/.test(String(data))) throw new Error('whole-bone-table');
    return parse(data,...rest);
  };
  chain = await forecast(profile,folder);
  second = await forecast(profile,folder);
} finally {
  JSON.parse = parse;
}
const {hip,keys,advance,samples,report,reportSha256} = chain;
const {clock,rows} = hip;

test('authenticated profile to 107, roles 127/128, computed 40 and computed 21 before comparison',async()=>{
  assert.equal(reportSha256,sha(JSON.stringify(report)));
  assert.equal(reportSha256,second.reportSha256);
  assert.equal(report.keySha256,trackHash(keys.flat()));
  assert.equal(report.sampleSha256,trackHash(samples.slice(571).flatMap(s=>s.world)));
  assert.equal(report.bySlot[40],hip.report.hashes.childSha256);
  assert.equal(report.bySlot[21],'01d4657060377d3aaaef5d479c1c44351d261a8a1a0344794097491c953bb638');
  assert.equal(keys.length,571);
  for (const [i,key] of keys.entries()) {
    const r = rows[i];
    assert.ok(key[0]===r.sacrum.elements && key[1]===r.q.world.elements &&
      key[2]===r.p.world.elements && key[3]===r.child.elements);
    assert.ok(Object.isFrozen(key) && key.every(Object.isFrozen));
    assert.ok(equal(advance(i,clock[i].t,r.q,r.child),key[4]));
    assert.ok(key.every((m,j)=>equal(m,samples[i].world[j])));
  }
  assert.throws(()=>{keys[12][4][0]=1;},TypeError);
  await assert.rejects(compareLower({...chain},folder),/unsealed-chain/);
  await assert.rejects(compareB({...chain},'unavailable'),/unsealed-chain/);
  const result = await compareLower(chain,folder);
  for (const slot of [40,21]) {
    const {keys,midpoints,probes} = result[slot];
    assert.deepEqual([keys.count,midpoints.count,probes.count],[571,570,8]);
    assert.ok([keys,midpoints,probes].every(g=>g.maxAbs<1e-12));
  }
});

test('each 21 consumes the authentic 40 of precisely this source, role and key',()=>{
  const target = JSON.parse(bytesFor('lower',folder)).frames;
  for (const [i,r] of rows.entries()) {
    const next=(i+1)%571, sameValue=second.hip.rows[i], t=clock[i].t;
    assert.ok(r.p.world.equals(r.q.world) && r.child.equals(sameValue.child));
    for (const q of [r.p,{...r.q},sameValue.q,rows[next].q]) {
      assert.throws(()=>advance(i,t,q,r.child),/role-127/);
    }
    const recorded = fixed(new Matrix4().fromArray(target[i].bones_left.femur));
    for (const child of [fixed(r.child.clone()),sameValue.child,rows[next].child,recorded,undefined]) {
      assert.throws(()=>advance(i,t,r.q,child),/computed-40/);
    }
    if (i!==285) {
      const returnPose = rows[570-i].child;
      assert.ok(r.child.equals(returnPose));
      assert.throws(()=>advance(i,t,r.q,returnPose),/computed-40/);
    }
    assert.throws(()=>advance(i,clock[next].t,r.q,r.child),/key-time/);
    assert.throws(()=>advance(i,t,r.q,r.child,recorded),/key-arguments/);
  }
  assert.throws(()=>advance(285,2.25,rows[285].q,rows[285].child),/key-time/);
  // The original external-parent check must not have become an epsilon test.
  const b = target[285].bones_right;
  assert.throws(()=>solveKey({rightFemur:b.femur,rightTibia:b.tibia,external:rows[285].child.toArray()}),
    /external-left|lower-matrix/);
});

test('isolated 127 displacement, wrong mirrors, stale 40 and arbitrary world relocation reach the tibia',async t=>{
  const d = await diagnostics(chain);
  const {shiftCheck,badHip,badKnee,transportedPlane,fixedPlane} = d;
  assert.equal(shiftCheck.bypassRejected,571);
  assert.ok(shiftCheck.originTransferErrorMm<1e-9);
  for (const segment of ['femur','tibia']) {
    assert.ok(shiftCheck[segment].maxAbs<1e-12 && transportedPlane[segment].maxAbs<1e-12);
    assert.equal(fixedPlane[segment].detected,571);
  }
  for (const fault of [badHip.femur,badHip.tibia,badKnee]) {
    assert.ok(fault.endsMax<1e-12 && fault.detected===569 && fault.maxOriginMm>1);
  }
  assert.equal(trackHash(keys.flat()),report.keySha256);
  await assert.rejects(compareLower(d,folder),/unsealed-chain/);
  t.diagnostic(JSON.stringify(d));
});

test('one hold-aware time for all five objects, at keys and world-only samples',async()=>{
  assert.equal(samples.length,1149);
  assert.equal(report.seekQueries,3447);
  assert.equal(report.intermediateFK,0);
  assert.equal(new Set(samples.map(s=>s.pose.time)).size,1149);
  for (const {pose,world} of samples) {
    const t=pose.time;
    const i=clock.findLastIndex(k=>k.t<=t); // independent linear search
    const from=clock[i].holdUntil??clock[i].t;
    const u=t<=from?0:(t-from)/(clock[i+1].t-from);
    assert.ok(i===pose.index && u===pose.u && pose.held===(t>=2 && t<=2.5));
    for (const [j,m] of world.entries()) {
      const left=keys[i][j],right=keys[Math.min(i+1,570)][j];
      if (!u) assert.ok(equal(m,left));
      for (const n of [12,13,14]) assert.ok(Math.abs(m[n]-((1-u)*left[n]+u*right[n]))<1e-12);
    }
    assert.equal(world.length,slots.length);
  }
  for (const [i,edit] of [[285,{holdUntil:undefined}],[30,{t:clock[30].t+.0001}],[286,{phase:'descent'}]]) {
    const times = clock.slice();
    times[i] = {...times[i],...edit};
    await assert.rejects(sample(times,keys),/clock/);
  }
});

function invoke(...argv) {
  const x = spawnSync(process.execPath,['check.mjs',...argv],
    {cwd:import.meta.dirname,encoding:'utf8',timeout:60000});
  assert.ok(!x.error);
  return {status:x.status,out:x.stdout && JSON.parse(x.stdout),
    log:x.stderr.trim().split('\n').filter(Boolean).map(s=>JSON.parse(s))};
}
test('CLI source-first ordering, no automatic profile, no archive fallback',()=>{
  const expected=invoke('--source-only',...args);
  assert.ok(!expected.status && !expected.log.length && !expected.out.lower && !expected.out.seek2);
  assert.equal(expected.out.reportSha256,reportSha256);
  const lower=invoke('--lower',...args);
  assert.ok(!lower.status && lower.out.lower[21].keys.count===571 && lower.out.seek2BKeys===0);
  assert.ok(lower.log.length===1 && lower.log[0].stage==='forecast-frozen' &&
    lower.log[0].reportSha256===reportSha256 && lower.log[0].keySha256===report.keySha256);
  for (const bad of [['--source-only','--git'],['--lower',...args,'--external','40'],
    ['--seek2','test.mjs','--profile','chain.mjs','--source-dir',folder]]) {
    const result=invoke(...bad);
    assert.ok(result.status===1 && !result.out && result.log.length===1 && result.log[0].blocked);
  }
  const bad=invoke('--seek2','test.mjs',...args); // harmless wrong-size local file
  assert.ok(bad.status===1 && !bad.out && bad.log.length===2 && bad.log[1].reason==='file-or-size');
  assert.deepEqual(bad.log[0],lower.log[0]);
});
