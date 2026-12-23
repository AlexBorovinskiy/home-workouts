// Two flat Three.js scenes. The left view always plays the original par A.
// On the right, exactly 45 lower/context roles follow the left view.
import {inflateRawSync} from 'node:zlib';
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {freezeMotion,openArchive} from '../engine-01-a-offline-player/archive.mjs';
import {importReplay,snapshotScene,worldPlayback,worldSampler} from '../engine-01-a-offline-player/importer.mjs';
import {need} from '../engine-01-a-thorax/thorax.mjs';
import {indices,context,checkProfile,checkClock,sha,parPin} from './profile.mjs';
import {motion} from './feed.mjs';

const freeze=Object.freeze;
const same=(a,b)=>['time','index','u','depth','held'].every(k=>a[k]===b[k]);

async function recording(profile,bytes) {
  need(bytes instanceof Uint8Array && bytes.length===22173151 && sha(bytes)===parPin,'par-identity');
  const raw=new TextDecoder('utf-8',{fatal:true}).decode(bytes), prefix='window.CT_REPLAY = ';
  need(raw.startsWith(prefix) && raw.endsWith(';\n'),'par-envelope');
  const data=JSON.parse(raw.slice(prefix.length,-2)), p=data.inputProvenance;
  need(data.schema==='claude-v5d-ct-replay-v1' && data.modelRevision===5 &&
    data.sourceCommit==='11dbf0775f897bb01ce171909bed1a906b8f1b26' && p.lp_rows==='candidate' &&
    p.schedule==='arms_forward_ramp' && p.ramp.blob==='183cf8ec791235d2ee717efc020c150ad0237bbd' &&
    data.meshes.length===160 && data.frames.every(f=>f.matrices.length===160),'par-metadata');
  const table=data.meshes.map(({geometry,group,id,mirrorZ})=>freeze({geometry,group,id,mirrorZ}));
  need(sha(JSON.stringify(table))===profile.receipt.table && profile.entries.every(e=>{
    const m=table[e.slot];
    return m.id===e.id && (!e.record || Object.keys(m).every(k=>m[k]===e.record.mesh[k]));
  }),'par-roles');
  await checkClock(data.frames);
  return freezeMotion({kind:'par-a',meshes:freeze(table),frames:data.frames,floorY:data.floorY});
}

function bareScene(input) {
  const scene=new T.Scene();
  for (const row of input.meshes) {
    const o=new T.Object3D();
    o.matrixAutoUpdate=false;
    o.name=row.id;
    scene.add(o);
  }
  return {scene,objects:freeze(scene.children.slice()),dispose(){scene.clear();}};
}

// The stock importer accepts C05 and seek2 only. Reuse the original C05 mesh
// bank with an exact identity check. Its own motion never drives this pair.
async function geometryScene(input,profile,read) {
  const c05=await openArchive(await read(),'c05',inflateRawSync);
  need(input.meshes.every((m,i)=>Object.keys(m).every(k=>m[k]===c05.meshes[i][k])),'c05-roles');
  const data=await importReplay(T,c05);
  try {
    for (const {slot,record} of profile.entries) {
      if (!record) continue; // Thorax roles are covered by the full QA160 digest.
      const witness=data.initial.records[slot], b=record.buffer;
      need(witness.positionHash===(b.localXYZ??b.positionsSha256) &&
        witness.vertices===(b.count??b.positionCount) &&
        witness.indexHash===(b.indices?.local??null),'local-buffer');
    }
    return data;
  } catch(e) { data.dispose(); throw e; }
}

