// Offline source-first CLI. No archive inspection, including stat(), before the seal.
import {pathToFileURL} from 'node:url';
import {resolve} from 'node:path';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {forecast,verify} from './source.mjs';

function parse(args) {
  const [a,drive,b,lower,mode,target]=args;
  const path=x=>typeof x==='string' && x.length>0 && !x.startsWith('--');
  need(a==='--drive' && path(drive) && b==='--lower' && path(lower) &&
    (mode==='--seek2' ? args.length===6 && path(target) :
      args.length===5 && ['--controls','--source-only','--compare-lower','--c05'].includes(mode)),
    'arguments');
  need(new Set([drive,lower,...(target?[target]:[])].map(x=>resolve(x))).size===(target?3:2),
    'distinct-files');
  return {drive,lower,mode,target};
}

export async function run(args) {
  let stage='inputs';
  try {
    const {drive,lower,mode,target}=parse(args);
    const source=await forecast(drive,lower);
    verify(source);
    const hash=source.reportSha256;
    console.error(JSON.stringify({stage:'forecast-frozen',reportSha256:hash,
      keysSha256:source.report.keysSha256,samplesSha256:source.report.samplesSha256}));
    stage=mode.slice(2);
    let result;
    if (mode==='--controls') {
      result=(await import('./controls.mjs')).controls(source,lower);
    } else if (mode==='--compare-lower') {
      result=await (await import('./compare.mjs')).compareLower(source,lower);
    } else if (mode==='--c05' || mode==='--seek2') {
      result=await (await import('./compare.mjs')).archive(source,stage,target);
    } else {
      need(mode==='--source-only','mode');
    }
    verify(source);
    console.log(JSON.stringify({report:source.report,hash,result}));
  } catch (e) {
    const reason=/^[a-z0-9-]{1,60}$/.test(e?.message??'')?e.message:'input-or-runtime';
    console.error(JSON.stringify({blocked:true,stage,reason,verdict:null}));
    process.exitCode=1;
  }
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href===import.meta.url) {
  await run(process.argv.slice(2));
}
