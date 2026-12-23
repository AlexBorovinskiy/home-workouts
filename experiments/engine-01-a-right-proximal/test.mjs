import {test} from 'node:test';
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {mkdtempSync,readFileSync,writeFileSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {pathToFileURL} from 'node:url';
import {Matrix4} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {error,inverse,mul,parent} from '../engine-01-a-left-hip/basis.mjs';
import {sample} from '../engine-01-a-left-chain/timeline.mjs';
import {forecast,verify,diagnostics} from './chain.mjs';
import {pins,lowerBytes,relative,track} from './inputs.mjs';
import {compareLower,compareArchive} from './compare.mjs';

const {PROFILE,LOWER,CHECK_C05,CHECK_PREVIEW,PUBLIC_JSON,DRIVE}=process.env;
assert.ok(PROFILE && LOWER,'set PROFILE and LOWER');
const c=await forecast(PROFILE,LOWER);
const matrix=a=>new Matrix4().fromArray(a);
const hash='0d1c08dcf3c8336d208c1f86a9765bcae836d5d010bd748915b2c0ac83069388';

test('frozen role 128 → 19 → 0, exact schedule, hold, return and release',async()=>{
  assert.equal(c.reportSha256,hash);
  assert.equal(c.report.hashes.bySlot[128],pins.role128);
  assert.equal(c.report.movingKneeTranslations,286);
  assert.equal(c.samples.length,1149);
  assert.ok(c.samples.every(s=>Object.isFrozen(s.world) && s.world.every(Object.isFrozen)));
  assert.ok(c.keys.every(k=>Object.isFrozen(k) && k.every(Object.isFrozen)));
  assert.deepEqual(c.keys[0],c.keys[570]);
  for (const s of c.samples.filter(s=>s.pose.time>=2 && s.pose.time<=2.5)) {
    assert.equal(s.pose.index,285);
    assert.equal(s.pose.u,0);
    assert.deepEqual(s.world,c.keys[285]);
  }
  const after=c.samples.find(s=>s.pose.time===2.500001);
  assert.ok(!after.pose.held && after.pose.index===285 && after.pose.u>0);
  for (const patch of [{holdUntil:2},{t:2.001},{phase:'ascent'},{pelvisDropMm:0}]) {
    const clock=c.clock.slice();
    clock[285]={...clock[285],...patch};
    await assert.rejects(sample(clock,c.keys),/^Error: clock$/);
  }
  assert.throws(()=>verify({...c}),/forecast-required/);
  await assert.rejects(forecast(PROFILE,LOWER,{}),/source-arguments/);
  await assert.rejects(compareArchive({...c},'seek2','missing'),/forecast-required/);
  await assert.rejects(compareLower({...c},'missing'),/forecast-required/);
});

test('two distinct role interventions, issued parent, wrong joint and local translation',async()=>{
  const s=await diagnostics(c);
  for (const name of ['wrongRole','roleCopy','equalWrite','foreign','stale','staleTime','duplicate',
    'wrongBasis','noLocal','leftOnlyUnchanged','rightShiftKeys']) assert.equal(s[name],571);
  assert.ok(s.maxTransfer<1e-12);
  assert.equal(s.stats.frozenTranslation.changed,569);
  assert.equal(s.stats.frozenTranslation.endpoints,0);
  for (const name of ['missingRoleConversion','nativeInsteadOfCT','nativeDescendant','doubleBake','rotationOnly'])
    assert.equal(s.stats[name].changed,571);
  const t=c.clock[285].t;
  assert.throws(()=>c.hip(285,t,c.right[284]),/pelvis-role/);
  assert.throws(()=>c.hip(285,2.25,c.right[285]),/hip-time/);
  assert.throws(()=>c.hip(285,t,c.right[285],{}),/hip-time/);
  const first=c.hip(0,0,c.right[0]), last=c.hip(570,4.5,c.right[570]);
  assert.ok(first.equals(last) && first!==last);
  assert.throws(()=>c.knee(570,4.5,first),/current-19/);
  verify(c);
});

test('after seal only, subtracting common translation has no effect on the source commands',()=>{
  const {frames}=JSON.parse(lowerBytes(LOWER));
  const shift=new Matrix4().makeTranslation(.18,-.73,.46);
  const locals=[];
  let gap=0;
  for (const {bones_right:{femur:f,tibia:t}} of frames) {
    const a=matrix(f), b=matrix(t);
    const k=relative(f,t);
    const moved=relative(mul(shift,a).elements,mul(shift,b).elements);
    assert.deepEqual(k.u,moved.u);
    locals.push(k.local);
    gap=Math.max(gap,error(matrix(k.local),mul(inverse(a),b)),error(matrix(k.local),matrix(moved.local)));
  }
  assert.ok(gap<1e-12);
  assert.equal(track(locals),c.report.local);
  assert.throws(()=>relative([],[]),/knee-layout/);
  const bad=matrix(frames[0].bones_right.femur).toArray();
  bad[12]=NaN;
  assert.throws(()=>relative(bad,frames[0].bones_right.tibia),/knee-finite/);
  verify(c);
});

test('same-producer lower, world playback, recorded parent refused',async()=>{
  const r=await compareLower(c,LOWER);
  assert.equal(r.independentTarget,false);
  assert.equal(r.referenceRejected,571);
  for (const j of [19,0]) {
    const x=r.bySlot[j];
    assert.deepEqual([x.keys.count,x.midpoints.count,x.probes.count],[571,570,8]);
    assert.ok([x.keys,x.midpoints,x.probes].every(v=>v.maxAbs<1e-8));
  }
});

test('CLI reads neither a target nor a comparator when the source is invalid',()=>{
  const dir=mkdtempSync(join(tmpdir(),'right-proximal-'));
  try {
    const mutate=(name,file)=>{
      const copy=readFileSync(file);
      copy[100]^=1;
      const path=join(dir,name);
      writeFileSync(path,copy,{mode:0o600});
      return path;
    };
    const missing=join(dir,'absent.zip');
    const monitor=join(dir,'monitor.mjs');
    // Record only attempts to touch this deliberately absent sentinel, without intercepting the result.
    writeFileSync(monitor,`import fs from 'node:fs';
import {syncBuiltinESMExports} from 'node:module';
for (const fn of ['lstatSync','statSync','readFileSync','openSync']) {
  const call=fs[fn];
  fs[fn]=function(...a){
    if(a[0]===process.env.SENTINEL) console.error(JSON.stringify({stage:'target-io'}));
    return call.apply(fs,a);
  };
}
syncBuiltinESMExports();`);
    function run(p,l,...mode) {
      const proc=spawnSync(process.execPath,['--import',pathToFileURL(monitor).href,
        'check.mjs','--profile',p,'--lower',l,...mode],
        {cwd:import.meta.dirname,encoding:'utf8',env:{...process.env,SENTINEL:missing}});
      assert.equal(proc.status,1);
      assert.equal(proc.stdout,'');
      return proc.stderr.trim().split('\n').map(s=>JSON.parse(s));
    }
    for (const [p,l,reason] of [
      [mutate('profile',PROFILE),LOWER,'profile-identity'],[PROFILE,mutate('lower',LOWER),'lower-identity'],
      [PROFILE,PROFILE,'file-alias']]) {
      const log=run(p,l,'--seek2',missing);
      assert.deepEqual(log,[{stage:'inputs',blocked:true,reason,verdict:null}]);
    }
    for (const mode of [['--producer'],['--source-only','--seek2',missing],['--seek2'],['--controls','--rotation']])
      assert.equal(run(PROFILE,LOWER,...mode)[0].reason,'arguments');
    const log=run(PROFILE,LOWER,'--seek2',missing);
    assert.deepEqual(log.map(l=>l.stage),['forecast-frozen','target-io','seek2']);
    assert.equal(log[0].reportSha256,hash);
    assert.equal(log[2].reason,'file-or-size');
  } finally {rmSync(dir,{recursive:true,force:true});}
});

test('pinned c05 objects and two independent pelvis swaps',{skip:CHECK_C05!=='1'},async()=>{
  const r=await compareArchive(c,'c05');
  assert.equal(r.geometry.positions,4);
  assert.equal(r.geometry.swapsRejected,2);
  assert.equal(r.bySlot,undefined);
});

test('read-only compatibility with the two roles and opposite branch in preview 24',
  {skip:CHECK_PREVIEW!=='1'},async()=>{
  assert.ok(PUBLIC_JSON && DRIVE);
  const {projectProfile,slots}=await import('../engine-01-a-24-preview/patella.mjs');
  const previous=await projectProfile(readFileSync(DRIVE));
  const before=track(previous.frames.flatMap(f=>f.matrices));
  // Only the opposite-side diagnostic uses its original r5 basis. No left input in forecast().
  const {forecast:opposite}=await import('../engine-01-a-left-hip/source.mjs');
  const {rows,reference}=await opposite(PROFILE,PUBLIC_JSON);
  const move=new Matrix4().makeTranslation(.01,0,0);
  for (const [i,r] of rows.entries()) {
    const prior=slot=>matrix(previous.frames[i].matrices[slots.indexOf(slot)]);
    assert.ok(prior(128).equals(c.right[i].world) && prior(127).equals(r.q.world));
    assert.ok(c.right[i].world.equals(r.p.world) && prior(40).equals(r.child));
    const shifted=parent('L',mul(move,r.q.world));
    const moved40=reference.link.solve(shifted,r.local);
    assert.ok(error(moved40,mul(move,prior(40)))<1e-12);
    assert.ok(reference.link.solve(r.q,r.local).equals(prior(40)));
    assert.throws(()=>reference.link.solve(parent('R',mul(move,r.p.world)),r.local),/parent-binding/);
  }
  assert.equal(track(previous.frames.flatMap(f=>f.matrices)),before);
  verify(c);
});
