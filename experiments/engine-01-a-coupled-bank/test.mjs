// No real correction file, release switch, saved prediction or reference.
// This is a decoder/seal boundary check, not the 18 perturbation experiment.
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {existsSync,mkdtempSync,readFileSync,readdirSync,rmSync,statSync,symlinkSync,writeFileSync}
  from 'node:fs';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {Matrix4} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {sha} from '../engine-01-a-upper-integration/profile.mjs';
import {openBank,seal} from '../engine-01-a-par-body/bank.mjs';
import {instant,need,pins} from '../engine-01-a-par-body/contract.mjs';
import {synthetic,checkSignal} from '../engine-01-a-routing18/signals.mjs';
import {COUPLED_BYTES,checkHeader} from './decoder.mjs';
import {checkClocks,provenance,matchHeader} from './binding.mjs';
import {authenticate,build} from './inlet.mjs';
import {checkPorts,layout,project,validateRows} from './project.mjs';
import {forecast} from './forecast.mjs';
import {readInput,outputLocation,writeNew} from './local.mjs';

const cli=fileURLToPath(new URL('check.mjs',import.meta.url));
const dir=fileURLToPath(new URL('.',import.meta.url));
let cliRejects=0, schemaRejects=0;

function boundary(temp) {
  const file=name=>join(temp,name);
  const missing=file('none'),small=file('short'),wrong=file('not-json');
  const output=file('must-not-exist.bank'),badLink=file('alias');
  writeFileSync(small,'inlet test');
  writeFileSync(wrong,Buffer.alloc(COUPLED_BYTES));
  symlinkSync(wrong,badLink);
  function deny(input,reason,extra=[],save=output) {
    // Even the A input is absent. A premature open changes the error code.
    const args=['--source-only','--coupled',input,'--par-bank',missing+'-A','--save-bank',save,...extra];
    const child=spawnSync(process.execPath,[cli,...args],{cwd:temp,encoding:'utf8'});
    const result=JSON.parse(child.stderr);
    need(child.status===1 && child.stdout==='' && result.blocked && result.reason===reason &&
      !result.targetRead && result.seek2BKeys===0 && result.predictedKeys===0 &&
      result.verdict===null && !existsSync(output) && !child.stderr.includes(temp),'cli-failure');
    cliRejects++;
  }
  deny(missing,'coupled-file');
  deny(temp,'coupled-file');
  deny(small,'coupled-size');
  deny(wrong,'coupled-identity');
  deny(badLink,'coupled-file');
  deny(wrong,'file-alias',[],wrong);
  deny(wrong,'arguments',['--seek2',missing]);
  deny(wrong,'arguments',['--synthetic-only']);
  deny(wrong,'arguments',['--sha256',sha(readFileSync(wrong))]);
  need(readFileSync(wrong).equals(Buffer.alloc(COUPLED_BYTES)),'source-edited');

  const text=Buffer.from('PRIVATE IO CHECK ONLY'), dest=file('marker');
  assert.throws(()=>outputLocation(wrong),/output-exists/);
  if (existsSync(resolve(dir,'../../.git'))) {
    assert.throws(()=>outputLocation(join(dir,'bad-output')),/output-in-git/);
  }
  const handle=outputLocation(dest);
  try {
    assert.throws(()=>writeNew(handle,text,'wrong'),/save-digest/);
    need(!existsSync(dest),'early-write');
    writeNew(handle,text,sha(text));
    assert.throws(()=>writeNew(handle,text,sha(text)),{code:'EEXIST'});
  } finally {handle.close();}
  need(readFileSync(dest).equals(text) && !(statSync(dest).mode&0o077) &&
    !readdirSync(temp).some(p=>p.endsWith('.tmp')),'publication');
}

function metadata() {
  const proof=provenance();
  // Incomplete test envelope only, never serialized and never passed to decode.
  const stub={schema:'shoulder01.coupled/1',kind:'sensitivity',sourceCommit:proof.binding.generator,
    baseReplaySha256:pins.par,inputs:proof.inputs,balance:'TEST',frames:[],
    assumptions:['TEST','TEST','rhythm gain 1 x (TEST)','TEST','TEST','TEST']};
  checkHeader(stub);
  matchHeader(stub,proof);
  for (const patch of [{sourceCommit:'unknown'},{baseReplaySha256:seal.sha256},{kind:'neutral'},
    {inputs:{...stub.inputs,builder:'unknown'}},{gain:1},{assumptions:['TEST']},
    {assumptions:Array(6).fill('TEST')}]) {
    const obj={...stub,...patch};
    assert.throws(()=>{checkHeader(obj);matchHeader(obj,proof);},/^(Error: )?(payload-|input-|assumptions|manifest-)/);
    schemaRejects++;
  }
}

// Digital sentinel, deliberately discontinuous and nonphysical. No file,
// no production header. Equal arm values use distinct arrays as in JSON.
function marker(f,i) {
  const matrix=n=>new Matrix4().makeTranslation(i===285?n*1000:0,0,0).toArray();
  const arm=n=>({C:matrix(7*n),S:matrix(8*n),H:matrix(9*n),radius:matrix(9*n),
    ulna:matrix(9*n),K:matrix(9*n)});
  return {...instant(f),trunkDeg:0,lumbarFlexDeg:0,delta:{T:matrix(1),L1:matrix(1),L2:matrix(2),
    L3:matrix(3),L4:matrix(4),L5:matrix(5),L:arm(-1),R:arm(1)}};
}

