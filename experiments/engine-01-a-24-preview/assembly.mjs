// A separate assembly. The two meshes for a given ID can share geometry,
// never a pose. Only the 136 context objects cross from playback to the right.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {openArchive} from '../engine-01-a-offline-player/archive.mjs';
import {importReplay,snapshotScene,worldSampler} from '../engine-01-a-offline-player/importer.mjs';
import {hashRows} from '../engine-01-a-left-preview/chain-view.mjs';
import {indices,realBindings} from '../engine-01-a-23-preview/scenes.mjs';
import {demoId} from '../engine-01-a-23-preview/robot-foot.mjs';
import {roles,distal} from '../engine-01-a-23-preview/roles.mjs';
import {checkGeometry} from '../engine-01-a-left-patella/compare.mjs';
import {slots,checkProfile,motion} from './patella.mjs';
import {robotKnee} from './knee-robot.mjs';
import {proof} from './patella-format.mjs';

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
  const {input,drive}=await robotKnee('normal');
  return pair(input,drive);
}
export async function faultDemo(variant) {
  need(arguments.length===1 && ['wrong-parent','frozen-radial'].includes(variant),'demo-fault');
  const {input,drive}=await robotKnee(variant);
  return pair(input,drive);
}

// Each metatarsal and its corresponding toe group share a hue, while
// retaining distinct materials and a separate ID for inspection.
const rays=[0x8cedc5,0x69d7ff,0x919aff,0xe09afb,0xff93ac];
const tarsals=[0x469fb8,0x58b9db,0x67c6d9,0x55b8c6];
for (const r of roles.slice(1)) tint.push(r.ray?rays[r.ray-1]:tarsals[r.slot-26]);

tint.push(0xff547b);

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
      await checkGeometry(input,data);
      for (const i of [19,20]) {
        const sum=await hashRows(data.frames.map(f=>[f.matrices[i]]));
        need(sum===proof['right'+i],'control-'+i);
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
    need(context.length===136 && context.includes(20) && !context.includes(41) && supports.length===34 && leftFoot.length===17 &&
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
    const driver=motion(drive,right);
    need(driver.end===4.5 && data.playback.end===driver.end && driver.bottom===285 &&
      data.playback.bottom===285,'duration');
    const bindings=left.map((o,i)=>{
      const geometry=o.geometry, attribute=geometry.getAttribute('position'), index=geometry.getIndex();
      return {geometry,material:o.material,id:o.name,original:o.matrix,view:right[i].matrix,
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
    const expected=new T.Matrix4(), sample=worldSampler(T);
    function verify(hit) {
      need(pose && hit===pose,'stale-time');
      driver.verify(last);
      bind(right,scene);
      for (const i of indices) {
        const a=left[i], b=right[i], ref=bindings[i], j=slots.indexOf(i);
        need(a.parent===data.scene && b.parent===scene && a===data.scene.children[i] &&
          b===scene.children[i] && !a.matrixAutoUpdate && !b.matrixAutoUpdate &&
          a.geometry===ref.geometry && b.geometry===ref.geometry && a.name===ref.id && b.name===ref.id &&
          ref.geometry.userData.localReflectionZ===ref.mirror && ref.geometry.getIndex()===ref.index &&
          ref.index?.array===ref.indices && ref.index?.version===ref.indexVersion &&
          ref.geometry.getAttribute('position')===ref.attribute && ref.attribute.version===ref.version &&
          ref.attribute.array===ref.array &&
          a.material===ref.material && b.material===material(i,j) &&
          a.matrix===ref.original && b.matrix===ref.view && a.matrix!==b.matrix &&
          a.matrix.equals(a.matrixWorld) && b.matrix.equals(b.matrixWorld),'scene-binding');
        if (j<0) need(a.matrixWorld.equals(b.matrixWorld),'context-change');
        else {
          const k=hit.index;
          sample(expected,drive.frames[k].matrices[j],drive.frames[k+1]?.matrices[j],hit.u);
          need(expected.equals(b.matrixWorld),'drive-change');
        }
      }
      return true;
    }

    function seek(t) {
      need(arguments.length===1 && Number.isFinite(t) && t>=0 && t<=driver.end,'time-range');
      const a=data.playback.seek(t);
      const b=driver.seek(t); // The previous 23 and the live 40 → 41 edge.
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
