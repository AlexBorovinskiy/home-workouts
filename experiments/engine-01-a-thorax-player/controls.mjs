// Exercise the connected player on the robot only. Never open a real archive.
import * as T from 'three';
import {worldSampler} from 'importer.mjs';
import {queries} from 'chain-view.mjs';
import {SLOTS,need} from 'thorax.mjs';
import {forecastWorld} from 'coupled-world.mjs';
import {slots as legSlots} from 'legs.mjs';
import {openRecording,openDemo,context} from 'combined-view.mjs';
import {baseline} from 'baseline.mjs';
import {observers} from 'leg-audit.mjs';
import {fixture,program,product} from 'fixture.mjs';
import {projectProfile,slots} from 'feed.mjs';

async function reject(code,fn) {
  try {await fn();}
  catch(e) {need(e.message===code,'unexpected-'+code);return;}
  throw Error('accepted-'+code);
}

function discrimination(drive,base,frames) {
  // Check all six channels on non-commuting inputs and the two identical end poses.
  const first=base.sample(0), last=base.sample(4.5), deep=base.sample(2);
  const groups=['T','L1','L2','L3','L4','L5'];
  for (const [i,name] of groups.entries()) {
    const n=i===0?111:101+i;
    const a=deep.world[n].toArray(), d=frames[285].delta[name];
    const expected=drive.frames[285].matrices[slots.indexOf(n)];
    need(product(d,a).every((v,j)=>v===expected[j]) &&
      product(a,d).some((v,j)=>v!==expected[j]),'undetected-order');
    for (const [k,pose] of [[0,first],[570,last]]) {
      const x=pose.world[n].toArray(), b=frames[k].delta[name];
      need(product(x,b).every((v,j)=>v===product(b,x)[j]),'endpoints');
    }
  }
  const at=(i,n)=>new T.Matrix4().fromArray(drive.frames[i].matrices[slots.indexOf(n)]);
  const locals=i=>[102,103,104,105,106].map(n=>at(i,n+1).invert().multiply(at(i,n)));
  const start=locals(0), bottom=locals(285);
  need(bottom.every((v,j)=>!v.equals(start[j]) && bottom.every((w,k)=>j===k || !w.equals(v)) &&
    v.elements.slice(12,15).some((x,k)=>x!==start[j].elements[k+12]) &&
    v.elements.slice(0,11).some((x,k)=>x!==start[j].elements[k])),'lumbar-locals');
}

function interpolation(pair,base,frames) {
  // Interpolate world keys. Interpolating D and A separately gives a different answer.
  const sample=worldSampler(T), n=111, j=slots.indexOf(n), i=172;
  const a=frames[i], b=frames[i+1];
  const pose=pair.seek((a.t+b.t)/2);
  const at=(l,r)=>sample(new T.Matrix4(),l,r,pose.u);
  const expected=at(pair.drive.frames[i].matrices[j],pair.drive.frames[i+1].matrices[j]);
  const wrong=at(a.delta.T,b.delta.T).multiply(at(base.sample(a.t).world[n].elements,
    base.sample(b.t).world[n].elements));
  need(pose.u>0 && pose.u<1 && expected.equals(pair.right[n].matrixWorld) &&
    !expected.equals(wrong),'factor-interpolation');
}

async function foreignWrites(pair) {
  // Same values as the recording. The right meshes must still have one writer.
  pair.seek(2.25);
  for (const n of SLOTS) {
    const l=pair.left[n], r=pair.right[n];
    need(l.matrix.equals(r.matrix) && l.matrixWorld.equals(r.matrixWorld),'equal-control');
    for (const key of ['matrix','matrixWorld'])
      await reject('foreign-write-'+n,()=>r[key].copy(l[key]));
  }
  pair.verify(pair.pose);
  // Insertions during a seek on either side of the 42 placements.
  for (const [mesh,method,n] of [[pair.right[0],'copy',102],[pair.left[0],'fromArray',111]]) {
    const m=mesh.matrix, original=m[method];
    let attempted=false;
    m[method]=function(...args) {
      attempted=true;
      pair.right[n].matrix.copy(pair.left[n].matrix);
      return original.apply(this,args);
    };
    try {await reject('foreign-write-'+n,()=>pair.seek(2.25));}
    finally {delete m[method];}
    need(attempted,'insertion');
    pair.seek(2.25);
  }
  const old=pair.pose;
  pair.seek(.18);
  await reject('stale-time',()=>pair.verify(old));
}

