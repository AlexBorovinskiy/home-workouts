// Full numerical sweep of the actual two scenes (no 1,149 GPU readbacks).
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {worldSampler,snapshotScene} from '../engine-01-a-offline-player/importer.mjs';
import {indices,context} from './comparison.mjs';
import {queries} from '../engine-01-a-left-preview/chain-view.mjs';
import {slots,hashes} from './six.mjs';

export async function audit(pair) {
  const {data,scene,left,right,drive,supports}=pair;
  const saved=pair.pose.time;
  const source=await data.capture(), target=await snapshotScene(scene);
  need(source.count===160 && source.sha256===target.sha256,'mesh-snapshot');
  const times=queries(drive.frames), measured=Array(1149);
  const original=worldSampler(T), predicted=worldSampler(T), ref=new T.Matrix4();
  const groups=['keys','midpoints','probes'].map(group=>({group,times:0,left:0,right:0,
    calculated:0,recorded:0,feet:0,maxAbs:0,maxOriginMm:0}));
  try {
    for (let k=0;k<times.length;k++) {
      // Cover the complete schedule in nonmonotonic order, but hash in source order.
      const q=(173*k+31)%1149;
      const t=times[q], hit=pair.seek(t), g=groups[q<571?0:q<1141?1:2];
      const {index:i,u,held}=hit;
      need(held===(t>=2 && t<=2.5) && (q>=571 || (i===q && !u)) &&
        (!held || i===285 && !u) && (i!==285 || t<=2.5 || u===(t-2.5)/(data.frames[286].t-2.5)),
        'sample-clock');
      for (const n of indices) {
        original(ref,data.frames[i].matrices[n],data.frames[i+1]?.matrices[n],u);
        need(left[n].matrixWorld.equals(ref),'recording-changed');
        g.left++;
      }
      for (const n of context) {
        need(left[n].matrixWorld.equals(right[n].matrixWorld),'context-changed');
        g.recorded++;
      }
      for (const n of supports) {
        need(left[n].geometry===right[n].geometry && left[n].material===right[n].material &&
          left[n].matrixWorld.equals(right[n].matrixWorld),'support-changed');
        g.feet++;
      }
      measured[q]=slots.map((n,j)=>{
        predicted(ref,drive.frames[i].matrices[j],drive.frames[i+1]?.matrices[j],u);
        need(right[n].matrixWorld.equals(ref),'prediction-changed');
        const a=left[n].matrixWorld.elements, b=right[n].matrixWorld.elements;
        for (let c=0;c<16;c++) g.maxAbs=Math.max(g.maxAbs,Math.abs(a[c]-b[c]));
        g.maxOriginMm=Math.max(g.maxOriginMm,1000*Math.hypot(a[12]-b[12],a[13]-b[13],a[14]-b[14]));
        g.calculated++;
        return b.slice();
      });
      g.right=g.recorded+g.calculated;
      g.times++;
    }
    need(groups.every(g=>g.maxAbs<1e-8 && g.left===g.right && g.recorded===154*g.times &&
      g.calculated===6*g.times && g.feet===34*g.times),'comparison');
    const sums=await hashes(measured);
    need(Object.keys(sums).every(k=>sums[k]===drive[k]),'rendered-keys');
    need((await data.capture()).sha256===source.sha256 &&
      (await snapshotScene(scene)).sha256===source.sha256,'post-geometry');
    return Object.freeze({kind:data.kind,slots:160,contexts:154,computed:6,footSlots:34,
      groups:Object.freeze(groups.map(Object.freeze)),
      ...sums,clock:data.clockHash,geometry:source.sha256,replay:data.sourceHash??null,
      seek2BKeys:data.kind==='seek2'?571:0,registeredFK:0,intermediateFK:0,contactPhysics:false});
  } finally {
    pair.seek(saved);
  }
}
