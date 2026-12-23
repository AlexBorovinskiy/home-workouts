// Numerical checks of both live scene graphs. No canvas readback or B export.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {worldSampler,snapshotScene} from '../engine-01-a-offline-player/importer.mjs';
import {queries} from '../engine-01-a-left-preview/chain-view.mjs';
import {indices,context} from './assembly.mjs';
import {slots,hashes} from './patella.mjs';
import {observe} from '../engine-01-a-nine-preview/floor.mjs';

export async function audit(pair) {
  const {data,scene,left,right,drive,supports,distal}=pair;
  const saved=pair.pose.time;
  const source=await data.capture(), target=await snapshotScene(scene);
  need(source.count===160 && source.sha256===target.sha256,'mesh-snapshot');
  const times=queries(drive.frames);
  const forward=times.map((_,i)=>i).sort((a,b)=>times[a]-times[b]);
  const shuffle=forward.map((_,i)=>(173*i+31)%1149);
  need(times.length===1149 && new Set(times).size===1149 && new Set(shuffle).size===1149,'schedule');
  const sample=worldSampler(T), ref=new T.Matrix4();
  const groups=['keys','midpoints','probes'].map(group=>({group,times:0,left:0,right:0,
    calculated:0,recorded:0,feet:0,distalInstances:0,previous:0,added:0,control20:0,maxAbs41:0,maxAbs:0,maxOriginMm:0}));
  const readFloor=observe(pair);
  const maxMinYDeltaMm={heel:0,representative:0,distal:0};
  const heldPose=new T.Matrix4().fromArray(drive.frames[285].matrices[23]);
  const startPose=new T.Matrix4().fromArray(drive.frames[0].matrices[23]);
  need(!heldPose.equals(startPose),'stationary-41');
  let sums,heldCount=0,deepMaxAbs41=0;
  try {
    for (const [pass,order] of [forward,forward.slice().reverse(),shuffle].entries()) {
      const measured=Array(1149);
      for (const q of order) {
        const t=times[q], hit=pair.seek(t), g=groups[q<571?0:q<1141?1:2];
        const {index:i,u,held}=hit;
        need(held===(t>=2 && t<=2.5) && (q>=571 || (i===q && !u)) &&
          (!held || i===285 && !u) && (i!==285 || t<=2.5 || u===(t-2.5)/(data.frames[286].t-2.5)),
          'sample-clock');
        if (!pass && held) heldCount++;
        for (const n of indices) {
          sample(ref,data.frames[i].matrices[n],data.frames[i+1]?.matrices[n],u);
          need(left[n].matrixWorld.equals(ref),'recording-changed');
          if (!pass) g.left++;
        }
        for (const n of context) {
          need(left[n].matrixWorld.equals(right[n].matrixWorld),'context-changed');
          if (!pass) {
            g.recorded++;
            if (n===20) g.control20++;
          }
        }
        for (const n of supports) {
          need(left[n].geometry===right[n].geometry,'foot-geometry');
          if (context.includes(n)) {
            need(left[n].material===right[n].material && left[n].matrixWorld.equals(right[n].matrixWorld),
              'foot-context');
          } else if (distal.includes(n) && n!==25) {
            need(right[n].matrix!==right[25].matrix &&
              right[n].matrixWorld.equals(right[25].matrixWorld),'distal-split');
            if (!pass) g.distalInstances++;
          }
          if (!pass) g.feet++;
        }
        measured[q]=slots.map((n,j)=>{
          sample(ref,drive.frames[i].matrices[j],drive.frames[i+1]?.matrices[j],u);
          need(right[n].matrixWorld.equals(ref),'prediction-changed');
          const a=left[n].matrixWorld.elements, b=right[n].matrixWorld.elements;
          let error=0;
          for (let c=0;c<16;c++) error=Math.max(error,Math.abs(a[c]-b[c]));
          g.maxAbs=Math.max(g.maxAbs,error);
          if (n===41) {
            g.maxAbs41=Math.max(g.maxAbs41,error);
            if (held) {
              need(right[n].matrixWorld.equals(heldPose),'held-patella');
              deepMaxAbs41=Math.max(deepMaxAbs41,error);
            }
            if (t===4.5) need(right[n].matrixWorld.equals(startPose),'patella-return');
          }
          g.maxOriginMm=Math.max(g.maxOriginMm,1000*Math.hypot(a[12]-b[12],a[13]-b[13],a[14]-b[14]));
          if (!pass) {
            g.calculated++;
            if (j<23) g.previous++;
            else g.added++;
          }
          return b.slice();
        });
        if (!pass) {
          const delta=readFloor();
          for (const key of Object.keys(delta)) maxMinYDeltaMm[key]=Math.max(maxMinYDeltaMm[key],delta[key]);
          g.right=g.recorded+g.calculated;
          g.times++;
        }
      }
      sums=await hashes(measured);
      need(Object.keys(sums).every(k=>sums[k]===drive[k]),'rendered-keys');
    }
    need(heldCount===6 && groups.every(g=>g.maxAbs<1e-8 && g.left===g.right && g.recorded===136*g.times && g.control20===g.times &&
      g.calculated===24*g.times && g.previous===23*g.times && g.added===g.times &&
      g.feet===34*g.times && g.distalInstances===14*g.times),'comparison');
    need((await data.capture()).sha256===source.sha256 &&
      (await snapshotScene(scene)).sha256===source.sha256,'post-geometry');
    return Object.freeze({kind:data.kind,slots:160,contexts:136,computed:24,sharedViews:14,representative:25,binding:drive.binding,footSlots:34,
      groups:Object.freeze(groups.map(Object.freeze)),heldCount,deepMaxAbs41,orders:3,seeks:3447,
      maxMinYDeltaMm:Object.freeze(maxMinYDeltaMm),floorSamples:1149,
      ...sums,clock:data.clockHash,geometry:source.sha256,replay:data.sourceHash??null,
      seek2BKeys:data.kind==='seek2'?571:0,registeredFK:0,intermediateFK:0,contactPhysics:false});
  } finally {
    pair.seek(saved);
  }
}
