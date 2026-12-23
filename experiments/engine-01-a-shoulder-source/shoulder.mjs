// Uncorrected par A only. Two computational transforms and six C05 placements.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {bindRig,composeMatrixPose} from '../../motion-core/kinematics.mjs';
import {clockDigest,digest} from '../engine-01-a-offline-player/archive.mjs';
import {worldPlayback,worldSampler} from '../engine-01-a-offline-player/importer.mjs';
import {createThoraxSource,need} from '../engine-01-a-thorax/thorax.mjs';

export const UPPER_SHA = '98895f06e505d70dd7129b9e60ca5b18cf4d7fd941a8b34d954ad7109492d1f0';
export const SLOTS = Object.freeze([129,130,42,131,132,72]);
const roles = ['LA_clavicle','LA_scapula','LA1H','RA_clavicle','RA_scapula','RA1H'];
const routes = ['lp2-l1','lp2-shoulder-ramp'];
const decode = bytes => JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes));
const shift = ([x,y],sign=1) => new T.Matrix4().makeTranslation(sign*x,sign*y,0);

function fixed(m) {
  need(m.elements.every(Number.isFinite),'nonfinite-pose');
  Object.freeze(m.elements);
  return Object.freeze(m);
}

function readRoles(rows) {
  need(rows.length===6 && new Set(rows.map(r=>r.mesh.id)).size===6 &&
    new Set(rows.map(r=>r.buffer.localXYZ)).size===6,'six-instances');
  const records={}, placements={};
  for (const [i,{slot,role,side,mesh,buffer,world}] of rows.entries()) {
    const left=i<3, arm=i%3===2, key=JSON.parse(mesh.id);
    need(slot===SLOTS[i] && role===roles[i] && side===(left?'left':'right') &&
      key[0]===(arm?'AAH':'CTShoulder') && key[1]===side && key[2]===role &&
      mesh.group===(arm?'arm':'shoulder') && mesh.mirrorZ===left,'instance-role');
    const right=rows[3+i%3];
    need(mesh.geometry===right.mesh.id && buffer.rawXYZ===right.buffer.rawXYZ &&
      (buffer.rawXYZ!==buffer.localXYZ)===left,'geometry-binding');
    if (arm) {
      const index=buffer.indices;
      need(index.bits===16 && index.count===1764 && index.raw===right.buffer.indices.raw &&
        (index.raw!==index.local)===left,'index-binding');
      Object.freeze(index);
    } else need(buffer.indices===null,'nonindexed');
    records[slot]=Object.freeze({slot,role,side,route:routes[Number(arm)],
      mesh:Object.freeze(mesh),buffer:Object.freeze(buffer)});
    placements[slot]=fixed(new T.Matrix4().fromArray(world));
  }
  return {records:Object.freeze(records),placements};
}

// 368d3b45 c07s/build.py:64–79 and c07/build.py:33–38. Each transform
// takes the original C05 placement directly to world. No T1 or contralateral pose.
function change(from,to,degrees) {
  return shift(to).multiply(new T.Matrix4().makeRotationZ(T.MathUtils.degToRad(degrees)))
    .multiply(shift(from,-1));
}

function solver(records) {
  const id=k=>records[k].mesh.id;
  // Unit service binds carry full matrices through the existing matrix core.
  const rig=bindRig([...routes.map(id=>({id,parentId:null})),
    ...SLOTS.map(k=>({id:id(k),parentId:records[k].route}))]
    .map(link=>({...link,restWorld:new T.Matrix4().toArray()})));
  return (trunk,arm,placements)=>{
    const local=new Map([[routes[0],trunk.toArray()],[routes[1],arm.toArray()]]);
    for (const k of SLOTS) local.set(id(k),placements[k].toArray());
    const solved=composeMatrixPose(rig,local);
    need(solved.status==='solved' && solved.world.size===8,'core');
    return Object.freeze(Object.fromEntries(SLOTS.map(k=>[k,fixed(solved.world.get(id(k)))])));
  };
}

