// There is deliberately no target, player activation, alternate hash or demo switch.
import {isAbsolute,resolve} from 'node:path';
import {seal} from '../engine-01-a-par-body/bank.mjs';
import {need} from '../engine-01-a-par-body/contract.mjs';
import {COUPLED_BYTES} from './decoder.mjs';
import {authenticate,build} from './inlet.mjs';
import {readInput,outputLocation,writeNew} from './local.mjs';

async function run(args) {
  need(args.length===7 && args[0]==='--source-only' && args[1]==='--coupled' &&
    args[3]==='--par-bank' && args[5]==='--save-bank','arguments');
  const paths=[args[2],args[4],args[6]];
  need(paths.every(isAbsolute),'absolute-paths');
  const [input,a,out]=paths.map(p=>resolve(p));
  need(new Set([input,a,out]).size===3,'file-alias');
  const token=await authenticate(readInput(input,COUPLED_BYTES,'coupled'));
  const output=outputLocation(out);
  let result;
  try {
    result=await build(token,readInput(a,seal.size,'par-bank'));
    writeNew(output,result.bytes,result.receipt.bankSha256);
  } finally {output.close();}
  console.log(JSON.stringify({...result.receipt,stage:'source-bank-saved',comparison:null,verdict:null}));
}

try {await run(process.argv.slice(2));}
catch(e) {
  const reason=/^[a-z0-9-]{1,64}$/.test(e.message)?e.message:
    e.code==='EEXIST'?'output-exists':'file-or-runtime';
  console.error(JSON.stringify({blocked:true,reason,targetRead:false,
    predictedKeys:0,seek2BKeys:0,verdict:null}));
  process.exitCode=1;
}
