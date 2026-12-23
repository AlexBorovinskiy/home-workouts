// Run with --synthetic-only and the seven previously verified SOURCE paths.
// No real coupled-file or comparison switch. Emit digests and counts only.
import assert from 'node:assert/strict';
import {resolve} from 'node:path';
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {queries,orders} from '../engine-01-a-upper-integration/times.mjs';
import {newHash,hashRow,sha} from '../engine-01-a-upper-integration/profile.mjs';
import {motion} from '../engine-01-a-par-body/feed.mjs';
import {checkBank} from '../engine-01-a-par-body/bank.mjs';
import {fromSources} from './source.mjs';
import {synthetic} from './signals.mjs';
import {laboratory,routeKey} from './adapter.mjs';
import {recipients,names,frozen,owner,product,expectedKeys,between,bracket} from './oracle.mjs';

const same=(a,b)=>a.length===b.length && a.every((x,j)=>Object.is(x,b[j]));
// Sign bits count when proving unchanged values, never as evidence of motion.
const equal=(a,b)=>a.length===b.length && a.every((x,j)=>x===b[j]);
const changed=(row,reference)=>row.flatMap((m,j)=>equal(m,reference[j])?[]:[j]);
const union=(...groups)=>groups.flat().sort((a,b)=>a-b);
const upper=union(...Object.values(recipients));
const rowHash=row=>{const h=newHash();hashRow(h,row);return h.digest('hex');};
const check=(ok,reason)=>{if (!ok) throw Error(reason);};

function baseline(base,times) {
  const lower=newHash(), total=newHash();
  const rows=times.map(t=>{
    const {world,hit}=base.sample(t);
    assert.deepEqual(hit,bracket(base.keys,t));
    const bottom=frozen.map(k=>world[k]);
    hashRow(lower,bottom);
    hashRow(total,world);
    return world;
  });
  check(total.digest('hex')===base.receipt.forecastSha256,'feed-all-times');
  return {rows,sha256:lower.digest('hex')};
}

function runCase(base,times,reference,only) {
  const signal=synthetic(base.keys,only);
  const lab=laboratory(base,signal);
  const oracle=expectedKeys(base.keys,signal);
  const digest=newHash(), bottom=newHash(), hashes=[];
  const mask=only==='all'?upper:recipients[only];
  check(same(changed(lab.keys[285].matrices,base.keys[285].matrices),mask),'owner-mask');
  let held=0;
  for (const [i,f] of lab.keys.entries()) {
    check(frozen.every(k=>f.matrices[k]===base.keys[i].matrices[k]),'lower-key-write');
    check(f.matrices.every((m,k)=>Object.isFrozen(m) && same(m,oracle[i][k])),'key-product');
  }
  for (const [q,t] of times.entries()) {
    const {world,hit}=lab.seek(t);
    const expected=bracket(base.keys,t);
    assert.deepEqual(hit,expected);
    const {index:i,u}=expected;
    if (hit.held) held++;
    for (const k of upper) {
      const m=between(oracle[i][k],oracle[i+1]?.[k],u);
      check(same(world[k],m),'sample-product');
    }
    const lower=frozen.map(k=>world[k]);
    const original=reference.rows[q];
    check(lower.every((m,j)=>same(m,original[frozen[j]])),'lower-sample');
    // The endpoints intentionally match. Every other query must change exactly
    // the expected IDs, including non-key and hold samples, not just the peak.
    const affected=changed(world,original);
    check(same(affected,t===0 || t===4.5?[]:mask),'sample-mask');
    hashRow(bottom,lower);
    hashRow(digest,world);
    if (only==='all') hashes.push(rowHash(world));
  }
  check(held===6 && bottom.digest('hex')===reference.sha256,'frozen-45');
  if (only==='all') {
    for (const order of orders(times)) for (const q of order) {
      const {world,hit}=lab.seek(times[q]);
      assert.deepEqual(hit,bracket(base.keys,times[q]));
      check(rowHash(world)===hashes[q],'seek-state');
    }
    // Inspect the effective write boundary even when values would be equal.
    assert.throws(()=>{lab.keys[285].matrices[42]=lab.keys[285].matrices[42];},TypeError);
    assert.throws(()=>{lab.seek(2.25).world[107][12]+=1;},TypeError);
    assert.throws(()=>lab.seek(NaN),/lab-time/);
    assert.throws(()=>lab.seek(2.25,base),/lab-time/);
  }
  return {only,affected:mask.length,sha256:digest.digest('hex')};
}

function swaps(base,reference) {
  // Pairs observationally indistinguishable in the recorded example (#7992078015).
  const risks=[['T','L1'],...['L','R'].map(s=>['H','radius','ulna','K'].map(p=>s+'.'+p))];
  let pairs=0, blind=0, opposite=0;
  const markers=synthetic(base.keys).at(285).ports;
  for (const [j,a] of names.entries()) for (const b of names.slice(j+1)) {
    check(!equal(product(markers[a],markers[b]),product(markers[b],markers[a])),'commuting-markers');
    const crossed=synthetic(base.keys,'all',[a,b]);
    for (const i of [0,570]) check(changed(routeKey(base,crossed,i).matrices,reference[i]).length===0,
      'swap-endpoints');
    const wrong=routeKey(base,crossed,285);
    assert.deepEqual(changed(wrong.matrices,reference[285]),union(recipients[a],recipients[b]));
    pairs++;
    if (risks.some(group=>group.includes(a)&&group.includes(b))) blind++;
    if (a.startsWith('L.') && b==='R.'+a.slice(2)) opposite++;
  }
  assert.deepEqual([pairs,blind,opposite],[153,13,6]);
  return {pairs,blind,opposite};
}

