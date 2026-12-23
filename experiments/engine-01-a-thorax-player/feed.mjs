// Experimental inlet. The source boundary accepts only authenticated inputs.
// No target object, file selector or replay matrices are passed to either solver.
import * as T from 'three';
import {digest} from 'archive.mjs';
import {worldSampler} from 'importer.mjs';
import {queries,hashRows} from 'chain-view.mjs';
import * as legs from 'legs.mjs';
import {SLOTS,CHEST,SOURCE_SHA,CLOCK_SHA,need} from 'thorax.mjs';
import {createCoupledForecast,COUPLED_BYTES,COUPLED_SHA} from 'coupled.mjs';
import {compareWorld} from 'coupled-world.mjs';

const freeze=Object.freeze, sources=new WeakMap();
export const sizes=freeze([legs.size,234176,COUPLED_BYTES]);
export const slots=freeze([...legs.slots,...SLOTS]);
const golden='69deacda28a168d7d07e015e8d9882bb394ceaee33ac492a90e56aadc2840cae';
need(legs.slots.length===45 && CHEST.length===37 && slots.length===87 &&
  new Set(slots).size===87 && SLOTS.every((s,i)=>s===(i<5?102+i:i<17?103+i:118+i)),
  'disjoint-sources');

const allRows=f=>[...f.batches.keys,...f.batches.midpoints,...f.batches.probes];
const clockFields=['t','phase','pelvisDropMm','holdUntil'];

export async function hashes(rows) {
  need(rows.length===1149 && rows.every(r=>r.length===slots.length),'sample-count');
  const prior=await legs.hashes(rows.map(r=>r.slice(0,45)));
  const thorax=rows.map(r=>r.slice(45));
  return freeze({legKeys:prior.keys,legSamples:prior.samples,
    bodyKeys:await hashRows(thorax.slice(0,571)),bodyAll:await hashRows(thorax),
    keys:await hashRows(rows.slice(0,571)),samples:await hashRows(rows.slice(571))});
}

async function seal(previous,{forecast,ids,receipt}) {
  const {keys,midpoints,probes}=forecast.batches;
  need([keys,midpoints,probes].every(Object.isFrozen) &&
    keys.length===571 && midpoints.length===570 && probes.length===8,'forecast-count');
  need(Object.keys(ids).length===42 && SLOTS.every(s=>typeof ids[s]==='string' && ids[s]) &&
    new Set(Object.values(ids)).size===42,'source-ids');
  const frames=freeze(previous.frames.map((k,i)=>{
    const b=keys[i];
    need(clockFields.every(n=>b[n]===k[n]) && k.matrices.length===45 &&
      b.matrices.length===42 && b.matrices.every(Object.isFrozen),'source-clock');
    return freeze({...k,matrices:freeze([...k.matrices,...b.matrices])});
  }));
  // Preserve the predecessor's identity-scene convention (including signed zeros).
  // The appended columns are the adapter's raw, already-world matrices.
  const expected=allRows(forecast), tmp=new T.Matrix4(), sampler=worldSampler(T);
  const rows=queries(frames).map((t,q)=>{
    const {index:i,time,u,held,matrices}=expected[q];
    need(time===t && held===(t>=2 && t<=2.5),'forecast-time');
    const prior=previous.frames[i].matrices.map((a,j)=>{
      sampler(tmp,a,previous.frames[i+1]?.matrices[j],u);
      return new T.Matrix4().multiply(tmp).toArray();
    });
    return prior.concat(matrices);
  });
  const sums=await hashes(rows);
  need(sums.legKeys===previous.keys && sums.legSamples===previous.samples &&
    sums.bodyKeys===forecast.keySha256 && sums.bodyAll===forecast.allSha256,'forecast-digest');
  const drive=freeze({kind:previous.kind,sha:previous.sha,binding:previous.binding,
    clock:previous.clock,frames,receipt,...sums});
  sources.set(drive,{previous,forecast,ids:freeze({...ids})});
  return drive;
}

