import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {test} from 'node:test';
import {Matrix4,Vector3} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {error,inverse,linear,mul,originMm,parent,rightLocal,transport} from './basis.mjs';
import {forecast,playback} from './source.mjs';
import {archiveCheck,lowerCheck} from './check.mjs';
import {bytesFor,sha} from './input.mjs';

const {LOCAL_PROFILE:profile=null,PUBLIC_JSON:folder=null} = process.env;
const args = profile ? ['--profile',profile,'--source-dir',folder] : ['--git'];
const S = new Matrix4().makeScale(1,1,-1), I = new Matrix4();
const shift = (...v)=>new Matrix4().makeTranslation(...v);
const rx = a=>new Matrix4().makeRotationX(a), ry = a=>new Matrix4().makeRotationY(a);
const rz = a=>new Matrix4().makeRotationZ(a);
const same = (a,b)=>assert.ok(error(a,b)<1e-12,'matrix residual');
const near = (a,b)=>assert.ok(Math.abs(a-b)<1e-9,'scalar residual');

// A numerical decoder must never see either complete bone table on the JS forecast path.
// This is scoped to the JS projection. The existing Python producer reads the original blobs.
const parse = JSON.parse;
let locked;
try {
  JSON.parse = function(value,...rest) {
    if (/"bones_(left|right)"/.test(String(value))) throw new Error('unmasked-bones');
    return parse(value,...rest);
  };
  locked = await forecast(profile,folder);
} finally {
  JSON.parse = parse;
}
const {reference:r,rows,children,clock,report,reportSha256} = locked;

test('sealed real source, then lower keys and world playback',async()=>{
  assert.equal(reportSha256,sha(JSON.stringify(report)));
  assert.equal(report.hashes.childSha256,'3957eff46be45b0e6cec3c653636699491dd8e6e98b0cb9268753a4e86304a0b');
  assert.equal(report.registeredFK,0);
  assert.equal(report.nativeLeftMount,'UNKNOWN');
  assert.equal(report.intermediateFK,0);
  assert.equal(report.keys,571);
  assert.throws(()=>{children[0].elements[12]+=0.01;},TypeError);
  await assert.rejects(lowerCheck({...locked},folder),/unsealed-forecast/);
  await assert.rejects(archiveCheck({...locked},'seek2','unused'),/unsealed-forecast/);
  const result = await lowerCheck(locked,folder);
  assert.deepEqual(Object.values(result).map(t=>t.count),[571,570,8]);
  assert.ok(Object.values(result).every(t=>t.maxAbs<1e-12));
  assert.throws(()=>playback(clock.map(k=>({...k,holdUntil:undefined})),children),/hold/);
  // Independent material-point convention. The right *translation* appears in this oracle only.
  const ref = JSON.parse(bytesFor('lower',folder)).frames;
  for (const [k,x] of rows.entries()) {
    const F = new Matrix4().fromArray(ref[k].bones_right.femur);
    same(mul(x.p.world,x.local),F);
    same(x.child,mul(S,F,S));
  }
});

test('different tagged parents on identical tracks and an isolated 10 mm displacement',()=>{
  const delta = shift(.010,0,0);
  for (const {p,q,local,child} of rows) {
    assert.ok(p!==q);
    same(p.world,q.world);
    assert.throws(()=>r.link.solve(p,local),/parent-binding/);
    assert.throws(()=>r.link.solve({...q,slot:128},local),/parent-binding/);
    assert.throws(()=>r.link.solve(q,local,child),/pose-sources/);
    // Deliberately split the normally welded outputs *after* fixing the right increment.
    const moved = r.link.solve(parent('L',mul(delta,q.world)),local);
    same(moved,mul(delta,child));
    near(originMm(moved,child),10);
    const wrongParent = r.link.solve(parent('L',p.world),local);
    same(wrongParent,child);
    near(originMm(moved,wrongParent),10);
  }
});

test('bad parent mapping can pass both endpoints',t=>{
  assert.ok(error(r.link.C,S)>.01 && error(r.D,rows[0].local)>.001);
  // A *mutation only*: retain the same left placement at the first sample, never a neutral.
  const inv0 = inverse(rows[0].local), start = mul(r.link.C,rows[0].local,S);
  const wrong = rows.map(({q,local})=>mul(q.world,S,local,inv0,S,start));
  const mismatch = wrong.map((m,i)=>error(m,children[i]));
  const errorsMm = wrong.map((m,i)=>originMm(m,children[i]));
  same(wrong[0],children[0]);
  same(wrong.at(-1),children.at(-1));
  assert.equal(mismatch.filter(e=>e>1e-8).length,569);
  assert.equal(errorsMm.indexOf(Math.max(...errorsMm)),285);
  assert.ok(errorsMm[285]>1);
  t.diagnostic(JSON.stringify({wrongDiagonalKeys:569,maxOriginMm:errorsMm[285]}));
});

