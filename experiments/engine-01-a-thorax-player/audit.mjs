// Measurement of both live scene graphs. The predecessor still checks every
// original and working object, including its geometry and material, on each seek.
import * as T from 'three';
import {snapshotScene,worldSampler} from 'importer.mjs';
import {queries} from 'chain-view.mjs';
import {error,originMm} from 'basis.mjs';
import {observers,orders} from 'leg-audit.mjs';
import {slots as lower} from 'legs.mjs';
import {SLOTS,need} from 'thorax.mjs';
import {context,indices} from 'combined-view.mjs';
import {slots,hashes} from 'feed.mjs';

const minima=()=>({heel:0,representative:0,distal:0});
export async function audit(pair) {
  const {data,scene,left,right,drive,supports}=pair;
  const saved=pair.pose.time, times=queries(drive.frames);
  const before=await data.capture(), floor=observers(pair);
  need(before.count===160 && (await snapshotScene(scene)).sha256===before.sha256 &&
    new Set([...slots,...context]).size===160 && context.length===73 && supports.length===34 &&
    supports.every(i=>lower.includes(i)),'partition');
  const groups=['keys','midpoints','probes'].map(group=>({group,times:0,
    left:0,right:0,prior:0,thorax:0,lumbar:0,context:0,feet:0,maxAbs:0,maxOriginMm:0}));
  const maxMinYDeltaMm={L:minima(),R:minima()}, tmp=new T.Matrix4(), sample=worldSampler(T);
  const start=drive.frames[0].matrices, deep=drive.frames[285].matrices;
  let heldCount=0,returnCount=0, sums;
  try {
    for (const [pass,order] of orders(times).entries()) {
      const measured=Array(times.length);
      for (const q of order) {
        const t=times[q], hit=pair.seek(t), {index:i,u,held}=hit;
        const g=groups[q<571?0:q<1141?1:2];
        need(t===hit.time && held===(t>=2 && t<=2.5) && (!held || i===285 && u===0) &&
          (q>=571 || q===i && u===0) &&
          (i!==285 || held || u===(t-2.5)/(data.frames[286].t-2.5)),'audit-time');
        for (const n of indices) {
          sample(tmp,data.frames[i].matrices[n],data.frames[i+1]?.matrices[n],u);
          need(left[n].matrixWorld.equals(tmp),'left-change');
        }
        for (const n of context) need(right[n].matrixWorld.equals(left[n].matrixWorld) &&
          right[n].material===left[n].material,'context-change');
        measured[q]=slots.map((n,j)=>{
          const a=left[n].matrixWorld, b=right[n].matrixWorld;
          sample(tmp,drive.frames[i].matrices[j],drive.frames[i+1]?.matrices[j],u);
          need(b.equals(tmp) && b!==a && right[n].geometry===left[n].geometry,'forecast-change');
          if (held) need(b.equals(tmp.fromArray(deep[j])),'held-pose');
          if (t===4.5) need(b.equals(tmp.fromArray(start[j])),'return-pose');
          const e=error(a,b), mm=originMm(a,b);
          if (j<45) need(e<1e-8,'prior-difference');
          else need(e<1e-11 && mm<1e-8,'body-difference');
          g.maxAbs=Math.max(g.maxAbs,e);
          g.maxOriginMm=Math.max(g.maxOriginMm,mm);
          return b.toArray();
        });
        if (!pass) {
          if (held) heldCount++;
          if (t===4.5) returnCount++;
          g.times++;
          g.left+=left.length;
          g.right+=right.length;
          g.prior+=lower.length;
          g.context+=context.length;
          g.lumbar+=5;
          g.thorax+=SLOTS.length-5;
          g.feet+=supports.length;
          for (const side of ['L','R']) {
            const deltas=floor[side](), maximum=maxMinYDeltaMm[side];
            for (const k of Object.keys(maximum)) {
              need(Number.isFinite(deltas[k]),'floor-witness');
              maximum[k]=Math.max(maximum[k],deltas[k]);
            }
          }
        }
      }
      sums=await hashes(measured);
      need(Object.keys(sums).every(k=>sums[k]===drive[k]),'rendered-digest');
    }
    need(heldCount===6 && returnCount===1 && groups.every(g=>g.left===g.right &&
      g.right===g.prior+g.context+g.thorax+g.lumbar && g.right===160*g.times),'audit-counts');
    need((await data.capture()).sha256===before.sha256 &&
      (await snapshotScene(scene)).sha256===before.sha256,'post-geometry');
    return Object.freeze({kind:data.kind,scope:drive.receipt.scope,slots:160,prior:45,added:42,
      contexts:73,computed:87,footSlots:34,groups,heldCount,returnCount,orders:3,seeks:3447,
      maxMinYDeltaMm,floorSamples:1149,body:pair.comparison,...sums,clock:data.clockHash,
      geometry:before.sha256,replay:data.sourceHash??null,worldSampling:true,
      seek2BKeys:data.kind==='seek2'?571:0,registeredFK:0,intermediateFK:0,contactPhysics:false});
  } finally {pair.seek(saved);}
}
