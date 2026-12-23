// Uncorrected par A. Two authenticated humeri in, 58 distinct C05 instances out.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {bindRig,composeMatrixPose} from '../../motion-core/kinematics.mjs';
import {digest} from '../engine-01-a-offline-player/archive.mjs';
import {worldPlayback,worldSampler} from '../engine-01-a-offline-player/importer.mjs';
import {need} from '../engine-01-a-thorax/thorax.mjs';
import {createShoulderSource,UPPER_SHA} from '../engine-01-a-shoulder-source/shoulder.mjs';

export const FOREARM_SHA='9ea74fd52af4bf3cd64bc9138e6616add28402a17ed86491552f2f231bacce56';
const anchors=[42,72];
export const SLOTS=Object.freeze(anchors.flatMap(h=>Array.from({length:29},(_,i)=>h+1+i)));
const read=bytes=>JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes));
const unique=list=>new Set(list).size===list.length;
const array=m=>new T.Matrix4().fromArray(m);
function fixed(m) {
  need(m.elements.every(Number.isFinite),'nonfinite');
  Object.freeze(m.elements);
  return Object.freeze(m);
}

function graph(input,upper,source) {
  const {topology,placements:rows}=input;
  need(input.schema==='engine01.par-forearm-hand/1' && input.upper===UPPER_SHA &&
    ['builder','c05','blob','archive','replay','report','upperManifest','table','modelRevision',
      'axes','units','layout'].every(k=>input[k]===upper[k]),'placement-lineage');
  need(topology.blob==='47ff56cf580752b3b8274b20da50673d1855577b' &&
    topology.sha256==='fd72d8de483a798181c00e4da681d823a98e3cdd14efb6ac3eb3113435590ee8' &&
    topology.sources.left!==topology.sources.right,'topology');
  const records={}, reference={}, order=[...anchors];
  for (const h of anchors) {
    records[h]=source.records[h];
    reference[h]=array(upper.placements.find(r=>r.slot===h).world);
  }
  need(rows.length===58 && unique(rows.map(r=>r.mesh.id)) && unique(rows.map(r=>r.buffer.localXYZ)),
    'distinct-instances');
  for (const [i,row] of rows.entries()) {
    const {slot,side,role,ray,mesh,buffer,path,parent,world}=row;
    const left=i<29, h=left?42:72, right=rows[i%29+29], key=JSON.parse(mesh.id);
    need(slot===SLOTS[i] && side===(left?'left':'right') && role[0]===(left?'L':'R') &&
      key[0]==='AAH' && key[1]===side && key[2]===role && key[3]===null && key[5]==='mesh' &&
      mesh.group===(slot-h<=2?'arm':'hand') && mesh.mirrorZ===left &&
      mesh.geometry===right.mesh.id && role.slice(1)===right.role.slice(1),'mesh-role');
    need(ray===(slot-h>=11?Number(role.at(-1)):null) && parent>=h && parent<h+30 &&
      path.length===(slot-h===11?2:1) && path.at(-1).child===role,'path');
    if (path.length===2) need(path[0].child===role+'_PHANT' && path[1].parent===path[0].child,
      'thumb-frame');
    const index=buffer.indices;
    need(buffer.rawXYZ===right.buffer.rawXYZ && buffer.count===right.buffer.count &&
      (buffer.rawXYZ!==buffer.localXYZ)===left && index.bits===16 &&
      index.count===right.buffer.indices.count && index.raw===right.buffer.indices.raw &&
      (index.raw!==index.local)===left,'local-buffer');
    Object.freeze(index);
    records[slot]=Object.freeze({slot,side,role,ray,parent,path:Object.freeze(path.map(Object.freeze)),
      mesh:Object.freeze(mesh),buffer:Object.freeze(buffer)});
    reference[slot]=array(world);
  }

  // C05 is a transport reference. The AAH parent field defines the order,
  // including 2U before 2R, irrespective of slot order or joint spelling.
  const pending=new Set(SLOTS);
  while (pending.size) {
    const remaining=pending.size;
    for (const k of pending) {
      const r=records[k], p=records[r.parent];
      if (!order.includes(r.parent)) continue;
      need(p.side===r.side && p.role===r.path[0].parent && (p.ray==null || p.ray===r.ray),
        'parent-role');
      order.push(k);
      pending.delete(k);
    }
    need(pending.size<remaining,'cycle');
  }
  const id=k=>records[k].mesh.id;
  const rig=bindRig(order.map(k=>({id:id(k),parentId:anchors.includes(k)?null:id(records[k].parent),
    restWorld:new T.Matrix4().toArray()})));
  // Complete affine inverse. Never invert a target or a first par key.
  const mounts=new Map(SLOTS.map(k=>[id(k),fixed(reference[records[k].parent].clone()
    .invert().multiply(reference[k])).toArray()]));
  const solve=(index,probe=null)=>{
    const pose=source.sample(source.clock[index].t);
    need(pose.mode==='key' && pose.index===index && pose.u===0,'humerus-time');
    const locals=new Map(mounts);
    // Perturb a boundary *before* assigning it to any link, so a mistaken
    // side or an extra read of the original input cannot pass on equal motion.
    const inputs={42:pose.world[42],72:pose.world[72]};
    if (probe && anchors.includes(probe.slot)) {
      inputs[probe.slot]=probe.shift.clone().multiply(inputs[probe.slot]);
    }
    for (const h of anchors) locals.set(id(h),inputs[h].toArray());
    if (probe && !anchors.includes(probe.slot)) {
      const {slot,shift}=probe;
      const changed=shift.clone().multiply(array(locals.get(id(slot))));
      locals.set(id(slot),changed.toArray());
    }
    const result=composeMatrixPose(rig,locals);
    need(result.status==='solved' && result.world.size===60,'core');
    return Object.freeze(Object.fromEntries(SLOTS.map(k=>[k,fixed(result.world.get(id(k)))])));
  };

  function checkRouting(base) {
    let shifted=0, unchanged=0;
    const axes=[[.01,-.004,.007],[-.003,.006,-.012]];
    for (const slot of order) {
      const affected=new Set([slot]);
      for (const k of order) if (affected.has(records[k].parent)) affected.add(k);
      const v=axes[slot<72?0:1];
      const actual=solve(285,{slot,shift:new T.Matrix4().makeTranslation(...v)});
      const parent=records[slot].parent;
      const delta=new T.Vector3(...v);
      if (parent!=null) {
        const wp=base[parent] ?? source.sample(source.clock[285].t).world[parent];
        delta.applyMatrix3(new T.Matrix3().setFromMatrix4(wp));
      }
      for (const k of SLOTS) {
        if (!affected.has(k)) {
          need(base[k].equals(actual[k]),'cross-branch');
          unchanged++;
        } else {
          const expected=base[k].clone().setPosition(new T.Vector3()
            .setFromMatrixPosition(base[k]).add(delta));
          need(expected.elements.every((n,j)=>Math.abs(n-actual[k].elements[j])<1e-11),'dropped-parent');
          shifted++;
        }
      }
      if (anchors.includes(slot)) need(affected.size===30,'side-count');
    }
    return {deepKey:285,isolatedInputs:order.length,shifted,unchanged};
  }
  return {records:Object.freeze(records),solve,checkRouting};
}

