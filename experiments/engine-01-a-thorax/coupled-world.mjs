// Pure world-space operations for the 42 par objects. No files or source trust here.
// The byte-authenticated entry is coupled.mjs. These functions also serve isolated tests.
import {createHash} from 'node:crypto';
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {bindRig, composeMatrixPose} from '../../motion-core/kinematics.mjs';
import {worldPlayback} from '../engine-01-a-offline-player/importer.mjs';
import {CHEST, SLOTS, need} from './thorax.mjs';

const groups = ['T','L1','L2','L3','L4','L5'];
const parts = ['C','S','H','radius','ulna','K'];
const fields = ['t','phase','pelvisDropMm','trunkDeg','lumbarFlexDeg','delta'];
const identity = new T.Matrix4().toArray();
// Independent identity binds expose the core's rigidMatrix validation unchanged.
// No anatomical graph or parent-local rotation is inferred from these six deltas.
const checkRig = bindRig(groups.map(id=>({id,restWorld:identity})));
const channel = SLOTS.map(k=>CHEST.includes(k) ? 'T' : 'L'+(k-101));
const vector = a => Array.isArray(a) && a.length === 16 && a.every(Number.isFinite);
const equal = (a,b) => a.every((x,j)=>x === b[j]);

export function exact(obj,names) {
  return obj !== null && typeof obj === 'object' && !Array.isArray(obj) &&
    Object.keys(obj).length === names.length && names.every(k=>Object.hasOwn(obj,k));
}

function checkDelta(delta) {
  need(exact(delta,[...groups,'L','R']),'delta-fields');
  // Parse the declared envelope only. No R/L members enter any matrix computation.
  for (const s of ['L','R']) {
    need(exact(delta[s],parts) && parts.every(k=>vector(delta[s][k])),'side-fields');
  }
  for (const k of groups) {
    const d = delta[k];
    need(vector(d),'delta-vector');
    need(d[3] === 0 && d[7] === 0 && d[11] === 0 && d[15] === 1,'delta-layout');
  }
  try {
    const pose = composeMatrixPose(checkRig,groups.map(k=>[k,delta[k]]));
    need(pose.status === 'solved' && groups.every(k=>equal(pose.world.get(k).elements,delta[k])),'rigid');
  } catch {
    throw new Error('delta-rigid');
  }
}

function checkRows(clock,frames) {
  need(Array.isArray(frames) && frames.length === 571 && clock.length === 571,'key-count');
  need(clock[0].t === 0 && clock[285].t === 2 && clock[285].holdUntil === 2.5 &&
    clock[286].t > 2.5 && clock[570].t === 4.5,'hold-clock');
  for (const [i,row] of frames.entries()) {
    const c = clock[i];
    need(exact(row,i===285 ? [...fields,'holdUntil'] : fields),'row-fields');
    need(Number.isFinite(row.t) && Number.isFinite(row.pelvisDropMm) &&
      row.t === c.t && row.phase === c.phase && row.phase === (i<=285 ? 'descent' : 'ascent') &&
      row.pelvisDropMm === c.pelvisDropMm && row.holdUntil === c.holdUntil &&
      (i===0 || row.t>clock[i-1].t),'paired-clock');
    need(Number.isFinite(row.trunkDeg) && Number.isFinite(row.lumbarFlexDeg),'axis-fields');
    checkDelta(row.delta);
    if (i > 285) {
      const other = frames[570-i];
      need(row.t + other.t === 4.5 && row.pelvisDropMm === other.pelvisDropMm &&
        row.trunkDeg === other.trunkDeg && row.lumbarFlexDeg === other.lumbarFlexDeg &&
        groups.every(k=>equal(row.delta[k],other.delta[k])),'paired-return');
    }
  }
  // par_coupled.py:73 checks closure at the source. Never subtract a fitted first pose.
  need(groups.every(k=>frames[0].delta[k].every((x,j)=>Math.abs(x-identity[j])<=1e-9)),'delta-stance');
}

function copyMatrix(m) {
  need(vector(m.elements),'output-matrix');
  return Object.freeze(m.toArray());
}

