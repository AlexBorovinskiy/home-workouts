// Offline only. Do not stat either optional file before issuing the receipt.
import {lstatSync,readFileSync,writeSync} from 'node:fs';
import {resolve} from 'node:path';
import {need} from '../engine-01-a-thorax/thorax.mjs';
import {sizes,prepare} from './profile.mjs';
import {openRecording} from './view.mjs';
import {audit} from './audit.mjs';

const emit=data=>writeSync(1,JSON.stringify(data)+'\n');
function read(path,size) {
  const meta=lstatSync(path,{throwIfNoEntry:false});
  need(meta?.isFile() && meta.size===size,'file');
  const raw=readFileSync(path);
  need(raw.byteLength===size,'file');
  return raw;
}
function parse(args) {
  need(['--projection','--neck','--upper','--forearm'].every((key,j)=>args[2*j]===key) &&
    (args.length===9 && args[8]==='--source-only' ||
     args[8]==='--par-replay' && (args.length===10 || args.length===12 && args[10]==='--c05')),
    'arguments');
  const paths=args.filter((_,i)=>i%2).map(p=>{
    need(p && !p.startsWith('--'),'path');
    return resolve(p);
  });
  need(paths.length===new Set(paths).size,'duplicate-path');
  return paths;
}
async function run(args) {
  const paths=parse(args);
  const profile=await prepare(...sizes.map((n,i)=>read(paths[i],n)));
  emit(profile.receipt);
  let comparison=null;
  if (paths.length>4) {
    const pair=await openRecording(profile,()=>read(paths[4],22173151),
      paths[5] ? ()=>read(paths[5],50581610) : undefined);
    try { comparison=await audit(pair); }
    finally { pair.dispose(); }
  }
  emit({stage:'complete',forecastSha256:profile.receipt.forecastSha256,comparison,seek2BKeys:0});
}
try { await run(process.argv.slice(2)); }
catch(e) {
  const reason=/^[a-z0-9-]{1,64}$/.test(e.message)?e.message:'input-or-runtime';
  console.error(JSON.stringify({blocked:true,reason,verdict:null,seek2BKeys:0}));
  process.exitCode=1;
}
