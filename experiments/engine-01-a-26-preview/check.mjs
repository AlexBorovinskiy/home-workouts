// Packaged and checkout CLI. Right producer bytes are rechecked separately
// even though the compact profile is sufficient for offline playback.
import {inflateRawSync} from 'node:zlib';
import {resolve} from 'node:path';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {read} from '../engine-01-a-left-hip/input.mjs';
import {lowerBytes,relative,clockOf,track} from '../engine-01-a-right-proximal/inputs.mjs';
import {clockDigest} from '../engine-01-a-offline-player/archive.mjs';
import {proof,start,size} from './chain-format.mjs';
import {projectProfile} from './proximal.mjs';
import {openDemo,openRecording} from './assembly.mjs';
import {audit} from './audit.mjs';
import {controls} from './controls.mjs';

async function receipt(path,lower) {
  const factors=[];
  // Authenticate the original blob. The only numerical extraction from
  // the bone table is the accepted U and full inv(W19)*W0 projection.
  const masked=lowerBytes(lower).toString('utf8')
    .replace(/"bones_left": \{[^{}]*\}/g,'"withheld": true')
    .replace(/"hip_centre_left": \[[^\]]*\]/g,'"excluded": true')
    .replace(/"bones_right": \{[^{}]*\}/g,block=>{
      const row=k=>block.match(k)[1].split(',');
      factors.push(relative(row(/"femur": \[([^\]]+)\]/),row(/"tibia": \[([^\]]+)\]/)));
      return '"index": '+(factors.length-1);
    });
  need(!/"bones_(?:left|right)"|"hip_centre_left"/.test(masked) && factors.length===571,'producer-mask');
  const {frames,schema,timing}=JSON.parse(masked);
  const clock=frames.map(clockOf), centers=frames.map(f=>f.pelvis.hip_centre_right);
  need(schema.name==='claude-squat-frames/1' && schema.revision===7 && schema.timing_mode==='path' &&
    timing.T_HOLD===.5 && clock.length===571 && await clockDigest(clock)===proof.clock &&
    frames.every((k,i)=>k.withheld && k.pelvis.excluded && k.index===i &&
      k.hold_until===(i===285?2.5:undefined)),'producer-clock');
  need(track(centers)===proof.centers && track(factors.map(k=>k.u))===proof.orientation &&
    track(factors.map(k=>k.local))===proof.knee,'producer-factors');
  const bytes=read(path,size);
  const drive=await projectProfile(bytes);
  const v=new Float64Array(new Uint8Array(bytes.subarray(start)).buffer);
  need(clock.every((k,i)=>Object.keys(k).every(name=>k[name]===drive.frames[i][name])),'clock');
  for (const [i,k] of factors.entries()) {
    const same=(a,index)=>a.every((x,j)=>Object.is(x,v[31*i+index+j]));
    need(same(k.u,0) && same(centers[i],9) && same(k.local,15),'projection');
  }
  const {frames:keys,...sums}=drive;
  const seal=Object.freeze({stage:'forecast-frozen',base:proof.base,producer:proof.producer,blob:proof.lowerBlob,
    lower:proof.lowerSha256,commands:factors.length,orientation:proof.orientation,knee:proof.knee,...sums,
    calculatedKeys:keys.length*26,worldSamples:578*26,seek2BKeys:0,canonicalWorld:true,
    producerFactors:false,independentOrientation:false,registeredFK:0,intermediateFK:0,contactPhysics:false});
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
