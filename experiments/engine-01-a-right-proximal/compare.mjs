// Only issued predictions reach the target readers. All comparisons are read-only.
import {execFileSync} from 'node:child_process';
import {inflateRawSync} from 'node:zlib';
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {clockDigest,openArchive} from '../engine-01-a-offline-player/archive.mjs';
import {importReplay} from '../engine-01-a-offline-player/importer.mjs';
import {weldBindings} from '../engine-01-a-offline-player/weld.mjs';
import {sample,samePose,groups} from '../engine-01-a-left-chain/timeline.mjs';
import {read,sha} from '../engine-01-a-left-hip/input.mjs';
import {need,fixed} from '../engine-01-a-left-hip/basis.mjs';
import {pins,lowerBytes,clockOf,track,registry} from './inputs.mjs';
import {slots,verify} from './chain.mjs';

const femur='eb8f73bab265c291bdc90ff49e2f969e373a1760d161242df72b3dac65421513';
const tibia='c4aa34b2480cb550538902c25ab61e72b43558338187ed3a7ecc54c6a5c688d7';

function residual(actual,expected) {
  let maxAbs=0,maxOriginMm=0,maxBasis=0;
  for (const [i,a] of actual.entries()) {
    const err=a.map((v,j)=>Math.abs(v-expected[i][j]));
    maxAbs=Math.max(maxAbs,...err);
    maxBasis=Math.max(maxBasis,...err.slice(0,12));
    maxOriginMm=Math.max(maxOriginMm,1000*Math.hypot(...err.slice(12,15)));
  }
  need(Number.isFinite(maxAbs) && maxAbs<1e-8,'comparison'); // left-chain/check.mjs
  return {count:actual.length,maxAbs,maxBasis,maxOriginMm};
}

async function compare(chain,clock,rows,ids) {
  need(await clockDigest(clock)===pins.clock && rows.length===571,'reference-clock');
  const ref=await sample(clock,rows);
  need(ref.every((r,i)=>samePose(r.pose,chain.samples[i].pose)),'reference-time');
  const bySlot={};
  for (const [j,slot] of ids.entries()) {
    const k=slots.indexOf(slot), referenceSha256=track(rows.map(r=>r[j]));
    if (slot===19 || slot===0) need(referenceSha256===(slot===19?femur:tibia),'lower-route');
    const result={referenceSha256};
    for (const [name,[start,end]] of Object.entries(groups)) {
      result[name]=residual(chain.samples.slice(start,end).map(s=>s.world[k]),
        ref.slice(start,end).map(s=>s.world[j]));
    }
    bySlot[slot]=result;
  }
  // Even a numerically indistinguishable recorded pose must not drive 0.
  let referenceRejected=0;
  for (const [i,row] of rows.entries()) {
    const time=clock[i].t;
    chain.hip(i,time,chain.right[i]);
    const copy=fixed(new T.Matrix4().fromArray(row[ids.indexOf(19)]));
    try {chain.knee(i,time,copy);}
    catch (e) {
      if (e.message!=='current-19') throw e;
      referenceRejected++;
    }
  }
  need(referenceRejected===571,'recorded-parent-accepted');
  verify(chain);
  return {bySlot,referenceRejected};
}

export async function compareLower(chain,path) {
  verify(chain);
  const {frames}=JSON.parse(lowerBytes(path));
  const rows=frames.map(({bones_right:r})=>[r.femur,r.tibia]);
  return {scope:'same-producer-conditional',independentTarget:false,
    ...await compare(chain,frames.map(clockOf),rows,[19,0])};
}

export function roleCheck(meshes,records) {
  const {R,L}=registry();
  for (const role of [R,L]) {
    const {slot,fullIdSha256,positionsSha256,positionCount,side}=role;
    const meta=meshes[slot], record=records[slot];
    need(sha(meta.id)===fullIdSha256 && record.nameHash===fullIdSha256 &&
      meta.geometry===meta.id && meta.group==='pelvis' && meta.mirrorZ===false &&
      JSON.parse(meta.id)[3]===side && record.slot===slot && record.indexHash===null &&
      record.vertices===positionCount && record.positionHash===positionsSha256,'geometry-'+slot);
  }
  for (const [slot,key,group,count,hash] of [
    [19,'femur','femur',652212,'8b9067fa2cc5728c3d445601e8a4db446d5841a1259ff97976b9d086e60b9593'],
    [0,'tibia','lower',459408,'cd6de060469c62fd8e71b2f5a04a543f43a6f2bb9a2c3af929a96e0d2bee2d4d']
  ]) {
    const m=meshes[slot], r=records[slot];
    need(m.id===key+'-r' && m.geometry===key && m.group===group && m.mirrorZ===false &&
      r.slot===slot && r.nameHash===sha(m.id) && r.positionHash===hash &&
      r.vertices===count && r.indexHash===null,'geometry-'+slot);
  }
}

async function geometry(input,data) {
  await weldBindings(input,data);
  const {records}=await data.capture();
  roleCheck(input.meshes,records);
  const buffers=new Set();
  for (const slot of [127,128,19,0]) {
    const mesh=data.objects[slot], g=mesh.geometry, a=g.getAttribute('position');
    need(mesh.parent===data.scene && mesh===data.scene.children[slot] &&
      mesh.isMesh && !mesh.matrixAutoUpdate && mesh.name===input.meshes[slot].id &&
      g.getIndex()===null && g.userData.localReflectionZ===false &&
      a.itemSize===3 && !a.normalized && a.array instanceof Float32Array &&
      sha(new Uint8Array(a.array.buffer,a.array.byteOffset,a.array.byteLength))===records[slot].positionHash,
      'object-'+slot);
    buffers.add(a.array.buffer);
  }
  need(buffers.size===4,'buffer-alias');
  // Corrupt copies of metadata and digests only, never mesh buffers or motions.
  const swap=input.meshes.slice();
  [swap[127],swap[128]]=[swap[128],swap[127]];
  const changed=records.slice();
  for (const [slot,other] of [[127,128],[128,127]])
    changed[slot]={...records[slot],positionHash:records[other].positionHash};
  let refused=0;
  for (const [m,r] of [[swap,records],[input.meshes,changed]]) {
    try {roleCheck(m,r);}
    catch (e) {if (e.message!=='geometry-128') throw e; refused++;}
  }
  need(refused===2,'accepted-role-swap');
  return {positions:buffers.size,swapsRejected:refused,scene:data.initial.sha256};
}

export async function compareArchive(chain,kind,path) {
  verify(chain);
  need((kind==='c05' && path===undefined) || (kind==='seek2' && path),'archive-kind');
  const bytes=kind==='c05'?execFileSync('git',['--no-lazy-fetch','--no-replace-objects','cat-file',
    'blob','bdb796e4981658004197f34541ecdd5084b69aea'],{cwd:import.meta.dirname,
    stdio:['ignore','pipe','ignore'],maxBuffer:50581611}):read(path,56131164);
  const input=await openArchive(bytes,kind,inflateRawSync);
  const data=await importReplay(T,input);
  try {
    const result={scope:kind==='c05'?'c05-geometry-only':'seek2-original-conditional',
      zip:sha(bytes),replay:input.sourceHash,geometry:await geometry(input,data)};
    if (kind==='seek2') {
      const rows=data.frames.map(f=>slots.map(j=>f.matrices[j]));
      Object.assign(result,await compare(chain,data.frames,rows,slots));
    }
    verify(chain);
    return result;
  } finally {data.dispose();}
}
