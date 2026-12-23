import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {digest,openArchive,freezeMotion} from '../engine-01-a-offline-player/archive.mjs';
import {importReplay,snapshotScene,worldPlayback,worldSampler,QA160} from '../engine-01-a-offline-player/importer.mjs';
import {need,freeze,pins,descriptors,clockCheck,all} from './contract.mjs';
import {checkBank} from './bank.mjs';
import {motion} from './feed.mjs';

async function recording(raw) {
  need(raw instanceof Uint8Array && raw.byteLength===22173151,'par-size');
  const bytes=new Uint8Array(raw);
  need(await digest(bytes)===pins.par,'par-identity');
  const text=new TextDecoder('utf-8',{fatal:true}).decode(bytes), prefix='window.CT_REPLAY = ';
  need(text.startsWith(prefix) && text.endsWith(';\n'),'par-envelope');
  const d=JSON.parse(text.slice(prefix.length,-2)), p=d.inputProvenance;
  need(d.schema==='claude-v5d-ct-replay-v1' && d.modelRevision===5 &&
    d.sourceCommit==='11dbf0775f897bb01ce171909bed1a906b8f1b26' && p.lp_rows==='candidate' &&
    p.schedule==='arms_forward_ramp' && p.ramp.blob==='183cf8ec791235d2ee717efc020c150ad0237bbd' &&
    d.frames.every(f=>f.matrices.length===160) && Number.isFinite(d.floorY),'par-metadata');
  await clockCheck(d.frames);
  return freezeMotion({frames:d.frames,meshes:await descriptors(d.meshes),floorY:d.floorY});
}

function bare(meshes) {
  const scene=new T.Scene();
  for (const {id} of meshes) {
    const o=new T.Object3D();
    o.name=id;
    o.matrixAutoUpdate=false;
    scene.add(o);
  }
  return {scene,objects:freeze(scene.children.slice()),dispose(){scene.clear();}};
}

async function originalMeshes(read,inflate) {
  // The unchanged C05 importer authenticates all 160 geometries. Discard its
  // initial placement before publishing a scene. Only par A drives the left.
  const input=await openArchive(new Uint8Array(await read()),'c05',inflate);
  await descriptors(input.meshes);
  return importReplay(T,input);
}

const same=(a,b)=>['time','index','depth','held','u'].every(k=>Object.is(a[k],b[k]));
export async function openPair(bank,read,geometry,inflate) {
  checkBank(bank);
  need(typeof read==='function' && (geometry===undefined || typeof geometry==='function') &&
    (inflate===undefined || typeof inflate==='function') && arguments.length<=4,'local-readers');
  const input=await recording(await read());
  const full=geometry!==undefined;
  const data=full?await originalMeshes(geometry,inflate):bare(input.meshes);
  const left=data.objects, scene=new T.Scene();
  function dispose(){scene.clear();data.dispose();}
  try {
    const right=freeze(left.map((src,k)=>{
      // Share geometry and base materials only. Never clone the source pose.
      const o=full?new T.Mesh(src.geometry,src.material):new T.Object3D();
      o.name=input.meshes[k].id;
      o.matrixAutoUpdate=false;
      scene.add(o);
      return o;
    }));
    const original=worldPlayback(T,left,input.frames);
    const driver=await motion(bank,right);
    need(driver.end===4.5 && original.end===driver.end && driver.bottom===285 &&
      original.bottom===driver.bottom && left.length===160,'player-clock');
    const objects=[...left,...right];
    need(new Set(objects).size===320 &&
      new Set(objects.flatMap(o=>[o.matrix,o.matrixWorld])).size===640 &&
      new Set(objects.flatMap(o=>[o.matrix.elements,o.matrixWorld.elements])).size===640,'alias');
    const refs=left.map((src,k)=>{
      const g=src.geometry, p=g?.getAttribute('position'), ix=g?.getIndex();
      return {g,p,ix,pa:p?.array,pv:p?.version,ia:ix?.array,iv:ix?.version,
        lm:src.matrix,lw:src.matrixWorld,rm:right[k].matrix,rw:right[k].matrixWorld};
    });
    const blank=new T.Matrix4(), expected=new T.Matrix4(), sample=worldSampler(T);
    let pose;
    function verify(hit) {
      need(hit && pose===hit,'stale-event');
      driver.verify(hit);
      need([data.scene,scene].every(s=>s.children.length===160 && s.matrix.equals(blank) &&
        s.matrixWorld.equals(blank)),'world-frame');
      const {index:i,u}=hit;
      for (const k of all) {
        const l=left[k], r=right[k], ref=refs[k], m=input.meshes[k];
        need(l===data.scene.children[k] && r===scene.children[k] &&
          l.parent===data.scene && r.parent===scene && l.name===m.id && r.name===m.id &&
          ref.lm===l.matrix && ref.lw===l.matrixWorld && ref.rm===r.matrix && ref.rw===r.matrixWorld &&
          !l.matrixAutoUpdate && !r.matrixAutoUpdate && l.matrix.equals(l.matrixWorld) &&
          r.matrix.equals(r.matrixWorld),'object-order');
        if (full) {
          const {g,p,ix}=ref;
          need(g===l.geometry && g===r.geometry && g.userData.localReflectionZ===m.mirrorZ &&
            p===g.getAttribute('position') && ix===g.getIndex() && p.array===ref.pa &&
            p.version===ref.pv && ix?.array===ref.ia && ix?.version===ref.iv,'geometry-binding');
        }
        sample(expected,input.frames[i].matrices[k],input.frames[i+1]?.matrices[k],u);
        need(expected.equals(l.matrixWorld),'reference-moved');
      }
      return true;
    }
    function seek(t) {
      need(arguments.length===1,'one-time');
      pose=null;
      const hit=driver.seek(t);
      scene.updateMatrixWorld(true);
      driver.verify(hit);
      need(same(hit,original.seek(t)),'desync');
      data.scene.updateMatrixWorld(true);
      pose=hit;
      verify(hit);
      return hit;
    }
    async function capture() {
      if (!full) return null;
      const a=await data.capture(), b=await snapshotScene(scene);
      need(a.sha256===QA160 && a.count===160 && b.count===160 && b.sha256===QA160,'live-meshes');
      return QA160;
    }
    seek(0);
    await capture();
    return freeze({left,right,leftScene:data.scene,scene,bank,full,seek,verify,capture,dispose,
      floorY:input.floorY,get pose(){return pose;}});
  } catch (e) {dispose();throw e;}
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
