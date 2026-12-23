// Source-only par A dependency. This module has no target reader or scene mutation.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {bindRig, composeMatrixPose} from '../../motion-core/kinematics.mjs';
import {digest} from '../engine-01-a-offline-player/archive.mjs';
import {worldPlayback, worldSampler} from '../engine-01-a-offline-player/importer.mjs';
import {createThoraxSource, need} from '../engine-01-a-thorax/thorax.mjs';

export const PLACEMENT_SHA = '06e10081dc83f8872110dc84c7006d61727544174d5438342e1dfdf442d5f303';
export const SLOTS = Object.freeze([126,125,124,123,122,121,120,134,133]);
const route = [108,...SLOTS];
const roles = ['thoracic1','cerv7','cerv6','cerv5','cerv4','cerv3','cerv2','cerv1','skull','jaw'];
const matrix = values => new T.Matrix4().fromArray(values);
const decode = bytes => JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes));

function fixed(m) {
  need(m.elements.every(Number.isFinite),'nonfinite-matrix');
  Object.freeze(m.elements);
  return Object.freeze(m);
}

function reference(data, input, thorax) {
  need(data.schema === 'engine01.c05-t1/1' && data.revision === 5 &&
    data.builder === input.builder && data.c05 === input.c05 && data.table === input.table &&
    data.layout === input.layout && data.axes === input.axes && data.units === input.units,'c05-binding');
  need(data.rows.length === route.length && new Set(data.rows.map(r=>r.mesh.id)).size === route.length,
    'c05-partition');
  const placements = {}, records = {};
  for (const [i,{slot,role,mesh,buffer,world}] of data.rows.entries()) {
    const [label,side] = JSON.parse(mesh.id).slice(2,4);
    need(slot === route[i] && role === roles[i] && label === role && side === null &&
      mesh.id === mesh.geometry && mesh.mirrorZ === false && mesh.group === (i<8?'spine':'skull') &&
      buffer.index === null && buffer.positionCount > 0 && buffer.positionCount % 3 === 0,'c05-role');
    placements[slot] = fixed(matrix(world));
    records[slot] = Object.freeze({slot,role,mesh:Object.freeze(mesh),buffer:Object.freeze(buffer)});
  }
  need(records[108].mesh.id === thorax.ids[108] &&
    placements[108].equals(matrix(input.placement[108].world)), 't1-reference');
  return {placements,records:Object.freeze(records)};
}

// All these placements share the producer's left factor D(t). The adjacent
// factorization is computational. It does not assert a native parent or joint.
function transport(placements, records) {
  const id = slot => records[slot].mesh.id;
  const links = route.map((slot,i)=>({id:id(slot),parentId:i ? id(route[i-1]) : null,
    restWorld:new T.Matrix4().toArray()}));
  const rig = bindRig(links);
  const mounts = {};
  for (const [i,slot] of SLOTS.entries()) {
    const parent = route[i];
    const local = placements[parent].clone().invert().multiply(placements[slot]);
    mounts[slot] = Object.freeze({parent,local:fixed(local)});
  }
  function compose(t1,edges) {
    const motion = new Map([[id(108),t1.toArray()]]);
    for (const slot of SLOTS) motion.set(id(slot),edges[slot].local.toArray());
    const result = composeMatrixPose(rig,motion);
    need(result.status === 'solved' && result.world.size === route.length &&
      result.world.get(id(108)).equals(t1), 'core-t1');
    return Object.freeze(Object.fromEntries(SLOTS.map(k=>[k,fixed(result.world.get(id(k)))])));
  }
  return {mounts:Object.freeze(mounts),compose};
}

export async function createCervicalSource(projection, placement) {
  need(arguments.length === 2 && projection instanceof Uint8Array && placement instanceof Uint8Array,
    'two-source-files');
  // Snapshot both inputs before the first await. The existing thorax source
  // authenticates the original projection, drive, frame convention and clock.
  const bytes = new Uint8Array(projection), c05 = new Uint8Array(placement);
  need(await digest(c05) === PLACEMENT_SHA,'placement-identity');
  const thorax = await createThoraxSource(bytes);
  const data = decode(c05), input = decode(bytes);
  const {placements,records} = reference(data,input,thorax);
  const {compose,mounts} = transport(placements,records);
  const {clock} = thorax;
  const keys = clock.map(({t},i)=>{
    const frame = thorax.sample(t);
    need(frame.mode === 'key' && frame.index === i && frame.time === t && frame.u === 0,'t1-time');
    const t1 = frame.world[108];
    return Object.freeze({t1,s1:frame.anchor,world:compose(t1,mounts)});
  });
  const timeline = worldPlayback(T,[],clock), interpolate = worldSampler(T);
  function sample(t) {
    need(arguments.length === 1 && Number.isFinite(t) && t >= 0 && t <= timeline.end,'time');
    const pose = timeline.seek(t), a = keys[pose.index];
    if (pose.u === 0) return Object.freeze({...pose,mode:t === clock[pose.index].t ? 'key' : 'hold',
      world:a.world});
    // Interpolate each pair of completed world keys, never a parent or a local factor.
    const b = keys[pose.index+1], world = {};
    for (const k of SLOTS) {
      world[k] = fixed(interpolate(new T.Matrix4(),a.world[k].elements,b.world[k].elements,pose.u));
    }
    return Object.freeze({...pose,mode:'world-interpolation',world:Object.freeze(world)});
  }
  const provenance = Object.freeze({...thorax.provenance,placement:PLACEMENT_SHA,
    shellBlob:data.blob,shellSha256:data.archive,memberSha256:data.replay,modelRevision:data.revision,
    c05SourceCommit:data.origin});
  const ids = Object.freeze(Object.fromEntries(SLOTS.map(k=>[k,records[k].mesh.id])));
  // Deliberate perturbations run on new matrices. No alternate pose source can be injected.
  const diagnose = () => controls(keys,input,placements,mounts,compose);
  return Object.freeze({scope:'par-base-t1',status:'unregistered',clock,ids,records,provenance,mounts,
    sample,diagnose,registeredFK:0,intermediateFK:0,seek2BKeys:0});
}

