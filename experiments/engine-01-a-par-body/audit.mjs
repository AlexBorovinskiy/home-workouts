import {sha} from '../engine-01-a-upper-integration/profile.mjs';
import {orders,queries} from '../engine-01-a-upper-integration/times.mjs';
import {need,all,lower} from './contract.mjs';
import {seal,checkBank} from './bank.mjs';
import {transport} from './pair.mjs';

function refuse(fn,reason) {
  try {fn();}
  catch(e){need(e.message===reason,'wrong-reason');return;}
  throw Error('unexpected-accept');
}

function controls(pair) {
  const prev=pair.seek(0), hit=pair.seek(2.25);
  refuse(()=>pair.verify(prev),'stale-event');
  refuse(()=>pair.seek(2.25,hit),'one-time');
  // Include every slot on both sides of every seam. Equal-value copying is
  // an error even if a numerical comparison with the reference would pass.
  for (const k of all) {
    const o=pair.right[k];
    refuse(()=>o.matrix.copy(o.matrix),'second-writer');
    refuse(()=>o.matrixWorld.copy(pair.left[k].matrixWorld),'second-writer');
  }
  for (const [k,j] of [[41,42],[101,102],[106,107],[107,108],[126,127],[128,129],[127,128]]) {
    const a=pair.right[k], b=pair.right[j];
    [a.name,b.name]=[b.name,a.name];
    try {refuse(()=>pair.verify(hit),'writer-state');}
    finally {[a.name,b.name]=[b.name,a.name];}
  }
  const s=pair.scene;
  s.position.z=.01;
  s.updateMatrixWorld(true);
  try {refuse(()=>pair.verify(hit),'world-frame');}
  finally {s.position.z=0; s.updateMatrixWorld(true);}
  pair.verify(hit);
  const p=transport(pair);
  p.jump(1.875);
  p.play(1000);
  need(p.tick(1001).u>0,'continuous');
  const h=p.tick(1375);
  need(h.time===2.25 && h.held,'held');
  p.pause();
  need(p.tick(4000)===h && pair.verify(h),'pause');
  p.play(4000);
  need(p.tick(4250).held && p.tick(4251).u>0,'hold-release');
  const end=p.tick(6250);
  need(end.time===4.5 && end.index===570 && !p.playing,'finish');
  p.play(7000);
  need(pair.pose.time===0 && p.tick(7001).u>0,'restart');
  const free=p.jump(2.500001);
  need(!p.playing && p.tick(9000)===free && free.u>0,'scrub');
  return {equalWrites:160,recordingWrites:160,swaps:7,extraWorld:true,
    continuous:1,pause:true,release:true,restart:true,freeSeek:true};
}

export async function audit(pair) {
  checkBank(pair.bank);
  const geometry=await pair.capture(), tests=controls(pair);
  const times=queries(pair.bank.frames), count=times.length*160;
  const a=new Float64Array(count*16), b=new Float64Array(count*16);
  const groups=['keys','midpoints','probes'].map(group=>({group,times:0,upper:0,lower:0,
    maxAbs:0,maxOriginMm:0}));
  let held=0, visits=0;
  const leftSha256='351a7effcf5bb116daf2865623caa777c4e8b20e088e20ace0ff447aeaf2a6f3';
  for (const [pass,order] of orders(times).entries()) {
    const seen=new Set();
    for (const q of order) {
      const t=times[q], hit=pair.seek(t), g=groups[q<571?0:q<1141?1:2];
      need(hit.time===t && (q>=571 || hit.index===q && hit.u===0) &&
        hit.held===(t>=2 && t<=2.5) && (!hit.held || hit.index===285 && !hit.u) &&
        (hit.index!==285 || t<=2.5 || hit.u===(t-2.5)/(pair.bank.frames[286].t-2.5)),
        'time');
      visits++;
      seen.add(q);
      if (!pass) {g.times++; if (hit.held) held++;}
      for (const k of all) {
        const l=pair.left[k].matrixWorld.elements, r=pair.right[k].matrixWorld.elements;
        const j=(q*160+k)*16;
        a.set(l,j); b.set(r,j);
        if (hit.held || t===4.5) {
          const m=pair.bank.frames[hit.held?285:0].matrices[k];
          need(m.every((x,c)=>x===r[c]),'hold-return');
        }
        let abs=0;
        for (let c=0;c<16;c++) abs=Math.max(abs,Math.abs(l[c]-r[c]));
        const mm=1000*Math.hypot(l[12]-r[12],l[13]-r[13],l[14]-r[14]);
        need(abs<1e-11 && mm<1e-8,'par-difference');
        g.maxAbs=Math.max(g.maxAbs,abs);
        g.maxOriginMm=Math.max(g.maxOriginMm,mm);
        if (!pass) g[lower(k)?'lower':'upper']++;
      }
    }
    need(seen.size===1149 && sha(a)===leftSha256 && sha(b)===seal.forecastSha256 &&
      sha(b.subarray(0,571*160*16))===seal.keySha256,'live-hashes');
  }
  need(held===6 && visits===3447 && count===183840 && await pair.capture()===geometry &&
    groups.every(g=>g.lower===g.times*45 && g.upper===g.times*115),'totals');
  return {scope:pair.full?'par-a-c05-meshes':'par-a-object3d',geometry,groups,tests,held,
    left:count,right:count,recordedRight:0,orders:3,visits,leftSha256,rightSha256:sha(b)};
}
