// Checkout only. No target path. Read the unchanged sources of both accepted
// projections, reduce to commands, and verify the actual integrated outputs.
import {readFileSync,writeFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {sha,read} from '../engine-01-a-left-hip/input.mjs';
import {inputs,pins} from '../engine-01-a-right-proximal/inputs.mjs';
import {forecast,verify} from '../engine-01-a-right-proximal/chain.mjs';
import {proof,header,frame,size,profileSha} from './chain-format.mjs';
import {projectProfile} from './proximal.mjs';

const packed=v=>Buffer.from(new Float64Array(v).buffer);
try {
  const args=process.argv.slice(2);
  const [a,prior,b,profile,c,lower,d,out]=args;
  const paths=[prior,profile,lower,out];
  need(args.length===8 && a==='--previous' && b==='--profile' && c==='--lower' && d==='--out' &&
    paths.every(p=>p && !p.startsWith('--')) && new Set(paths.map(p=>resolve(p))).size===4,'arguments');
  const previous=read(prior,proof.previousSize);
  need(sha(previous)===proof.previousSha,'previous');
  for (const [name,hash] of [
    ['inputs','77eb774118c853cd9af3fb0fe1c50855123570a9be904120ec07d879c71e439e'],
    ['chain','c91c1ff886a674ebd484765411a1ff4a766356cefad04b131b5f5166aba80c91']
  ]) need(sha(readFileSync(new URL('../engine-01-a-right-proximal/'+name+'.mjs',import.meta.url)))===hash,
    'source-code');
  const {ref,commands}=await inputs(profile,lower);
  need(['producer','lowerBlob','lowerSha256','clock','orientation','registry','role128','core']
    .every(k=>pins[k]===proof[k]) && pins.profile===proof.sourceProfile && pins.base===proof.previous &&
    Object.keys(frame).every(k=>frame[k]===ref[k]),'origin');
  const basis=packed(['pelvisRest','femurRest','p','f','c'].flatMap(k=>ref[k]));
  const factors=packed(commands.flatMap(({rotation,center,sideChange,local})=>
    [...rotation,...center,...sideChange,...local]));
  need(sha(basis)===proof.reference && sha(factors)===proof.series,'factor-seal');
  const bytes=Buffer.concat([Buffer.from(header),previous,basis,factors]);
  need(bytes.length===size && sha(bytes)===profileSha,'profile-layout');
  const drive=await projectProfile(bytes);
  // The old batch solver is used here only as a compatibility oracle for
  // the new scene adapter, never as a table of playback matrices.
  const accepted=await forecast(profile,lower);
  verify(accepted);
  need(accepted.reportSha256===drive.source && drive.rightKeys===accepted.report.hashes.keys &&
    drive.rightSamples===accepted.report.hashes.samples && drive.frames.every(({matrices:m},i)=>
      [2,24,25].every((j,n)=>m[j].every((x,k)=>Object.is(x,accepted.keys[i][n][k])))),'right-compatibility');
  writeFileSync(out,bytes,{flag:'wx',mode:0o600});
  need(read(out,size).equals(bytes),'profile-readback');
  console.log(JSON.stringify({size,sha:drive.sha,source:drive.source,keys:drive.keys,samples:drive.samples,
    rightKeys:drive.rightKeys,rightSamples:drive.rightSamples,seek2BKeys:0}));
} catch (e) {
  console.error(JSON.stringify({blocked:true,reason:/^[a-z0-9-]{1,48}$/.test(e.message)?e.message:'input-or-output'}));
  process.exitCode=1;
}
