// Source boundary only. There is no loader for lower targets, a replay or a mesh here.
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {Matrix4} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {bindRig,composeMatrixPose} from '../../motion-core/kinematics.mjs';
import {projectProfile,checkProfile,pins,size} from '../engine-01-a-left-preview/profile.mjs';
import {slots} from '../engine-01-a-left-preview/chain-view.mjs';
import {sample} from '../engine-01-a-left-chain/timeline.mjs';
import {inverse,mul,error,need} from '../engine-01-a-left-hip/basis.mjs';
import {read,sha,doubles} from '../engine-01-a-left-hip/input.mjs';
import {trackHash} from '../engine-01-a-left-knee/left.mjs';

export const atlas = Object.freeze({
  commit:'89238d8e1c87b0c94fe23db3c7b277b44e0b4265',
  blob:'38a6497b7f9951a24a4b3a85f4c7b8e6dc6050dd', bytes:1270486,
  sha256:'3ad867c883b9e204d2612fe5b0e8061a47fc35e32deb63e060b43b9acf30e6fa',
  tibia:'cd6de060469c62fd8e71b2f5a04a543f43a6f2bb9a2c3af929a96e0d2bee2d4d',
  fibula:'83e466dbcfb060e70f2fa7f182e6b109fb5ed6f6113a1cca22327b7109e82946'
});
const modules = {
  '../engine-01-a-left-preview/profile.mjs':'494c2970301853696efdd404b4cd976aa8ab8dcc01515287d2efab85c580d77e',
  '../engine-01-a-left-preview/chain-view.mjs':'d407d84189b7efc0dc021ad0ed4dbd83b25b511e2a13f9274dabbeaef338d439',
  '../engine-01-a-left-chain/timeline.mjs':'7ef0efb2ff6c5379cf724b66115fa6b3415bfd0be904bc70421c99001d28a449',
  '../engine-01-a-left-hip/basis.mjs':'3993f10dff6d840f949f8840d72b25076f6fb6115690117df73a95a7de7c7c1e',
  '../engine-01-a-left-hip/input.mjs':'1c9756873b8bee055e346d3abd3115ec1fa65b4c1936c48357402bb705075718',
  '../engine-01-a-left-knee/left.mjs':'22c754a976f15d7de3d73c2a6817d120003f8eb6fd2a90235b16492d1ba9edfb',
  '../engine-01-a-offline-player/knee.mjs':'692a17c2ee5140cf8390df3e0ee59308845c0af35a57370cab4d834c75d7129a',
  '../engine-01-a-offline-player/sacrum.mjs':'f5078417ed8c23a812b665907e6befff1da21546cc4bdb7e2e1041ab8d795171',
  '../engine-01-a-offline-player/rigfiles.mjs':'00fc10afcd7f42fc0aa30846cffc8f1816a4ad4596ce4f06e18e303040247737',
  '../engine-01-a-offline-player/archive.mjs':'64a908b5290715dbe87f3d6559a663e13ca5dd916b83e333b576790192abb8f0',
  '../engine-01-a-offline-player/importer.mjs':'3c52c974d92d147df28d64621563199cda345bdc5764d309b9ca1e705f11d9af',
  '../engine-01-a-offline-player/weld.mjs':'392dcfc485b1513c14e153ffe91f25a49a5a1f13f8195aacd7455cd65cc0290d',
  '../../motion-core/kinematics.mjs':'a5f3b7394efb4d3a91ca58b4060ab7b768ec623483bf53b103f3715d6759442b',
  '../../opensim-lab/vendor/three-anatomy.mjs':'100a695a1f790c119eb782ba37f86ff3fa5aefedda4dfec4b601973b14ba5f66'
};
const attachments=new WeakMap(), forecasts=new WeakSet(), derivedFrom=new WeakMap();
const matrix=a=>new Matrix4().fromArray(a);
const index=slots.indexOf(21);
const eq=(a,b)=>a.length===b.length && a.every((v,i)=>Object.is(v,b[i]));

