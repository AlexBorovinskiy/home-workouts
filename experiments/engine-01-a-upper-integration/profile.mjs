// Pure par A forecast. This file has no replay reader or lower-chain inputs.
import {createHash} from 'node:crypto';
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {clockDigest} from '../engine-01-a-offline-player/archive.mjs';
import {worldPlayback} from '../engine-01-a-offline-player/importer.mjs';
import {need,CLOCK_SHA} from '../engine-01-a-thorax/thorax.mjs';
import {buildSources} from './parents.mjs';
import {queries} from './times.mjs';

const freeze=Object.freeze, issued=new WeakSet();
export const indices=freeze(Array.from({length:160},(_,i)=>i));
export const context=freeze([...indices.slice(0,42),107,127,128]);
export const slots=freeze(indices.filter(s=>!context.includes(s)));
export const sizes=freeze([234176,6550,95388,55830]);
const idPin='a5cf27a0ecd8c3afefca662a318f3bfd25531a9ea57f7bd079ecd690b7e46a42';
export const parPin='d7bbda7e7f5c13cee52cf670ec9ba0e657feba956e6c377d794a8bc01c08d662';
const expected={
  thorax:[42,'07c7102bebf31d08032d3634fe278440e0d8cc2661d5ee7bcbb9fb4613e1a4ec',
    '18032179f2350570ca9697b49221b2c73a748fb3456fae64d35ae9e825641d57'],
  neck:[9,'92c431c003faec669f3fa9b67e70961b072550e55632551ff7d33e256d0d2fc1',
    '03a316fccad391f345085c122002350b89d1ae89897398668e846cb9f4827de6'],
  shoulder:[6,'63180d7175891026f6d9abf6a92d7c1ca14f4a2d05f0e9828db7fff2ce48b799',
    'd36d02ba48e63f0f3ad26088c831b02ed1b617f8a942634c87e3bcb18235168a'],
  hand:[58,'29ddcb6a103c4ca79594d5d6a38fa3dfa27e4b19c0cb326669da167798903d9e',
    '1a8a5e368459b127387e861da94dd34b3750e4922aeb805bc30d9fb32c7c2c40']
};

export const sha=b=>createHash('sha256').update(b).digest('hex');
export const newHash=()=>createHash('sha256');
export function hashRow(hash,arrays) {
  const row=new Float64Array(arrays.length*16);
  for (let j=0;j<arrays.length;j++) row.set(arrays[j],j*16);
  hash.update(row);
}
const owner=k=>k<=101 ? (k===42||k===72?'shoulder':'hand') :
  (k>=120 && k<=126 || k===133 || k===134?'neck':k>=129 && k<=132?'shoulder':'thorax');

// All checks are also applied to the actual data before the private brand is issued.
export function checkLayout(entries) {
  const seen=new Set(), ids=new Set();
  for (const {slot,id,tag} of entries) {
    need(slots.includes(slot) && tag===owner(slot),'role');
    need(!seen.has(slot) && typeof id==='string' && id && !ids.has(id),'duplicate');
    seen.add(slot);
    ids.add(id);
  }
  need(slots.length===115 && slots.every(k=>seen.has(k)),'incomplete');
  need(entries.every((e,j)=>e.slot===slots[j]) &&
    sha(JSON.stringify(entries.map(r=>[r.slot,r.id])))===idPin,'id-order');
}
export async function checkClock(clock) {
  need(clock?.length===571 && clock[0].t===0 && clock[570].t===4.5 &&
    clock[285].t===2 && clock[285].holdUntil===2.5 && await clockDigest(clock)===CLOCK_SHA,'clock');
}
export function checkProfile(profile) {
  need(issued.has(profile),'unsealed');
}
function instance(tag,source,k) {
  const r=source.records?.[k], id=source.ids?.[k]??r.mesh.id;
  if (r) need(r.slot===k && r.mesh.id===id,'role-binding');
  return freeze({slot:k,tag,id,record:r});
}
function combine(groups) {
  const entries=[];
  for (const {tag,source,slots:list} of groups) {
    need(list.length===expected[tag][0] && source.status==='unregistered' &&
      source.seek2BKeys===0 && source.registeredFK===0 && source.intermediateFK===0,'module');
    for (const slot of list) entries.push(instance(tag,source,slot));
  }
  entries.sort((a,b)=>a.slot-b.slot);
  checkLayout(entries);
  const [body,neck,shoulder,hand]=groups.map(g=>g.source);
  need(neck.records[108].mesh.id===body.ids[108] && [42,72].every(k=>
    hand.records[k]===shoulder.records[k]),'shared-inputs');
  need(groups.every(({source:s})=>['source','clock','builder','table','lp2','r5','c05'].every(k=>
    s.provenance[k]===body.provenance[k])) && neck.provenance.shellSha256===hand.provenance.c05Archive &&
    neck.provenance.memberSha256===shoulder.provenance.c05Member,'lineage');
  return freeze(entries);
}

