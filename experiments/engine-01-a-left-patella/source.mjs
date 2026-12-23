// The entire raw blob is authenticated, then opposite-side data is removed
// as text. No reader for a B archive or a left reference trajectory here.
import {createHash} from 'node:crypto';
import {lstatSync,readFileSync} from 'node:fs';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {clockDigest} from '../engine-01-a-offline-player/archive.mjs';
import {projectProfile,checkProfile,size,slots} from '../engine-01-a-23-preview/distal.mjs';
import {proof,profileSha} from '../engine-01-a-nine-preview/nine-format.mjs';
import {compose,fromRight} from './pair.mjs';
import {player,sweep} from './timeline.mjs';

export const sha=b=>createHash('sha256').update(b).digest('hex');
export const track=rows=>sha(new Float64Array(rows.flat()));
export const pins=Object.freeze({
  base:'327d0b9d3154aea179619e04ed7c2ec7ce65d16c',
  core:'63a1954bfad0e5ec25b329adfa90b109fb534c81',
  producer:proof.producer,lowerBlob:proof.lowerBlob,lowerSha256:proof.lowerSha256,
  masked:'bf5e25935d76f39efeb7494f8b05941714fe46ab0a3c26924e2af58cbbcc1b5c',
  clock:proof.clock,profileSha,
  previousKeys:'e76fd987c682b0b9c76cdf3f75ce1cc2060e5023846fbd9d2e23f5c098acc5dd',
  previousSamples:'b3c1a627737867a036d38842e964ac07f485521ac20acc8ae0ba8c1909a2710b',
  right19:'eb8f73bab265c291bdc90ff49e2f969e373a1760d161242df72b3dac65421513',
  right20:'993047c3f6040edb5c84d54324d524d2eb8136f7aa86cb2e1fbaf186ae9610d5',
  parent40:'3957eff46be45b0e6cec3c653636699491dd8e6e98b0cb9268753a4e86304a0b',
  local41:'33b9d4577863400731281fa3b9b7771edd1b51535cc314bfae8775f1a0202624'
});

export function read(file,bytes) {
  const stat=lstatSync(file,{throwIfNoEntry:false});
  need(stat?.isFile() && stat.size===bytes,'file-or-size');
  const raw=readFileSync(file);
  need(raw.length===bytes,'file-size');
  return raw;
}

export function lowerBytes(file) {
  const raw=read(file,2943105);
  need(sha(raw)===pins.lowerSha256 &&
    createHash('sha1').update('blob 2943105\0').update(raw).digest('hex')===pins.lowerBlob,'lower-identity');
  return raw;
}

export function rightOnly(file) {
  const masked=lowerBytes(file).toString('utf8')
    .replace(/"bones_left": \{[^{}]*\}/g,'"withheld": true')
    .replace(/"hip_centre_left": \[[^\]]*\]/g,'"excluded": true');
  need(!masked.includes('"bones_left"') && !masked.includes('"hip_centre_left"') &&
    sha(masked)===pins.masked,'lower-redaction');
  const {schema:s,timing,frames}=JSON.parse(masked);
  need(s.name==='claude-squat-frames/1' && s.revision===7 && s.timing_mode==='path' &&
    s.frame==='symmetric world (data_sym): metres, +X anterior, +Y up, +Z right, pelvic plane z=0' &&
    s.matrices==='4x4 local->world, column-major; right: donor-reference local buffers; left: buffers S*p (S=diag(1,1,-1), reversed winding), matrix S*M*S' &&
    s.bones.femur==='FEMUR (VHM, reference frame)' &&
    s.bones.patella==='PATELLA (VHM): rotation about the knee axis + radial seating, constant patellar-tendon length (analysis/patella.py)' &&
    timing.T_DOWN===2 && timing.T_HOLD===.5 && timing.T_UP===2 &&
    frames.length===571 && frames.every(k=>k.withheld && k.pelvis.excluded &&
      k.bones_right?.femur?.length===16 && k.bones_right.patella?.length===16),'lower-format');
  need(track(frames.map(k=>k.bones_right.femur))===pins.right19 &&
    track(frames.map(k=>k.bones_right.patella))===pins.right20,'right-tracks');
  return frames;
}

export function clockOf(k) {
  return Object.freeze({t:k.t,phase:k.direction,pelvisDropMm:k.pelvis_drop_mm,holdUntil:k.hold_until});
}

