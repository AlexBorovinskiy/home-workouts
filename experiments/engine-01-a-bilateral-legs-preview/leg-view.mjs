// A separate assembly. The two meshes for a given ID can share geometry,
// never a pose. Only the 115 context objects cross from playback to the right.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {openArchive} from '../engine-01-a-offline-player/archive.mjs';
import {importReplay,snapshotScene,worldSampler} from '../engine-01-a-offline-player/importer.mjs';
import {hashRows} from '../engine-01-a-left-preview/chain-view.mjs';
import {indices,realBindings} from '../engine-01-a-23-preview/scenes.mjs';
import {demoId} from '../engine-01-a-23-preview/robot-foot.mjs';
import {roles,distal} from '../engine-01-a-23-preview/roles.mjs';
import {rightGeometry} from '../engine-01-a-26-preview/assembly.mjs';
import {added,foot,rightDistal,rightBindings,world} from './leg-roles.mjs';
import {slots,checkProfile,motion} from './legs.mjs';
import {bilateralRobot} from './leg-robot.mjs';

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
  const {input,drive}=await bilateralRobot('normal');
  return pair(input,drive);
}
export async function faultDemo(variant) {
  need(arguments.length===1 && ['fixed-radius','fixed-transfer','wrong-side'].includes(variant),'demo-fault');
  const {input,drive}=await bilateralRobot(variant);
  return pair(input,drive);
}

// Each metatarsal and its corresponding toe group share a hue, while
// retaining distinct materials and a separate ID for inspection.
const rays=[0x8cedc5,0x69d7ff,0x919aff,0xe09afb,0xff93ac];
const tarsals=[0x469fb8,0x58b9db,0x67c6d9,0x55b8c6];
for (const r of roles.slice(1)) tint.push(r.ray?rays[r.ray-1]:tarsals[r.slot-26]);

tint.push(0xff547b,0xff895e,0xb8ec5b);

// Reuse the color scheme across both feet. Only the working materials change.
tint.push(...tint.slice(5,24));
need(tint.length===45 && added.every(({slot},i)=>slot===slots[26+i]),'paint-order');
const selectable=Object.freeze([...distal,...rightDistal]);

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
    const bindRight=data.kind==='seek2'?await rightBindings(input,data):()=>{};
    if (data.kind==='seek2') {
      await rightGeometry(input,data);
      // Post-seal comparison only. Every group member must have the
      // producer track AND the matching ID / raw buffer, including rays.
      for (const {slot,channel} of [{slot:0,channel:'tibia'},{slot:19,channel:'femur'},...added]) {
        const sum=await hashRows(data.frames.map(f=>[f.matrices[slot]]));
        need(sum===world[channel],'control-'+slot);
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
    need(context.length===115 && context.every(i=>i>41 && ![107,127,128].includes(i)) &&
      supports.length===34 && supports.every(i=>slots.includes(i)) &&
      leftFoot.length===17 && leftFoot.every((i,j)=>i===23+j) &&
      supports.filter(i=>!input.meshes[i].mirrorZ).every((i,j)=>i===2+j),'foot-roles');
    const entries=Object.freeze([...roles,...foot].map(r=>{
      const i=r.slot, mirrorZ=r.side==='L';
      const robot=mirrorZ?demoId(r):demoId(roles[i-4]).replace(/-l$/,'-r');
      const id=data.kind==='demo'?robot:r.id;
      need(left[i].name===id && right[i].name===id && input.meshes[i].id===id &&
        input.meshes[i].mirrorZ===mirrorZ && left[i].geometry.userData.localReflectionZ===mirrorZ,
        'slot-role-'+i);
      return Object.freeze({id,slot:i,ray:r.ray,family:r.family,side:r.side,mirrorZ});
    }));
    need(new Set(selectable.map(i=>left[i].geometry)).size===30,'shared-foot-geometry');
    const witness=await snapshotScene(scene);
    need(witness.sha256===data.initial.sha256 && witness.count===160,'view-witness');
    need(right[41].geometry!==right[20].geometry &&
      !right[20].geometry.userData.localReflectionZ && right[41].geometry.userData.localReflectionZ &&
      right[41].name===(data.kind==='demo'?'knee-plate-l':'patella-l') &&
      right[20].name===(data.kind==='demo'?'knee-plate-r':'patella-r'),'cover-side');
    need(right[1].name===(data.kind==='demo'?'shank-r':'fibula-r') &&
      right[1].geometry!==right[0].geometry && !right[1].geometry.userData.localReflectionZ,'fibula-side');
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
      if (selected!==null && selectable.includes(i)) return selected===i?focus:soft;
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
      need(slot===null || selectable.includes(slot),'inspection-slot');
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
      bindRight(right);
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
      const b=driver.seek(t); // Advance all 45 before sampling the left-hand scene.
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
    return Object.freeze({data,drive,scene,left,right,supports,distal,rightDistal,selectable,entries,seek,verify,highlight,inspect,dispose,
      get selected(){return selected;},
      get pose(){return pose;}, get highlighted(){return highlighted;}});
  } catch (e) {
    dispose();
    throw e;
  }
}
