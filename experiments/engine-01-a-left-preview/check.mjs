// Local CLI for the same controller that runs in the preview. No browser or server.
import {inflateRawSync} from 'node:zlib';
import {resolve} from 'node:path';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {read} from '../engine-01-a-left-hip/input.mjs';
import {projectProfile,size,pins} from './profile.mjs';
import {openDemo,openRecording} from './comparison.mjs';
import {audit} from './audit.mjs';

async function run(args) {
  let pair;
  if (args.length===1 && args[0]==='--demo') {
    pair=await openDemo();
  } else {
    const [flag,path,mode,archive]=args;
    const file=s=>s && !s.startsWith('--');
    need(flag==='--drive' && file(path),'profile-required');
    need(args.length===2 || (args.length===4 && mode==='--seek2' &&
      file(archive) && resolve(archive)!==resolve(path)),'arguments');
    const drive=await projectProfile(read(path,size));
    const preflight={stage:'forecast-frozen',chain:pins.chain,driveSha256:drive.sha,
      keysSha256:drive.keys,samplesSha256:drive.samples,clock:drive.clock,
      calculatedKeys:571*5,worldSamples:578*5,seek2BKeys:0,registeredFK:0};
    if (!archive) return preflight;
    console.error(JSON.stringify(preflight));
    pair=await openRecording(drive,()=>read(archive,56131164),inflateRawSync);
  }
  try {return await audit(pair);}
  finally {pair.dispose();}
}

try {
  console.log(JSON.stringify(await run(process.argv.slice(2))));
} catch (e) {
  console.error(JSON.stringify({blocked:true,verdict:null,
    reason:/^[a-z0-9-]{1,60}$/.test(e.message)?e.message:'input'}));
  process.exitCode=1;
}
