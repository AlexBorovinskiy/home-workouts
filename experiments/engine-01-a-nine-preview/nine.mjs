// Nine independently issued tracks. The reference recording never enters this module.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import * as six from '../engine-01-a-six-preview/six.mjs';
import {solve,links} from '../engine-01-a-left-hindfoot/chain.mjs';
import {hashRows,queries} from '../engine-01-a-left-preview/chain-view.mjs';
import {worldPlayback,worldSampler} from '../engine-01-a-offline-player/importer.mjs';
import {digest} from '../engine-01-a-offline-player/archive.mjs';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {proof,header,size,offset,profileSha,nineKeys,nineSamples} from './nine-format.mjs';

const {Matrix4}=T;
export {size};
export const foot=Object.freeze(links.map(r=>r.left));
export const slots=Object.freeze([...six.slots,...foot]);
const issued=new WeakMap();

export async function hashes(rows) {
  need(rows.length===1149 && rows.every(row=>row.length===9),'nine-rows');
  const keys=rows.slice(0,571), samples=rows.slice(571);
  const last=row=>row.slice(6);
  const prior=await six.hashes(rows.map(row=>row.slice(0,6)));
  return Object.freeze({keys:await hashRows(keys),samples:await hashRows(samples),
    sixKeys:prior.keys,sixSamples:prior.samples,
    footKeys:await hashRows(keys.map(last)),footSamples:await hashRows(samples.map(last))});
}

async function seal(previous,locals,sha) {
  const real=previous.kind==='seek2';
  if (real) six.checkProfile(previous);
  need(previous.frames.length===571 && previous.frames.every(k=>k.matrices.length===6) &&
    previous.frames.every(k=>Object.isFrozen(k.matrices[4])) &&
    six.slots[4]===21 && links.every((r,j)=>r.parent===[21,23,24][j]) &&
    locals.length===571 && Object.isFrozen(locals),'input-roles');
  const frames=Object.freeze(previous.frames.map((k,i)=>{
    const children=solve(k.matrices[4],locals[i]);
    return Object.freeze({...k,matrices:Object.freeze([...k.matrices,...children])});
  }));
  const objects=slots.map(()=>({matrix:new Matrix4()}));
  const player=worldPlayback(T,objects,frames);
  const rows=queries(frames).map(t=>{
    const hit=player.seek(t);
    need(hit.time===t && hit.held===(t>=2 && t<=2.5) &&
      (!hit.held || hit.index===285 && hit.u===0),'hold-time');
    // Use the same identity parent as the scene graph, including signed zeros.
    return objects.map(o=>new Matrix4().multiply(o.matrix).toArray());
  });
  const sums=await hashes(rows);
  need(sums.sixKeys===previous.keys && sums.sixSamples===previous.samples,'six-regression');
  if (real) need(previous.clock===proof.clock && sums.footKeys===proof.footKeys &&
    sums.footSamples===proof.footSamples && sums.keys===nineKeys && sums.samples===nineSamples,
    'hindfoot-regression');
  const drive=Object.freeze({kind:previous.kind,sha,clock:previous.clock,frames,...sums});
  issued.set(drive,{previous,locals});
  return drive;
}

export async function projectProfile(input) {
  need(arguments.length===1 && input instanceof Uint8Array && input.length===size,'profile-size');
  const raw=new Uint8Array(input);
  need(await digest(raw)===profileSha,'profile-identity');
  need(new TextDecoder('utf-8',{fatal:true}).decode(raw.subarray(0,header.length))===header &&
    new Uint8Array(new Uint16Array([1]).buffer)[0]===1,'profile-format');
  const previous=await six.projectProfile(raw.subarray(header.length,offset));
  const data=new Float64Array(raw.slice(offset).buffer);
  need(data.every(Number.isFinite) && data.length===571*48,'local-columns');
  const locals=Object.freeze(previous.frames.map((_,i)=>Object.freeze(foot.map((_,j)=>{
    const start=(3*i+j)*16;
    return Object.freeze(Array.from(data.subarray(start,start+16)));
  }))));
  for (const j of foot.keys()) {
    need(await hashRows(locals.map(row=>[row[j]]))===proof.locals[j],'local-identity');
  }
  return seal(previous,locals,profileSha);
}

export function checkProfile(drive) {
  need(issued.has(drive) && drive.kind==='seek2' && drive.sha===profileSha,'nine-profile-required');
  six.checkProfile(issued.get(drive).previous);
}

export function demoDrive(previous,locals) {
  need(previous.kind==='demo' && previous.sha===null,'synthetic-only');
  return seal(previous,locals,null);
}

// A same-value replay write must invalidate the render receipt too.
function watch(mesh,slot) {
  const matrix=mesh.matrix;
  let seq=0;
  const elements=new Proxy(matrix.elements,{
    set(a,k,v){seq++;return Reflect.set(a,k,v);},
    defineProperty(a,k,desc){seq++;return Reflect.defineProperty(a,k,desc);}
  });
  matrix.elements=elements;
  return ()=>{
    need(mesh.matrix===matrix && matrix.elements===elements,'view-'+slot);
    return seq;
  };
}

export function motion(drive,right) {
  const state=issued.get(drive);
  need(state && right.length===160 && new Set(slots.map(i=>right[i].matrix)).size===9,'view-source');
  const {previous,locals}=state;
  const names=drive.kind==='seek2'?links.map(r=>r.name+'-l'):['boot-l','heel-l','toe-l'];
  need(foot.every((s,j)=>right[s].name===names[j]),'foot-roles');
  const prior=six.motion(previous,right);
  const revisions=foot.map(s=>watch(right[s],s));
  const sample=worldSampler(T), expected=new Matrix4();
  let last;
  function seek(t) {
    const hit=prior.seek(t);
    const {index:i,u}=hit, key=drive.frames[i], next=drive.frames[i+1];
    need(hit.time===t && hit.held===(t>=2 && t<=2.5),'foot-time');
    // At a key (also during hold) consume the live same-key computed 21.
    // Else sample already solved world keys. No interpolated local FK.
    const parent=right[21].matrix;
    if (!u) need(parent.elements.every((v,j)=>v===key.matrices[4][j]),'parent-key');
    const children=u?null:solve(parent.elements,locals[i]);
    const receipt=foot.map((s,j)=>{
      const mesh=right[s], rev=revisions[j], before=rev();
      sample(expected,key.matrices[6+j],next?.matrices[6+j],u);
      if (children) mesh.matrix.fromArray(children[j]);
      else mesh.matrix.copy(expected);
      mesh.matrixWorldNeedsUpdate=true;
      need(rev()>before && mesh.matrix.equals(expected),'foot-pose-'+s);
      return rev();
    });
    prior.verify(hit);
    last={hit,receipt};
    return hit;
  }
  function verify(hit) {
    need(last && hit===last.hit,'foot-event');
    prior.verify(hit);
    for (const [j,s] of foot.entries()) need(revisions[j]()===last.receipt[j],'foot-write-'+s);
  }
  return Object.freeze({seek,verify,end:prior.end,bottom:prior.bottom});
}