async function unchanged(pair,input,previous) {
  // Same synthetic reference, two actual versions of the scene assembly.
  // Every original 45 placement, all outside context, every left mesh and
  // all six floor observers must be unchanged by the inlet.
  const stock=await baseline(input,previous);
  try {
    const before=observers(stock), after=observers(pair);
    need(stock.data.initial.sha256===pair.data.initial.sha256 &&
      stock.drive.keys===pair.drive.legKeys && stock.drive.samples===pair.drive.legSamples,
      'previous-identity');
    for (const t of queries(previous.frames)) {
      const a=stock.seek(t), b=pair.seek(t);
      need(['time','index','u','held','depth'].every(k=>a[k]===b[k]),'previous-time');
      for (let n=0;n<160;n++) {
        need(stock.left[n].matrixWorld.equals(pair.left[n].matrixWorld),'previous-left');
        if (legSlots.includes(n) || context.includes(n)) {
          const l=stock.right[n],r=pair.right[n];
          need(l.matrixWorld.equals(r.matrixWorld) && l.name===r.name &&
            l.material.color.equals(r.material.color),'previous-right');
        }
      }
      for (const k of ['L','R']) {
        const l=before[k](),r=after[k]();
        need(['heel','representative','distal'].every(key=>l[key]===r[key]),'previous-floor');
      }
    }
  } finally {stock.dispose();}
}

export async function controls() {
  const pair=await openDemo();
  try {
    const {input,previous}=await fixture();
    const {base,frames}=program(previous.frames);
    let opened=0;
    const target=()=>{opened++; throw Error('read-too-soon');};
    for (const wrong of [undefined,previous,pair.drive,{...pair.drive,kind:'seek2'}])
      await reject('sealed-sources-required',()=>openRecording(wrong,target));
    await reject('source-size',()=>projectProfile(new Uint8Array(1)));
    need(opened===0,'target-opened');
    discrimination(pair.drive,base,frames);
    interpolation(pair,base,frames);
    await foreignWrites(pair);
    await unchanged(pair,input,previous);
    for (const [variant,code] of [['swap','target-difference'],['reverse','target-difference'],
      ['target-clock','target-key'],['wrong-id','target-id']])
      await reject(code,()=>openDemo(variant));
    for (const [code,mutate] of [
      ['paired-clock',f=>{f[285].holdUntil=2.4;}],
      ['paired-clock',f=>{f[99].t+=.0001;}],
      ['delta-fields',f=>{delete f[201].delta.L4;}],
      ['delta-vector',f=>{f[83].delta.T[4]=NaN;}],
      ['delta-rigid',f=>{f[112].delta.L2[0]*=2;}],
    ]) {
      const changed=structuredClone(frames);
      mutate(changed);
      await reject(code,()=>forecastWorld(base,changed));
    }
    return {scope:'synthetic',baseline45:true,baselineTimes:1149,unchangedLeft:160,
      unchangedRight:118,unchangedFloorWitnesses:6,worldBeforeInterpolation:true,
      noncommutingChannels:6,distinctVariableLocals:5,wrongOrder:true,swappedLevels:true,
      holdAndClock:true,incompleteAndInvalidDelta:true,rejectedEqualWrites:84,
      earlyAndLate:true,staleTime:true,blockedProfiles:4,targetReads:opened,seek2BKeys:0};
  } finally {pair.dispose();}
}
