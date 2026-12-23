// The 45-player's query schedule and traversal orders, verbatim.
// d9d4400e5010f451b711d164cacebba3d39c68ce, chain-view.mjs and leg-audit.mjs.
import {need} from '../engine-01-a-thorax/thorax.mjs';

export function queries(clock) {
  const times = clock.map(f=>f.t);
  const mids = clock.slice(1).map((k,i)=>(clock[i].t+k.t)/2);
  return [...times,...mids,1.999999,2.000001,2.25,2.499999,2.5,2.500001,2.55,(2.5+clock[286].t)/2];
}

export function orders(times) {
  const forward=times.map((_,i)=>i).sort((a,b)=>times[a]-times[b]);
  const shuffle=forward.map((_,i)=>(173*i+31)%1149);
  need(times.length===1149 && new Set(times).size===1149 && new Set(shuffle).size===1149,'schedule');
  return [forward,forward.slice().reverse(),shuffle];
}