const position = m => new T.Vector3().setFromMatrixPosition(m);
export const mm = (a,b) => 1000*position(a).distanceTo(position(b));
export const diff = (a,b) => Math.max(...a.elements.map((v,i)=>Math.abs(v-b.elements[i])));

function controls(keys,input,placements,mounts,compose) {
  // Negative control only. Align the deliberately wrong S1 parent at the
  // first *computed source* key. This alignment is never used in the forecast.
  const alignment = keys[0].s1.clone().invert().multiply(keys[0].t1);
  const moved = {...mounts,134:{local:new T.Matrix4().makeTranslation(.01,0,0)
    .multiply(mounts[134].local)}};
  const incorrectMm = Object.fromEntries(SLOTS.map(k=>[k,0]));
  let endpointMm=0, endpointMaxAbs=0, directMaxAbs=0, skullShiftErrorMm=0, jawFollowErrorMm=0;
  let bypassMm=0, rigidBetweenMm=0;
  const interpolate = worldSampler(T);
  const r = input.reference;
  for (const [i,{t1,s1,world}] of keys.entries()) {
    const row = input.drive[i];
    // Direct original C07s formula, independent of the adjacent edge products.
    const direct = new T.Matrix4().makeTranslation(...row.l1,0)
      .multiply(new T.Matrix4().makeRotationZ(T.MathUtils.degToRad(r.up-row.up)))
      .multiply(new T.Matrix4().makeTranslation(-r.l1[0],-r.l1[1],0));
    const wrong = compose(s1.clone().multiply(alignment),mounts);
    const shifted = compose(t1,moved);
    for (const k of SLOTS) {
      directMaxAbs = Math.max(directMaxAbs,diff(world[k],direct.clone().multiply(placements[k])));
      const error = mm(wrong[k],world[k]);
      incorrectMm[k] = Math.max(incorrectMm[k],error);
      if (i === 0 || i === keys.length-1) {
        endpointMm = Math.max(endpointMm,error);
        endpointMaxAbs = Math.max(endpointMaxAbs,diff(wrong[k],world[k]));
      }
      if (k !== 134 && k !== 133) need(shifted[k].equals(world[k]),'skull-leak');
    }
    const delta = k => position(shifted[k]).sub(position(world[k]));
    skullShiftErrorMm = Math.max(skullShiftErrorMm,Math.abs(10-1000*delta(134).length()));
    jawFollowErrorMm = Math.max(jawFollowErrorMm,1000*delta(133).distanceTo(delta(134)));
    bypassMm = Math.max(bypassMm,mm(shifted[133],world[133]));
    need(diff(shifted[134].clone().multiply(mounts[133].local),shifted[133]) < 1e-11,'jaw-parent');
    if (i > 0) {
      // All active half-steps, including the half-step after the hold.
      const mid = (a,b) => interpolate(new T.Matrix4(),a.elements,b.elements,.5);
      const prev = keys[i-1], rigid = compose(mid(prev.t1,t1),mounts);
      for (const k of SLOTS) {
        rigidBetweenMm = Math.max(rigidBetweenMm,mm(rigid[k],mid(prev.world[k],world[k])));
      }
    }
  }
  need(directMaxAbs < 1e-11 && endpointMm < 1e-8 && endpointMaxAbs < 1e-11 &&
    SLOTS.every(k=>incorrectMm[k] > 1e-8),'source-vs-s1');
  need(placements[134].equals(placements[133]) && skullShiftErrorMm < 1e-8 &&
    jawFollowErrorMm < 1e-8 && Math.abs(bypassMm-10) < 1e-8,'skull-propagation');
  return {directMaxAbs,incorrectMm,endpointMm,endpointMaxAbs,skullShiftErrorMm,jawFollowErrorMm,
    equalC05SkullAndJaw:true,bypassMm,rigidBetweenMm,
    affected:[134,133],unchangedCervicalKeys:7*keys.length};
}
