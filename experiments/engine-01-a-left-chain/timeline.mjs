// Sample already composed world columns with the actual player clock and TRS operation.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {worldPlayback} from '../engine-01-a-offline-player/importer.mjs';
import {clockDigest} from '../engine-01-a-offline-player/archive.mjs';
import {CLOCK} from '../engine-01-a-left-hip/input.mjs';
import {need} from '../engine-01-a-left-hip/basis.mjs';

export const slots = Object.freeze([107,127,128,40,21]);
export const groups = Object.freeze({keys:Object.freeze([0,571]),midpoints:Object.freeze([571,1141]),
  probes:Object.freeze([1141,1149])});
const equal = (a,b)=>a.every((v,i)=>Object.is(v,b[i]));
export const samePose = (a,b)=>['time','index','u','held','depth'].every(k=>a[k]===b[k]);

function schedule(clock) {
  const times = clock.map(k=>k.t);
  const mids = clock.slice(1).map((k,i)=>(clock[i].t+k.t)/2);
  const probes = [1.999999,2.000001,2.25,2.499999,2.5,2.500001,2.55,(2.5+clock[286].t)/2];
  const all = [...times,...mids,...probes];
  need(all.length===1149 && new Set(all).size===1149,'query-count');
  return all;
}

// Each row is one time and all supplied slots. A single seek updates the complete row.
export async function sample(clock,rows) {
  need(await clockDigest(clock)===CLOCK && clock.length===571 && rows.length===571,'clock');
  const times = schedule(clock);
  const objects = rows[0].map(()=>({matrix:new T.Matrix4()}));
  const player = worldPlayback(T,objects,clock.map((k,i)=>({...k,matrices:rows[i]})));
  need(player.bottom===285 && clock[285].t===2 && clock[285].holdUntil===2.5,'hold-key');
  function seek(t) {
    const hit = player.seek(t), held = t>=2 && t<=2.5;
    const {index:i,u} = hit;
    need(hit.time===t && hit.held===held && t>=clock[i].t && (!clock[i+1] || t<clock[i+1].t),'locate');
    if (held) need(i===285 && u===0,'hold');
    if (i===285 && t>2.5) need(u===(t-2.5)/(clock[286].t-2.5),'release');
    if (t===clock[i].t || held) {
      need(u===0 && objects.every((o,j)=>equal(o.matrix.elements,rows[i][j])),'key-columns');
    }
    const world = Object.freeze(objects.map(o=>Object.freeze(o.matrix.toArray())));
    return Object.freeze({pose:Object.freeze(hit),world});
  }
  const order = times.map((_,i)=>i).sort((a,b)=>times[a]-times[b]);
  const results = Array(times.length);
  for (const i of order) results[i] = seek(times[i]);
  const shuffled = order.map((_,i)=>(i*137+19)%times.length);
  need(new Set(shuffled).size===times.length,'seek-permutation');
  for (const i of [...order.reverse(),...shuffled]) {
    const prior = results[i], current = seek(times[i]);
    need(samePose(prior.pose,current.pose) &&
      prior.world.every((v,j)=>equal(v,current.world[j])),'history-dependent-seek');
  }
  return Object.freeze(results);
}
