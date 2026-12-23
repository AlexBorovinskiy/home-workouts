// Fixed producer and named donor frames. Only a relative knee transform and
// nine femur coefficients cross the lower bone boundary. No replay argument.
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {Matrix4,Vector3} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {inverse,mul,need,error} from '../engine-01-a-left-hip/basis.mjs';
import {read,CLOCK,doubles,sha} from '../engine-01-a-left-hip/input.mjs';
import {clockDigest} from '../engine-01-a-offline-player/archive.mjs';
import {profileSource} from '../engine-01-a-offline-player/sacrum.mjs';
import {weldSolver} from '../engine-01-a-offline-player/weld.mjs';

export const pins=Object.freeze({
  base:'668e580521a627cbe2868c0498fb06f442399cb1',
  core:'63a1954bfad0e5ec25b329adfa90b109fb534c81',
  hip:'01cf3875609ca724ed15fc444e7b2a57da5eb6ea',
  hipBlob:'ac9b95c691ad733a12d2e52196ebee03790d40a8',
  registry:'12982873ac6f52d21fbfa7c687bba6ce39dc90af',
  sequence:'ce6b7defb2ae9ef581fbd141cfa101fc4a766418',
  ct:'99ac7d7d833c44c13928aac85d27ff9295f8c6a5bcc0a31202019290ab5d2cbc',
  profile:'ae36661f5f94fc11c7a230f39c9a29539089a5323a8b2a5ce77fdb81ac551326',
  producer:'52660aa992b9c9d488b968d9b26e6b4e219cdadf',
  lowerBlob:'643b9b0ca99fe01cfcf00577054637bb0aa9ea2f',
  lowerSha256:'faeaa581dd84ad8caebdfa7d514c1320e2cf4888076027dd8aaae10220191443',
  clock:CLOCK,orientation:'6910bf0a59473dc7cb64ac5928627b8303a3278e2578a004ecaaefde08248f17',
  role128:'7ab88e248d93e8f6f2bbbde24f513656983781badad0d0482afcd97aab153927'
});

const blob=b=>createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex');
const matrix=a=>new Matrix4().fromArray(a);
const vector=a=>new Vector3().fromArray(a);
export const track=rows=>doubles(rows.flat());
export const clockOf=k=>({t:k.t,phase:k.direction,pelvisDropMm:k.pelvis_drop_mm,holdUntil:k.hold_until});

function checked(path,sum,id) {
  const b=readFileSync(new URL(path,import.meta.url));
  need(sha(b)===sum && (!id || blob(b)===id),'source-dependency');
  return b;
}
function dependencies() {
  const files={
    '../../motion-core/kinematics.mjs':'a5f3b7394efb4d3a91ca58b4060ab7b768ec623483bf53b103f3715d6759442b',
    '../../opensim-lab/vendor/three-anatomy.mjs':'100a695a1f790c119eb782ba37f86ff3fa5aefedda4dfec4b601973b14ba5f66',
    '../engine-01-a-offline-player/sacrum.mjs':'f5078417ed8c23a812b665907e6befff1da21546cc4bdb7e2e1041ab8d795171',
    '../engine-01-a-offline-player/weld.mjs':'392dcfc485b1513c14e153ffe91f25a49a5a1f13f8195aacd7455cd65cc0290d',
    '../engine-01-a-offline-player/importer.mjs':'3c52c974d92d147df28d64621563199cda345bdc5764d309b9ca1e705f11d9af',
    '../engine-01-a-offline-player/archive.mjs':'64a908b5290715dbe87f3d6559a663e13ca5dd916b83e333b576790192abb8f0',
    '../engine-01-a-offline-player/rigfiles.mjs':'00fc10afcd7f42fc0aa30846cffc8f1816a4ad4596ce4f06e18e303040247737',
    '../engine-01-a-left-hip/input.mjs':'1c9756873b8bee055e346d3abd3115ec1fa65b4c1936c48357402bb705075718',
    '../engine-01-a-left-hip/basis.mjs':'3993f10dff6d840f949f8840d72b25076f6fb6115690117df73a95a7de7c7c1e',
    '../engine-01-a-left-chain/timeline.mjs':'7ef0efb2ff6c5379cf724b66115fa6b3415bfd0be904bc70421c99001d28a449'
  };
  for (const [name,hash] of Object.entries(files)) checked(name,hash);
  checked('../engine-01-a-pelvis-femur/body.mjs',
    '10feccfc7840a8d43bce38b3208a55f8d09b0d1566f9077f3fc3abc1c7efedcf',pins.hipBlob);
}

