// A separate assembly. The two meshes for a given ID can share geometry,
// never a pose. Only the 134 context objects cross from playback to the right.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {openArchive,digest} from '../engine-01-a-offline-player/archive.mjs';
import {importReplay,snapshotScene,worldSampler} from '../engine-01-a-offline-player/importer.mjs';
import {hashRows} from '../engine-01-a-left-preview/chain-view.mjs';
import {indices,realBindings} from '../engine-01-a-23-preview/scenes.mjs';
import {demoId} from '../engine-01-a-23-preview/robot-foot.mjs';
import {roles,distal} from '../engine-01-a-23-preview/roles.mjs';
import {checkGeometry} from '../engine-01-a-left-patella/compare.mjs';
import {slots,checkProfile,motion} from './proximal.mjs';
import {rightRobot} from './right-robot.mjs';
import {proof} from '../engine-01-a-24-preview/patella-format.mjs';

export {indices};
export const context=Object.freeze(indices.filter(i=>!slots.includes(i)));
const tint=[0xfaac45,0x1addbc,0x1addbc,0x1addbc,0x1addbc,0xbc96ff,0x70c9ff,0xff7f68,0xfbd65b];
const same=(a,b)=>['time','index','u','depth','held'].every(k=>a[k]===b[k]);

export async function openRecording(profile,read,inflate) {
  checkProfile(profile); // No file read, size check or decoding before the source seal.
  need(typeof read==='function','recording-required');
  const input = await openArchive(await read(),'seek2',inflate);
  return pair(input,profile);
}

export async function openDemo() {
  need(!arguments.length,'demo-only');
  const {input,drive}=await rightRobot('normal');
  return pair(input,drive);
}
export async function faultDemo(variant) {
  need(arguments.length===1 && variant==='frozen-translation','demo-fault');
  const {input,drive}=await rightRobot(variant);
  return pair(input,drive);
}

// Each metatarsal and its corresponding toe group share a hue, while
// retaining distinct materials and a separate ID for inspection.
const rays=[0x8cedc5,0x69d7ff,0x919aff,0xe09afb,0xff93ac];
const tarsals=[0x469fb8,0x58b9db,0x67c6d9,0x55b8c6];
for (const r of roles.slice(1)) tint.push(r.ray?rays[r.ray-1]:tarsals[r.slot-26]);

tint.push(0xff547b,0xff895e,0xb8ec5b);

// In addition to the 24 bindings (including the reflection / winding
// control for 19 and 40), bind the four distinct live buffers of this link.
export async function rightGeometry(input,data) {
  await checkGeometry(input,data);
  const buffers=new Set();
  for (const [i,side,n,sha] of [
    [127,'L',612516,'7cae6c9e1503df0efdd6a527f671608ebc3f849f93b38acc44f0f2d059adc786'],
    [128,'R',605496,'b632ad973beca89142a3a8e30589db5d8567957cc973ec36d719368911ca3cc4'],
    [19,null,652212,'8b9067fa2cc5728c3d445601e8a4db446d5841a1259ff97976b9d086e60b9593'],
    [0,null,459408,'cd6de060469c62fd8e71b2f5a04a543f43a6f2bb9a2c3af929a96e0d2bee2d4d']
  ]) {
    const m=input.meshes[i],o=data.objects[i],g=o.geometry,p=g.getAttribute('position'),a=p.array;
    const record=data.initial.records[i];
    const role=side?m.geometry===m.id && m.group==='pelvis' && JSON.parse(m.id)[3]===side:
      i===19?m.id==='femur-r' && m.geometry==='femur' && m.group==='femur':
      m.id==='tibia-r' && m.geometry==='tibia' && m.group==='lower';
    need(role && o.isMesh && !o.matrixAutoUpdate && data.scene.children[i]===o && o.parent===data.scene &&
      o.name===m.id && record.slot===i && record.nameHash===await digest(o.name) &&
      m.mirrorZ===false && g.userData.localReflectionZ===false && g.getIndex()===null &&
      !p.normalized && p.itemSize===3 && p.count===n && a instanceof Float32Array &&
      record.positionHash===sha && await digest(new Uint8Array(a.buffer,a.byteOffset,a.byteLength))===sha,
      'right-buffer-'+i);
    buffers.add(a.buffer);
  }
  need(buffers.size===4,'right-buffers');
}

