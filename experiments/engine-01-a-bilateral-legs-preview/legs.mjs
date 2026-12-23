// The actual player and the CLI share this exact solver and sampling path.
// No recording parameter. The issued profile hides all mutable working state.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {digest} from '../engine-01-a-offline-player/archive.mjs';
import {worldPlayback,worldSampler} from '../engine-01-a-offline-player/importer.mjs';
import {hashRows,queries} from '../engine-01-a-left-preview/chain-view.mjs';
import * as prior from '../engine-01-a-26-preview/proximal.mjs';
import {added,checkRoles} from './leg-roles.mjs';
import {connect,distribute} from './right-links.mjs';
import {proof,header,offset,start,size,profileSha} from './legs-format.mjs';

export {size};
const freeze=Object.freeze, issued=new WeakMap();
export const slots=freeze([...prior.slots,...added.map(r=>r.slot)]);
const column=new Map(slots.map((slot,j)=>[slot,j]));

export async function hashes(rows) {
  need(rows.length===1149 && rows.every(r=>r.length===45),'placement-count');
  const old=await prior.hashes(rows.map(r=>r.slice(0,26)));
  const a=rows.slice(0,571),b=rows.slice(571),extra=r=>r.slice(26);
  return freeze({...old,oldKeys:old.keys,oldSamples:old.samples,
    addedKeys:await hashRows(a.map(extra)),addedSamples:await hashRows(b.map(extra)),
    keys:await hashRows(a),samples:await hashRows(b)});
}

async function seal(previous,mount,commands,sha) {
  const real=previous.kind==='seek2';
  if (real) prior.checkProfile(previous);
  need(previous.frames.length===571 && column.size===45 && column.get(19)===24 && column.get(0)===25 &&
    commands.every(row=>row.every(a=>a.length===16 && a.every(Number.isFinite))) &&
    await checkRoles()===proof.table,'source-layout');
  const tibia={matrix:new T.Matrix4()}, femur={matrix:new T.Matrix4()};
  const solve=connect(mount,commands,previous.frames,tibia,femur);
  const frames=freeze(previous.frames.map((k,i)=>{
    const row=k.matrices.slice();
    need(row.length===26 && row.every(Object.isFrozen),'source-parents');
    tibia.matrix.fromArray(row[25]);
    femur.matrix.fromArray(row[24]);
    const solved=solve({index:i,time:k.t,u:0,held:i===285},tibia,femur);
    distribute(n=>solved[n],(slot,m)=>{
      need(row.length===column.get(slot),'slot-order');
      row.push(freeze(m.toArray()));
      return m;
    });
    return freeze({...k,matrices:freeze(row)});
  }));
  const work=slots.map(()=>({matrix:new T.Matrix4()}));
  const player=worldPlayback(T,work,frames);
  const rows=queries(frames).map(t=>{
    const h=player.seek(t);
    need(h.time===t && h.held===(t>=2 && t<=2.5) &&
      (!h.held || h.index===285 && h.u===0),'seal-clock');
    return work.map(o=>new T.Matrix4().multiply(o.matrix).toArray());
  });
  const sums=await hashes(rows);
  need(sums.oldKeys===previous.keys && sums.oldSamples===previous.samples &&
    rows[0].slice(26).every((m,j)=>m.every((x,k)=>x===rows[570][26+j][k])),'prior-or-return');
  if (real) {
    need(sha===profileSha && previous.sha===proof.previousSha && previous.clock===proof.clock &&
      sums.oldKeys===proof.oldKeys && sums.oldSamples===proof.oldSamples,'prior-forecast');
    need(sums.addedKeys==='17a029474b6d9cffa1a69411894f99dfc86601edcaec69a417d3ee7aa8b50551' &&
      sums.addedSamples==='2a36234d662c178d9f9786accd015346a3892355da19a1d61fa62bd64ad6d679' &&
      sums.keys==='91f6eb0f57c51ff8a5dd2eefb39196885ae7f3a0a486de55a51a84a791834e5e' &&
      sums.samples==='0dcb541eaa2d11d25fe47411750683bc276b2df8c866e62c361e3ed23c6d14a4',
      'leg-forecast');
  }
  const drive=freeze({kind:previous.kind,sha,clock:previous.clock,binding:previous.binding,
    source:previous.source,frames,...sums});
  issued.set(drive,{previous,commands,mount});
  return drive;
}

