// The only input to 22 is the freshly calculated 21. This module never receives
// a replay frame, a reference mesh, or a B file. All times use the viewer clock.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {bindRig,composeMatrixPose} from '../../motion-core/kinematics.mjs';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {digest} from '../engine-01-a-offline-player/archive.mjs';
import {worldPlayback,worldSampler} from '../engine-01-a-offline-player/importer.mjs';
import {projectProfile as projectFive,checkProfile as checkFive,pins} from '../engine-01-a-left-preview/profile.mjs';
import {slots as five,hashRows,queries} from '../engine-01-a-left-preview/chain-view.mjs';
import {proof,header,end,size,profileSha} from './format.mjs';

export {size};
export const slots=Object.freeze([...five,22]);
export const target=Object.freeze({
  keys:'5c859e8e1c6859f12260158f36f6b2201b631491bb6d761ee2cbe50cad3e8f66',
  samples:'cdaf08ce4af817d0cd45d703ccbb2fb260f0e72ddc9c62ec7fcff05c51865b59',
  priorKeys:pins.keys,priorSamples:pins.samples,
  childKeys:'01d4657060377d3aaaef5d479c1c44351d261a8a1a0344794097491c953bb638',
  childSamples:'a20aa38dd9ea17f5178f4b7583c8a417bcdb17f9fc4252e14e0b6ef3f7563260'
});
const issued=new WeakMap();

export async function hashes(rows) {
  need(rows.length===1149 && rows.every(r=>r.length===6),'six-rows');
  const key=rows.slice(0,571), rest=rows.slice(571);
  const prior=r=>r.slice(0,5), child=r=>[r[5]];
  return Object.freeze({keys:await hashRows(key),samples:await hashRows(rest),
    priorKeys:await hashRows(key.map(prior)),priorSamples:await hashRows(rest.map(prior)),
    childKeys:await hashRows(key.map(child)),childSamples:await hashRows(rest.map(child))});
}

function solve(rig,parent) {
  // Keep the two nodes distinct even when they have byte-identical poses.
  const pose=composeMatrixPose(rig,new Map([['tibia-l',parent]]));
  const a=pose.world.get('tibia-l'), b=pose.world.get('fibula-l');
  need(pose.status==='solved' && pose.world.size===2 && a!==b && b!==undefined &&
    a.elements.every((x,j)=>x===parent[j]),'fibula-core');
  return b;
}

async function seal(previous,bind,sha) {
  const real=previous.kind==='seek2';
  if (real) checkFive(previous);
  need(previous.frames.length===571 && five.length===5 && five[4]===21 && slots[5]===22 &&
    Object.isFrozen(previous.frames) && (!real || previous.clock===proof.clock),'five-source');
  const rig=bindRig([{id:'tibia-l',restWorld:new T.Matrix4().toArray()},
    {id:'fibula-l',parentId:'tibia-l',restWorld:bind}]);
  const link=rig.byId.get('fibula-l');
  need(link.parent===rig.byId.get('tibia-l') &&
    await digest(new Float64Array(link.bind.elements))===proof.mountSha256,'bind');
  const frames=Object.freeze(previous.frames.map(k=>{
    const parent=k.matrices[4];
    need(k.matrices.length===5 && Object.isFrozen(parent),'unsealed-21');
    const child=Object.freeze(solve(rig,parent).toArray());
    return Object.freeze({...k,matrices:Object.freeze([...k.matrices,child])});
  }));
  const dest=slots.map(()=>({matrix:new T.Matrix4()}));
  const playback=worldPlayback(T,dest,frames);
  const rows=queries(frames).map(t=>{
    const hit=playback.seek(t);
    need(hit.time===t && hit.held===(t>=2 && t<=2.5) &&
      (!hit.held || hit.index===285 && hit.u===0),'seal-clock');
    // A live transport from the same interpolated parent must agree with
    // playback of the solved child keys. This holds for this exact bind only.
    need(solve(rig,dest[4].matrix.elements).equals(dest[5].matrix),'sample-22');
    // Match the actual scene's matrixWorld = identity * matrix, including
    // IEEE signed zeros in the robot's sparse, planar intermediate poses.
    return dest.map(o=>new T.Matrix4().multiply(o.matrix).toArray());
  });
  const sums=await hashes(rows);
  need(sums.priorKeys===previous.keys && (!real || Object.keys(target).every(k=>sums[k]===target[k])),
    'prediction-identity');
  const drive=Object.freeze({kind:previous.kind,sha,clock:previous.clock,frames,...sums});
  issued.set(drive,{rig,previous});
  return drive;
}

