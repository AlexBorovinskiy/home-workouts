import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {worldPlayback,worldSampler} from '../engine-01-a-offline-player/importer.mjs';
import {digest} from '../engine-01-a-offline-player/archive.mjs';
import {need,freeze,all} from './contract.mjs';
import {checkBank} from './bank.mjs';

const claimed=new WeakSet();

// The same one-writer rule for all 160 right objects, including formerly
// recorded context slots. The renderer may read, but cannot recompose them.
function writer(o) {
  const local=o.matrix, world=o.matrixWorld, name=o.name;
  let active=false, count=0;
  function guard(m) {
    return m.elements=new Proxy(m.elements,{
      set(arr,k,value) {
        need(active,'second-writer');
        count++;
        return Reflect.set(arr,k,value);
      },
      defineProperty(){throw Error('second-writer');},
      deleteProperty(){throw Error('second-writer');}
    });
  }
  const a=guard(local), b=guard(world);
  o.matrixWorldAutoUpdate=false;
  function verify(generation) {
    need(o.name===name && !o.matrixAutoUpdate && !o.matrixWorldAutoUpdate &&
      o.matrix===local && o.matrixWorld===world && local.elements===a && world.elements===b &&
      count===32*generation && local.equals(world),'writer-state');
  }
  return {verify,write(m,generation) {
    verify(generation-1);
    active=true;
    try { local.copy(m); world.copy(m); }
    finally { active=false; }
    verify(generation);
  }};
}

// The only pose input is a fully validated, unregistered 160-column bank.
export async function motion(bank,objects) {
  checkBank(bank);
  need(arguments.length===2 && objects.length===160,'motion-input');
  const zero=new T.Matrix4(), bound=objects.slice(), names=bound.map(o=>o.name);
  const ids=await Promise.all(names.map(digest));
  need(new Set(bound.flatMap(o=>[o.matrix,o.matrixWorld])).size===320 &&
    new Set(bound.flatMap(o=>[o.matrix.elements,o.matrixWorld.elements])).size===320 &&
    bound.every((o,k)=>o===objects[k] && o.name===names[k] && ids[k]===bank.roles[k][5] &&
      !claimed.has(o) && !o.matrixAutoUpdate && o.matrix.equals(zero) && o.matrixWorld.equals(zero)),
    'consumer-binding');
  for (const o of bound) claimed.add(o);
  const writes=bound.map(writer), {frames}=bank;
  const timer=worldPlayback(T,[],frames), sample=worldSampler(T), tmp=new T.Matrix4();
  const current=()=>need(bound.every((o,k)=>o===objects[k]),'consumer-changed');
  const at=({index:i,u},k)=>sample(tmp,frames[i].matrices[k],frames[i+1]?.matrices[k],u);
  let last, generation=0;
  function verify(hit) {
    need(hit && last===hit,'stale-event');
    current();
    for (const k of all) {
      writes[k].verify(generation);
      need(bound[k].matrixWorld.equals(at(hit,k)),'world-changed');
    }
    return true;
  }
  function seek(t) {
    need(arguments.length===1 && Number.isFinite(t) && t>=0 && t<=timer.end,'time');
    current();
    last=null;
    const hit=timer.seek(t);
    need(t===hit.time && hit.held===(t>=2 && t<=2.5),'hold-time');
    generation++;
    for (const k of all) writes[k].write(at(hit,k),generation);
    last=freeze(hit);
    return last;
  }
  return freeze({seek,verify,end:timer.end,bottom:timer.bottom});
}
