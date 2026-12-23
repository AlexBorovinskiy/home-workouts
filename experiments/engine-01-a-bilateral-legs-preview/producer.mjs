// Node only. This boundary has no B input. Only right local factors and
// scalar provenance leave the authenticated producer projection.
import {Matrix4} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {inverse,need} from '../engine-01-a-left-hip/basis.mjs';
import {sha} from '../engine-01-a-left-hip/input.mjs';
import {lowerBytes,relative,clockOf,track} from '../engine-01-a-right-proximal/inputs.mjs';
import {clockDigest} from '../engine-01-a-offline-player/archive.mjs';
import {proof as before,start as priorStart} from '../engine-01-a-26-preview/chain-format.mjs';
import {channels,checkRoles,routes,world} from './leg-roles.mjs';
import {proof} from './legs-format.mjs';

const M=a=>new Matrix4().fromArray(a);
const edges=[['tibia','talus'],['talus','calcaneus'],['calcaneus','forefoot'],['femur','patella']];

export function rightRows(path) {
  const masked=lowerBytes(path).toString('utf8')
    .replace(/"bones_left": \{[^{}]*\}/g,'"withheld": true')
    .replace(/"hip_centre_left": \[[^\]]*\]/g,'"excluded": true');
  need(sha(masked)==='bf5e25935d76f39efeb7494f8b05941714fe46ab0a3c26924e2af58cbbcc1b5c' &&
    !/"bones_left"|"hip_centre_left"/.test(masked),'producer-mask');
  const {schema:s,timing,frames}=JSON.parse(masked);
  need(s.name==='claude-squat-frames/1' && s.revision===7 && s.timing_mode==='path' &&
    s.frame==='symmetric world (data_sym): metres, +X anterior, +Y up, +Z right, pelvic plane z=0' &&
    s.matrices.startsWith('4x4 local->world, column-major; right: donor-reference local buffers;') &&
    timing.T_DOWN===2 && timing.T_HOLD===.5 && timing.T_UP===2 && frames.length===571 &&
    frames.every((k,i)=>k.withheld && k.pelvis.excluded && k.hold_until===(i===285?2.5:undefined)),
    'producer-frame');
  routes(s.bones);
  for (const {bones_right:b} of frames) {
    routes(b);
    need(channels.every(n=>b[n].length===16 && b[n].every(Number.isFinite) &&
      b[n][3]===0 && b[n][7]===0 && b[n][11]===0 && b[n][15]===1),'right-layout');
  }
  for (const key of channels)
    need(track(frames.map(k=>k.bones_right[key]))===world[key],'right-bank-'+key);
  return frames;
}

export async function projection(path,previous) {
  need(previous.length===proof.previousSize && sha(previous)===proof.previousSha,'previous');
  need(await checkRoles()===proof.table,'role-table');
  const rows=rightRows(path);
  need(await clockDigest(rows.map(clockOf))===proof.clock,'producer-clock');
  const old=new Float64Array(new Uint8Array(previous.subarray(priorStart)).buffer);
  let fixedResidual=0;
  const locals=rows.map(({bones_right:b,pelvis},i)=>{
    const k=relative(b.femur,b.tibia);
    const same=(a,j)=>a.every((x,n)=>Object.is(x,old[31*i+j+n]));
    need(same(k.u,0) && same(pelvis.hip_centre_right,9) && same(k.local,15),'previous-command');
    // Confirm that this particular variant took the fixed placement branch.
    // Do not estimate a mount from the motion series.
    for (let j=0;j<16;j++) fixedResidual=Math.max(fixedResidual,Math.abs(b.tibia[j]-b.fibula[j]));
    return edges.map(([p,c])=>inverse(M(b[p])).multiply(M(b[c])).toArray());
  });
  need(fixedResidual<1e-8,'variable-fibula');
  const variation=proof.factors.map((hash,j)=>{
    const seq=locals.map(k=>k[j]);
    need(track(seq)===hash,'factor-'+j);
    const states=(a,b)=>new Set(seq.map(x=>x.slice(a,b).join(','))).size;
    const rotation=states(0,12),translation=states(12,15);
    need(rotation>1 && translation>1,'fixed-local');
    return Object.freeze({rotation,translation});
  });
  const bytes=Buffer.from(new Float64Array(locals.flat(2)).buffer);
  need(sha(bytes)===proof.series && before.clock===proof.clock,'projection-series');
  return {bytes,variation:Object.freeze(variation),fixedResidual};
}