export async function projectProfile(leg,projection,coupled) {
  need(arguments.length===3 && [leg,projection,coupled].every((b,i)=>
    b instanceof Uint8Array && b.byteLength===sizes[i]),'source-size');
  const [raw,a,d]=[leg,projection,coupled].map(b=>new Uint8Array(b));
  need(await digest(raw)==='b42471e606dcbcd92d4ad8ba3df2599700cdd6b7d96a7eb0760ed7c9fecda4de','profile-identity');
  need(await digest(a)===SOURCE_SHA,'source-identity');
  need(await digest(d)===COUPLED_SHA,'coupled-identity');
  const previous=await legs.projectProfile(raw);
  legs.checkProfile(previous);
  const result=await createCoupledForecast(a,d);
  need(result.receipt.clock===CLOCK_SHA && previous.clock===CLOCK_SHA &&
    result.receipt.projectionSha256===SOURCE_SHA && result.receipt.coupledSha256===COUPLED_SHA,
    'source-binding');
  return seal(previous,result);
}

// Only programmatic demo data can enter here. It cannot unlock openRecording.
export function demoOnly(previous,forecast,ids) {
  need(previous.kind==='demo' && previous.sha===null,'demo-required');
  return seal(previous,{forecast,ids,receipt:freeze({scope:'synthetic',realCoupled:false})});
}

export function checkProfile(drive) {
  need(sources.has(drive) && drive.kind==='seek2' && drive.receipt.scope==='par-coupled-world',
    'sealed-sources-required');
  legs.checkProfile(sources.get(drive).previous);
}

export function verifyTarget(drive,input) {
  const state=sources.get(drive);
  need(state && drive.kind===input.kind && drive.clock===input.clockHash,'target-kind');
  if (drive.kind==='seek2') {
    checkProfile(drive);
    need(input.sourceHash===golden && input.clockHash===CLOCK_SHA,'target-binding');
  } else need(drive.kind==='demo' && !input.sourceHash,'demo-required');
  return compareWorld(state.forecast,state.ids,input);
}

// Count ownership, not just equality. Guard both the local and world buffers
// of these 42 right-side working meshes. No freezes on Three.js objects.
function writer(mesh,id,slot) {
  const local=mesh.matrix, world=mesh.matrixWorld;
  let count=0, active=false;
  const guard=m=>new Proxy(m.elements,{
    set(t,k,v) {
      need(active,'foreign-write-'+slot);
      count++;
      return Reflect.set(t,k,v);
    },
    defineProperty(){throw Error('foreign-write-'+slot);},
    deleteProperty(){throw Error('foreign-write-'+slot);}
  });
  const a=local.elements=guard(local), b=world.elements=guard(world);
  // Both scenes are flat and verified canonical. These matrices already include world pose.
  mesh.matrixWorldAutoUpdate=false;
  function check() {
    need(mesh.name===id && !mesh.matrixWorldAutoUpdate && !mesh.matrixAutoUpdate &&
      mesh.matrix===local && mesh.matrixWorld===world && local.elements===a && world.elements===b &&
      local!==world && local.equals(world),'body-owner-'+slot);
  }
  check();
  return freeze({check,place(value) {
    check();
    const start=count;
    active=true;
    try {local.copy(value); world.copy(value);}
    finally {active=false;}
    need(count-start===32 && world.equals(value),'body-writes-'+slot);
  }});
}

export function motion(drive,right) {
  const state=sources.get(drive);
  need(arguments.length===2 && state && right.length===160 &&
    new Set(right.flatMap(o=>[o.matrix,o.matrixWorld])).size===320,'motion-source');
  const old=legs.motion(state.previous,right), keys=state.forecast.batches.keys;
  const writes=SLOTS.map(n=>writer(right[n],state.ids[n],n));
  const sample=worldSampler(T), temp=new T.Matrix4();
  let last;
  function verify(hit) {
    need(hit && last===hit,'body-event');
    old.verify(hit);
    for (const w of writes) w.check();
  }
  function seek(t) {
    need(arguments.length===1,'one-time');
    last=null;
    const hit=old.seek(t);
    old.verify(hit);
    const {u,index:i}=hit;
    need(hit.time===t && hit.held===(t>=2 && t<=2.5),'body-time');
    // Single transport. Interpolate corrected world keys, never the factors.
    for (const [j,w] of writes.entries()) {
      w.place(sample(temp,keys[i].matrices[j],keys[i+1]?.matrices[j],u));
    }
    last=hit;
    verify(hit);
    return hit;
  }
  return freeze({seek,verify,end:old.end,bottom:old.bottom});
}