export async function projectProfile(input) {
  need(arguments.length===1 && input instanceof Uint8Array && input.length===size,'profile-size');
  const raw=new Uint8Array(input);
  need(await digest(raw)===profileSha,'profile-identity');
  need(new TextDecoder('utf-8',{fatal:true}).decode(raw.subarray(0,header.length))===header &&
    new Uint8Array(new Uint16Array([1]).buffer)[0]===1,'profile-format');
  const previous=await prior.projectProfile(raw.subarray(header.length,offset));
  need(await digest(raw.subarray(offset,start))===proof.mount &&
    await digest(raw.subarray(start))===proof.series,'profile-factors');
  const v=new Float64Array(raw.slice(offset).buffer);
  const take=k=>freeze(Array.from(v.subarray(k,k+16)));
  const commands=freeze(previous.frames.map((_,i)=>freeze([0,1,2,3].map(j=>take(16+64*i+16*j)))));
  for (const [j,hash] of proof.factors.entries())
    need(await hashRows(commands.map(k=>[k[j]]))===hash,'factor-'+j);
  return seal(previous,take(0),commands,profileSha);
}

export function checkProfile(drive) {
  need(issued.has(drive) && drive.kind==='seek2' && drive.sha===profileSha,'verified-profile-required');
  prior.checkProfile(issued.get(drive).previous);
}

export function demoDrive(previous,mount,commands) {
  need(previous.kind==='demo' && previous.sha===null,'robot-only');
  return seal(previous,mount,commands,null);
}

// Same write receipts as the previous adapter, confined to new working
// local matrices. Equal-valued writes are still a second pose source.
function watch(objects,slot,id) {
  const mesh=objects[slot], m=mesh.matrix;
  let changes=0;
  const a=new Proxy(m.elements,{
    set(t,k,v){changes++;return Reflect.set(t,k,v);},
    defineProperty(t,k,v){changes++;return Reflect.defineProperty(t,k,v);},
    deleteProperty(t,k){changes++;return Reflect.deleteProperty(t,k);}
  });
  m.elements=a;
  return ()=>{
    need(objects[slot]===mesh && mesh.name===id && mesh.matrix===m && m.elements===a,'view-'+slot);
    return changes;
  };
}

export function motion(drive,right) {
  const state=issued.get(drive);
  need(arguments.length===2 && state && right.length===160 &&
    new Set(right.map(o=>o.matrix)).size===160 &&
    new Set(right.map(o=>o.matrix.elements)).size===160,'view-source');
  const {previous,commands,mount}=state;
  const old=prior.motion(previous,right);
  const solve=connect(mount,commands,drive.frames,right[0],right[19]);
  const reads=new Map(added.map(({slot:i,id})=>{
    need(drive.kind==='demo' || right[i].name===id,'leg-role-'+i);
    return [i,watch(right,i,right[i].name)];
  }));
  const sample=worldSampler(T), expected=new T.Matrix4(), interpolated=new T.Matrix4();
  let last;
  function verify(hit) {
    need(hit && last?.hit===hit,'leg-event');
    old.verify(hit);
    for (const [slot,read] of reads) need(read()===last.counts.get(slot),'late-write-'+slot);
  }
  function seek(t) {
    need(arguments.length===1,'one-time');
    last=null;
    const counts=new Map();
    for (const [n,read] of reads) counts.set(n,read());
    const hit=old.seek(t);
    old.verify(hit);
    const {u,index:i}=hit, a=drive.frames[i].matrices, b=drive.frames[i+1]?.matrices;
    need(t===hit.time && hit.held===(t>=2 && t<=2.5),'leg-time');
    const solved=u?null:solve(hit,right[0],right[19]);
    const at=(m,slot)=>sample(m,a[column.get(slot)],b?.[column.get(slot)],u);
    // Keys and the entire hold consume live parents. At subframes sample
    // completed world endpoints with the original playback law.
    distribute(slot=>u?at(interpolated,slot):solved[slot],(slot,value)=>{
      const o=right[slot], read=reads.get(slot);
      need(read()===counts.get(slot),'early-write-'+slot);
      o.matrix.copy(value);
      o.matrixWorldNeedsUpdate=true;
      counts.set(slot,counts.get(slot)+16);
      need(read()===counts.get(slot) && o.matrix.equals(at(expected,slot)),'placement-'+slot);
      return o.matrix;
    });
    last={hit,counts};
    verify(hit);
    return hit;
  }
  return freeze({seek,verify,end:old.end,bottom:old.bottom});
}
