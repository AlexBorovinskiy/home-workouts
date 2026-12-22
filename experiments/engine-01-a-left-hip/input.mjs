// Offline source routes. Only the fixed original or the existing, byte-pinned profile is accepted.
import {execFileSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {lstatSync,readFileSync} from 'node:fs';
import {join} from 'node:path';
import {parSource,profileSource} from '../engine-01-a-offline-player/sacrum.mjs';
import {clockDigest} from '../engine-01-a-offline-player/archive.mjs';
import {need} from './basis.mjs';

const pins = {
  '../engine-01-a-offline-player/sacrum.mjs':'f5078417ed8c23a812b665907e6befff1da21546cc4bdb7e2e1041ab8d795171',
  '../engine-01-a-offline-player/weld.mjs':'392dcfc485b1513c14e153ffe91f25a49a5a1f13f8195aacd7455cd65cc0290d',
  '../engine-01-a-offline-player/rigfiles.mjs':'00fc10afcd7f42fc0aa30846cffc8f1816a4ad4596ce4f06e18e303040247737',
  '../engine-01-a-offline-player/archive.mjs':'64a908b5290715dbe87f3d6559a663e13ca5dd916b83e333b576790192abb8f0',
  '../engine-01-a-offline-player/importer.mjs':'3c52c974d92d147df28d64621563199cda345bdc5764d309b9ca1e705f11d9af',
  '../../motion-core/kinematics.mjs':'a5f3b7394efb4d3a91ca58b4060ab7b768ec623483bf53b103f3715d6759442b',
  '../../opensim-lab/vendor/three-anatomy.mjs':'100a695a1f790c119eb782ba37f86ff3fa5aefedda4dfec4b601973b14ba5f66'
};
export const CLOCK = 'b77da7556469667d4b1221ef7d1b88c0cb2758b0534754010e0dd5ed893dfeb3';
const series = {
  r5:['squat_frames_v5d_r5.json',1737462,'85bf52bb3bce6464895726c453cdebf07c8142df',
      '52d81a4d043f359e8cff160bc3247206e9ed98316db0f3cabd62f37a8bf6b88e'],
  lower:['squat_frames_glideBs3par.json',2943105,'643b9b0ca99fe01cfcf00577054637bb0aa9ea2f',
         'faeaa581dd84ad8caebdfa7d514c1320e2cf4888076027dd8aaae10220191443']
};
export const sha = data => createHash('sha256').update(data).digest('hex');
export const doubles = values => sha(new Float64Array(values));
export function read(path,size) {
  const info = lstatSync(path,{throwIfNoEntry:false});
  need(info?.isFile() && info.size===size,'file-or-size');
  const bytes = readFileSync(path);
  need(bytes.length===size,'size');
  return bytes;
}
export function git(oid,size) {
  return execFileSync('git',['--no-lazy-fetch','--no-replace-objects','cat-file','blob',oid],
    {cwd:import.meta.dirname,stdio:['ignore','pipe','ignore'],maxBuffer:size+1024});
}
export function bytesFor(kind,folder) {
  const [name,size,oid,sum] = series[kind];
  const b = folder ? read(join(folder,name),size) : git(oid,size);
  need(b.length===size && sha(b)===sum &&
    createHash('sha1').update('blob '+size+'\0').update(b).digest('hex')===oid,kind+'-identity');
  return b;
}

// These two exact blobs store the comparator alongside the inputs. Remove *all* left bone
// blocks and all but the nine right femur basis entries before decoding the numerical data.
function selected(kind,folder) {
  const raw = bytesFor(kind,folder).toString('utf8');
  const projected = raw.replace(/"bones_left": \{[^{}]*\}/g,'"withheld": true')
    .replace(/"bones_right": \{[^{}]*\}/g, block=>{
      const v = block.match(/"femur": \[([^\]]+)\]/)[1].split(',');
      need(v.length===16,'right-layout');
      return '"u": ['+[0,1,2,4,5,6,8,9,10].map(i=>v[i]).join(',')+']';
    });
  need(!/"bones_(left|right)"/.test(projected),'unmasked');
  const {frames,schema} = JSON.parse(projected);
  need(schema.frame==='symmetric world (data_sym): metres, +X anterior, +Y up, +Z right, pelvic plane z=0' &&
    schema.matrices==='4x4 local->world, column-major; right: donor-reference local buffers; left: buffers S*p (S=diag(1,1,-1), reversed winding), matrix S*M*S' &&
    frames.every(k=>k.withheld && k.u.length===9),'producer-frame');
  return frames.map(k=>({t:k.t,phase:k.direction,holdUntil:k.hold_until,pelvisDropMm:k.pelvis_drop_mm,
    u:k.u,center:k.pelvis.hip_centre_right}));
}