async function pair(input,drive) {
  need(input.kind===drive.kind && drive.clock===input.clockHash && input.frames.length===571 &&
    input.meshes.length===160 && drive.frames.length===571 && Object.isFrozen(drive.frames),'pair-input');
  const data=await importReplay(T,input), scene=new T.Scene(), materials=[];
  function dispose() {
    scene.clear();
    for (const m of materials) m.dispose();
    data.dispose();
  }
  try {
    const bind=data.kind==='seek2'?await realBindings(input,data):()=>{};
    if (data.kind==='seek2') {
      await rightGeometry(input,data);
      for (const i of [19,0,20]) {
        const sum=await hashRows(data.frames.map(f=>[f.matrices[i]]));
        need(sum===(i===0?'c4aa34b2480cb550538902c25ab61e72b43558338187ed3a7ecc54c6a5c688d7':
          proof['right'+i]),'control-'+i);
      }
    }
    const left=data.objects;
    const right=Object.freeze(left.map(source=>{
      const view=new T.Mesh(source.geometry,source.material);
      view.matrixAutoUpdate=false;
      view.name=source.name;
      scene.add(view);
      return view;
    }));
    const supports=Object.freeze(indices.filter(i=>data.kind==='seek2' ?
      input.meshes[i].group==='foot' : input.meshes[i].support));
    const leftFoot=supports.filter(i=>input.meshes[i].mirrorZ);
    need(context.length===134 && [1,20].every(i=>context.includes(i)) && [0,19,41].every(i=>!context.includes(i)) && supports.length===34 && leftFoot.length===17 &&
      leftFoot.every((slot,j)=>slot===23+j && slots.includes(slot)) &&
      supports.filter(i=>context.includes(i)).length===17,'foot-roles');
    const entries=Object.freeze(roles.map(r=>{
      const i=r.slot, id=data.kind==='demo'?demoId(r):r.id;
      need(left[i].name===id && right[i].name===id && input.meshes[i].id===id &&
        input.meshes[i].mirrorZ && left[i].geometry.userData.localReflectionZ,'slot-role-'+i);
      return Object.freeze({id,slot:i,ray:r.ray,family:r.family,side:r.side,mirrorZ:true});
    }));
    need(new Set(distal.map(i=>left[i].geometry)).size===15,'shared-foot-geometry');
    const witness=await snapshotScene(scene);
    need(witness.sha256===data.initial.sha256 && witness.count===160,'view-witness');
    need(right[41].geometry!==right[20].geometry &&
      !right[20].geometry.userData.localReflectionZ && right[41].geometry.userData.localReflectionZ &&
      right[41].name===(data.kind==='demo'?'knee-plate-l':'patella-l') &&
      right[20].name===(data.kind==='demo'?'knee-plate-r':'patella-r'),'cover-side');
    need(right[1].name===(data.kind==='demo'?'shank-r':'fibula-r') &&
      (data.kind==='demo' || supports.filter(i=>context.includes(i)).every((i,j)=>i===j+2)),
      'right-context');
    const driver=motion(drive,right);
    need(driver.end===4.5 && data.playback.end===driver.end && driver.bottom===285 &&
      data.playback.bottom===285,'duration');
    const bindings=left.map((o,i)=>{
      const geometry=o.geometry, attribute=geometry.getAttribute('position'), index=geometry.getIndex();
      return {geometry,material:o.material,id:o.name,original:o.matrix,view:right[i].matrix,
        originalWorld:o.matrixWorld,viewWorld:right[i].matrixWorld,
        mirror:geometry.userData.localReflectionZ,attribute,array:attribute.array,version:attribute.version,
        index,indices:index?.array,indexVersion:index?.version};
    });
    const colors=slots.map((i,j)=>{
      const m=left[i].material.clone();
      m.color.set(tint[j]);
      m.emissive.set(tint[j]);
      m.emissiveIntensity=.13;
      materials.push(m);
      return m;
    });
    const focus=new T.MeshBasicMaterial({color:0xfffaac,side:T.DoubleSide});
    const soft=new T.MeshStandardMaterial({color:0x405b6e,roughness:.78,side:T.DoubleSide});
    materials.push(focus,soft);
    let pose,last,highlighted=false,selected=null;
    function material(i,j) {
      if (j<0 || !highlighted) return bindings[i].material;
      if (selected!==null && distal.includes(i)) return selected===i?focus:soft;
      return colors[j];
    }
    function paint() {
      for (const [j,i] of slots.entries()) right[i].material=material(i,j);
    }
    function highlight(value) {
      need(typeof value==='boolean','highlight');
      highlighted=value;
      paint();
    }
    function inspect(slot) {
      need(slot===null || distal.includes(slot),'inspection-slot');
      selected=slot;
      paint();
    }
    const expected=new T.Matrix4(), sample=worldSampler(T), canonical=new T.Matrix4();
    function verify(hit) {
      need(pose && hit===pose,'stale-time');
      need([data.scene,scene].every(s=>s.matrix.equals(canonical) && s.matrixWorld.equals(canonical)),
        'canonical-world');
      driver.verify(last);
      bind(right,scene);
      for (const i of indices) {
        const a=left[i], b=right[i], ref=bindings[i], j=slots.indexOf(i);
        const k=hit.index;
        sample(expected,data.frames[k].matrices[i],data.frames[k+1]?.matrices[i],hit.u);
        need(a.matrixWorld.equals(expected),'recording-pose');
        need(a.parent===data.scene && b.parent===scene && a===data.scene.children[i] &&
          b===scene.children[i] && !a.matrixAutoUpdate && !b.matrixAutoUpdate &&
          a.geometry===ref.geometry && b.geometry===ref.geometry && a.name===ref.id && b.name===ref.id &&
          ref.geometry.userData.localReflectionZ===ref.mirror && ref.geometry.getIndex()===ref.index &&
          ref.index?.array===ref.indices && ref.index?.version===ref.indexVersion &&
          ref.geometry.getAttribute('position')===ref.attribute && ref.attribute.version===ref.version &&
          ref.attribute.array===ref.array &&
          a.material===ref.material && b.material===material(i,j) &&
          a.matrix===ref.original && b.matrix===ref.view && a.matrix!==b.matrix &&
          a.matrixWorld===ref.originalWorld && b.matrixWorld===ref.viewWorld && a.matrixWorld!==b.matrixWorld &&
          a.matrix.equals(a.matrixWorld) && b.matrix.equals(b.matrixWorld),'scene-binding');
        if (j<0) need(a.matrixWorld.equals(b.matrixWorld),'context-change');
        else {
          sample(expected,drive.frames[k].matrices[j],drive.frames[k+1]?.matrices[j],hit.u);
          need(expected.equals(b.matrixWorld),'drive-change');
        }
      }
      return true;
    }

    function seek(t) {
      need(arguments.length===1 && Number.isFinite(t) && t>=0 && t<=driver.end,'time-range');
      const b=driver.seek(t); // Advance all 26 before sampling the left-hand scene.
      const a=data.playback.seek(t);
      last=b;
      need(a.time===t && same(a,b) && a.held===(t>=2 && t<=2.5),'time-desync');
      for (const i of context) {
        right[i].matrix.copy(left[i].matrix);
        right[i].matrixWorldNeedsUpdate=true;
      }
      data.scene.updateMatrixWorld(true);
      scene.updateMatrixWorld(true);
      pose=Object.freeze(a);
      verify(pose);
      return pose;
    }

    highlight(true);
    seek(0);
    return Object.freeze({data,drive,scene,left,right,supports,distal,entries,seek,verify,highlight,inspect,dispose,
      get selected(){return selected;},
      get pose(){return pose;}, get highlighted(){return highlighted;}});
  } catch (e) {
    dispose();
    throw e;
  }
}
