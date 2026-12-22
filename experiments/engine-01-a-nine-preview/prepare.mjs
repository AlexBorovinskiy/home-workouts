// Offline build step only. No B argument or target input. Use the original
// full raw file guards and sealed forecast, not a substitute for lower.
import {readFileSync,writeFileSync} from 'node:fs';
import {forecast,verify} from '../engine-01-a-left-hindfoot/source.mjs';
import {sha,read} from '../engine-01-a-left-hip/input.mjs';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {size as priorSize} from '../engine-01-a-six-preview/format.mjs';
import {proof,header,size,profileSha} from './nine-format.mjs';

async function run(args) {
  const [p,drive,s,dir,o,out]=args;
  need(args.length===6 && p==='--previous' && s==='--source-dir' && o==='--out' &&
    [drive,dir,out].every(x=>x && !x.startsWith('--')),'arguments');
  for (const [path,hash] of Object.entries({
    'left-hindfoot/inputs.mjs':'c6241e9c498d12e4ab46611b5995aecca455266429f17a0441da6b11e53de867',
    'left-hindfoot/chain.mjs':'016ecc3312aa170b4665b950f4473df84dcf6b3fdd3e2c6785180bc0ea8c5dce',
    'left-hindfoot/source.mjs':'e8cb74a00489b3be9861e5805d3dd4e2a59852b981ad941f9d83d38c04acae1d'
  })) need(sha(readFileSync(new URL('../engine-01-a-'+path,import.meta.url)))===hash,'source-version');
  const source=await forecast(drive,dir);
  verify(source);
  const {pins,tracks,keySha256,sampleSha256}=source.report;
  const six=read(drive,priorSize);
  need(sha(six)===proof.sixSha && pins.drive===proof.sixSha && pins.lowerBlob===proof.lowerBlob &&
    pins.lowerSha256===proof.lowerSha256 && pins.clock===proof.clock && pins.generator===proof.producer &&
    tracks.every((r,i)=>r.localSha256===proof.locals[i]) &&
    source.reportSha256===proof.sourceReport && keySha256===proof.footKeys && sampleSha256===proof.footSamples,
    'projection-source');
  const commands=new Float64Array(source.factors.flat(2));
  const raw=Buffer.concat([Buffer.from(header),six,Buffer.from(commands.buffer)]);
  need(raw.length===size && sha(raw)===profileSha,'profile-identity');
  writeFileSync(out,raw,{flag:'wx',mode:0o600});
  need(read(out,size).equals(raw),'profile-readback');
  console.log(JSON.stringify({size,profileSha,report:source.reportSha256,keySha256,
    sampleSha256,localCommands:1713,seek2BKeys:0}));
}
try {await run(process.argv.slice(2));}
catch (e) {
  console.error(JSON.stringify({blocked:true,reason:/^[a-z0-9-]+$/.test(e.message)?e.message:'file'}));
  process.exitCode=1;
}
