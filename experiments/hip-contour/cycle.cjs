'use strict';
const {volume6, prepared, balanced}=require('./balance.cjs');

// Cubic in u on a single linear vertex interval. Endpoints share topology
// and reference frame. Use a constant normalization, never divide by a
// time-varying polynomial. The latter would not give a cubic.
function limits(samples) {
  const [v0,v1,v2,v3]=samples;
  const d1=v1-v0, d2=(v2-v1)-d1, d3=(v3-v2)-(v2-v1)-d2;
  const a=4.5*d3, b=4.5*(d2-d3), c=3*d1-1.5*d2+d3;
  const result={min:v0,max:v0,atMin:0,atMax:0};
  function consider(u,v) {
    if(!Number.isFinite(v)) throw Error('non-finite volume');
    if(v<result.min) { result.min=v; result.atMin=u; }
    if(v>result.max) { result.max=v; result.atMax=u; }
  }
  consider(1,v3);
  const scale=Math.max(Math.abs(3*a),Math.abs(2*b),Math.abs(c));
  if(!Number.isFinite(scale)) throw Error('coefficient overflow');
  if(scale===0) return result;
  const A=3*a/scale, B=2*b/scale, C=c/scale;
  const disc=B*B-4*A*C;
  const roots=[];
  if(A===0) {if(B!==0) roots.push(-C/B);}
  else if(disc>=0) {
    const q=-.5*(B+(B<0?-1:1)*Math.sqrt(disc));
    if(q===0) roots.push(-B/(2*A));
    else roots.push(q/A,C/q);
  }
  for(const u of roots) if(u>0 && u<1) consider(u,((a*u+b)*u+c)*u+v0);
  return result;
}

function volumeSamples(a,b,f,reference) {
  const v=new Float64Array(a.length);
  return [0,1,2,3].map(i=>{
    for(let k=0;k<a.length;k++) v[k]=a[k]+(b[k]-a[k])*(i/3);
    return volume6(v,f)/reference;
  });
}

// Merge a pair of aligned timelines before calling this routine if comparing
// streams with different sample times. Only linear interpolation is modelled.
function auditLinear(before,after,triangles,times) {
  const N=times.length;
  if (N<2 || N!==before.length || N!==after.length ||
      !times.every((t,k)=>Number.isFinite(t) && (!k || t>times[k-1])))
    throw Error('bad clock');
  const {base,f}=prepared({xyz:before[0],triangles});
  const ref=volume6(base,f);
  if (!(ref>0 && Number.isFinite(ref))) throw Error('initial volume');
  for(const series of [before,after]) for(const v of series)
    if(v.length!==base.length || !v.every(Number.isFinite)) throw Error('frame data');
  const low={value:Infinity},high={value:-Infinity},error={value:-1};
  let minSource=Infinity;
  for(let k=1;k<N;k++) {
    const src=volumeSamples(before[k-1],before[k],f,ref);
    const dst=volumeSamples(after[k-1],after[k],f,ref);
    const delta=limits(dst.map((v,i)=>v-src[i]));
    const out=limits(dst);
    const clock=u=>times[k-1]+u*(times[k]-times[k-1]);
    minSource=Math.min(minSource,limits(src).min);
    if(out.min<low.value) Object.assign(low,{value:out.min,time:clock(out.atMin)});
    if(out.max>high.value) Object.assign(high,{value:out.max,time:clock(out.atMax)});
    for(const [x,u] of [[delta.min,delta.atMin],[delta.max,delta.atMax]])
      if(Math.abs(x)>error.value) Object.assign(error,{value:Math.abs(x),signed:x,time:clock(u)});
  }
  return {low,high,error,minSource};
}