export async function openRecording(profile,read,geometry) {
  checkProfile(profile);
  need((arguments.length===2 || arguments.length===3) && typeof read==='function' &&
    (geometry===undefined || typeof geometry==='function'),'local-input');
  const input=await recording(profile,await read());
  const full=typeof geometry==='function';
  const data=full?await geometryScene(input,profile,geometry):bareScene(input);
  const left=data.objects, scene=new T.Scene();
  function dispose() { scene.clear(); data.dispose(); }
  try {
    const right=freeze(left.map(src=>{
      const obj=full?new T.Mesh(src.geometry,src.material):new T.Object3D();
      obj.matrixAutoUpdate=false;
      obj.name=src.name;
      scene.add(obj);
      return obj;
    }));
    const original=worldPlayback(T,left,input.frames);
    const driver=motion(profile,right);
    need(driver.end===4.5 && original.end===driver.end &&
      driver.bottom===285 && original.bottom===285,'time-base');
    const all=[...left,...right];
    need(new Set(all).size===320 && new Set(all.flatMap(m=>[m.matrix,m.matrixWorld])).size===640,
      'aliased-view');
    const bindings=left.map((l,i)=>{
      const r=right[i], geometry=l.geometry;
      const position=geometry?.getAttribute('position'), index=geometry?.getIndex();
      return {geometry,position,array:position?.array,pv:position?.version,index,
        indices:index?.array,iv:index?.version,material:l.material,
        a:l.matrix,b:r.matrix,aw:l.matrixWorld,bw:r.matrixWorld};
    });
    async function capture() {
      if (!full) return null;
      const a=await data.capture(), b=await snapshotScene(scene);
      need(a.sha256===data.initial.sha256 && b.sha256===a.sha256 && a.count===160 && b.count===160,
        'geometry-changed');
      return a.sha256;
    }
    const identity=new T.Matrix4(), tmp=new T.Matrix4(), sample=worldSampler(T);
    let pose;
    function verify(hit) {
      need(hit && hit===pose,'stale-event');
      driver.verify(hit);
      need([scene,data.scene].every(s=>s.children.length===160 && s.matrix.equals(identity) &&
        s.matrixWorld.equals(identity)),'world-frame');
      const {index:j,u}=hit;
      for (const k of indices) {
        const l=left[k], r=right[k], ref=bindings[k], m=input.meshes[k];
        need(l.parent===data.scene && r.parent===scene && data.scene.children[k]===l &&
          scene.children[k]===r && l.name===m.id && r.name===m.id &&
          l.matrix===ref.a && r.matrix===ref.b && l.matrixWorld===ref.aw && r.matrixWorld===ref.bw &&
          !l.matrixAutoUpdate && !r.matrixAutoUpdate &&
          r.matrix.equals(r.matrixWorld) && l.matrix.equals(l.matrixWorld),'scene-binding');
        if (full) {
          const g=ref.geometry, a=ref.position, ix=ref.index;
          need(l.geometry===g && r.geometry===g && l.material===ref.material && r.material===ref.material &&
            g.userData.localReflectionZ===m.mirrorZ && g.getAttribute('position')===a &&
            a.array===ref.array && a.version===ref.pv && g.getIndex()===ix &&
            ix?.array===ref.indices && ix?.version===ref.iv,'view-geometry');
        }
        sample(tmp,input.frames[j].matrices[k],input.frames[j+1]?.matrices[k],u);
        need(l.matrixWorld.equals(tmp),'recording-change');
      }
      for (const k of context) need(left[k].matrixWorld.equals(right[k].matrixWorld),'context-change');
      return true;
    }
    function seek(t) {
      need(arguments.length===1,'one-time');
      pose=null;
      const hit=driver.seek(t); // No target object is passed to the 115 writers.
      const recorded=original.seek(t);
      need(same(recorded,hit),'time-desync');
      for (const k of context) {
        right[k].matrix.copy(left[k].matrix);
        right[k].matrixWorldNeedsUpdate=true;
      }
      data.scene.updateMatrixWorld(true);
      scene.updateMatrixWorld(true);
      pose=hit;
      verify(hit);
      return hit;
    }
    await capture();
    seek(0);
    return freeze({profile,left,right,leftScene:data.scene,scene,full,seek,verify,capture,dispose,
      get pose(){return pose;}});
  } catch(e) { dispose(); throw e; }
}

// Clock-injected continuous transport. Same elapsed-time rule as the 45-view
// player, without requestAnimationFrame, a last-key quantizer or a second timer.
export function transport(pair) {
  let playing=false, offset, origin;
  function pause(){playing=false;}
  function jump(t){pause();return pair.seek(t);}
  function play(ms) {
    need(Number.isFinite(ms),'timestamp');
    if (pair.pose.time===4.5) pair.seek(0);
    offset=pair.pose.time;
    origin=ms;
    playing=true;
  }
  function tick(ms) {
    if (!playing) return pair.pose;
    need(Number.isFinite(ms) && ms>=origin,'timestamp');
    const t=Math.min(4.5,offset+(ms-origin)/1000);
    const pose=pair.seek(t);
    if (t===4.5) pause();
    return pose;
  }
  return freeze({play,pause,jump,tick,get playing(){return playing;}});
}
