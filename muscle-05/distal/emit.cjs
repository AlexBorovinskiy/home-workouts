'use strict';
// Pipe to offline.py only. No file writes, browser, clock driver or network.
const fs=require('node:fs');
const {createHash}=require('node:crypto');
const vm=require('node:vm');
const {rig}=require('../path.js');
const {support,propose}=require('./approach.cjs');

function need(b) {if(!b) throw Error('offline contract');}
function freeze(item) {
  if(item && typeof item==='object' && !Object.isFrozen(item)) {
    for(const k of Object.keys(item)) freeze(item[k]);
    Object.freeze(item);
  }
  return item;
}

// The only externally supplied executable input is the pinned Three r186
// dependency already present in the verified archive. Recipe and replay
// are inert parsed data. Mirror the viewer's exact-key shortcut and its TRS.
function sampler(three,frames) {
  need(createHash('sha256').update(three).digest('hex')===
       '1e71e71b8384bdd161d29b0ccb2663b81535612d55df393ed01a344a8aa9218b');
  const THREE=vm.runInNewContext(three+'\nTHREE;',{}, {timeout:15000});
  need(THREE.REVISION==='186');
  const a=new THREE.Matrix4(),b=new THREE.Matrix4();
  const start=new THREE.Vector3(),end=new THREE.Vector3();
  const p=new THREE.Vector3(),q=new THREE.Vector3();
  const u=new THREE.Quaternion(),v=new THREE.Quaternion();
  freeze(frames);
  return t=>{
    let i=0;
    while(i+1<frames.length && frames[i+1].t<=t) i++;
    const f=frames[i],g=frames[i+1]??f,leave=f.holdUntil??f.t;
    const alpha=t>leave ? (t-leave)/(g.t-leave) : 0;
    need(t>=0 && t<=frames.at(-1).t && alpha>=0 && alpha<1 && f.matrices.length===160);
    const matrices=f.matrices.map((m,j)=>{
      const n=g.matrices[j];
      if(!alpha || m.every((x,k)=>x===n[k])) return m;
      a.fromArray(m).decompose(start,u,p);
      b.fromArray(n).decompose(end,v,q);
      return Object.freeze(a.compose(start.lerp(end,alpha),u.slerp(v,alpha),p.lerp(q,alpha)).toArray());
    });
    const phase=t===0?'stance':i<285?'descent':i===285&&!alpha?'hold':i===570?'return':'ascent';
    const blend=k=>f[k]+alpha*(g[k]-f[k]);
    return {i,t,alpha,phase,knee:blend('kneeFlexDeg'),depth:blend('pelvisDropMm'),
            matrices:Object.freeze(matrices)};
  };
}

function emit({recipe,frames,three,times,obstacle,faceIds}) {
  need(obstacle && obstacle.closed===true && Array.isArray(times) && times.length>0);
  const sample=sampler(three,frames);
  const model=rig(freeze(recipe)), parts=model.surfaces;
  need(parts.map(p=>p.id).join(',')==='VL,VM,VI');
  const {index,sides,rings}=parts[0].geometry;
  need(sides===24 && rings===67 && index.length===3216*3);
  const regions=parts.map(({id,shape,geometry})=>{
    need(geometry.index.every((v,k)=>v===index[k]));
    return support(obstacle,faceIds[id],shape.cap);
  });
  const send=m=>process.stdout.write(JSON.stringify(m)+'\n');
  const floats=a=>process.stdout.write(Buffer.from(a.buffer,a.byteOffset,a.byteLength));
  send({index,sides,rings,count:times.length});
  for(const t of times) {
    const {matrices,...clock}=sample(t);
    const frame=Object.freeze(model.pose(matrices[19],matrices[20]));
    // Copy the unmodified emitted arrays before any proposed displacement.
    const r1=parts.map(p=>p.geometry.positions.slice());
    const result=parts.map((p,j)=>propose(p,frame,matrices[20],regions[j]));
    const stats=result.map(({visible,reason,lift,bound,pending})=>{
      need(!visible && Boolean(reason)!==Boolean(pending));
      return {reason,lift,bound};
    });
    need(result[0].reason==='control only');
    need(r1.every((p,k)=>p.every((x,i)=>x===parts[k].geometry.positions[i])));
    send({clock,stats});
    floats(Float64Array.from(matrices.flat()));
    for(const p of r1) floats(p);
    for(const p of result) if(p.pending) floats(p.pending);
  }
}

if(require.main===module) {
  need(!process.stdout.isTTY && require('node:os').endianness()==='LE');
  emit(JSON.parse(fs.readFileSync(0,'utf8')));
}
module.exports={sampler};