export function registry() {
  const r=JSON.parse(checked('../engine-01-a-buffer-binding/identity.json',
    '51ebb59dfc56e5a956ed83b09cf8edb3333aae7c991206d0c2ad80cbb679f1dc',pins.registry));
  need(r.femur19Trace.donorOnly.fileSha256===pins.ct && r.femur19Trace.producer===pins.producer &&
    r.femur19Trace.mesh.id==='femur-r' && r.femur19Trace.mesh.mirrorZ===false &&
    r.geometryEqualsFullId && !r.indexed && r.units==='m' && r.format==='Float32LE','registry');
  const pelvis=r.slots.filter(s=>s.body==='pelvis');
  function role(side) {
    const match=pelvis.filter(s=>s.side===side && !s.mirrorZ && s.group==='pelvis');
    need(match.length===1,'pelvis-side');
    return Object.freeze(match[0]);
  }
  const R=role('R'), L=role('L');
  need(R.slot===128 && L.slot===127 && R.fullIdSha256!==L.fullIdSha256 &&
    R.positionsSha256!==L.positionsSha256,'pelvis-roles');
  return Object.freeze({R,L});
}

export function lowerBytes(path) {
  const b=read(path,2943105);
  need(sha(b)===pins.lowerSha256 && blob(b)===pins.lowerBlob,'lower-identity');
  return b;
}

// Reduce each pair in isolation before numerical decoding of the frame table.
// In inv(W19) W0 the only translation term is inv(U) (t0 - t19).
// No absolute translation, world row or bone table is passed to either solver.
export function relative(f,t) {
  need([f,t].every(x=>x.length===16 && +x[3]===0 && +x[7]===0 && +x[11]===0 &&
    +x[15]===1),'knee-layout');
  const u=[0,1,2,4,5,6,8,9,10].map(j=>Number(f[j]));
  const U=new Matrix4().set(u[0],u[3],u[6],0, u[1],u[4],u[7],0, u[2],u[5],u[8],0, 0,0,0,1);
  // Numeric world translations are never stored as a vector, even here.
  const delta=t.slice(0,12).map(Number);
  for (let axis=12;axis<15;axis++) delta.push(Number(t[axis])-Number(f[axis]));
  delta.push(1);
  need(u.every(Number.isFinite) && delta.every(Number.isFinite),'knee-finite');
  return {u,local:inverse(U).multiply(matrix(delta)).toArray()};
}

async function lower(path,clock) {
  const bones=[];
  const raw=lowerBytes(path).toString('utf8')
    .replace(/"bones_left": \{[^{}]*\}/g,'"withheld": true')
    .replace(/"hip_centre_left": \[[^\]]*\]/g,'"excluded": true')
    .replace(/"bones_right": \{[^{}]*\}/g,block=>{
      const f=block.match(/"femur": \[([^\]]+)\]/)[1].split(',');
      const t=block.match(/"tibia": \[([^\]]+)\]/)[1].split(',');
      bones.push(relative(f,t));
      return '"factorIndex": '+(bones.length-1);
    });
  need(!/"bones_(?:right|left)"|"hip_centre_left"/.test(raw) && bones.length===571,'lower-mask');
  const {frames,schema:s,timing}=JSON.parse(raw);
  need(s.name==='claude-squat-frames/1' && s.revision===7 && s.timing_mode==='path' &&
    s.frame==='symmetric world (data_sym): metres, +X anterior, +Y up, +Z right, pelvic plane z=0' &&
    s.matrices==='4x4 local->world, column-major; right: donor-reference local buffers; left: buffers S*p (S=diag(1,1,-1), reversed winding), matrix S*M*S' &&
    s.bones.femur==='FEMUR (VHM, reference frame)' && s.bones.tibia==='TIBIA_RIGHT' &&
    timing.T_DOWN===2 && timing.T_HOLD===.5 && timing.T_UP===2,'lower-frame');
  need(await clockDigest(frames.map(clockOf))===CLOCK && frames.length===571 &&
    frames.every((k,i)=>k.withheld && k.pelvis.excluded && k.factorIndex===i &&
      Object.entries(clockOf(k)).every(([name,v])=>v===clock[i][name]) &&
      k.hold_until===(i===285?2.5:undefined)),'lower-clock');
  const centers=frames.map(k=>k.pelvis.hip_centre_right);
  need(track(bones.map(b=>b.u))===pins.orientation &&
    track(centers)==='d29b8b274e2d64f0e1507f940b8b954bdbe8625e5e3c164ec198cc1d5a264055','lower-fields');
  return {centers,bones};
}