function placement(base,signal,reference) {
  const key=285, a=base.keys[key].matrices, d=signal.at(key).ports;
  const fault=(name,transform)=>{
    const bad=a.map((w,k)=>owner[k]===null?w:transform(w,d[owner[k]],k));
    const diff=changed(bad,reference[key]);
    check(diff.length===115 && diff.every((k,j)=>k===upper[j]),name);
    return diff.length;
  };
  const post=fault('order',(w,m)=>product(w,m));
  const twice=fault('twice',(_,m,k)=>product(m,reference[key][k]));
  const inverse=fault('inverse',(w,m)=>product(new T.Matrix4().fromArray(m).invert().toArray(),w));
  const leak=reference[key].map((w,k)=>owner[k]===null?product(d.T,w):w);
  assert.deepEqual(changed(leak,reference[key]),frozen);

  // A post-sampling application is different, even when applied once on
  // the left. Check both flanks of the hold with the clock's true fraction.
  let late=0;
  for (const i of [284,285]) {
    const t=((base.keys[i].holdUntil??base.keys[i].t)+base.keys[i+1].t)/2;
    const {hit,world}=base.sample(t);
    check(hit.index===i && hit.u>0 && hit.u<1,'release-midpoint');
    const x=signal.at(i).ports,y=signal.at(i+1).ports;
    for (const k of upper) {
      const p=owner[k];
      const wrong=product(between(x[p],y[p],hit.u),world[k]);
      const wanted=between(reference[i][k],reference[i+1][k],hit.u);
      check(!equal(wanted,wrong),'post-sampling');
      late++;
    }
  }
  return {post,twice,inverse,leak:frozen.length,late};
}

async function negatives(base) {
  const signal=synthetic(base.keys);
  const reference=expectedKeys(base.keys,signal);
  const swapsDetected=swaps(base,reference);
  const wrongProducts=placement(base,signal,reference);
  const altered=[
    [42,{t:base.keys[42].t+.0001}],
    [285,{phase:'ascent'}],
    [285,{pelvisDropMm:base.keys[285].pelvisDropMm+1}],
    [285,{holdUntil:undefined}],
    [285,{holdUntil:2.499}],
    [286,{t:base.keys[285].t}]
  ];
  for (const [index,change] of altered) {
    const bad=base.keys.map((f,i)=>i===index?{...f,...change}:f);
    assert.throws(()=>laboratory(base,synthetic(bad)),/seam-clock/);
  }
  const lab=laboratory(base,signal);
  for (const value of [signal,lab]) {
    assert.throws(()=>checkBank(value),/unverified-bank/);
    await assert.rejects(motion(value,[]),/unverified-bank/);
  }
  for (const wrong of [{...signal},{schema:'shoulder01.coupled/1'},lab,base]) {
    assert.throws(()=>laboratory(base,wrong),/synthetic-only/);
  }
  assert.throws(()=>laboratory({...base},signal),/source-only/);
  assert.throws(()=>laboratory(base,signal,signal),/lab-inputs/);
  assert.throws(()=>synthetic(base.keys,'L1',['T','R.unknown']),/test-swap/);
  assert.throws(()=>synthetic(base.keys.slice(1)),/test-clock-or-port/);
  return {swapsDetected,wrongProducts,badClocks:altered.length,productionFeedRejected:2};
}

async function main(args) {
  check(args.length===8 && args[0]==='--synthetic-only' &&
    args.slice(1).every(p=>p && !p.startsWith('-')),'arguments');
  // Recovered separately from ROOT, SIDES, FROZEN and GROUPS in 6cce7c4.
  const oracle=sha(JSON.stringify({recipients,frozen}));
  check(oracle==='88f208f19fe277ac113f7a9475c76742b0bb5ea8d59cdcf1648c92fe0b5eb4ca','topology');
  const base=await fromSources(args.slice(1).map(p=>resolve(p)));
  const times=queries(base.keys);
  check(times.length===1149 && new Set(times).size===1149,'schedule');
  const reference=baseline(base,times);
  const isolated=names.map(name=>runCase(base,times,reference,name));
  check(new Set(isolated.map(r=>r.sha256)).size===18 && upper.length===115,'distinguishability');
  const combined=runCase(base,times,reference,'all');
  const controls=await negatives(base);
  const report={scope:'synthetic-only',base:base.receipt.profile,clock:base.receipt.clock,
    descriptor:base.map.sha256,mapActive:base.map.active,oracle,
    isolated,combined,unchangedLower:frozen.length,lowerAllSha256:reference.sha256,
    perCase:{keys:571,midpoints:570,probes:8,held:6,maskChecks:times.length,matrices:times.length*160,
      lowerMatrices:times.length*frozen.length,upperMatrices:times.length*upper.length},
    extraCombinedSeeks:times.length*3,...controls,
    targetRead:false,coupledInput:false,seek2BKeys:0,registeredFK:0,intermediateFK:0};
  console.log(JSON.stringify(report));
}

try { await main(process.argv.slice(2)); }
catch (e) {
  // No path, input excerpt or matrix values in command output.
  const reason=e.code==='ERR_ASSERTION'?'assertion-line-'+(e.stack.match(/test\.mjs:(\d+)/)?.[1]??'?'):
    /^[a-z0-9-]{1,64}$/.test(e.message)?e.message:'source-or-runtime';
  console.error(JSON.stringify({scope:'synthetic-only',blocked:true,reason,seek2BKeys:0}));
  process.exitCode=1;
}
