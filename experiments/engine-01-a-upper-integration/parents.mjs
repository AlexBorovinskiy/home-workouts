// Resolve only the three dependency edges of the isolated Node integration.
// No edits to the original factories. No cached motion shared between runs.
import {AsyncLocalStorage} from 'node:async_hooks';
import {registerHooks} from 'node:module';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {createThoraxSource as original,SLOTS,need} from '../engine-01-a-thorax/thorax.mjs';
export {need};
export {UPPER_SHA} from '../engine-01-a-shoulder-source/shoulder.mjs';

const path={
  thorax:'../engine-01-a-thorax/thorax.mjs',
  neck:'../engine-01-a-cervical-source/cervical.mjs',
  shoulder:'../engine-01-a-shoulder-source/shoulder.mjs',
  hand:'../engine-01-a-forearm-hand-source/forearm.mjs'
};
const pins=new Map([
  [path.thorax,'ba12bdf74620d70e1f2aaf8c038a651ab47e2bf4286263621be5e64831ceaf17'],
  [path.neck,'e396bafda9a9648d9d52ab854e97e4659beaeecb7182d01a8defd01fc096184f'],
  [path.shoulder,'1e277baed4a4e4a38134487b904c26056993e42d14c2a590308869960bb9f952'],
  [path.hand,'48f8da47718f41572159c13235b3fd4f11f0642dad75446dfe5d8da0d678bd09'],
  ['../engine-01-a-offline-player/archive.mjs','64a908b5290715dbe87f3d6559a663e13ca5dd916b83e333b576790192abb8f0'],
  ['../engine-01-a-offline-player/importer.mjs','3c52c974d92d147df28d64621563199cda345bdc5764d309b9ca1e705f11d9af'],
  ['../../motion-core/kinematics.mjs','a5f3b7394efb4d3a91ca58b4060ab7b768ec623483bf53b103f3715d6759442b'],
  ['../../opensim-lab/vendor/three-anatomy.mjs','100a695a1f790c119eb782ba37f86ff3fa5aefedda4dfec4b601973b14ba5f66']
]);
const sha=b=>createHash('sha256').update(b).digest('hex');
const scope=new AsyncLocalStorage();

// These names match the existing imports inside the child modules. Exact bytes
// must match the already authenticated parent inputs. One request per edge.
export async function createThoraxSource(a) {
  const state=scope.getStore();
  need(arguments.length===1 && state && sha(a)===state.tHash &&
    ['neck','shoulder'].includes(state.edge) && !state.claimed.has(state.edge),'thorax-dependency');
  state.claimed.add(state.edge);
  return state.thorax;
}
export async function createShoulderSource(a,b) {
  const state=scope.getStore();
  need(arguments.length===2 && state?.edge==='hand' && sha(a)===state.tHash && sha(b)===state.sHash &&
    !state.claimed.has('hand'),'shoulder-dependency');
  state.claimed.add('hand');
  return state.shoulder;
}

// The bridge is scoped by exact parent URL and active only during linking.
// Unqualified imports elsewhere, including the old CLIs, keep original behavior.
async function link() {
  for (const [file,pin] of pins) {
    need(sha(readFileSync(new URL(file,import.meta.url)))===pin,'dependency');
  }
  const urls=['neck','shoulder','hand'].map(k=>new URL(path[k]+'?upper115',import.meta.url).href);
  const hook=registerHooks({resolve(spec,ctx,next) {
    const i=urls.indexOf(ctx.parentURL);
    if (i>=0 && spec===(i===2?path.shoulder:path.thorax)) {
      return {url:import.meta.url,shortCircuit:true};
    }
    return next(spec,ctx);
  }});
  try { return await Promise.all(urls.map(url=>import(url))); }
  finally { hook.deregister(); }
}

// Cache the upstream factory graph, not any target. Child consumers receive
// the very same frame objects placed in the final 115-column key bank.
function parent(source) {
  const keys=Object.freeze(source.clock.map(({t})=>source.sample(t)));
  let next=0;
  const sample=t=>{
    const frame=keys[next++];
    need(frame?.time===t && frame.index===next-1 && frame.mode==='key','parent-time');
    return frame;
  };
  return {keys,used:()=>next,forChild:Object.freeze({...source,sample})};
}

let loaded;
export async function buildSources(a,n,s,f) {
  const [neck,shoulder,hand]=await (loaded??=link());
  const t=parent(await original(a));
  const state={tHash:sha(a),sHash:sha(s),edge:'neck',claimed:new Set(),thorax:t.forChild};
  return scope.run(state,async()=>{
    const cervical=await neck.createCervicalSource(a,n);
    need(t.used()===571,'t1-consumer');
    state.edge='shoulder';
    const h=parent(await shoulder.createShoulderSource(a,s));
    state.shoulder=h.forChild;
    state.edge='hand';
    const distal=await hand.createForearmSource(a,s,f);
    state.edge=null;
    need(state.claimed.size===3 && t.used()===571 && h.used()===571,'shared-parents');
    return [
      {tag:'thorax',slots:SLOTS,source:t.forChild,keys:t.keys},
      {tag:'neck',slots:neck.SLOTS,source:cervical},
      {tag:'shoulder',slots:shoulder.SLOTS,source:h.forChild,keys:h.keys},
      {tag:'hand',slots:hand.SLOTS,source:distal}
    ];
  });
}
