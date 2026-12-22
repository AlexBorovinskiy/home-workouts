// CLI for the same nine-track controller as the browser, with an additional
// optional raw-byte receipt. An exact-B CLI run requires this receipt.
import {inflateRawSync} from 'node:zlib';
import {createHash} from 'node:crypto';
import {lstatSync,readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {clockDigest} from '../engine-01-a-offline-player/archive.mjs';
import {roles,fromRight} from '../engine-01-a-left-hindfoot/chain.mjs';
import {projectProfile,size} from './nine.mjs';
import {proof,offset} from './nine-format.mjs';
import {openDemo,openRecording} from './comparison.mjs';
import {audit} from './audit.mjs';
import {controls} from './controls.mjs';

function read(file,n) {
  const stat=lstatSync(file,{throwIfNoEntry:false});
  need(stat?.isFile() && stat.size===n,'file-or-size');
  const raw=readFileSync(file);
  need(raw.length===n,'file-size');
  return raw;
}

async function receiveLower(path,profile) {
  const raw=read(path,2943105);
  need(createHash('sha256').update(raw).digest('hex')===proof.lowerSha256 &&
    createHash('sha1').update('blob 2943105\0').update(raw).digest('hex')===proof.lowerBlob,
    'lower-identity');
  const masked=raw.toString('utf8').replace(/"bones_left": \{[^{}]*\}/g,'"withheld": true');
  need(createHash('sha256').update(masked).digest('hex')===
    '42da1823ecf9b18ed5cc3c1add5b0531e7015cca09cf6ba63070f3953424f712' &&
    !masked.includes('"bones_left"'),'lower-mask');
  const {frames}=JSON.parse(masked);
  const clock=frames.map(k=>({t:k.t,phase:k.direction,pelvisDropMm:k.pelvis_drop_mm,holdUntil:k.hold_until}));
  need(frames.length===571 && await clockDigest(clock)===proof.clock,'lower-clock');
  // Recompute every local, retaining the exact Float64LE layout of the profile.
  const rows=frames.map(k=>fromRight(roles.map(r=>k.bones_right[r.channel])));
  const bytes=Buffer.from(new Float64Array(rows.flat(2)).buffer);
  need(bytes.equals(profile.subarray(offset)),'lower-commands');
  return {bytes:raw.length,blob:proof.lowerBlob,sha256:proof.lowerSha256,localCommands:rows.length*3};
}

async function run(args) {
  let pair;
  if (args.length===1 && args[0]==='--controls') return controls();
  if (args.length===1 && args[0]==='--demo') {
    pair=await openDemo();
  } else {
    const [flag,path,opt,lower,mode,archive]=args;
    const file=s=>s && !s.startsWith('--');
    need(flag==='--drive' && file(path),'profile-required');
    need([2,4,6].includes(args.length) && (args.length===2 || opt==='--lower' && file(lower)) &&
      (args.length!==6 || mode==='--seek2' && file(archive)),'arguments');
    const files=[path,lower,archive].filter(Boolean).map(p=>resolve(p));
    need(new Set(files).size===files.length,'file-alias');
    const raw=read(path,size);
    const drive=await projectProfile(raw);
    const receipt=lower?await receiveLower(lower,raw):null;
    const {frames,...hashes}=drive;
    const sealed={stage:'forecast-frozen',source:proof.source,sourceReport:proof.sourceReport,
      ...hashes,receipt,calculatedKeys:frames.length*9,worldSamples:578*9,
      seek2BKeys:0,registeredFK:0,intermediateFK:0};
    if (!archive) return sealed;
    console.error(JSON.stringify(sealed));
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