function correctedKeys(base,frames) {
  const changed = new Set();
  const keys = base.clock.map((c,i)=>{
    const a = base.sample(c.t);
    need(a.mode === 'key' && a.index === i && a.time === c.t && a.u === 0 &&
      a.held === (i===285),'base-time');
    const {delta,trunkDeg,lumbarFlexDeg} = frames[i];
    const matrices = SLOTS.map((slot,j)=>{
      const name = channel[j];
      // par_coupled.py:80–89. D is a world transform for this key, acting on the left.
      const world = new T.Matrix4().fromArray(delta[name]).multiply(a.world[slot]);
      if (!world.equals(a.world[slot])) changed.add(name);
      return copyMatrix(world);
    });
    return Object.freeze({...c,index:i,time:c.t,u:0,held:a.held,trunkDeg,lumbarFlexDeg,
      matrices:Object.freeze(matrices)});
  });
  need(groups.every(k=>changed.has(k)),'unchanged-group');
  return Object.freeze(keys);
}

const objects = () => SLOTS.map(()=>({matrix:new T.Matrix4()}));

export function forecastWorld(base,frames) {
  checkRows(base.clock,frames);
  const keys = correctedKeys(base,frames);
  const meshes = objects();
  const player = worldPlayback(T,meshes,keys);
  function sample(t) {
    const pose = player.seek(t);
    need(pose.time===t && pose.held===(t>=2 && t<=2.5),'sample-clock');
    return Object.freeze({...pose,matrices:Object.freeze(meshes.map(o=>copyMatrix(o.matrix)))});
  }
  const midpoints = Object.freeze(keys.slice(1).map((f,i)=>sample((keys[i].t+f.t)/2)));
  const probes = Object.freeze([1.999999,2.000001,2.25,2.499999,2.5,2.500001,2.55,
    (2.5+keys[286].t)/2].map(sample));
  const batches = Object.freeze({keys,midpoints,probes});
  const hash = createHash('sha256');
  need(new Uint8Array(new Uint16Array([1]).buffer)[0]===1,'endian');
  for (const row of keys) for (const m of row.matrices) hash.update(new Float64Array(m));
  const keySha256 = hash.copy().digest('hex');
  for (const batch of [midpoints,probes]) for (const row of batch) {
    for (const m of row.matrices) hash.update(new Float64Array(m));
  }
  return Object.freeze({batches,keySha256,allSha256:hash.digest('hex')});
}

// The real caller first authenticates the exact seek2 ZIP, replay, table and clock.
export function compareWorld(forecast,ids,target) {
  const {keys} = forecast.batches;
  need(SLOTS.every(k=>target.meshes[k]?.id === ids[k]),'target-id');
  need(target.frames.length===keys.length && keys.every((q,i)=>{
    const b = target.frames[i];
    return q.t===b.t && q.phase===b.phase && q.pelvisDropMm===b.pelvisDropMm &&
      q.holdUntil===b.holdUntil && q.trunkDeg===b.trunkDeg && q.lumbarFlexDeg===b.lumbarFlexDeg;
  }),'target-key');
  const meshes = objects();
  const player = worldPlayback(T,meshes,target.frames.map(f=>({...f,matrices:SLOTS.map(k=>f.matrices[k])})));
  const results = {};
  for (const [label,rows] of Object.entries(forecast.batches)) {
    let maxAbs=0, maxOriginMm=0;
    for (const row of rows) {
      const q = player.seek(row.time);
      need(q.index===row.index && q.u===row.u && q.held===row.held,'target-time');
      for (const [j,m] of row.matrices.entries()) {
        const n = meshes[j].matrix.elements;
        for (let i=0;i<16;i++) maxAbs = Math.max(maxAbs,Math.abs(n[i]-m[i]));
        maxOriginMm = Math.max(maxOriginMm,1000*Math.hypot(n[12]-m[12],n[13]-m[13],n[14]-m[14]));
      }
    }
    // Same diagnostic comparison as check.mjs. No clinical or registration verdict.
    need(maxAbs < 1e-11 && maxOriginMm < 1e-8,'target-difference');
    results[label] = {times:rows.length,thorax:rows.length*CHEST.length,lumbar:rows.length*5,
      maxAbs,maxOriginMm};
  }
  return results;
}