export function attachment(raw) {
  need(arguments.length===1 && raw instanceof Uint8Array && raw.length===atlas.bytes,'atlas-required');
  const bytes=Buffer.from(raw);
  need(sha(bytes)===atlas.sha256 && createHash('sha1').update('blob '+atlas.bytes+'\0')
    .update(bytes).digest('hex')===atlas.blob,'atlas-identity');
  const data=JSON.parse(bytes), r=data.sides.r;
  need(data.version===1 && data.referenceSequence==='pronation' &&
    data.coordinates==='Metres; +X anterior, +Y superior, +Z right; column-major local-to-world','atlas-frame');
  for (const [i,name,count,hash] of [[0,'TIBIA',153136,atlas.tibia],[1,'FIBULA',57344,atlas.fibula]]) {
    const m=r.meshes[i];
    need(m.name===name && m.id===name+'_RIGHT.stl' && m.triangles===count &&
      m.positionsSha256===hash,'atlas-mesh');
  }
  const zero=r.motions.ankle.frames.filter(k=>Math.abs(k.angle)<1e-9);
  need(zero.length===1 && zero[0].angle===0 && zero[0].matrices.length===4,'atlas-angle');
  const [t,f]=zero[0].matrices;
  need(t.length===16 && t.every(Number.isFinite) && eq(t,f),'mount-not-shared');
  const placementSha256=trackHash([t]);
  need(placementSha256==='3bded58ad90cfa87f028f418243e1e0a749f60a89759e73ed8d9677189e2e612',
    'donor-placement');
  // chain3.py:91–94, export_frames.py:42–56. The effective fixed branch
  // is checked against the immutable lower export only AFTER this forecast.
  // Identical A0 records imply inv(A0[0]) A0[1] = I exactly. Retain the
  // cancellation analytically; do not turn inverse roundoff into a mount.
  const S=new Matrix4().makeScale(1,1,-1), identity=new Matrix4();
  const right=mul(inverse(matrix(t)),matrix(f)), left=mul(S,right,S);
  const inverseResidual=error(left,identity);
  need(Math.abs(matrix(t).determinant()-1)<1e-8 && inverseResidual<1e-12,'mount-inverse');
  const bind=mul(S,identity,S);
  const rig=bindRig([{id:'tibia-l',restWorld:identity.toArray()},
    {id:'fibula-l',parentId:'tibia-l',restWorld:bind.toArray()}]);
  const link=rig.byId.get('fibula-l');
  need(link.parent===rig.byId.get('tibia-l') && link.bind.equals(identity),'mount-role');
  const mount=Object.freeze({atlas,source:'sides.r.motions.ankle(angle=0)',placementSha256,
    equalDonorRecords:true,inverseResidual,mountSha256:trackHash([link.bind.elements])});
  attachments.set(mount,rig);
  return mount;
}

function compose(rig,world21) {
  const solved=composeMatrixPose(rig,new Map([['tibia-l',world21]]));
  const anchor=solved.world.get('tibia-l'), child=solved.world.get('fibula-l');
  need(solved.status==='solved' && solved.world.size===2 && anchor!==child &&
    anchor.equals(matrix(world21)) && child.equals(anchor),'core-attachment');
  const result=Object.freeze(child.toArray());
  derivedFrom.set(result,{rig,world21});
  return result;
}

// No caller-provided matrix can replace the frozen result of the exact source at i.
export function connect(drive,mount) {
  need(arguments.length===2 && attachments.has(mount),'attachment-required');
  checkProfile(drive);
  need(index===4 && slots.length===5 && drive.kind==='seek2' && drive.sha===pins.drive &&
    drive.clock===pins.clock && drive.keys===pins.keys && drive.frames.length===571,'drive-source');
  const rig=attachments.get(mount);
  return function advance(i,time,role,world21) {
    need(arguments.length===4 && Number.isInteger(i) && i>=0 && i<571,'key-required');
    const key=drive.frames[i];
    need(time===key.t && key.holdUntil===(i===285?2.5:undefined),'key-time');
    need(role===21,'parent-role');
    need(world21===key.matrices[index] && Object.isFrozen(world21),'computed-21');
    return compose(rig,world21);
  };
}

