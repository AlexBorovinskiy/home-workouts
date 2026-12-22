// The only entry point that can issue a source forecast. No target path.
import {sample} from '../engine-01-a-left-chain/timeline.mjs';
import {doubles,sha} from '../engine-01-a-left-hip/input.mjs';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {trackHash} from '../engine-01-a-left-knee/left.mjs';
import {inputs,pins} from './inputs.mjs';
import {links,solve} from './chain.mjs';

const sealed=new WeakSet();
export function verify(source) {
  need(sealed.has(source),'forecast-required');
}
function bind({clock,parents,factors}) {
  const receipts=new WeakMap();
  function advance(i,t,slot,world21,locals) {
    need(arguments.length===5 && Number.isInteger(i) && i>=0 && i<571,'key');
    need(t===clock[i].t,'key-time');
    need(slot===21 && world21===parents[i],'computed-21');
    need(locals===factors[i],'source-locals');
    const row=solve(world21,locals);
    for (const [j,link] of links.entries()) {
      receipts.set(row[j],{i,link,parent:j?row[j-1]:world21});
    }
    return row;
  }
  function consume(i,slot,parentSlot,parent,child) {
    const receipt=receipts.get(child);
    need(receipt && receipt.i===i && receipt.link.left===slot && receipt.link.parent===parentSlot &&
      receipt.parent===parent,'computed-link');
    return child;
  }
  return {advance,consume};
}

export async function forecast(profile,folder) {
  need(arguments.length===2,'source-arguments');
  const input=await inputs(profile,folder);
  const {clock,parents,factors}=input;
  const {advance,consume}=bind(input);
  const keys=Object.freeze(clock.map((k,i)=>{
    const row=advance(i,k.t,21,parents[i],factors[i]);
    return Object.freeze(links.map((r,j)=>consume(i,r.left,r.parent,j?row[j-1]:parents[i],row[j])));
  }));
  const samples=await sample(clock,keys);
  const tracks=Object.freeze(links.map((r,j)=>{
    const col=factors.map(row=>row[j]);
    const states=new Set(col.map(v=>trackHash([v]))).size;
    need(states>1,'constant-local');
    return Object.freeze({...r,states,localSha256:trackHash(col),keySha256:trackHash(keys.map(row=>row[j]))});
  }));
  const report=Object.freeze({scope:'source-conditioned-left-hindfoot',status:'unregistered',
    pins,external:'computed 21 from six.profile (right orientation and knee), right lower bone placements',
    factors:'S * (inverse(W_parent_R) * W_child_R) * S',tracks,units:'m',layout:'column-major',
    keys:571,keyMatrices:keys.length*links.length,keySha256:trackHash(keys.flat()),
    worldMidpoints:570,worldProbes:8,sampleSha256:trackHash(samples.slice(571).flatMap(s=>s.world)),
    querySha256:doubles(samples.map(s=>s.pose.time)),heldSamples:samples.filter(s=>s.pose.held).length,
    seekOrders:3,seekQueries:3*samples.length,intermediateFK:0,registeredFK:0,contactPhysics:false,verdict:null});
  // Pinned in the initial source-only run, before any left comparison. Do
  // not open a target if a changed solver/clock yields a different result.
  const reportSha256=sha(JSON.stringify(report));
  need(reportSha256==='30c17f00298ce6b0aa4036e50cd11bd2e9dc28c36a1d434fd2513a16728cd80a',
    'forecast-identity');
  const source=Object.freeze({...input,keys,samples,advance,consume,report,reportSha256});
  sealed.add(source);
  return source;
}