// Apply one strength to the entire sequence. Local direction may move with
// the pose, but pin masks, tissue indices, and reserve identity stay fixed.
// Guard inspects the full trial before returning true. Never patch a single
// failed frame by substituting the original and leaving its neighbours edited.
function cycle({before,triangles,times,axes,weights,requested,reserve,pins,
                strengths,maxMove,maxSpeed,maxSpeedJump,maxVolumeError,
                minVolume,hold,stillTolerance,guard}) {
  const N=times.length;
  if(![maxMove,maxSpeed,maxSpeedJump,maxVolumeError,minVolume,stillTolerance]
       .every(x=>Number.isFinite(x) && x>=0) || minVolume<=0 || minVolume>=1 ||
     !strengths.length || !strengths.every((x,k)=>x>0 && x<=1 && (!k || x<strengths[k-1])) ||
     axes.length!==N || weights.length!==N || !weights.every(x=>Number.isFinite(x)&&x>=0&&x<=1) ||
     typeof guard!=='function') throw Error('bad limits or fields');
  const audit=auditLinear(before,before,triangles,times);
  if(audit.minSource<minVolume) throw Error('source below floor');
  const [a,b]=hold;
  if(!Number.isFinite(a) || !Number.isFinite(b) || a>=b ||
     !times.includes(a) || !times.includes(b)) throw Error('need both pause boundaries');
  const anchor=times.indexOf(a);
  const size=before[0].length;
  function peak(p,q) {
    let v=0;
    for(let i=0;i<size;i+=3)
      v=Math.max(v,Math.hypot(p[i]-q[i],p[i+1]-q[i+1],p[i+2]-q[i+2]));
    return v;
  }
  function stable(sequence) {
    return peak(sequence[0],sequence[N-1])<=stillTolerance &&
      sequence.every((v,k)=>times[k]<a || times[k]>b || peak(v,sequence[anchor])<=stillTolerance);
  }
  if(!stable(before)) throw Error('input drift');
  const log=[];
  for(const strength of strengths) {
    const trial=[];
    let reason=null;
    for(let k=0;k<N;k++) {
      const result=balanced({xyz:before[k],triangles},{
        axis:axes[k], requested:Float64Array.from(requested,x=>x*strength*weights[k]),
        reserve,pins,maxMove,accept:()=>true
      });
      if(!result.xyz) {reason=result.reason;break;}
      trial.push(result.xyz);
    }
    if(reason) {log.push({strength,reason,index:trial.length});continue;}
    if(!stable(trial)) {log.push({strength,reason:'drift'});continue;}
    const zero=new Float64Array(size);
    let speed=0, jump=0, prev=null, first=null;
    for(let k=1;k<N;k++) {
      const dt=times[k]-times[k-1];
      const dv=Float64Array.from(trial[k],(v,i)=>
        ((v-before[k][i])-(trial[k-1][i]-before[k-1][i]))/dt);
      if(!first) first=dv;
      speed=Math.max(speed,peak(dv,zero));
      if(prev) jump=Math.max(jump,peak(dv,prev));
      prev=dv;
    }
    jump=Math.max(jump,peak(first,prev));
    if(!(speed<=maxSpeed && jump<=maxSpeedJump)) {
      log.push({strength,reason:'speed',speed,jump});continue;
    }
    const report=auditLinear(before,trial,triangles,times);
    if(report.low.value<minVolume || report.error.value>maxVolumeError) {
      log.push({strength,reason:'volume',report});continue;
    }
    if(guard(trial.map(v=>v.slice()),strength)!==true) {
      log.push({strength,reason:'guard'});continue;
    }
    return {trial,strength,report,speed,jump,log};
  }
  return {reason:'no admissible strength',log};
}
// Same amplitude across multiple source clocks or left/right homologues.
// Each stream keeps its own masks, positions, units and guards. Only jointly
// admissible changes are returned, never a partial set of streams.
function jointCycle(streams,strengths,acceptAll) {
  if(!Array.isArray(streams) || !streams.length || typeof acceptAll!=='function' ||
     !strengths.length || !strengths.every((x,k)=>x>0 && x<=1 && (!k || x<strengths[k-1])))
    throw Error('bad joint trial');
  const log=[];
  for(const strength of strengths) {
    const results=[];
    for(const input of streams) {
      const out=cycle({...input,strengths:[strength]});
      if(!out.trial) {
        log.push({...out.log[0],stream:results.length});break;
      }
      results.push(out);
    }
    if(results.length!==streams.length) continue;
    if(acceptAll(results.map(r=>r.trial.map(v=>v.slice())),strength)!==true) {
      log.push({strength,reason:'joint guard'});continue;
    }
    return {results,strength,log};
  }
  return {reason:'no common strength',log};
}
module.exports={auditLinear,cycle,jointCycle};