async function internal(path) {
  const raw=readInput(path,seal.size,'par-bank');
  const bank=await openBank(raw), base=layout(bank);
  const bad=Buffer.from(raw);
  bad[bad.length-1]^=1;
  await assert.rejects(openBank(bad),/bank-identity/);
  const lab=synthetic(bank.frames);
  checkSignal(lab);
  await assert.rejects(authenticate(lab),/coupled-size/);
  await assert.rejects(authenticate(raw),/coupled-size/);
  await assert.rejects(build(lab,raw),/unverified-coupled/);
  await assert.rejects(build({kind:'verified-coupled/1'},raw),/unverified-coupled/);
  assert.throws(()=>layout({roles:bank.roles,frames:bank.frames}),/unverified-bank/);
  await checkClocks(bank.frames);
  const changed=bank.frames.map(instant);
  changed[286].t+=.001;
  await assert.rejects(checkClocks(changed),/clock/);

  const clock=bank.frames, rows=clock.map(marker);
  // This checks only the new nested JSON → port boundary. Do not rerun
  // the previously accepted asymmetric marker suite.
  const ports=validateRows(clock,rows,base.names)[285].ports;
  for (const [u,v] of [['L.H','L.radius'],['T','L1']]) {
    need(ports[u]!==ports[v] && ports[u].every((n,j)=>n===ports[v][j]),'equal-port-test');
    const swapped={...ports,[u]:ports[v],[v]:ports[u]};
    assert.throws(()=>checkPorts(rows[285].delta,swapped,base.names),/port-identity/);
  }
  const negatives=[
    [0,r=>r.delta.R.H[12]=.001,/world-closure/],
    [1,r=>r.t+=.001,/paired-clock/],
    [1,r=>r.phase='ascent',/paired-clock/],
    [1,r=>r.pelvisDropMm+=1,/paired-clock/],
    [285,r=>delete r.holdUntil,/row-fields/],
    [285,r=>r.holdUntil=2.49,/paired-clock/],
    [285,r=>delete r.delta.R.radius,/side-fields/],
    [285,r=>r.delta.L.K=r.delta.L.ulna,/port-coverage/],
    [285,r=>r.delta.R.K[7]=1,/world-layout/],
    [285,r=>r.delta.L.C[0]*=-1,/world-layout/],
    [285,r=>r.delta.L.H[0]=NaN,/side-fields/],
    [285,r=>r.delta.R.H[4]=.1,/world-rigidity/],
    [285,r=>r.delta.T[0]=2,/delta-rigid/],
    [285,r=>r.delta.R.S=r.delta.T.slice(),/missing-relative/],
    [570,r=>r.delta.L.K[12]=1,/world-return/],
    [570,r=>r.lumbarFlexDeg+=1,/paired-return/]
  ];
  assert.throws(()=>validateRows(clock,rows.slice(1),base.names),/key-count/);
  for (const [i,edit,code] of negatives) {
    const wrong=rows.slice();
    wrong[i]=marker(clock[i],i);
    edit(wrong[i]);
    assert.throws(()=>validateRows(clock,wrong,base.names),code);
  }

  // Do not run another per-channel experiment. Check the connection to
  // the strict A bank and the 45 untouched columns at the actual query times.
  const experiment=await project(bank,rows);
  const {cells,sums}=forecast(bank,experiment);
  need(sums.keySha256!==seal.keySha256 && sums.forecastSha256!==seal.forecastSha256 &&
    cells.length===571*160*16*8,'internal-only');
  for (const [i,key] of experiment.keys.entries()) for (const k of base.upper) {
    need((key.matrices[k][12]!==clock[i].matrices[k][12])===(i===285),'marker-time');
  }
  // Neither a successful unsealed calculation nor its bytes convey authority.
  await assert.rejects(build(experiment,raw),/unverified-coupled/);
  await assert.rejects(authenticate(cells),/coupled-size/);
  await assert.rejects(openBank(cells),/bank-input/);
  need(sha(raw)===seal.sha256,'changed-input');
  return {scope:'internal-only',cliRejects,schemaRejects,rowRejects:1+negatives.length,equalPortSwaps:2,
    parBankSha256:seal.sha256,mapSha256:base.map.sha256,lowerSha256:sums.lowerSha256,
    testKeys:571,midpoints:570,probes:8,protectedChecks:51705,bankSaved:false,
    realCoupledKeys:0,seek2BKeys:0,targetRead:false,verdict:null};
}

try {
  need(process.argv.length===4 && process.argv[2]==='--internal-only','arguments');
  const temp=mkdtempSync(join(tmpdir(),'coupled-inlet-'));
  try {boundary(temp);} finally {rmSync(temp,{recursive:true,force:true});}
  metadata();
  console.log(JSON.stringify(await internal(resolve(process.argv[3]))));
} catch(e) {
  const reason=/^[a-z0-9-]{1,64}$/.test(e.message)?e.message:'test-failed';
  console.error(JSON.stringify({blocked:true,reason,code:e.code??null,seek2BKeys:0}));
  process.exitCode=1;
}
