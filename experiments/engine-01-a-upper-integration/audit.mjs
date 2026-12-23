import {need} from '../engine-01-a-thorax/thorax.mjs';
import {indices,slots,context,hashRow,newHash,parPin,checkProfile} from './profile.mjs';
import {queries,orders} from './times.mjs';
import {transport} from './view.mjs';

function exercise(pair) {
  const p=transport(pair);
  p.jump(1.875);
  p.play(1000);
  const before=p.tick(1001);
  need(before.time===1.876 && before.u>0,'free-play');
  const deep=p.tick(1375);
  need(deep.time===2.25 && deep.held,'deep');
  p.pause();
  need(p.tick(4000)===deep && pair.verify(deep),'pause');
  p.play(4000);
  need(p.tick(4250).held && p.tick(4251).u>0,'resume');
  const end=p.tick(6250);
  need(!p.playing && end.time===4.5 && end.index===570,'return');
  p.play(7000);
  need(pair.pose.time===0 && p.tick(7001).u>0,'restart');
  const free=p.jump(2.500001);
  need(!p.playing && p.tick(9000)===free && free.u>0,'scrub');
  return {speed:1,pause:true,release:true,return:true,restart:true,freeSeek:true};
}

function refuse(fn,reason) {
  try { fn(); }
  catch(e) { need(e.message===reason,'wrong-refusal'); return; }
  throw Error('unexpected-accept');
}

function ownership(pair) {
  const old=pair.seek(0), current=pair.seek(2.25);
  refuse(()=>pair.verify(old),'stale-event');
  refuse(()=>pair.seek(2.25,old),'one-time');
  for (const k of slots) {
    const obj=pair.right[k];
    // Equal-value substitutions, including an exact self copy.
    refuse(()=>obj.matrix.copy(obj.matrix),'foreign-write');
    refuse(()=>obj.matrixWorld.copy(pair.left[k].matrixWorld),'foreign-write');
  }
  const l=pair.right[42], r=pair.right[72], name=l.name;
  try {
    l.name=r.name;
    refuse(()=>pair.verify(current),'writer-state');
  } finally { l.name=name; }
  const scene=pair.scene;
  try {
    scene.position.x=.01;
    scene.updateMatrixWorld(true);
    refuse(()=>pair.verify(current),'world-frame');
  } finally {
    scene.position.x=0;
    scene.updateMatrixWorld(true);
  }
  pair.verify(current);
  return {equalValueOverrides:slots.length,recordingOverrides:slots.length,
    stale:true,sideSwap:true,extraWorld:true};
}

const originMm=(a,b)=>1000*Math.hypot(a[12]-b[12],a[13]-b[13],a[14]-b[14]);

export async function audit(pair) {
  const {profile,right,left}=pair;
  checkProfile(profile);
  const geometry=await pair.capture(), controls=ownership(pair), play=exercise(pair);
  const times=queries(profile.frames);
  const groups=['keys','midpoints','probes'].map(group=>({group,times:0,
    upper:0,recorded:0,maxAbs:0,maxOriginMm:0}));
  const byOwner=Object.fromEntries(profile.receipt.modules.map(({tag})=>[tag,{matrices:0,maxAbs:0}]));
  let held=0, visits=0, leftCount=0, leftHash,lowerHash;
  for (const [pass,order] of orders(times).entries()) {
    // Collect in canonical query order even for reverse and shuffled seeks.
    const rows=Array(times.length), recorded=Array(times.length), lower=Array(times.length);
    for (const q of order) {
      const t=times[q], hit=pair.seek(t), g=groups[q<571?0:q<1141?1:2];
      const {index:i,u}=hit;
      visits++;
      need(hit.time===t && hit.held===(t>=2 && t<=2.5) && (!hit.held || i===285 && u===0) &&
        (q>=571 || i===q && !u) && (i!==285 || t<=2.5 || u===(t-2.5)/(profile.frames[286].t-2.5)),
        'sample-clock');
      if (!pass) {
        g.times++;
        if (hit.held) held++;
      }
      recorded[q]=indices.map(k=>left[k].matrixWorld.toArray());
      if (!pass) leftCount+=recorded[q].length;
      lower[q]=context.map(k=>{
        need(left[k].matrixWorld.equals(right[k].matrixWorld),'context-motion');
        if (!pass) g.recorded++;
        return right[k].matrixWorld.toArray();
      });
      rows[q]=profile.entries.map(({tag,slot:k},j)=>{
        const a=recorded[q][k], b=right[k].matrixWorld.toArray();
        if (hit.held || t===4.5) {
          const key=profile.frames[hit.held?285:0].matrices[j];
          need(key.every((x,p)=>x===b[p]),'held-or-return');
        }
        let abs=0;
        for (let p=0;p<16;p++) abs=Math.max(abs,Math.abs(a[p]-b[p]));
        const origin=originMm(a,b);
        need(abs<1e-11 && origin<1e-8,'par-difference');
        g.maxAbs=Math.max(g.maxAbs,abs);
        g.maxOriginMm=Math.max(g.maxOriginMm,origin);
        byOwner[tag].maxAbs=Math.max(byOwner[tag].maxAbs,abs);
        if (!pass) { g.upper++; byOwner[tag].matrices++; }
        return b;
      });
    }
    const predicted=newHash(), original=newHash(), background=newHash();
    for (let q=0;q<times.length;q++) {
      hashRow(predicted,rows[q]);
      hashRow(original,recorded[q]);
      hashRow(background,lower[q]);
      if (q===570) need(predicted.copy().digest('hex')===profile.receipt.keySha256,'live-keys');
    }
    const l=original.digest('hex'), r=background.digest('hex');
    if (!pass) { leftHash=l; lowerHash=r; }
    need(predicted.digest('hex')===profile.receipt.forecastSha256 &&
      l===leftHash && r===lowerHash,'live-samples');
  }
  const upper=groups.reduce((n,g)=>n+g.upper,0), recorded=groups.reduce((n,g)=>n+g.recorded,0);
  need(held===6 && visits===3447 && leftCount===upper+recorded &&
    groups.every(g=>g.upper===115*g.times && g.recorded===45*g.times) &&
    profile.receipt.modules.every(m=>byOwner[m.tag].matrices===1149*m.count) &&
    await pair.capture()===geometry,'audit');
  return {scope:pair.full?'par-a-c05-meshes':'par-a-object3d',geometry,reference:parPin,
    groups,byOwner,upper,recorded,left:leftCount,right:upper+recorded,
    forecastSha256:profile.receipt.forecastSha256,leftHash,lowerHash,
    orders:3,visits,held,play,controls,registeredFK:0,intermediateFK:0,seek2BKeys:0};
}
