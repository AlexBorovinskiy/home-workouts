// Browser and Node share this source-only solve and same-event scene adapter.
// Neither has a recording parameter, orientation switch or camera input.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {digest} from '../engine-01-a-offline-player/archive.mjs';
import {worldPlayback,worldSampler} from '../engine-01-a-offline-player/importer.mjs';
import {queries,hashRows} from '../engine-01-a-left-preview/chain-view.mjs';
import * as prior from '../engine-01-a-24-preview/patella.mjs';
import {connect} from './joints.mjs';
import {proof,header,offset,start,size,frame,profileSha} from './chain-format.mjs';

export {size};
export const slots=Object.freeze([...prior.slots,19,0]);
const issued=new WeakMap();

export async function hashes(rows) {
  need(rows.length===1149 && rows.every(row=>row.length===26),'placement-count');
  const old=await prior.hashes(rows.map(r=>r.slice(0,24)));
  const a=rows.slice(0,571), b=rows.slice(571), right=r=>[r[2],r[24],r[25]];
  return Object.freeze({...old,keptKeys:old.keys,keptSamples:old.samples,
    rightKeys:await hashRows(a.map(right)),rightSamples:await hashRows(b.map(right)),
    keys:await hashRows(a),samples:await hashRows(b)});
}

async function seal(previous,ref,commands,sha) {
  const real=previous.kind==='seek2';
  if (real) prior.checkProfile(previous);
  need(previous.frames.length===571 && slots[1]===127 && slots[2]===128 && slots[23]===41 &&
    new Set(slots).size===26 && [1,20].every(i=>!slots.includes(i)) &&
    Object.isFrozen(commands) && commands.length===571 && commands.every(k=>Object.isFrozen(k) &&
      Object.values(k).every(a=>Object.isFrozen(a) && a.every(Number.isFinite))),'source-layout');
  const left={matrix:new T.Matrix4()}, right={matrix:new T.Matrix4()};
  const link=connect(ref,commands,previous.frames,left,right);
  const frames=Object.freeze(previous.frames.map((f,i)=>{
    const m=f.matrices;
    need(m.length===24 && m[1]!==m[2] && Object.isFrozen(m[1]) && Object.isFrozen(m[2]),'parent-roles');
    left.matrix.fromArray(m[1]);
    right.matrix.fromArray(m[2]);
    const hit=Object.freeze({index:i,time:f.t,u:0,held:i===285});
    const femur=link.hip(hit,right), tibia=link.knee(hit,femur);
    return Object.freeze({...f,matrices:Object.freeze([...m,femur.elements,tibia.elements])});
  }));
  const work=slots.map(()=>({matrix:new T.Matrix4()}));
  const viewer=worldPlayback(T,work,frames);
  const rows=queries(frames).map(t=>{
    const h=viewer.seek(t);
    need(h.time===t && h.held===(t>=2 && t<=2.5) &&
      (!h.held || h.index===285 && !h.u),'seal-clock');
    // Compare the same representation as matrixWorld in an identity scene.
    return work.map(o=>new T.Matrix4().multiply(o.matrix).toArray());
  });
  const sums=await hashes(rows);
  need(sums.keptKeys===previous.keys && sums.keptSamples===previous.samples &&
    [24,25].every(j=>rows[0][j].every((v,k)=>v===rows[570][j][k])),'prior-or-return');
  if (real) {
    need(sha===profileSha && previous.sha===proof.previousSha && previous.clock===proof.clock &&
      previous.keys===proof.previousKeys && previous.samples===proof.previousSamples &&
      await hashRows(frames.map(f=>[f.matrices[2]]))===proof.role128,'integrated-parent');
    need(sums.rightKeys===proof.rightKeys && sums.rightSamples===proof.rightSamples,'integrated-right');
    need(sums.keys==='f6eeaa2ef9bcf4012e0a22af35931af9ad1f78d4ee63743334d7aad2a1da9e5e' &&
      sums.samples==='8dce9a5517d19f5cb1dbbea6ce5a4285ef2acd56d8adb33c8601d7d168234f54',
      'integrated-forecast');
  }
  const drive=Object.freeze({kind:previous.kind,sha,clock:previous.clock,binding:previous.binding,
    source:real?proof.sourceSeal:null,frames,...sums});
  issued.set(drive,{previous,ref,commands});
  return drive;
}

