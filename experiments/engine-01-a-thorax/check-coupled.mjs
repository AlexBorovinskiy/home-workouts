// Isolated Node entry, separate from the player and the par A commands.
import {lstatSync,readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {digest} from '../engine-01-a-offline-player/archive.mjs';
import {need} from './thorax.mjs';
import {COUPLED_BYTES, createCoupledForecast} from './coupled.mjs';

const dependencies = {
  './thorax.mjs':'ba12bdf74620d70e1f2aaf8c038a651ab47e2bf4286263621be5e64831ceaf17',
  '../engine-01-a-offline-player/archive.mjs':'64a908b5290715dbe87f3d6559a663e13ca5dd916b83e333b576790192abb8f0',
  '../engine-01-a-offline-player/importer.mjs':'3c52c974d92d147df28d64621563199cda345bdc5764d309b9ca1e705f11d9af',
  '../../motion-core/kinematics.mjs':'a5f3b7394efb4d3a91ca58b4060ab7b768ec623483bf53b103f3715d6759442b',
  '../../opensim-lab/vendor/three-anatomy.mjs':'100a695a1f790c119eb782ba37f86ff3fa5aefedda4dfec4b601973b14ba5f66'
};

function read(path,size,label) {
  const st = lstatSync(path,{throwIfNoEntry:false});
  need(st?.isFile(),label+'-file');
  need(st.size===size,label+'-size');
  const raw = readFileSync(path);
  need(raw.byteLength===size,label+'-size');
  return raw;
}

async function main([mode,...args]) {
  const path = p => p && !p.startsWith('--');
  need(mode==='--source-only' || mode==='--seek2','mode');
  const target = mode==='--seek2' ? args.shift() : null;
  need((mode==='--source-only' || path(target)) && args.length===4 && args[0]==='--projection' &&
    path(args[1]) && args[2]==='--coupled' && path(args[3]),'arguments');
  const names = target ? [args[1],args[3],target] : [args[1],args[3]];
  need(new Set(names.map(p=>resolve(p))).size===names.length,'same-path');
  for (const [name,hash] of Object.entries(dependencies)) {
    need(await digest(readFileSync(new URL(name,import.meta.url)))===hash,'dependency');
  }
  const coupled = read(args[3],COUPLED_BYTES,'coupled');
  const projection = read(args[1],234176,'projection');
  const {receipt,compareSeek2} = await createCoupledForecast(projection,coupled);
  if (!target) return {...receipt,seek2BKeys:0,reference:null};
  console.error(JSON.stringify({stage:'forecast-frozen',...receipt}));
  const reference = await compareSeek2(read(target,56131164,'seek2'));
  return {...receipt,seek2BKeys:reference.results.keys.times,reference};
}

try {
  console.log(JSON.stringify(await main(process.argv.slice(2))));
} catch (e) {
  const reason = /^[a-z0-9-]{1,48}$/.test(e.message) ? e.message : 'invalid-input';
  console.error(JSON.stringify({blocked:true,reason,seek2BKeys:0,registeredFK:0}));
  process.exitCode = 1;
}
