// Local two-pane controller. Only the 154 context slots have a replay -> view edge.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {openArchive,digest} from '../engine-01-a-offline-player/archive.mjs';
import {importReplay,snapshotScene,worldSampler} from '../engine-01-a-offline-player/importer.mjs';
import {weldBindings} from '../engine-01-a-offline-player/weld.mjs';
import {slots,checkProfile,demoDrive,motion} from './six.mjs';
import {robot} from '../engine-01-a-left-preview/robot.mjs';

export const indices = Object.freeze(Array.from({length:160},(_,i)=>i));
export const context = Object.freeze(indices.filter(i=>!slots.includes(i)));
const tint = [0xfaac45,0x1addbc,0x1addbc,0x1addbc,0x1addbc,0xbc96ff];
const same = (a,b)=>['time','index','u','depth','held'].every(k=>a[k]===b[k]);

async function realBindings(input,data) {
  const verify = await weldBindings(input,data);
  for (const [i,bone,group,n,hash] of [
    [40,'femur','femur',652212,'352a01ffe97b437100e22a3fdacc6c93e501325a40396102a7f866e9da4d6803'],
    [21,'tibia','lower',459408,'f9f9b8213a5195a748bad9d21c5779297ded1d3ff774cd0a83aa502157054821'],
    [22,'fibula','lower',172032,'0ff0d68346b7898da1ab418e1176440e8dc2110a79512adada11aa04abc2b631']
  ]) {
    const m=input.meshes[i], o=data.objects[i], g=o.geometry;
    const p=g.getAttribute('position'), a=p.array;
    need(m.id===bone+'-l' && m.geometry===bone && m.group===group && m.mirrorZ===true &&
      o.name===m.id && o===data.scene.children[i] && g.userData.localReflectionZ===true &&
      g.getIndex()===null && p.itemSize===3 && p.count===n && a instanceof Float32Array &&
      await digest(new Uint8Array(a.buffer,a.byteOffset,a.byteLength))===hash,'slot-'+i);
  }
  need(data.objects[21].geometry!==data.objects[22].geometry &&
    data.objects[21].geometry.getAttribute('position').array.buffer!==
    data.objects[22].geometry.getAttribute('position').array.buffer,'fibula-geometry');
  return verify;
}

export async function openRecording(profile,read,inflate) {
  checkProfile(profile); // No file read, size check or decoding before the source seal.
  need(typeof read==='function','recording-required');
  const input = await openArchive(await read(),'seek2',inflate);
  return pair(input,profile);
}

async function demo(shift) {
  const {input,drive}=await robot();
  const predicted=await demoDrive(drive,shift);
  // Reuse the original two distinct synthetic leg parts. Only the demo slot
  // table and corresponding same-time references are permuted, no buffer edits.
  const n=input.meshes.findIndex(m=>m.id==='shank-l');
  need(input.meshes[21].id==='shin-l' && n===120 && input.meshes[22].id==='accent-r','demo-table');
  const swap=row=>{[row[22],row[n]]=[row[n],row[22]];};
  swap(input.meshes);
  for (const k of input.frames) swap(k.matrices);
  return pair(input,predicted);
}

export async function openDemo() {
  need(arguments.length===0,'demo-only');
  return demo(false);
}

// Test-only counterfactual. It takes no profile and cannot load a recording.
export function shiftedDemo() {
  need(arguments.length===0,'demo-only');
  return demo(true);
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
    const bind = data.kind==='seek2' ? await realBindings(input,data) : ()=>{};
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
    need(supports.length===34 && supports.every(i=>context.includes(i)) &&
      supports.filter(i=>input.meshes[i].mirrorZ).length===17,'foot-context');
    const witness=await snapshotScene(scene);
    need(witness.sha256===data.initial.sha256 && witness.count===160,'view-witness');
    const driver=motion(drive,right);
    need(driver.end===4.5 && data.playback.end===driver.end && driver.bottom===285 &&
      data.playback.bottom===285,'duration');
    const bindings=left.map((o,i)=>({geometry:o.geometry,material:o.material,id:o.name,
      original:o.matrix,view:right[i].matrix,attribute:o.geometry.getAttribute('position'),
      version:o.geometry.getAttribute('position').version}));
    const colors=slots.map((i,j)=>{
      const m=left[i].material.clone();
      m.color.set(tint[j]);
      m.emissive.set(tint[j]);
      m.emissiveIntensity=.13;
      materials.push(m);
      return m;
    });
    let pose,last,highlighted=false;
    function highlight(value) {
      need(typeof value==='boolean','highlight');
      highlighted=value;
      for (const [j,i] of slots.entries()) right[i].material=value?colors[j]:bindings[i].material;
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
          ref.geometry.getAttribute('position')===ref.attribute && ref.attribute.version===ref.version &&
          a.material===ref.material && b.material===(j>=0 && highlighted?colors[j]:ref.material) &&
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
      const b=driver.seek(t); // five previous tracks, then computed 21 -> 22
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
    return Object.freeze({data,drive,scene,left,right,supports,seek,verify,highlight,dispose,
      get pose(){return pose;}, get highlighted(){return highlighted;}});
  } catch (e) {
    dispose();
    throw e;
  }
}
