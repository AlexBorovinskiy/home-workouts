// Packaged and checkout CLI. Right producer bytes are rechecked separately
// even though the compact profile is sufficient for offline playback.
import {inflateRawSync} from 'node:zlib';
import {resolve} from 'node:path';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {read,rightOnly,clockOf,track} from '../engine-01-a-left-patella/source.mjs';
import {fromRight} from '../engine-01-a-left-patella/pair.mjs';
import {clockDigest} from '../engine-01-a-offline-player/archive.mjs';
import {proof,offset,size} from './patella-format.mjs';
import {projectProfile} from './patella.mjs';
import {openDemo,openRecording} from './assembly.mjs';
import {audit} from './audit.mjs';
import {controls} from './controls.mjs';

async function receipt(path,lower) {
  const frames=rightOnly(lower);
  const clock=frames.map(clockOf);
  need(await clockDigest(clock)===proof.clock,'producer-clock');
  const locals=frames.map(({bones_right:r})=>fromRight(r.femur,r.patella));
  need(track(locals)===proof.local41,'producer-locals');
  const bytes=read(path,size);
  need(Buffer.from(new Float64Array(locals.flat()).buffer).equals(bytes.subarray(offset)),'commands');
  const drive=await projectProfile(bytes);
  need(clock.every((k,i)=>Object.keys(k).every(name=>k[name]===drive.frames[i][name])),'clock');
  const {frames:keys,...sums}=drive;
  const seal={stage:'forecast-frozen',base:proof.base,producer:proof.producer,blob:proof.lowerBlob,
    lower:proof.lowerSha256,commands:locals.length,local41:proof.local41,...sums,
    calculatedKeys:keys.length*24,worldSamples:578*24,seek2BKeys:0,
    registeredFK:0,intermediateFK:0,contactPhysics:false};
  return {drive,seal};
}

async function run(args) {
  let pair;
  if (args.length===1 && args[0]==='--controls') return controls();
  if (args.length===1 && args[0]==='--demo') {
    pair=await openDemo();
  } else {
    const [a,path,b,lower,c,archive]=args;
    const file=s=>s && !s.startsWith('--');
    need(a==='--drive' && file(path) && b==='--lower' && file(lower) &&
      (args.length===4 || args.length===6 && c==='--seek2' && file(archive)),'arguments');
    const files=[path,lower,archive].filter(Boolean).map(p=>resolve(p));
    need(new Set(files).size===files.length,'file-alias');
    const {drive,seal}=await receipt(path,lower);
    if (!archive) return seal;
    console.error(JSON.stringify(seal));
    pair=await openRecording(drive,()=>read(archive,56131164),inflateRawSync);
  }
  try {return await audit(pair);}
  finally {pair.dispose();}
}

try {console.log(JSON.stringify(await run(process.argv.slice(2))));}
catch (e) {
  console.error(JSON.stringify({blocked:true,verdict:null,
    reason:/^[a-z0-9-]{1,60}$/.test(e.message)?e.message:'input'}));
  process.exitCode=1;
}
