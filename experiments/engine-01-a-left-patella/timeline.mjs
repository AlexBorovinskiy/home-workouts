// Use the comparison player's own clock, world interpolation and hold rule.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {worldPlayback} from '../engine-01-a-offline-player/importer.mjs';
import {queries} from '../engine-01-a-left-preview/chain-view.mjs';
import {need} from '../engine-01-a-left-hip/basis.mjs';

const groups={keys:[0,571],midpoints:[571,1141],probes:[1141,1149]};
export const same=(a,b)=>a.length===b.length && a.every((v,i)=>Object.is(v,b[i]));
export const sameHit=(a,b)=>['time','index','u','held','depth'].every(k=>a[k]===b[k]);

export function player(clock,keys) {
  need(clock.length===571 && keys.length===571,'schedule');
  const mesh={matrix:new T.Matrix4()};
  const viewer=worldPlayback(T,[mesh],clock.map((k,i)=>({...k,matrices:[keys[i]]})));
  need(viewer.bottom===285 && viewer.end===4.5 && clock[285].t===2 && clock[285].holdUntil===2.5,
    'schedule-hold');
  return t=>{
    const hit=viewer.seek(t), {index:i,u,held}=hit;
    need(hit.time===t && held===(t>=2 && t<=2.5) && t>=clock[i].t &&
      (!clock[i+1] || t<clock[i+1].t),'sample-time');
    if (held) need(i===285 && !u,'sample-hold');
    if (i===285 && t>2.5) need(u===(t-2.5)/(clock[286].t-2.5),'sample-release');
    if (held || t===clock[i].t) need(u===0 && same(mesh.matrix.elements,keys[i]),'sample-key');
    return Object.freeze({hit:Object.freeze(hit),world:Object.freeze(mesh.matrix.toArray())});
  };
}

export function sweep(clock,seek) {
  const times=queries(clock), results=Array(times.length);
  const forward=times.map((_,i)=>i).sort((a,b)=>times[a]-times[b]);
  const shuffle=times.map((_,i)=>(173*i+31)%1149);
  need(times.length===1149 && new Set(times).size===1149 && new Set(shuffle).size===1149,'time-queries');
  for (const order of [forward,forward.slice().reverse(),shuffle]) {
    for (const q of order) {
      const sample=seek(times[q]);
      need(sample.hit.time===times[q] && (!results[q] || (sameHit(sample.hit,results[q].hit) &&
        same(sample.world,results[q].world))),'seek-history');
      results[q]=sample;
    }
  }
  need(results.filter(s=>s.hit.held).length===6 &&
    results.slice(0,571).every((s,i)=>s.hit.index===i && !s.hit.u) &&
    same(results[0].world,results[570].world),'cycle');
  return Object.freeze(results);
}

export function residual(rows,expected) {
  need(rows.length===1149 && expected.length===1149,'comparison-length');
  const out={};
  for (const [name,[start,end]] of Object.entries(groups)) {
    let maxAbs=0,maxOriginMm=0;
    for (let i=start;i<end;i++) {
      need(sameHit(rows[i].hit,expected[i].hit),'comparison-clock');
      const a=rows[i].world, b=expected[i].world;
      for (let j=0;j<16;j++) maxAbs=Math.max(maxAbs,Math.abs(a[j]-b[j]));
      maxOriginMm=Math.max(maxOriginMm,1000*Math.hypot(a[12]-b[12],a[13]-b[13],a[14]-b[14]));
    }
    need(Number.isFinite(maxAbs+maxOriginMm),'comparison-values');
    out[name]={count:end-start,maxAbs,maxOriginMm};
  }
  return out;
}
