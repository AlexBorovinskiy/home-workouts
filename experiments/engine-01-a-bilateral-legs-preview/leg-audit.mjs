// Both complete live scene graphs. Receipts and snapshots are checked even
// when a recording and a computed view have numerically identical poses.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {need,error,originMm} from '../engine-01-a-left-hip/basis.mjs';
import {worldSampler,snapshotScene} from '../engine-01-a-offline-player/importer.mjs';
import {queries} from '../engine-01-a-left-preview/chain-view.mjs';
import {observe} from '../engine-01-a-nine-preview/floor.mjs';
import {indices,context} from './leg-view.mjs';
import {slots,hashes} from './legs.mjs';

// Reuse the vertex-based visual-floor observer. Role remapping only, no
// geometry or matrix copies. Heel and distal minima are independent.
export function observers(pair) {
  const {data,distal,rightDistal}=pair;
  need(distal.every((n,j)=>n===25+j && rightDistal[j]===n-21),'foot-observer');
  const remap=objects=>[...Array(21),...objects.slice(0,21)];
  return {L:observe(pair),R:observe({data,distal,left:remap(pair.left),right:remap(pair.right)})};
}
export function orders(times) {
  const forward=times.map((_,i)=>i).sort((a,b)=>times[a]-times[b]);
  const shuffle=forward.map((_,i)=>(173*i+31)%1149);
  need(times.length===1149 && new Set(times).size===1149 && new Set(shuffle).size===1149,'schedule');
  return [forward,forward.slice().reverse(),shuffle];
}
const zero=()=>({heel:0,representative:0,distal:0});
const special=[0,1,2,3,4,19,20,41];
const counters=()=>Object.fromEntries(special.map(n=>[n,0]));

export async function audit(pair) {
  const {data,scene,left,right,drive,supports,distal,rightDistal}=pair;
  const saved=pair.pose.time;
  const source=await data.capture(),target=await snapshotScene(scene);
  need(source.count===160 && source.sha256===target.sha256,'mesh-snapshot');
  const times=queries(drive.frames),sample=worldSampler(T),ref=new T.Matrix4();
  const groups=['keys','midpoints','probes'].map(group=>({group,times:0,left:0,right:0,
    calculated:0,recorded:0,feet:0,distalInstances:0,previous:0,added:0,maxAbs:0,maxOriginMm:0,
    byRole:counters()}));
  const floor=observers(pair), maxMinYDeltaMm={L:zero(),R:zero()};
  const at=i=>drive.frames[i].matrices.map(m=>new T.Matrix4().fromArray(m));
  const deep=at(285),start=at(0),deepMax=counters();
  need([0,1,2,3,19,20,41].every(n=>!deep[slots.indexOf(n)].equals(start[slots.indexOf(n)])),
    'stationary-link');
  for (const side of [left,right]) need(new Set(slots.map(i=>side[i].name)).size===45 &&
    new Set(slots.map(i=>side[i].geometry)).size===45 &&
    new Set(side.map(o=>o.matrixWorld)).size===160,'separate-roles');
  let sums,heldCount=0;
  try {
    for (const [pass,order] of orders(times).entries()) {
      const measured=Array(1149);
      for (const q of order) {
        const t=times[q], hit=pair.seek(t), g=groups[q<571?0:q<1141?1:2];
        const {index:i,u,held}=hit;
        need(held===(t>=2 && t<=2.5) && (q>=571 || (i===q && !u)) &&
          (!held || i===285 && !u) && (i!==285 || t<=2.5 || u===(t-2.5)/(data.frames[286].t-2.5)),
          'sample-clock');
        if (!pass && held) heldCount++;
        need(right[127].matrixWorld.equals(right[128].matrixWorld),'pelvis-placements');
        for (const n of indices) {
          sample(ref,data.frames[i].matrices[n],data.frames[i+1]?.matrices[n],u);
          need(left[n].matrixWorld.equals(ref),'recording-changed');
          if (!pass) g.left++;
        }
        for (const n of context) {
          need(left[n].matrixWorld.equals(right[n].matrixWorld) &&
            left[n].material===right[n].material,'context-changed');
          if (!pass) g.recorded++;
        }
        for (const n of supports) {
          need(left[n].geometry===right[n].geometry && slots.includes(n),'foot-geometry');
          if (!pass) g.feet++;
        }
        for (const group of [distal,rightDistal]) for (const n of group.slice(1)) {
          const anchor=right[group[0]];
          need(right[n].matrix!==anchor.matrix && right[n].matrixWorld.equals(anchor.matrixWorld),
            'distal-split');
          if (!pass) g.distalInstances++;
        }
        measured[q]=slots.map((n,j)=>{
          sample(ref,drive.frames[i].matrices[j],drive.frames[i+1]?.matrices[j],u);
          const a=left[n].matrixWorld,b=right[n].matrixWorld;
          need(b.equals(ref),'prediction-changed');
          if (held) need(b.equals(deep[j]),'held-'+n);
          if (t===4.5) need(b.equals(start[j]),'return-'+n);
          const e=error(a,b);
          g.maxAbs=Math.max(g.maxAbs,e);
          g.maxOriginMm=Math.max(g.maxOriginMm,originMm(a,b));
          if (special.includes(n)) {
            g.byRole[n]=Math.max(g.byRole[n],e);
            if (held) deepMax[n]=Math.max(deepMax[n],e);
          }
          if (!pass) {
            g.calculated++;
            if (j<26) g.previous++;
            else g.added++;
          }
          return b.toArray();
        });
        if (!pass) {
          for (const side of ['L','R']) {
            const delta=floor[side](), maximum=maxMinYDeltaMm[side];
            for (const key of Object.keys(delta)) maximum[key]=Math.max(maximum[key],delta[key]);
          }
          g.right=g.recorded+g.calculated;
          g.times++;
        }
      }
      sums=await hashes(measured);
      need(Object.keys(sums).every(k=>sums[k]===drive[k]),'rendered-keys');
    }
    need(heldCount===6 && groups.every(g=>g.maxAbs<1e-8 && g.left===g.right && g.recorded===115*g.times &&
      g.calculated===45*g.times && g.previous===26*g.times && g.added===19*g.times &&
      g.feet===34*g.times && g.distalInstances===28*g.times),'comparison');
    need((await data.capture()).sha256===source.sha256 &&
      (await snapshotScene(scene)).sha256===source.sha256,'post-geometry');
    return Object.freeze({kind:data.kind,slots:160,contexts:115,computed:45,sharedViews:28,
      representatives:[4,25],binding:drive.binding,footSlots:34,
      groups:Object.freeze(groups.map(Object.freeze)),heldCount,deepMax:Object.freeze(deepMax),orders:3,seeks:3447,
      maxMinYDeltaMm:Object.freeze(maxMinYDeltaMm),floorSamples:1149,
      ...sums,clock:data.clockHash,geometry:source.sha256,replay:data.sourceHash??null,
      mode:data.kind==='demo'?'robot':'conditional-bilateral',canonicalWorld:true,
      producerFactors:false,independentOrientation:false,worldSampling:true,
      seek2BKeys:data.kind==='seek2'?571:0,registeredFK:0,intermediateFK:0,contactPhysics:false});
  } finally {pair.seek(saved);}
}