export async function source(profile,folder) {
  need((profile===null && folder===null) || (profile && folder),'source-mode');
  need(new Uint8Array(new Uint16Array([1]).buffer)[0]===1,'little-endian');
  for (const [file,pin] of Object.entries(pins)) {
    need(sha(readFileSync(new URL(file,import.meta.url)))===pin,'driver-version');
  }
  let fields,driver,leftRecord;
  if (profile) {
    const b = read(profile,95275);
    driver = await profileSource('seek2',b);
    fields = b.subarray(b.indexOf(10)+1);
  } else {
    const pipe = "import runpy,sys; sys.stdout.buffer.write(b'\\n'.join(runpy.run_path('original.py')['original']()[:2]))";
    const bytes = execFileSync('python3',['-I','-B','-c',pipe],
      {cwd:import.meta.dirname,stdio:['ignore','pipe','pipe'],maxBuffer:100000});
    const split = bytes.indexOf(10);
    need(split>0 && split===bytes.lastIndexOf(10),'original-fields');
    fields = bytes.subarray(0,split);
    leftRecord = JSON.parse(bytes.subarray(split+1));
    driver = await parSource(fields,null);
  }
  need(sha(fields)===driver.inputSha && driver.inputSha===
    '0add097311d036e8d9aec86ab71b3751bf322d04b35146beb6d51bae1a41abef','driver-fields');
  const f = JSON.parse(fields), r5 = selected('r5',folder), keys = selected('lower',folder);
  // The archived zero-advance L and R records have the same 16 doubles. The smaller
  // profile stores only R. original.py checks both actual records on the Git route.
  const placedL = profile ? f.pelvisPlaced.slice() : leftRecord;
  const placedSha = 'abba5320b6637531784022ceb9d99c2b38d09906dc34995459524bd83207f852';
  need(doubles(f.pelvisPlaced)===placedSha && doubles(placedL)===placedSha &&
    doubles(f.pelvisRest)==='592b9db81354b5442d038f82653b2601eeb1c7bd6ac8ada766b4c4cd467db324','parent-fields');
  need(r5.length===337 && r5[0].t===0 && r5[0].pelvisDropMm===0 &&
    r5[0].center.every((v,i)=>v===f.r5RightM[i]) &&
    doubles(r5[0].u)==='a847a924939de1afba438efaa341772239d925ffda3162d26f9906477ed89d41','r5-reference');
  need(keys.length===571 && await clockDigest(keys)===CLOCK && await clockDigest(driver.clock)===CLOCK &&
    keys[285].t===2 && keys[285].holdUntil===2.5,'source-clock');
  const orientationSha256 = doubles(keys.flatMap(k=>k.u));
  need(orientationSha256==='6910bf0a59473dc7cb64ac5928627b8303a3278e2578a004ecaaefde08248f17' &&
    doubles(keys.flatMap(k=>k.center))==='d29b8b274e2d64f0e1507f940b8b954bdbe8625e5e3c164ec198cc1d5a264055',
    'right-fields');
  return {driver,f,placedL,stance:r5[0],keys,orientationSha256};
}