function keyBank(groups,clock) {
  return freeze(clock.map((c,i)=>{
    const writes=new Map();
    for (const group of groups) {
      const frame=group.keys ? group.keys[i] : group.source.sample(c.t);
      need(frame.index===i && frame.mode==='key' && frame.u===0 && frame.time===c.t &&
        frame.depth===c.pelvisDropMm && frame.held===(i===285),'key-time');
      need(Object.keys(frame.world).length===group.slots.length,'world-size');
      for (const k of group.slots) {
        const m=frame.world[k]?.elements;
        need(!writes.has(k) && m?.length===16 && Object.isFrozen(m) && m.every(Number.isFinite),
          'key-owner');
        writes.set(k,m);
      }
    }
    const matrices=slots.map(k=>writes.get(k));
    need(writes.size===115 && new Set(matrices).size===115,'key-collision');
    return freeze({...c,matrices:freeze(matrices)});
  }));
}

// Use the unmodified world player to construct all query poses before I/O.
// Check the constituent receipts in each accepted module's own slot order.
export function fingerprint(frames,groups) {
  need(new Uint8Array(new Uint16Array([1]).buffer)[0]===1,'endianness');
  const work=slots.map(()=>({matrix:new T.Matrix4()}));
  const player=worldPlayback(T,work,frames), times=queries(frames);
  const total=newHash(), parts=groups.map(({tag,slots:list})=>({
    tag,indices:list.map(k=>slots.indexOf(k)),hash:newHash()
  }));
  need(player.end===4.5 && player.bottom===285 && times.length===1149 &&
    new Set(times).size===1149,'timeline');
  let held=0, keySha256;
  for (const [q,t] of times.entries()) {
    const hit=player.seek(t);
    need(hit.time===t && hit.held===(t>=2 && t<=2.5) &&
      (q>=571 || hit.index===q && hit.u===0),'forecast-time');
    if (hit.held) held++;
    const row=work.map(o=>o.matrix.elements);
    hashRow(total,row);
    for (const part of parts) hashRow(part.hash,part.indices.map(j=>row[j]));
    if (q===570) {
      keySha256=total.copy().digest('hex');
      for (const p of parts) {
        p.keys=p.hash.copy().digest('hex');
        need(p.keys===expected[p.tag][1],'key-digest-'+p.tag);
      }
    }
  }
  need(held===6,'hold');
  const modules=parts.map(p=>{
    const all=p.hash.digest('hex'), pin=expected[p.tag][2];
    need(all===pin,'sample-digest-'+p.tag);
    return freeze({tag:p.tag,count:p.indices.length,keys:p.keys,all});
  });
  return freeze({keySha256,forecastSha256:total.digest('hex'),modules:freeze(modules)});
}

export async function prepare(...files) {
  need(files.length===4 && files.every((b,i)=>b instanceof Uint8Array && b.byteLength===sizes[i]),
    'four-files');
  const raw=files.map(b=>new Uint8Array(b));
  const groups=await buildSources(...raw);
  const {clock,provenance}=groups[0].source;
  for (const g of groups) await checkClock(g.source.clock);
  const entries=combine(groups);
  need(JSON.parse(new TextDecoder().decode(raw[0])).parSha===parPin,'target-pin');
  const frames=keyBank(groups,clock);
  const sums=fingerprint(frames,groups);
  need(sums.keySha256==='41c98aa3798d4d8ae3685a46bf0e40baead088da2e9cbe1f14c5289cbfb85ed0' &&
    sums.forecastSha256==='1c6f23cca3130c60bc621c34d40418ec52d53c4cd78618eec3002d2ec39b3ff9',
    'combined-digest');
  const receipt=freeze({stage:'forecast-frozen',scope:'par-a-upper',status:'unregistered',
    source:freeze(raw.map(sha)),builder:provenance.builder,c05:provenance.c05,
    clock:provenance.clock,table:provenance.table,idSha256:idPin,
    roles:entries.length,sharedParentKeys:571,keys:571,midpoints:570,probes:8,
    keyMatrices:571*115,worldSamples:578*115,...sums,
    targetRead:false,seek2BKeys:0,registeredFK:0,intermediateFK:0});
  const profile=freeze({kind:'par-a-upper',clock:provenance.clock,entries,frames,receipt});
  issued.add(profile);
  return profile;
}
