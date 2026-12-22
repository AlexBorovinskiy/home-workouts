// Full producer-local transport. This layer has no file, archive or anatomical rest input.
import {createHash} from 'node:crypto';
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {bindRig, composeMatrixPose} from '../../motion-core/kinematics.mjs';
import {readProducer} from '../engine-01-a-offline-player/knee.mjs';
import {clockDigest} from '../engine-01-a-offline-player/archive.mjs';
import {worldPlayback} from '../engine-01-a-offline-player/importer.mjs';

export const LOWER = '643b9b0ca99fe01cfcf00577054637bb0aa9ea2f';
const CLOCK = 'b77da7556469667d4b1221ef7d1b88c0cb2758b0534754010e0dd5ed893dfeb3';
const S = new T.Matrix4().makeScale(1,1,-1);
const identity = new T.Matrix4().toArray();
const rig = bindRig([{id:'femur-l',restWorld:identity},
  {id:'tibia-l',parentId:'femur-l',restWorld:identity}]);

export function need(ok,code) {
  if (!ok) throw new Error(code);
}
export function mirror(matrix) {
  return S.clone().multiply(matrix).multiply(S);
}
function readMatrix(v) {
  need(Array.isArray(v) && v.length===16 && v.every(Number.isFinite) &&
    v[3]===0 && v[7]===0 && v[11]===0 && v[15]===1,'lower-matrix');
  return new T.Matrix4().fromArray(v);
}
export function trackHash(values) {
  need(new Uint8Array(new Uint16Array([1]).buffer)[0]===1,'little-endian');
  const sha = createHash('sha256');
  for (const v of values) {
    need(v.length===16 && v.every(Number.isFinite),'track');
    sha.update(new Float64Array(v));
  }
  return sha.digest('hex');
}
export const sha = data => createHash('sha256').update(data).digest('hex');

async function project(bytes) {
  need(bytes.length===2943105 && createHash('sha1').update('blob 2943105\0').update(bytes)
    .digest('hex')===LOWER,'lower-blob');
  const clock = await readProducer(bytes); // unchanged right module: SHA-256, angle channels, clock
  const {schema,frames} = JSON.parse(bytes);
  need(schema.frame==='symmetric world (data_sym): metres, +X anterior, +Y up, +Z right, pelvic plane z=0' &&
    schema.matrices==='4x4 local->world, column-major; right: donor-reference local buffers; left: buffers S*p (S=diag(1,1,-1), reversed winding), matrix S*M*S','lower-convention');
  const inputs = frames.map(f=>({rightFemur:f.bones_right.femur,rightTibia:f.bones_right.tibia,
    external:f.bones_left.femur}));
  need(trackHash(inputs.map(q=>q.rightFemur))==='eb8f73bab265c291bdc90ff49e2f969e373a1760d161242df72b3dac65421513' &&
    trackHash(inputs.map(q=>q.rightTibia))==='c4aa34b2480cb550538902c25ab61e72b43558338187ed3a7ecc54c6a5c688d7',
    'right-tracks');
  return {clock,inputs};
}

export function solveKey({rightFemur,rightTibia,external}) {
  const parent = readMatrix(rightFemur), anchor = readMatrix(external);
  need(mirror(parent).equals(anchor),'external-left');
  return kneeStep(rightFemur,rightTibia).compose(anchor);
}

// The standalone route above still requires the exact mirrored external parent.
// A chained solve instead authenticates a computed Matrix4 before this same core step.
export function kneeStep(rightFemur,rightTibia) {
  // D_R includes the entire donor placement. No decomposition into a supposed rest and motion.
  const right = readMatrix(rightFemur).invert().multiply(readMatrix(rightTibia));
  const local = Object.freeze(mirror(right).toArray());
  function compose(anchor) {
    need(arguments.length===1 && anchor?.isMatrix4,'knee-anchor');
    const pose = composeMatrixPose(rig,new Map([['femur-l',anchor.elements],['tibia-l',local]]));
    need(pose.status==='solved' && pose.world.size===2 &&
      pose.world.get('femur-l').equals(anchor),'core-left');
    return Object.freeze({anchor:Object.freeze(anchor.toArray()),local,
      child:Object.freeze(pose.world.get('tibia-l').toArray())});
  }
  return Object.freeze({local,compose});
}

