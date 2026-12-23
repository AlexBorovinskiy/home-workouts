// This module has no target reader. The lock is computed over completed world
// keys and the exact samples that the single player timeline will produce.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {worldPlayback} from '../engine-01-a-offline-player/importer.mjs';
import {prepare,checkProfile,sizes,sha,hashRow,newHash} from '../engine-01-a-upper-integration/profile.mjs';
import {queries} from '../engine-01-a-upper-integration/times.mjs';
import {prepareLower,verifiedLower,read} from './lower.mjs';
import {all,freeze,need,lower,side,pins,sourcePins,instant,clockCheck,rolesCheck,matrixCheck} from './contract.mjs';

// Verified name hashes from weld.mjs. No assumption that two equal poses
// identify the two native pelvis instances. S1 is a source role, not a root.
const native=new Map([
  [107,'e9c26a3bfce8634bae8ac458e495240bfede2b0944249d92f926e39f99eec0ca'],
  [127,'13299048db03dc06dcca633533830d4f8498bebd68229052a630b165720c51c4'],
  [128,'3c4edd7817af3412a799fff47ee1db230f9b1f8e95e504d17612a38b9614e12a']
]);

function lowerRoles(legs) {
  const registry=new Map(legs.added.map(r=>[r.slot,r]));
  registry.set(0,{geometry:'tibia',group:'lower'});
  registry.set(19,{geometry:'femur',group:'femur'});
  return legs.slots.map(k=>{
    if (native.has(k)) return [k,'conditioned',side(k),k===107?'spine':'pelvis',false,native.get(k),native.get(k)];
    const left=k>=21, r=registry.get(left?k-21:k);
    need(r && k<42,'leg-role');
    // Exact 23/26/45 registry rule. The full table is independently pinned
    // from C05 metadata. Sides and ray membership survive shared motion.
    const id=r.geometry+(left?'-l':'-r');
    if (!left && r.id) need(id===r.id && r.mirrorZ===false && r.side==='R','right-role');
    return [k,'conditioned',left?'left':'right',r.group,left,sha(id),sha(r.geometry)];
  });
}

function upperRoles(top) {
  return top.entries.map(({slot:k,record:r,id,tag})=>{
    if (!r) {
      need(tag==='thorax','thorax-role');
      return [k,tag,null,k>=135?'thorax':'spine',false,sha(id),sha(id)];
    }
    need(r.slot===k && r.mesh.id===id && (r.side??null)===side(k),'upper-side');
    return [k,tag,r.side??null,r.mesh.group,r.mesh.mirrorZ,sha(id),sha(r.mesh.geometry)];
  });
}

export function route(bottom,top) {
  const bySlot=new Map();
  for (const [isLower,columns] of [[true,bottom],[false,top]]) {
    for (const [j,k] of columns.entries()) {
      need(Number.isInteger(k) && k>=0 && k<160 && !bySlot.has(k),'duplicate-slot');
      need(lower(k)===isLower,'seam-owner');
      bySlot.set(k,freeze({isLower,j}));
    }
  }
  need(bySlot.size===160 && bottom.length===45 && top.length===115,'missing-slot');
  return freeze(all.map(k=>bySlot.get(k)));
}

export function sameInstant(a,b) {
  need(a && b && ['t','phase','pelvisDropMm','holdUntil'].every(f=>Object.is(a[f],b[f])),
    'seam-clock');
}

function combine(top,legs) {
  const columns=route(legs.slots,top.entries.map(e=>e.slot));
  return freeze(top.frames.map((a,i)=>{
    const b=legs.drive.frames[i];
    sameInstant(a,b);
    need(a.matrices.length===115 && b.matrices.length===45,'key-width');
    const matrices=columns.map(({isLower,j})=>{
      const m=(isLower?b:a).matrices[j];
      need(Object.isFrozen(m),'mutable-source');
      matrixCheck(m);
      // A representative may drive several objects. Give each a unique,
      // immutable pose cell even when the previous solver shared an array.
      return freeze(m.slice());
    });
    return freeze({...instant(a),matrices:freeze(matrices)});
  }));
}

export function forecast(frames,legs,upper) {
  const work=all.map(()=>({matrix:new T.Matrix4()})), player=worldPlayback(T,work,frames);
  const times=queries(frames), total=newHash(), top=newHash(), base=newHash(), other=newHash();
  const copy=new T.Matrix4();
  let keySha256, held=0;
  need(player.bottom===285 && player.end===4.5 && times.length===1149 &&
    new Set(times).size===1149,'schedule');
  for (const [q,t] of times.entries()) {
    const hit=player.seek(t);
    need(hit.held===(t>=2 && t<=2.5) && (!hit.held || hit.index===285 && hit.u===0) &&
      (q>=571 || hit.index===q && hit.u===0),'forecast-clock');
    if (hit.held) held++;
    hashRow(total,work.map(o=>o.matrix.elements));
    hashRow(top,upper.map(k=>work[k].matrix.elements));
    // Match d9d4400e's own digest convention solely for its receipt. Never
    // use this multiplication to place an object or to modify the bank.
    hashRow(q<571?base:other,legs.map(k=>copy.identity().multiply(work[k].matrix).toArray()));
    if (q===570) {
      keySha256=total.copy().digest('hex');
      need(top.copy().digest('hex')===pins.upperKeys,'upper-keys');
    }
  }
  need(held===6 && top.digest('hex')===pins.upperAll &&
    base.digest('hex')===pins.legKeys && other.digest('hex')===pins.legSamples,'split-forecast');
  return freeze({keySha256,forecastSha256:total.digest('hex')});
}

export async function join(top,legs) {
  checkProfile(top);
  verifiedLower(legs);
  const u=top.receipt, d=legs.drive, p=legs.proof;
  need(u.clock===d.clock && d.clock===pins.clock && u.table===pins.table &&
    u.builder===p.builder && p.builder===pins.builder &&
    d.keys===pins.legKeys && d.samples===pins.legSamples &&
    u.keySha256===pins.upperKeys && u.forecastSha256===pins.upperAll &&
    JSON.stringify(u.source)===JSON.stringify(sourcePins.projections) &&
    d.sha===sourcePins.drive && d.source===sourcePins.profileSource &&
    ['producer','lowerBlob','lowerSha256'].every(k=>p[k]===sourcePins[k]),'provenance');
  await clockCheck(top.frames);
  await clockCheck(d.frames);
  const roles=freeze([...lowerRoles(legs),...upperRoles(top)].sort((a,b)=>a[0]-b[0]).map(freeze));
  await rolesCheck(roles);
  const frames=combine(top,legs);
  const sums=forecast(frames,legs.slots,top.entries.map(e=>e.slot));
  const header=Buffer.from(JSON.stringify({pins,sourcePins,roles,clock:frames.map(instant),...sums})+'\n');
  const cells=new Float64Array(571*160*16);
  let n=0;
  for (const {matrices} of frames) for (const pose of matrices) {cells.set(pose,n);n+=16;}
  need(n===cells.length && sha(cells)===sums.keySha256,'key-bytes');
  return Buffer.concat([header,Buffer.from(cells.buffer)]);
}

export async function build(paths) {
  need(paths.length===6,'inputs');
  const top=await prepare(...sizes.map((size,i)=>read(paths[i],size,sourcePins.projections[i])));
  const legs=await prepareLower(paths[4],paths[5]);
  return join(top,legs);
}
