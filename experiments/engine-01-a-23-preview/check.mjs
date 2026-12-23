// CLI for the same nine-track controller as the browser, with an additional
// optional raw-byte receipt. An exact-B CLI run requires this receipt.
import {inflateRawSync} from 'node:zlib';
import {createHash} from 'node:crypto';
import {lstatSync,readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {clockDigest} from '../engine-01-a-offline-player/archive.mjs';
import {Matrix4} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {mirror} from '../engine-01-a-left-knee/left.mjs';
import {roles as block,tableHash} from './roles.mjs';
import {roles,fromRight} from '../engine-01-a-left-hindfoot/chain.mjs';
import {projectProfile,size} from './distal.mjs';
import {proof,offset} from '../engine-01-a-nine-preview/nine-format.mjs';
import {openDemo,openRecording} from './scenes.mjs';
import {audit} from './audit.mjs';
import {controls} from './controls.mjs';

function read(file,n) {
  const stat=lstatSync(file,{throwIfNoEntry:false});
  need(stat?.isFile() && stat.size===n,'file-or-size');
  const raw=readFileSync(file);
  need(raw.length===n,'file-size');
  return raw;
}

async function receiveLower(path,profile,drive) {
  const raw=read(path,2943105);
  need(createHash('sha256').update(raw).digest('hex')===proof.lowerSha256 &&
    createHash('sha1').update('blob 2943105\0').update(raw).digest('hex')===proof.lowerBlob,
    'lower-identity');
  const masked=raw.toString('utf8').replace(/"bones_left": \{[^{}]*\}/g,'"withheld": true');
  need(createHash('sha256').update(masked).digest('hex')===
    '42da1823ecf9b18ed5cc3c1add5b0531e7015cca09cf6ba63070f3953424f712' &&
    !masked.includes('"bones_left"'),'lower-mask');
  const {schema:s,timing,frames}=JSON.parse(masked);
  need(s.name==='claude-squat-frames/1' && s.revision===7 && s.timing_mode==='path' &&
    s.frame==='symmetric world (data_sym): metres, +X anterior, +Y up, +Z right, pelvic plane z=0' &&
    s.matrices==='4x4 local->world, column-major; right: donor-reference local buffers; left: buffers S*p (S=diag(1,1,-1), reversed winding), matrix S*M*S' &&
    s.bones.forefoot==='NAVICULAR, CUBOID, CUNEIFORMS, METATARSALS, PHALANGES (rigid block, planted)' &&
    timing.T_DOWN===2 && timing.T_HOLD===.5 && timing.T_UP===2,'lower-format');
  const clock=frames.map(k=>({t:k.t,phase:k.direction,pelvisDropMm:k.pelvis_drop_mm,holdUntil:k.hold_until}));
  need(frames.length===571 && await clockDigest(clock)===proof.clock && clock.every((row,i)=>
    Object.keys(row).every(k=>row[k]===drive.frames[i][k])),'lower-clock');
  // Recompute every local, retaining the exact Float64LE layout of the profile.
  const rows=frames.map(k=>fromRight(roles.map(r=>k.bones_right[r.channel])));
  const bytes=Buffer.from(new Float64Array(rows.flat(2)).buffer);
  need(bytes.equals(profile.subarray(offset)),'lower-commands');
  // Exact c07s/build.py lower dispatch. All 15 geometry IDs are absent
  // as single-bone overrides and explicitly covered by the forefoot schema.
  const expected='calcaneus,femur,fibula,forefoot,patella,talus,tibia';
  const table=frames.map(k=>{
    const right=k.bones_right;
    need(k.withheld===true && Object.keys(right).sort().join(',')===expected &&
      block.every(r=>r.mirrorZ && !Object.hasOwn(right,r.geometry) && r.channel==='forefoot'),
      'lower-override');
    return right.forefoot;
  });
  const track=createHash('sha256').update(new Float64Array(table.flat())).digest('hex');
  need(track==='8dc43974630c23e9656f3a42ff8f4f7a1a7855386df19dcea08e2311a38e992e','lower-forefoot');
  let maxAbs=0;
  for (const [i,row] of table.entries()) {
    const reference=mirror(new Matrix4().fromArray(row)).elements;
    for (const [j,r] of block.entries()) {
      const placement=drive.frames[i].matrices[8+j];
      need(r.slot===25+j && placement===drive.frames[i].matrices[8],'group-provider');
      for (let k=0;k<16;k++) maxAbs=Math.max(maxAbs,Math.abs(placement[k]-reference[k]));
    }
  }
  need(maxAbs<1e-8 && drive.binding===tableHash,'lower-route');
  return {bytes:raw.length,blob:proof.lowerBlob,sha256:proof.lowerSha256,
    localCommands:rows.length*3,track,sharedChannel:'forefoot',sourceSlots:block.length,
    checkedPlacements:block.length*frames.length,maxAbs};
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
    const receipt=lower?await receiveLower(lower,raw,drive):null;
    const {frames,...hashes}=drive;
    const sealed={stage:'forecast-frozen',base:'1e23f81264c7f660483eef1c9152530688aa1d39',
      producer:proof.producer,source:proof.source,sourceReport:proof.sourceReport,
      ...hashes,receipt,calculatedKeys:frames.length*23,worldSamples:578*23,
      sharedViews:14,representative:25,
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