export async function projectProfile(input) {
  need(arguments.length===1 && input instanceof Uint8Array && input.length===size,'profile-size');
  const raw=new Uint8Array(input);
  need(await digest(raw)===profileSha,'profile-identity');
  need(new TextDecoder('utf-8',{fatal:true}).decode(raw.subarray(0,header.length))===header &&
    new Uint8Array(new Uint16Array([1]).buffer)[0]===1,'profile-format');
  const bind=raw.slice(end);
  need(await digest(bind)===proof.mountSha256,'profile-bind');
  const previous=await projectFive(raw.subarray(header.length,end));
  return seal(previous,Array.from(new Float64Array(bind.buffer)),profileSha);
}

export function checkProfile(drive) {
  need(issued.has(drive) && drive.kind==='seek2' && drive.sha===profileSha,'six-profile-required');
  checkFive(issued.get(drive).previous);
}

export async function demoDrive(previous,shift=false) {
  need(previous.kind==='demo' && previous.sha===null && typeof shift==='boolean','synthetic-only');
  if (shift) {
    // Isolated control in a fresh robot. Change only the solved parent before
    // the child is calculated. No production source can enter this branch.
    const frames=Object.freeze(previous.frames.map(k=>{
      const m=k.matrices[4].slice();
      m[12]+=.01;
      return Object.freeze({...k,matrices:Object.freeze([...k.matrices.slice(0,4),Object.freeze(m)])});
    }));
    previous=Object.freeze({...previous,frames,keys:await hashRows(frames.map(f=>f.matrices))});
  }
  return seal(previous,new T.Matrix4().toArray(),null);
}

// Detect writes through copy(), fromArray() or direct elements even if a replay
// has exactly the same coefficients. Only the two local view matrices are watched.
function monitor(mesh) {
  const matrix=mesh.matrix;
  let revision=0;
  const array=new Proxy(matrix.elements,{
    set(a,k,v){revision++;return Reflect.set(a,k,v);},
    defineProperty(a,k,desc){revision++;return Reflect.defineProperty(a,k,desc);},
    deleteProperty(a,k){revision++;return Reflect.deleteProperty(a,k);}
  });
  matrix.elements=array;
  return ()=>{
    need(mesh.matrix===matrix && matrix.elements===array,'matrix-binding');
    return revision;
  };
}

export function motion(drive,right) {
  const state=issued.get(drive);
  need(state && right.length===160 && right[21]!==right[22] &&
    right[21].matrix!==right[22].matrix,'view-source');
  const {rig,previous}=state;
  const [tibia,fibula]=drive.kind==='seek2'?['tibia-l','fibula-l']:['shin-l','shank-l'];
  need(right[21].name===tibia && right[22].name===fibula,'view-roles');
  const parent=right[21], child=right[22], a=monitor(parent), b=monitor(child);
  const player=worldPlayback(T,five.map(i=>right[i]),previous.frames);
  const sample=worldSampler(T), expected=new T.Matrix4();
  let last;
  function seek(t) {
    const before=a(), hit=player.seek(t);
    const i=hit.index, k=drive.frames[i], next=drive.frames[i+1];
    sample(expected,k.matrices[4],next?.matrices[4],hit.u);
    need(hit.time===t && a()>before && parent.matrix.equals(expected),'parent-time');
    const computed=solve(rig,parent.matrix.elements);
    sample(expected,k.matrices[5],next?.matrices[5],hit.u);
    need(computed.equals(expected),'child-time');
    child.matrix.copy(computed);
    child.matrixWorldNeedsUpdate=true;
    last={hit:Object.freeze(hit),parent:a(),child:b()};
    return last.hit;
  }
  function verify(hit) {
    need(hit===last?.hit && a()===last.parent,'parent-write');
    need(b()===last.child,'child-write');
  }
  return Object.freeze({seek,verify,end:player.end,bottom:player.bottom});
}
