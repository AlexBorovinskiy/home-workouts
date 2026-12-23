// Isolated analogue of the 45-player's motion(drive,right) entry.
// Only completed source keys cross this boundary. There is no recording argument.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {worldPlayback,worldSampler} from '../engine-01-a-offline-player/importer.mjs';
import {need} from '../engine-01-a-thorax/thorax.mjs';
import {slots,checkProfile} from './profile.mjs';

const freeze=Object.freeze, claimed=new WeakSet();

// Count and gate writes even when the numerical value being copied is identical.
// Guard only the working matrices of the 115 consumers, never imported geometry.
function writer(mesh,entry) {
  const local=mesh.matrix, world=mesh.matrixWorld;
  let active=false, count=0, generation=0;
  const guard=m=>new Proxy(m.elements,{
    set(array,k,v) {
      need(active,'foreign-write');
      count++;
      return Reflect.set(array,k,v);
    },
    defineProperty(){throw Error('foreign-write');},
    deleteProperty(){throw Error('foreign-write');}
  });
  const a=local.elements=guard(local), b=world.elements=guard(world);
  mesh.matrixWorldAutoUpdate=false;
  function verify(gen) {
    need(mesh.name===entry.id && !mesh.matrixAutoUpdate && !mesh.matrixWorldAutoUpdate &&
      mesh.matrix===local && mesh.matrixWorld===world && local.elements===a && world.elements===b &&
      local.equals(world) && generation===gen && count===32*gen,'writer-state');
  }
  return freeze({verify,write(value,gen) {
    verify(gen-1);
    active=true;
    try { local.copy(value); world.copy(value); }
    finally { active=false; }
    generation=gen;
    verify(gen);
  }});
}

export function motion(profile,right) {
  checkProfile(profile);
  const identity=new T.Matrix4();
  need(arguments.length===2 && right.length===160 && new Set(right.map(m=>m.name)).size===160 &&
    new Set(right.flatMap(m=>[m.matrix,m.matrixWorld])).size===320 &&
    new Set(right.flatMap(m=>[m.matrix.elements,m.matrixWorld.elements])).size===320 &&
    profile.entries.every(({slot,id})=>right[slot].name===id && !right[slot].matrixAutoUpdate &&
      !claimed.has(right[slot]) && right[slot].matrix.equals(identity) &&
      right[slot].matrixWorld.equals(identity)),'view-binding');
  const {frames}=profile;
  for (const k of slots) claimed.add(right[k]);
  const bound=slots.map(k=>right[k]);
  const writes=profile.entries.map((entry,j)=>writer(bound[j],entry));
  const timeline=worldPlayback(T,[],frames), sample=worldSampler(T), temp=new T.Matrix4();
  let last, generation=0;
  const at=(i,u,j)=>sample(temp,frames[i].matrices[j],frames[i+1]?.matrices[j],u);
  function verify(hit) {
    need(hit && hit===last,'stale-event');
    for (const [j,k] of slots.entries()) {
      need(right[k]===bound[j],'consumer-changed');
      writes[j].verify(generation);
      need(right[k].matrixWorld.equals(at(hit.index,hit.u,j)),'extra-transform');
    }
    return true;
  }
  function seek(t) {
    need(arguments.length===1 && Number.isFinite(t) && t>=0 && t<=timeline.end,'time');
    last=null;
    need(bound.every((mesh,j)=>mesh===right[slots[j]]),'consumer-changed');
    const hit=timeline.seek(t);
    need(hit.time===t && hit.held===(t>=2 && t<=2.5),'timeline');
    generation++;
    for (const [j,w] of writes.entries()) w.write(at(hit.index,hit.u,j),generation);
    last=freeze(hit);
    return hit;
  }
  return freeze({seek,verify,end:timeline.end,bottom:timeline.bottom});
}
