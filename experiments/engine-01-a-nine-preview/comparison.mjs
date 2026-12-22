// Local two-pane controller. Only the 151 context slots have a replay -> view edge.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {openArchive,digest} from '../engine-01-a-offline-player/archive.mjs';
import {importReplay,snapshotScene,worldSampler} from '../engine-01-a-offline-player/importer.mjs';
import {weldBindings} from '../engine-01-a-offline-player/weld.mjs';
import {slots,checkProfile,demoDrive,motion} from './nine.mjs';
import {synthetic} from './demo.mjs';

export const indices = Object.freeze(Array.from({length:160},(_,i)=>i));
export const context = Object.freeze(indices.filter(i=>!slots.includes(i)));
const tint = [0xfaac45,0x1addbc,0x1addbc,0x1addbc,0x1addbc,0xbc96ff,0x70c9ff,0xff7f68,0xfbd65b];
const same = (a,b)=>['time','index','u','depth','held'].every(k=>a[k]===b[k]);

// Keep both original handedness and real buffer identities, even if the
// related right and left motions happen to have identical coefficients.
export async function checkFootBuffers(input,data) {
  const seen=new Set();
  for (const [slot,name,count,rHash,lHash] of [
    [2,'talus',73224,'197d1c836840ce05509076de42f5b19ffe0ecfe939fca6e45703ff01251a1a49',
      'fd08c4ddd0e5ba22d6e3113dc0903045c7ba54c2a85a72035377f61872932254'],
    [3,'calcaneus',112656,'38ff24f84d6b9ced3497ffadc405e9d506d18b5caf77fddd2c2c295be7bc9cad',
      'a7174208e9c4bc0cfc15e35f7b3ec603beda773008abfab46dc5f62f3ab1023c'],
    [4,'navicular',29988,'673ea8c50026113bd64ccc6431d4d6c0d0d2a8e073d90fd18624294082d47539',
      '79bf867457a9823e3ae1d01f1c72bd44795a79a3bc15a6dc2735015e21ff42a8']
  ]) {
    for (const left of [false,true]) {
      const i=left?slot+21:slot, m=input.meshes[i], o=data.objects[i], g=o.geometry;
      const p=g.getAttribute('position'), a=p.array;
      need(m.id===name+(left?'-l':'-r') && m.geometry===name && m.group==='foot' &&
        m.mirrorZ===left && o.name===m.id && data.scene.children[i]===o &&
        g.userData.localReflectionZ===left && g.getIndex()===null &&
        p.itemSize===3 && p.count===count && a instanceof Float32Array &&
        await digest(new Uint8Array(a.buffer,a.byteOffset,a.byteLength))===(left?lHash:rHash),
        'foot-buffer-'+i);
      seen.add(a.buffer);
    }
  }
  need(seen.size===6,'shared-buffer');
}

async function realBindings(input,data) {
  const verify = await weldBindings(input,data);
  await checkFootBuffers(input,data);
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

async function demo(variant) {
  const {input,prediction}=await synthetic(variant);
  return pair(input,prediction);
}

export function openDemo() {
  need(arguments.length===0,'demo-only');
  return demo('normal');
}

// Test-only, no profile or file arguments.
export function controlDemo(variant) {
  need(arguments.length===1 && ['shift','no-mirror','wrong-parent'].includes(variant),'demo-only');
  return demo(variant);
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
    const leftFoot=supports.filter(i=>input.meshes[i].mirrorZ);
    const distal=Object.freeze(leftFoot.filter(i=>i!==23 && i!==24));
    need(supports.length===34 && leftFoot.length===17 && leftFoot.includes(23) &&
      leftFoot.includes(24) && distal.includes(25) && distal.length===15 &&
      supports.filter(i=>context.includes(i)).length===31 &&
      distal.filter(i=>context.includes(i)).length===14,'foot-roles');
    if (data.kind==='seek2') need(distal.every((slot,j)=>slot===25+j),'distal-order');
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
      const b=driver.seek(t); // six unchanged, then 21 -> 23 -> 24 -> 25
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
    return Object.freeze({data,drive,scene,left,right,supports,distal,seek,verify,highlight,dispose,
      get pose(){return pose;}, get highlighted(){return highlighted;}});
  } catch (e) {
    dispose();
    throw e;
  }
}