// Diagnostic playback only. Compose at exact keys, then sample each world track as the viewer does.
function playback(clock,track) {
  const mesh = {matrix:new T.Matrix4()};
  const player = worldPlayback(T,[mesh],clock.map((c,i)=>({...c,matrices:[track[i]]})));
  function at(t) {
    const p = player.seek(t);
    const held = t>=2 && t<=2.5;
    need(p.time===t && p.held===held && (!held || (p.index===285 && p.u===0 &&
      mesh.matrix.equals(new T.Matrix4().fromArray(track[285])))),'hold');
    if (t>2.5 && t<clock[286].t) need(p.index===285 && p.u===(t-2.5)/(clock[286].t-2.5),'release');
    return Object.freeze(mesh.matrix.toArray());
  }
  const midpoints = clock.slice(1).map((c,i)=>at((clock[i].t+c.t)/2));
  const probes = [1.999999,2.000001,2.25,2.499999,2.5,2.500001,2.55,(2.5+clock[286].t)/2].map(at);
  return Object.freeze({midpoints:Object.freeze(midpoints),probes:Object.freeze(probes)});
}

export function residual(actual,expected) {
  need(actual.length===expected.length && actual.length>0,'comparison-count');
  let maxAbs=0,maxOriginMm=0;
  for (const [i,a] of actual.entries()) {
    const b = expected[i];
    for (let j=0;j<16;j++) maxAbs = Math.max(maxAbs,Math.abs(a[j]-b[j]));
    maxOriginMm = Math.max(maxOriginMm,1000*Math.hypot(a[12]-b[12],a[13]-b[13],a[14]-b[14]));
  }
  need(Number.isFinite(maxAbs) && Number.isFinite(maxOriginMm),'nonfinite-comparison');
  return Object.freeze({count:actual.length,maxAbs,maxOriginMm});
}

export async function compareTrack(forecast,clock,parents,children) {
  need(await clockDigest(clock)===CLOCK,'comparison-clock');
  need(trackHash(parents)===forecast.hashes.parentSha256,'comparison-anchor');
  need(children.length===571,'comparison-count');
  const sampled = playback(clock,children);
  return Object.freeze({referenceSha256:trackHash(children),keys:residual(forecast.children,children),
    midpoints:residual(forecast.midpoints,sampled.midpoints),probes:residual(forecast.probes,sampled.probes)});
}

export async function sourceForecast(bytes) {
  need(bytes instanceof Uint8Array,'lower-bytes');
  const raw = Buffer.from(bytes);
  const {clock,inputs} = await project(raw);
  const keys = Object.freeze(inputs.map(solveKey));
  const children = Object.freeze(keys.map(k=>k.child));
  const {midpoints,probes} = playback(clock,children);
  const hashes = Object.freeze({parentSha256:trackHash(keys.map(k=>k.anchor)),
    localSha256:trackHash(keys.map(k=>k.local)),childSha256:trackHash(children),
    allChildSha256:trackHash([...children,...midpoints,...probes])});
  const forecast = Object.freeze({keys,children,midpoints,probes,hashes});

  // Only now select the left tibia from lower for a same-producer consistency check.
  const reference = JSON.parse(raw).frames.map(f=>f.bones_left.tibia);
  const lowerCheck = await compareTrack(forecast,clock,inputs.map(k=>k.external),reference);
  const report = Object.freeze({scope:'lower-mirrored-local',generator:'52660aa992b9c9d488b968d9b26e6b4e219cdadf',
    lowerBlob:LOWER,lowerSha256:sha(raw),clock:CLOCK,core:'63a1954bfad0e5ec25b329adfa90b109fb534c81',
    external:'bones_left.femur',parent:40,child:21,engineKeys:keys.length,worldPlaybackOnly:578,
    registeredFK:0,intermediateFK:0,verdict:null,hashes,lowerCheck});
  return Object.freeze({forecast,report,reportSha256:sha(JSON.stringify(report))});
}