// 0dc44430 native_frames and 01cf387 bridge.donor, with original serialized columns.
function donor(f) {
  const top=JSON.parse(checked('../../unified-rig/topology.json',
    'fd72d8de483a798181c00e4da681d823a98e3cdd14efb6ac3eb3113435590ee8'));
  const seq=JSON.parse(checked('../../unified-rig/sequences-head-neck.json',
    '69fdaf333a1a01039ac7e47d218f16c71ce4e344938309fce88a2f0ce5437b8c',pins.sequence));
  for (const [joint,parent,child,source] of [['hip_r','pelvis','femur_r','legs'],
    ['pelvis_sacrum','sacrum','pelvis','fhs']]) {
    const edges=top.joints.filter(e=>e.child===child && e.source===source);
    need(edges.length===1 && edges[0].joint===joint && edges[0].parent===parent,'donor-edge');
  }
  const poses=seq.sequences.filter(v=>v.id==='pronation');
  need(poses.length===1 && poses[0].frames[0].u===0,'reference-sequence');
  const frame=poses[0].frames[0];
  function rest(name) {
    const k=seq.bodyNames.indexOf(name),r=frame.rotations[k],v=frame.bodies[k];
    return new Matrix4().set(...r[0],v[0], ...r[1],v[1], ...r[2],v[2], 0,0,0,1);
  }
  const P=rest('pelvis'), F=rest('femur_r'), c=f.socketM;
  need(error(P,matrix(f.pelvisRest))<1e-12 && error(rest('sacrum'),matrix(f.donorSacrum))<1e-12 &&
    doubles(c)==='d266a21aa50b57664563ed5a9f93b8136fa5c32fe3742f023a6aa9c120fd5972' &&
    doubles(f.pelvisPlaced)==='abba5320b6637531784022ceb9d99c2b38d09906dc34995459524bd83207f852','ct-frame');
  const point=m=>vector(c).applyMatrix4(inverse(m)).toArray();
  const ref={parent:'pelvis',child:'femur_r',side:'r',units:'m',layout:'column-major',axes:f.axes,
    pelvisRest:P.toArray(),femurRest:F.toArray(),c,p:point(P),f:point(F)};
  const native=frame.points[seq.jointNames.indexOf('hip_r')];
  return {ref,native};
}

export async function inputs(profile,path) {
  need(arguments.length===2 && profile && path && profile!==path,'inputs');
  need(new Uint8Array(new Uint16Array([1]).buffer)[0]===1,'little-endian');
  dependencies();
  const raw=read(profile,95275), driver=await profileSource('seek2',raw);
  need(driver.provenance.scope==='verified-subset' && driver.provenance.profileSha===pins.profile &&
    driver.sequence==='pronation' && await clockDigest(driver.clock)===CLOCK,'pelvis-source');
  const f=JSON.parse(raw.subarray(raw.indexOf(10)+1)), roles=registry();
  const {ref,native}=donor(f);
  const K=(await weldSolver())(new Matrix4()).world;
  // 648c168a / ad2ca23b. Convert the welded body to the R placement recorded by
  // the CLOSED bilateral donor. This serialized frame also drives preview 24.
  const H=mul(inverse(K),inverse(matrix(f.donorSacrum)),matrix(f.pelvisPlaced));
  need(doubles(H.elements)==='07909823033fdc63c5be6c163cc3a57b7549fd2ccdb06b3fea0803a6745734ed','role-basis');
  const {centers,bones}=await lower(path,driver.clock);
  const offset=vector(f.r5RightM).sub(vector(f.r5MidM));
  const commands=Object.freeze(f.drive.map(({midM,pitchDeg},i)=>{
    const turn=new Matrix4().makeRotationZ((f.r5PitchDeg-pitchDeg)*Math.PI/180);
    const center=centers[i];
    const sideChange=vector(center).sub(vector(midM)).sub(offset.clone().applyMatrix4(turn)).toArray();
    return Object.freeze({rotation:Object.freeze(bones[i].u),center:Object.freeze(center),
      sideChange:Object.freeze(sideChange),local:Object.freeze(bones[i].local)});
  }));
  return {driver,roles,ref,H,commands,native};
}