export async function projectProfile(input) {
  need(arguments.length===1 && input instanceof Uint8Array && input.length===size,'profile-size');
  const raw=new Uint8Array(input);
  need(await digest(raw)===profileSha,'profile-identity');
  need(new TextDecoder('utf-8',{fatal:true}).decode(raw.subarray(0,header.length))===header &&
    new Uint8Array(new Uint16Array([1]).buffer)[0]===1,'profile-format');
  const previous=await prior.projectProfile(raw.subarray(header.length,offset));
  need(await digest(raw.subarray(offset,start))===proof.reference &&
    await digest(raw.subarray(start))===proof.series,'profile-factors');
  const v=new Float64Array(raw.slice(offset).buffer);
  need(v.every(Number.isFinite),'profile-finite');
  const take=(k,n)=>Object.freeze(Array.from(v.subarray(k,k+n)));
  const ref=Object.freeze({...frame,pelvisRest:take(0,16),femurRest:take(16,16),
    p:take(32,3),f:take(35,3),c:take(38,3)});
  const commands=Object.freeze(previous.frames.map((_,i)=>{
    const j=41+i*31;
    return Object.freeze({rotation:take(j,9),center:take(j+9,3),sideChange:take(j+12,3),local:take(j+15,16)});
  }));
  for (const [name,key] of [['rotation','orientation'],['center','centers'],['sideChange','offsets'],['local','knee']])
    need(await hashRows(commands.map(c=>[c[name]]))===proof[key],'command-'+name);
  return seal(previous,ref,commands,profileSha);
}

export function checkProfile(drive) {
  need(issued.has(drive) && drive.kind==='seek2' && drive.sha===profileSha,'verified-profile-required');
  prior.checkProfile(issued.get(drive).previous);
}

export function demoDrive(previous,ref,commands) {
  need(previous.kind==='demo' && previous.sha===null,'robot-only');
  return seal(previous,ref,commands,null);
}

// Only consumer matrices are watched. A second write invalidates a draw
// even if the coefficients were restored before verification.
function watch(right,slot,id) {
  const o=right[slot], m=o.matrix;
  let changes=0;
  const a=new Proxy(m.elements,{
    set(t,k,v){changes++;return Reflect.set(t,k,v);},
    defineProperty(t,k,v){changes++;return Reflect.defineProperty(t,k,v);},
    deleteProperty(t,k){changes++;return Reflect.deleteProperty(t,k);}
  });
  m.elements=a;
  return ()=>{
    need(o===right[slot] && o.name===id && o.matrix===m && m.elements===a,'view-'+slot);
    return changes;
  };
}

// Bind by role and by object before accepting any pose. The geometry and
// full-ID digests are additionally checked by the scene importer.
export function motion(drive,right) {
  const state=issued.get(drive);
  need(arguments.length===2 && state && right.length===160 &&
    new Set(right.map(o=>o.matrix)).size===160 &&
    new Set(right.map(o=>o.matrix.elements)).size===160,'view-source');
  const {previous,ref,commands}=state;
  const real=drive.kind==='seek2';
  const parent=(i,side,id)=>{
    const name=right[i].name;
    if (!real) return name===id;
    const fields=JSON.parse(name);
    return fields.length===6 && fields[2]==='pelvis' && fields[3]===side;
  };
  need(parent(127,'L','port') && parent(128,'R','starboard') &&
    right[19].name===(real?'femur-r':'thigh-r') && right[0].name===(real?'tibia-r':'shin-r'),
    'right-roles');
  const ids=[127,128,19,0];
  const columns=ids.map(id=>slots.indexOf(id));
  const revisions=ids.map(i=>watch(right,i,right[i].name));
  const link=connect(ref,commands,drive.frames,right[127],right[128]);
  const old=prior.motion(previous,right);
  const sample=worldSampler(T), expected=new T.Matrix4();
  let last;
  function verify(hit) {
    need(hit && hit===last?.hit,'right-event');
    old.verify(hit);
    revisions.forEach((read,j)=>need(read()===last.counts[j],'late-write-'+ids[j]));
  }
  function seek(t) {
    need(arguments.length===1,'one-time');
    last=null;
    const before=revisions.map(read=>read());
    const hit=old.seek(t);
    old.verify(hit);
    const {index:i,u}=hit, a=drive.frames[i].matrices, b=drive.frames[i+1]?.matrices;
    need(t===hit.time && hit.held===(t>=2 && t<=2.5),'right-clock');
    const counts=revisions.map(read=>read());
    for (const [j,n] of [127,128].entries()) {
      const k=columns[j];
      sample(expected,a[k],b?.[k],u);
      need(right[n].matrix.equals(expected) && (u?counts[j]>before[j]:counts[j]===before[j]+16),
        'live-parent-'+n);
    }
    need(counts[2]===before[2] && counts[3]===before[3],'early-write');
    function put(j,solved) {
      const n=ids[j], mesh=right[n], k=columns[j];
      sample(expected,a[k],b?.[k],u);
      // At subframes use completed world endpoints only. A missing key
      // result has no fallback to either the recording or a cached sample.
      if (u) mesh.matrix.copy(expected);
      else mesh.matrix.copy(solved);
      mesh.matrixWorldNeedsUpdate=true;
      counts[j]+=16;
      need(revisions[j]()===counts[j] && mesh.matrix.equals(expected),'placement-'+n);
    }
    const femur=u?null:link.hip(hit,right[128]);
    put(2,femur);
    // The one-shot 19 object goes both to the view and to the knee call.
    // Never recapture an equal-valued mutable or replay matrix as the parent.
    put(3,u?null:link.knee(hit,femur));
    last={hit,counts};
    verify(hit);
    return hit;
  }
  return Object.freeze({seek,verify,end:old.end,bottom:old.bottom});
}