test('transport the world plane, never the child coordinate convention',t=>{
  const H = mul(shift(.11,-.23,.31),ry(.64),rx(-.32));
  const move = p=>parent(p.side,mul(H,p.world));
  const setup = plane=>transport(move(r.right),move(r.left),r.D,plane,S);
  const correct = setup(mul(H,S,inverse(H))), bad = setup(S);
  same(correct.C,r.link.C);
  same(correct.leftMount,r.link.leftMount);
  let worst=0,wrong=0;
  for (const {q,local,child} of rows) {
    const expected = mul(H,child), moved = move(q);
    const next = correct.solve(moved,local);
    same(next,expected);
    worst = Math.max(worst,originMm(next,expected));
    wrong = Math.max(wrong,originMm(bad.solve(moved,local),expected));
  }
  assert.ok(wrong>1);
  t.diagnostic(JSON.stringify({relocatedMaxMm:worst,fixedPlaneMaxMm:wrong}));
});

test('affine inverse preserves serialized coefficients and translations',t=>{
  const Q = r.left.world, tr = linear(Q).transpose();
  tr.setPosition(new Vector3().setFromMatrixPosition(Q).negate().applyMatrix4(tr));
  const exact = inverse(Q);
  same(mul(exact,Q),I);
  same(mul(Q,exact),I);
  const transposeError = error(mul(tr,S,r.right.world),r.link.C);
  assert.ok(transposeError>1e-8);
  assert.throws(()=>inverse(new Matrix4().makeScale(1,0,1)),/affine-inverse/);
  t.diagnostic(JSON.stringify({transposeBasisError:transposeError}));
});

test('synthetic noncoincident parent bases, independent child reflection and off-axis motion',()=>{
  const p = parent('R',mul(shift(.2,.7,.1),rx(.12),ry(-.39)));
  const q = parent('L',mul(shift(-.4,.9,-.08),ry(.27),rx(.4)));
  const J = mul(rx(.17),S,rx(-.17));
  const F = mul(shift(.11,.75,.07),rx(.33),ry(-.14));
  const D = mul(inverse(p.world),F);
  const link = transport(p,q,D,S,J);
  const turn = mul(shift(.28,-.35,0),rz(-.56)); // commutes with the producer plane
  const f = mul(shift(.3,-.45,.14),ry(.6),rx(-.29),F);
  const left = parent('L',mul(turn,q.world));
  const local = mul(inverse(mul(turn,p.world)),f);
  const derived = link.solve(left,local);
  same(derived,mul(S,f,J));
  assert.ok(error(derived,mul(S,f,S))>.01);
  assert.throws(()=>transport(q,p,D,S,J),/parent-binding/);
  assert.throws(()=>transport(p,q,D,I,J),/affine-basis/);
  assert.throws(()=>rightLocal(p,new Vector3(),new Vector3(),new Vector3(),F.toArray()),/orientation-only/);
});

function cli(...options) {
  const run = spawnSync(process.execPath,['check.mjs',...options],
    {cwd:import.meta.dirname,encoding:'utf8',timeout:60000});
  assert.ok(!run.error);
  const log = run.stderr.trim().split('\n').filter(Boolean).map(s=>JSON.parse(s));
  return {log,status:run.status,output:run.stdout ? JSON.parse(run.stdout) : null};
}

test('real CLI seals before comparison, refuses unregistered and extra pose inputs',()=>{
  const ok = cli('--lower',...args);
  assert.equal(ok.status,0);
  assert.equal(ok.log.length,1);
  assert.equal(ok.log[0].stage,'forecast-frozen');
  assert.equal(ok.log[0].reportSha256,reportSha256);
  assert.equal(ok.output.reportSha256,reportSha256);
  assert.equal(ok.output.seek2BKeys,0);
  for (const bad of [['--native',...args],['--source-only',...args,'--parent','128'],
    ['--source-only','--profile','missing','--source-dir','.']]) {
    const failure = cli(...bad);
    assert.equal(failure.status,1);
    assert.equal(failure.output,null);
    assert.ok(failure.log.length===1 && failure.log[0].blocked);
  }
  const off = cli('--seek2','./check.mjs',...args); // harmless local code, never a target
  assert.equal(off.status,1);
  assert.equal(off.output,null);
  assert.deepEqual(off.log[0],ok.log[0]);
  assert.ok(off.log.length===2 && off.log[1].blocked && off.log[1].reason==='file-or-size');
});