export async function createShoulderSource(projection,upper) {
  need(arguments.length===2 && projection instanceof Uint8Array && upper instanceof Uint8Array,
    'two-source-files');
  const a=new Uint8Array(projection), b=new Uint8Array(upper);
  need(await digest(b)===UPPER_SHA,'upper-identity');
  const thorax=await createThoraxSource(a); // Pinned LP2 drive and transport clock.
  const input=decode(a), extra=decode(b);
  const {clock}=thorax;
  need(extra.schema==='engine01.par-shoulder/1' && extra.modelRevision===5 &&
    ['builder','lp2','r5','c05','table','axes','units','layout'].every(k=>extra[k]===input[k]),
    'upper-binding');
  need(extra.drive.length===571 && await clockDigest(extra.drive)===thorax.provenance.clock,
    'upper-clock');
  const {records,placements}=readRoles(extra.placements);
  const solve=solver(records);
  const {reference}=input;
  function transforms(i) {
    const lp=input.drive[i], drive=extra.drive[i];
    return [change(reference.l1,lp.l1,reference.up-lp.up),
      change(extra.referenceShoulder,drive.shoulder,drive.worldDeg)];
  }
  const keys=clock.map((_,i)=>solve(...transforms(i),placements));
  const timeline=worldPlayback(T,[],clock), interpolate=worldSampler(T);
  function sample(t) {
    need(arguments.length===1 && Number.isFinite(t) && t>=0 && t<=timeline.end,'time');
    const pose=timeline.seek(t), left=keys[pose.index];
    if (pose.u===0) return Object.freeze({...pose,mode:t===clock[pose.index].t?'key':'hold',world:left});
    const right=keys[pose.index+1], world={};
    for (const k of SLOTS) {
      world[k]=fixed(interpolate(new T.Matrix4(),left[k].elements,right[k].elements,pose.u));
    }
    return Object.freeze({...pose,mode:'world-interpolation',world:Object.freeze(world)});
  }

  // Diagnostics only. Perturb each route and each original placement in isolation
  // at the bottom to catch hidden dependencies when nominal trajectories coincide.
  function checkRouting() {
    const [trunk,arm]=transforms(285);
    const move=m=>new T.Matrix4().makeTranslation(.01,0,0).multiply(m);
    const verify=(changed,affected)=>{
      for (const k of SLOTS) {
        const prior=keys[285][k];
        if (!affected.includes(k)) need(prior.equals(changed[k]),'cross-route');
        else {
          const delta=new T.Vector3().setFromMatrixPosition(changed[k])
            .sub(new T.Vector3().setFromMatrixPosition(prior));
          need(Math.abs(1000*delta.length()-10)<1e-8,'dropped-input');
        }
      }
    };
    verify(solve(move(trunk),arm,placements),[129,130,131,132]);
    verify(solve(trunk,move(arm),placements),[42,72]);
    for (const k of SLOTS) verify(solve(trunk,arm,{...placements,[k]:move(placements[k])}),[k]);
    return {routes:2,isolatedPlacements:6,deepKey:285};
  }
  const ids=Object.freeze(Object.fromEntries(SLOTS.map(k=>[k,records[k].mesh.id])));
  const provenance=Object.freeze({...thorax.provenance,upper:UPPER_SHA,modelRevision:extra.modelRevision,
    c05Blob:extra.blob,c05Archive:extra.archive,c05Member:extra.replay,c05Report:extra.report,
    upperManifest:extra.upperManifest,ramp:extra.ramp,rampBlob:extra.rampBlob,rampSha256:extra.rampSha256});
  return Object.freeze({scope:'par-base-shoulder',status:'unregistered',clock,ids,records,provenance,
    sample,checkRouting,registeredFK:0,intermediateFK:0,seek2BKeys:0});
}
