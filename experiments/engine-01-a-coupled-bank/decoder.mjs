// Source-only extraction from a00c319c's 42-slot inlet (see README).
// The byte gate, parser, header, shape and six central checks stay verbatim.
// No archive reader, target, 42-slot solver or new identity fallback here.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {bindRig, composeMatrixPose} from '../../motion-core/kinematics.mjs';
import {digest} from '../engine-01-a-offline-player/archive.mjs';
import {need} from '../engine-01-a-par-body/contract.mjs';

// 75021854.../results/shoulder01_coupled_summary_par_gain1.0.json and par_binding.json.
export const COUPLED_BYTES = 2191786;
export const COUPLED_SHA = '6aa3895605c80203cda9750f851ebafbf99212cf2d153120c78db805dc99975a';
const generator = '52660aa992b9c9d488b968d9b26e6b4e219cdadf';
const inputs = {
  'replay-data.js':'d7bbda7e7f5c13cee52cf670ec9ba0e657feba956e6c377d794a8bc01c08d662',
  'squat_frames_glideBs3par.json':'643b9b0ca99fe01cfcf00577054637bb0aa9ea2f',
  'trunk_arms_glideBs3par.json':'183cf8ec791235d2ee717efc020c150ad0237bbd',
  'lumbopelvic_glideBs3par_lp2.json':'25e3f991596a0315fa88af70d2e71460b161cb2f',
  builder:'368d3b457df0e29b4f6a1fcdadd59a3671d813f2'
};

export function checkHeader(doc) {
  need(exact(doc,['schema','kind','sourceCommit','baseReplaySha256','inputs','assumptions',
    'balance','frames']),'payload-fields');
  need(doc.schema==='shoulder01.coupled/1' && doc.kind==='sensitivity' &&
    doc.sourceCommit===generator && doc.baseReplaySha256===inputs['replay-data.js'],'payload-binding');
  need(exact(doc.inputs,Object.keys(inputs)) &&
    Object.entries(inputs).every(([k,v])=>doc.inputs[k]===v),'input-pins');
  need(Array.isArray(doc.assumptions) && doc.assumptions.length===6 &&
    [...doc.assumptions,doc.balance].every(v=>typeof v==='string' && v.trim()),'assumptions');
}

export async function decode(coupled) {
  need(arguments.length===1,'source-count');
  need(coupled instanceof Uint8Array && coupled.byteLength===COUPLED_BYTES,'coupled-size');
  const raw = new Uint8Array(coupled);
  need(await digest(raw)===COUPLED_SHA,'coupled-identity');
  const doc = JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(raw));
  checkHeader(doc);
  return doc;
}

const groups = ['T','L1','L2','L3','L4','L5'];
const parts = ['C','S','H','radius','ulna','K'];
const fields = ['t','phase','pelvisDropMm','trunkDeg','lumbarFlexDeg','delta'];
const identity = new T.Matrix4().toArray();
// Independent identity binds expose the core's rigidMatrix validation unchanged.
// No anatomical graph or parent-local rotation is inferred from these six deltas.
const checkRig = bindRig(groups.map(id=>({id,restWorld:identity})));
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

export {checkRows};
