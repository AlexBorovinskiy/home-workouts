// Checkout only. Build a NEW profile from the accepted masked producer.
import {writeFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {forecast,verify,read,sha} from '../engine-01-a-left-patella/source.mjs';
import {proof,size,header,profileSha} from './patella-format.mjs';

try {
  const args=process.argv.slice(2);
  const [a,prior,b,lower,c,output]=args;
  need(args.length===6 && a==='--previous' && b==='--lower' && c==='--out' &&
    [prior,lower,output].every(v=>v && !v.startsWith('--')) &&
    new Set([prior,lower,output].map(v=>resolve(v))).size===3,'arguments');
  const source=await forecast(prior,lower);
  verify(source);
  const previous=read(prior,proof.previousSize);
  const local=Buffer.from(new Float64Array(source.locals.flat()).buffer);
  need(sha(previous)===proof.previousSha && source.reportSha256===proof.sourceSeal &&
    source.report.keysSha256===proof.patellaKeys && source.report.samplesSha256===proof.patellaSamples &&
    sha(local)===proof.local41,'source-mismatch');
  const bytes=Buffer.concat([Buffer.from(header),previous,local]);
  need(bytes.length===size && sha(bytes)===profileSha,'profile-layout');
  writeFileSync(output,bytes,{flag:'wx',mode:0o600});
  need(read(output,size).equals(bytes),'profile-readback');
  console.log(JSON.stringify({size,sha:sha(bytes),source:source.reportSha256,seek2BKeys:0}));
} catch (e) {
  console.error(JSON.stringify({blocked:true,reason:/^[a-z0-9-]{1,48}$/.test(e.message)?e.message:'input-or-output'}));
  process.exitCode=1;
}