// This stage can also be exercised on an isolated displaced edge. Nothing
// short of forecast() issues an input to the consumer or target comparators.
export function bindPair(clock,parents,locals) {
  need([clock,parents,locals].every(a=>a.length===571 && Object.isFrozen(a) &&
    a.every(Object.isFrozen)),'pair-tables');
  const receipts=new WeakMap();
  function advance(i,t,slot,femur,local) {
    need(arguments.length===5 && Number.isInteger(i) && i>=0 && i<571 && t===clock[i].t,'key-time');
    need(slot===40 && femur===parents[i],'computed-femur');
    need(local===locals[i],'patella-local');
    const child=compose(femur,local);
    receipts.set(child,{i,femur});
    return child;
  }
  function consume(i,slot,femur,child) {
    const q=receipts.get(child);
    need(arguments.length===4 && slot===41 && q && q.i===i && q.femur===femur,'patella-receipt');
    return child;
  }
  const keys=Object.freeze(clock.map((k,i)=>{
    const child=advance(i,k.t,40,parents[i],locals[i]);
    return consume(i,41,parents[i],child);
  }));
  return Object.freeze({advance,consume,keys});
}

const issued=new WeakSet();
export function verify(source) {
  need(issued.has(source),'forecast-required');
  checkProfile(source.drive);
  need(track(source.parents)===pins.parent40 && track(source.locals)===pins.local41 &&
    track(source.keys)===source.report.keysSha256 &&
    track(source.samples.slice(571).map(s=>s.world))===source.report.samplesSha256,'forecast-change');
}

export async function forecast(profile,lower) {
  need(arguments.length===2 && profile && lower && profile!==lower,'source-arguments');
  need(new Uint8Array(new Uint16Array([1]).buffer)[0]===1,'little-endian');
  const frames=rightOnly(lower);
  const drive=await projectProfile(read(profile,size));
  checkProfile(drive);
  need(drive.sha===pins.profileSha && drive.keys===pins.previousKeys &&
    drive.samples===pins.previousSamples && slots[3]===40 && slots[4]===21 &&
    !slots.includes(41) && !slots.includes(20),'parent-profile');
  const clock=Object.freeze(frames.map(clockOf));
  need(await clockDigest(clock)===pins.clock && drive.clock===pins.clock &&
    clock.every((k,i)=>k.phase===(i<=285?'descent':'ascent') && (!i || k.t>clock[i-1].t) &&
      k.holdUntil===(i===285?2.5:undefined) && Object.keys(k).every(key=>k[key]===drive.frames[i][key])),
    'parent-clock');
  const parents=Object.freeze(drive.frames.map(k=>k.matrices[3]));
  need(parents.every(Object.isFrozen) && track(parents)===pins.parent40,'parent-track');
  const locals=Object.freeze(frames.map(({bones_right:r})=>fromRight(r.femur,r.patella)));
  need(track(locals)===pins.local41,'local-track');
  const {advance,consume,keys}=bindPair(clock,parents,locals);
  const samples=sweep(clock,player(clock,keys));
  const distinct=values=>new Set(values.map(v=>track([v]))).size;
  const localStates=distinct(locals), translations=distinct(locals.map(m=>m.slice(12,15)));
  need(localStates===286 && translations===286,'local-variation');
  const report=Object.freeze({
    scope:'source-conditioned-left-patella',status:'unregistered',pins,
    input:'right 19/20 and computed 40',output:41,layout:'Float64LE column-major metres',
    mapping:'W40 * S * inverse(W19) * W20 * S',localStates,translations,
    keys:571,midpoints:570,probes:8,held:samples.filter(s=>s.hit.held).length,orders:3,seeks:3447,
    keysSha256:track(keys),samplesSha256:track(samples.slice(571).map(s=>s.world)),
    timesSha256:track(samples.map(s=>[s.hit.time])),
    registeredFK:0,intermediateFK:0,contactPhysics:false,verdict:null
  });
  const reportSha256=sha(JSON.stringify(report));
  // Pinned in the original masked source-only run, before any target decode.
  need(reportSha256==='6da5550509095298bb4be9bf38240329824a42b5a8b4c5eca00e7740d067f4dc',
    'forecast-identity');
  const source=Object.freeze({drive,clock,parents,locals,advance,consume,keys,samples,report,reportSha256});
  issued.add(source);
  return source;
}
