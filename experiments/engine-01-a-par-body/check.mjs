import {writeSync,writeFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {inflateRawSync} from 'node:zlib';
import {need} from './contract.mjs';
import {build} from './join.mjs';
import {read} from './lower.mjs';
import {openBank,seal} from './bank.mjs';
import {openPair} from './pair.mjs';
import {audit} from './audit.mjs';

function parse(args) {
  const flags=['--projection','--neck','--upper','--forearm','--legs','--lower'];
  const compare=args[12]==='--par-replay', save=args[12]==='--save-bank';
  need(flags.every((f,i)=>args[2*i]===f) && (
    args.length===13 && args[12]==='--source-only' ||
    save && args.length===14 ||
    compare && (args.length===14 || args.length===16 && args[14]==='--c05')
  ),'arguments');
  const paths=args.filter((_,i)=>i%2).map(p=>{
    need(p && !p.startsWith('--'),'path');
    return resolve(p);
  });
  need(new Set(paths).size===paths.length,'file-alias');
  return {paths,compare,save};
}
const emit=line=>writeSync(1,JSON.stringify(line)+'\n');
async function run(args) {
  const {paths,compare,save}=parse(args);
  const raw=await build(paths.slice(0,6)), bank=await openBank(raw);
  emit(bank.receipt);
  let comparison=null;
  if (save) {
    writeFileSync(paths[6],raw,{flag:'wx',mode:0o600});
    read(paths[6],seal.size,seal.sha256);
  }
  if (compare) {
    const pair=await openPair(bank,()=>read(paths[6],22173151),
      paths[7]?()=>read(paths[7],50581610):undefined,inflateRawSync);
    try {comparison=await audit(pair);}
    finally {pair.dispose();}
  }
  emit({stage:'complete',forecastSha256:seal.forecastSha256,bankSaved:save,comparison,
    seek2BKeys:0,registeredFK:0,intermediateFK:0});
}

try {await run(process.argv.slice(2));}
catch(e) {
  const reason=/^[a-z0-9-]{1,64}$/.test(e.message)?e.message:'input-or-runtime';
  console.error(JSON.stringify({blocked:true,reason,verdict:null,seek2BKeys:0}));
  process.exitCode=1;
}