export async function createForearmSource(projection,upper,forearm) {
  need(arguments.length===3 && [projection,upper,forearm].every(b=>b instanceof Uint8Array),
    'three-source-files');
  const a=new Uint8Array(projection), b=new Uint8Array(upper), c=new Uint8Array(forearm);
  need(c.length===55830 && await digest(c)===FOREARM_SHA,'forearm-identity');
  const source=await createShoulderSource(a,b);
  const input=read(c), {clock}=source;
  const {records,solve,checkRouting}=graph(input,read(b),source);
  const keys=Object.freeze(clock.map((_,i)=>solve(i)));
  const timeline=worldPlayback(T,[],clock), interpolate=worldSampler(T);
  function sample(time) {
    need(arguments.length===1 && Number.isFinite(time) && time>=0 && time<=timeline.end,'time');
    const pose=timeline.seek(time), left=keys[pose.index];
    if (pose.u===0) return Object.freeze({...pose,mode:time===clock[pose.index].t?'key':'hold',world:left});
    const right=keys[pose.index+1], world={};
    for (const k of SLOTS) {
      world[k]=fixed(interpolate(new T.Matrix4(),left[k].elements,right[k].elements,pose.u));
    }
    return Object.freeze({...pose,mode:'world-interpolation',world:Object.freeze(world)});
  }
  // An ID match alone cannot detect a replaced buffer, side, ray or parent.
  function verifyBinding(k,row) {
    const r=records[k];
    need(SLOTS.includes(k) && row?.slot===k && row.side===r.side && row.role===r.role &&
      row.parent===r.parent && row.ray===r.ray &&
      ['id','geometry','mirrorZ','group'].every(p=>row.mesh?.[p]===r.mesh[p]) &&
      ['count','rawXYZ','localXYZ','chunk','chunkSha256'].every(p=>row.buffer?.[p]===r.buffer[p]) &&
      ['bits','count','raw','local'].every(p=>row.buffer?.indices?.[p]===r.buffer.indices[p]) &&
      Array.isArray(row.path) && row.path.length===r.path.length && r.path.every((edge,i)=>
        ['joint','parent','child'].every(p=>row.path[i]?.[p]===edge[p])),'instance-binding');
    return true;
  }
  const provenance=Object.freeze({...source.provenance,forearm:FOREARM_SHA,
    topology:input.topology.sha256,topologyBlob:input.topology.blob,topologyCommit:input.topology.commit});
  return Object.freeze({scope:'par-base-forearm-hand',status:'unregistered',clock,records,provenance,
    sample,verifyBinding,checkRouting:()=>checkRouting(keys[285]),
    registeredFK:0,intermediateFK:0,seek2BKeys:0});
}
