// The producer emits one world placement for the entire forefoot. Slot 25
// represents that channel. The other fourteen are separate geometry instances,
// not additional joints. There is no dependency on a replay or an archive.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {hashRows,queries} from '../engine-01-a-left-preview/chain-view.mjs';
import {worldPlayback} from '../engine-01-a-offline-player/importer.mjs';
import {nineKeys,nineSamples,proof} from '../engine-01-a-nine-preview/nine-format.mjs';
import * as nine from '../engine-01-a-nine-preview/nine.mjs';
import {roles,followers,tableHash,checkTable} from './roles.mjs';

export const size=nine.size;
export const slots=Object.freeze([...nine.slots,...followers.map(r=>r.slot)]);
const issued=new WeakMap();
const pins={
  keys:'e76fd987c682b0b9c76cdf3f75ce1cc2060e5023846fbd9d2e23f5c098acc5dd',
  samples:'b3c1a627737867a036d38842e964ac07f485521ac20acc8ae0ba8c1909a2710b',
  addedKeys:'635ce299f5b23fc9591c52ebe59dcde56e70b8639644da5e9e0a4b95956a9c3a',
  addedSamples:'de8222b3849967d0d1241415a7b1e10de77435cd122c0ff0a3710ef1f643c206',
  nineKeys,nineSamples
};

export async function hashes(rows) {
  need(rows.length===1149 && rows.every(r=>r.length===23),'distal-rows');
  const prior=await nine.hashes(rows.map(r=>r.slice(0,9)));
  const a=rows.slice(0,571), b=rows.slice(571), added=r=>r.slice(9);
  return Object.freeze({...prior,nineKeys:prior.keys,nineSamples:prior.samples,
    keys:await hashRows(a),samples:await hashRows(b),
    addedKeys:await hashRows(a.map(added)),addedSamples:await hashRows(b.map(added))});
}

async function seal(source) {
  const real=source.kind==='seek2';
  if (real) nine.checkProfile(source);
  await checkTable();
  need(source.frames.length===571 && slots.length===23 && new Set(slots).size===23 &&
    slots[8]===roles[0].slot && slots[8]===25 && (!real || source.clock===proof.clock),'distal-source');
  // Independent immutable forecast: sample all 23 world tracks. At runtime
  // there is only one live writer for the shared placement, the 9/160 driver.
  const frames=Object.freeze(source.frames.map(f=>{
    need(f.matrices.length===9 && Object.isFrozen(f.matrices[8]),'distal-25');
    const matrices=Object.freeze([...f.matrices,...followers.map(()=>f.matrices[8])]);
    return Object.freeze({...f,matrices});
  }));
  const work=slots.map(()=>({matrix:new T.Matrix4()}));
  const viewer=worldPlayback(T,work,frames);
  const rows=queries(frames).map(t=>{
    const hit=viewer.seek(t);
    need(hit.time===t && hit.held===(t>=2 && t<=2.5) &&
      (!hit.held || hit.index===285 && !hit.u),'distal-clock');
    return work.map(m=>new T.Matrix4().multiply(m.matrix).toArray());
  });
  const sums=await hashes(rows);
  need(sums.nineKeys===source.keys && sums.nineSamples===source.samples &&
    (!real || Object.entries(pins).every(([k,v])=>sums[k]===v)),'distal-seal');
  const drive=Object.freeze({kind:source.kind,sha:source.sha,clock:source.clock,
    binding:real?tableHash:null,frames,...sums});
  issued.set(drive,source);
  return drive;
}

export async function projectProfile(bytes) {
  need(arguments.length===1,'one-profile');
  return seal(await nine.projectProfile(bytes));
}

export function demoDrive(source) {
  need(source.kind==='demo' && source.sha===null,'demo-only');
  return seal(source);
}

export function checkProfile(drive) {
  need(issued.has(drive) && drive.kind==='seek2' && drive.binding===tableHash,'distal-profile-required');
  nine.checkProfile(issued.get(drive));
}

// Detect a second writer even when a recording, another ray or a stale
// pose would produce exactly the same coefficients. No source array is proxied.
function bindView(mesh,slot,representative) {
  const dest=mesh.matrix;
  let changes=0, receipt;
  const array=new Proxy(dest.elements,{
    set(a,k,v){changes++;return Reflect.set(a,k,v);},
    defineProperty(a,k,v){changes++;return Reflect.defineProperty(a,k,v);},
    deleteProperty(a,k){changes++;return Reflect.deleteProperty(a,k);}
  });
  dest.elements=array;
  const own=()=>mesh.matrix===dest && dest.elements===array;
  return {
    apply(){
      need(own(),'distal-view-'+slot);
      const before=changes;
      dest.copy(representative);
      mesh.matrixWorldNeedsUpdate=true;
      need(changes===before+16 && dest.equals(representative),'distal-apply-'+slot);
      receipt=changes;
    },
    verify(){
      need(own() && receipt===changes && dest.equals(representative),'distal-write-'+slot);
    }
  };
}

export function motion(drive,right) {
  need(arguments.length===2 && issued.has(drive) && right.length===160 &&
    new Set(slots.map(i=>right[i].matrix)).size===23 &&
    new Set(slots.map(i=>right[i].matrix.elements)).size===23,'distal-view-source');
  if (drive.kind==='seek2') need(roles.every(r=>right[r.slot].name===r.id),'distal-id');
  const upstream=nine.motion(issued.get(drive),right);
  const owner=right[25], source=owner.matrix;
  const views=followers.map(r=>bindView(right[r.slot],r.slot,source));
  let last;
  function verify(hit) {
    need(hit && hit===last && right[25]===owner && owner.matrix===source,'distal-event');
    upstream.verify(hit);
    for (const view of views) view.verify();
  }
  function seek(t) {
    need(arguments.length===1,'one-time');
    const hit=upstream.seek(t);
    upstream.verify(hit);
    need(right[25]===owner && owner.matrix===source && hit.time===t,'distal-provider');
    for (const view of views) view.apply();
    last=hit;
    verify(hit);
    return hit;
  }
  return Object.freeze({seek,verify,end:upstream.end,bottom:upstream.bottom});
}
