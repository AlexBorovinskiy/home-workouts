// The optional target module and any target I/O are strictly after the seal.
import {pathToFileURL} from 'node:url';
import {resolve} from 'node:path';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {forecast,verify,diagnostics} from './chain.mjs';

function parse(args) {
  const [p,profile,l,lower,mode,target]=args;
  const path=x=>typeof x==='string' && x.length>0 && !x.startsWith('--');
  need(p==='--profile' && path(profile) && l==='--lower' && path(lower) &&
    (mode==='--seek2' ? args.length===6 && path(target) :
      args.length===5 && ['--controls','--source-only','--compare-lower','--c05'].includes(mode)),
    'arguments');
  const files=[profile,lower,target].filter(Boolean).map(x=>resolve(x));
  need(new Set(files).size===files.length,'file-alias');
  return {profile,lower,mode,target};
}

export async function run(args) {
  let stage='inputs';
  try {
    const {profile,lower,mode,target}=parse(args);
    const chain=await forecast(profile,lower);
    verify(chain);
    const {report,reportSha256}=chain;
    console.error(JSON.stringify({stage:'forecast-frozen',reportSha256,keys:report.hashes.keys,
      samples:report.hashes.samples}));
    stage=mode.slice(2);
    let result=null;
    if (mode==='--controls') result=await diagnostics(chain);
    if (mode==='--compare-lower') result=await (await import('./compare.mjs')).compareLower(chain,lower);
    if (mode==='--c05' || mode==='--seek2')
      result=await (await import('./compare.mjs')).compareArchive(chain,stage,target);
    verify(chain);
    console.log(JSON.stringify({report,reportSha256,result,
      lowerCompared:mode==='--compare-lower'?571:0,seek2BKeys:mode==='--seek2'?571:0}));
  } catch(e) {
    const reason=/^[a-z0-9-]{1,60}$/.test(e.message)?e.message:'unavailable-or-invalid-input';
    console.error(JSON.stringify({stage,blocked:true,reason,verdict:null}));
    process.exitCode=1;
  }
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href===import.meta.url)
  await run(process.argv.slice(2));
