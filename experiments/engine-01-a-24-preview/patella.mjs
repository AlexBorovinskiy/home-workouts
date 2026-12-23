// The public API has no recording argument. 41 alone extends the old controller.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {compose} from '../engine-01-a-left-patella/pair.mjs';
import {queries,hashRows} from '../engine-01-a-left-preview/chain-view.mjs';
import {worldPlayback,worldSampler} from '../engine-01-a-offline-player/importer.mjs';
import {digest} from '../engine-01-a-offline-player/archive.mjs';
import * as prior from '../engine-01-a-23-preview/distal.mjs';
import {proof,profileSha,header,size,offset} from './patella-format.mjs';

export {size};
export const slots=Object.freeze([...prior.slots,41]);
const issued=new WeakMap();

export async function hashes(rows) {
  need(rows.length===1149 && rows.every(row=>row.length===24),'placement-count');
  const old=await prior.hashes(rows.map(r=>r.slice(0,23)));
  const a=rows.slice(0,571), b=rows.slice(571);
  return Object.freeze({...old,previousKeys:old.keys,previousSamples:old.samples,
    patellaKeys:await hashRows(a.map(row=>[row[23]])),
    patellaSamples:await hashRows(b.map(row=>[row[23]])),
    keys:await hashRows(a),samples:await hashRows(b)});
}

async function seal(previous,locals,sha) {
  const real=previous.kind==='seek2';
  if (real) prior.checkProfile(previous);
  need(previous.frames.length===571 && slots[3]===40 && slots[23]===41 && !slots.includes(20) &&
    new Set(slots).size===24 && Object.isFrozen(locals) && locals.length===571 &&
    locals.every(a=>Object.isFrozen(a) && a.length===16 && a.every(Number.isFinite)),'inputs-41');
  const frames=Object.freeze(previous.frames.map((f,i)=>{
    need(f.matrices.length===23 && Object.isFrozen(f.matrices[3]),'parent-40');
    const placement=compose(f.matrices[3],locals[i]);
    return Object.freeze({...f,matrices:Object.freeze([...f.matrices,placement])});
  }));
  const work=slots.map(()=>({matrix:new T.Matrix4()}));
  const viewer=worldPlayback(T,work,frames);
  const rows=queries(frames).map(t=>{
    const hit=viewer.seek(t);
    need(hit.time===t && hit.held===(t>=2 && t<=2.5) &&
      (!hit.held || hit.index===285 && !hit.u),'seal-clock');
    return work.map(o=>new T.Matrix4().multiply(o.matrix).toArray());
  });
  const sums=await hashes(rows);
  need(sums.previousKeys===previous.keys && sums.previousSamples===previous.samples &&
    rows[0][23].every((v,j)=>v===rows[570][23][j]),'prior-or-return');
  if (real) {
    need(sha===profileSha && previous.sha===proof.previousSha && previous.clock===proof.clock &&
      sums.keys==='d99edc2a24aea6da41b2a93ab3c697a89498748f8960c4558d8e4d731966c330' &&
      sums.samples==='d8ad4d4c68cc355dce7ff8928b345f3cac7f0a277ca89ef6ee1fed8901ff9888' &&
      await hashRows(frames.map(f=>[f.matrices[3]]))===proof.parent40 &&
      ['previousKeys','previousSamples','patellaKeys','patellaSamples'].every(k=>sums[k]===proof[k]),
      'integrated-forecast');
  }
  const drive=Object.freeze({kind:previous.kind,sha,clock:previous.clock,binding:previous.binding,
    source:real?proof.sourceSeal:null,frames,...sums});
  issued.set(drive,{previous,locals});
  return drive;
}

export async function projectProfile(input) {
  need(arguments.length===1 && input instanceof Uint8Array && input.length===size,'profile-size');
  const raw=new Uint8Array(input);
  need(await digest(raw)===profileSha,'profile-identity');
  need(new TextDecoder('utf-8',{fatal:true}).decode(raw.subarray(0,header.length))===header &&
    new Uint8Array(new Uint16Array([1]).buffer)[0]===1,'profile-format');
  const previous=await prior.projectProfile(raw.subarray(header.length,offset));
  const bytes=raw.slice(offset);
  need(await digest(bytes)===proof.local41,'factor-41');
  const values=new Float64Array(bytes.buffer);
  const locals=Object.freeze(previous.frames.map((_,i)=>
    Object.freeze(Array.from(values.subarray(i*16,i*16+16)))));
  return seal(previous,locals,profileSha);
}

export function checkProfile(drive) {
  need(issued.has(drive) && drive.kind==='seek2' && drive.sha===profileSha,'verified-profile-required');
  prior.checkProfile(issued.get(drive).previous);
}

export function demoDrive(previous,locals) {
  need(previous.kind==='demo' && previous.sha===null,'robot-only');
  return seal(previous,locals,null);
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

export function motion(drive,right) {
  const state=issued.get(drive);
  need(arguments.length===2 && state && right.length===160 &&
    new Set(right.map(o=>o.matrix)).size===160 &&
    new Set(right.map(o=>o.matrix.elements)).size===160,'view-source');
  const {previous,locals}=state;
  const [name40,name41]=drive.kind==='seek2'?['femur-l','patella-l']:['thigh-l','knee-plate-l'];
  need(right[40].name===name40 && right[41].name===name41,'femur-role');
  const parent=right[40].matrix, child=right[41].matrix;
  const rev40=watch(right,40,name40), rev41=watch(right,41,name41);
  const old=prior.motion(previous,right);
  const expected=new T.Matrix4(), sample=worldSampler(T);
  let last;
  function verify(hit) {
    need(hit && hit===last?.hit,'patella-event');
    old.verify(hit);
    need(rev40()===last.femur,'late-write-40');
    need(rev41()===last.patella,'late-write-41');
  }
  function seek(t) {
    need(arguments.length===1,'one-time');
    const before=rev40(), untouched=rev41();
    const hit=old.seek(t);
    old.verify(hit);
    const {index:i,u}=hit, a=drive.frames[i].matrices, b=drive.frames[i+1]?.matrices;
    const femur=rev40();
    sample(expected,a[3],b?.[3],u);
    need(hit.time===t && femur>before && parent.equals(expected) &&
      hit.held===(t>=2 && t<=2.5),'live-parent-40');
    need(rev41()===untouched,'early-write-41');
    // Only at a key or in the hold does 41 consume the just-written 40.
    // Otherwise use the old world sampler on the completed 41 endpoints.
    sample(expected,a[23],b?.[23],u);
    if (u) child.copy(expected);
    else child.fromArray(compose(parent.elements,locals[i]));
    right[41].matrixWorldNeedsUpdate=true;
    need(rev41()===untouched+16 && child.equals(expected),'patella-pose');
    last={hit,femur,patella:rev41()};
    verify(hit);
    return hit;
  }
  return Object.freeze({seek,verify,end:old.end,bottom:old.bottom});
}