export function verify(value) {
  need(forecasts.has(value),'forecast-required');
}

// A numeric match cannot prove a dependency when the two placements coincide.
// Check the actual child object and the event that produced it before playback.
function requireChild(mount,parent,row) {
  const receipt=derivedFrom.get(row);
  need(receipt?.rig===attachments.get(mount) && receipt.world21===parent,'computed-22');
}

export function verifyChild(source,i,row) {
  verify(source);
  need(Number.isInteger(i) && i>=0 && i<571,'key-required');
  requireChild(source.mount,source.parents[i],row);
}

export async function forecast(drivePath,atlasPath) {
  need(arguments.length===2 && drivePath && atlasPath,'source-required');
  for (const [file,pin] of Object.entries(modules)) {
    need(sha(readFileSync(new URL(file,import.meta.url)))===pin,'module-version');
  }
  function input(path,bytes,role) {
    try {
      return read(path,bytes);
    } catch {
      throw new Error(role+'-unavailable');
    }
  }
  const mount=attachment(input(atlasPath,atlas.bytes,'atlas'));
  const drive=await projectProfile(input(drivePath,size,'drive'));
  const advance=connect(drive,mount);
  const parents=Object.freeze(drive.frames.map(k=>k.matrices[index]));
  const parentSha256=trackHash(parents);
  need(parentSha256==='01d4657060377d3aaaef5d479c1c44351d261a8a1a0344794097491c953bb638','parent-track');
  const keys=Object.freeze(drive.frames.map((k,i)=>{
    const row=advance(i,k.t,21,parents[i]);
    requireChild(mount,parents[i],row);
    return row;
  }));
  const samples=await sample(drive.frames,keys.map(k=>[k]));
  const report=Object.freeze({scope:'conditional-left-fibula',status:'unregistered',
    preview:'92bf03d18a53853c925c329d0ad04cfe1ad6e8ae',driveSha256:drive.sha,
    producer:'52660aa992b9c9d488b968d9b26e6b4e219cdadf',mount,
    core:'63a1954bfad0e5ec25b329adfa90b109fb534c81',condition:'fixed-effective-fibula-placement',
    parent:21,child:22,clockSha256:drive.clock,parentSha256,keys:571,keySha256:trackHash(keys),
    worldMidpoints:570,worldProbes:8,sampleSha256:trackHash(samples.slice(571).map(s=>s.world[0])),
    querySha256:doubles(samples.map(s=>s.pose.time)),seekOrders:3,seekQueries:3*samples.length,
    heldSamples:samples.filter(s=>s.pose.held).length,intermediateFK:0,registeredFK:0,forces:false,verdict:null});
  const out=Object.freeze({drive,mount,parents,keys,samples,advance,report,
    reportSha256:sha(JSON.stringify(report))});
  forecasts.add(out);
  return out;
}

// Diagnostic only. The counterfactual cannot be registered as a live source.
export function transferControl(source,recorded22) {
  verify(source);
  const rig=attachments.get(source.mount);
  let maxShiftErrorMm=0, minStaleMm=Infinity, maxStaleMm=0;
  need(recorded22?.length===571,'recorded-count');
  for (const [i,world] of source.parents.entries()) {
    const moved=world.slice();
    moved[12]+=.01;
    const output=compose(rig,moved);
    requireChild(source.mount,moved,output);
    const gap=1000*Math.hypot(...[12,13,14].map(j=>output[j]-recorded22[i][j]));
    minStaleMm=Math.min(minStaleMm,gap);
    maxStaleMm=Math.max(maxStaleMm,gap);
    maxShiftErrorMm=Math.max(maxShiftErrorMm,Math.abs(1000*(output[12]-source.keys[i][12])-10));
    need(output.every((v,j)=>j===12 || v===source.keys[i][j]),'unrelated-motion');
  }
  need(maxShiftErrorMm<1e-9 && minStaleMm>9.999999 && maxStaleMm<10.000001,'stale-replay');
  return Object.freeze({count:571,shiftMm:10,maxShiftErrorMm,minStaleMm,maxStaleMm});
}
