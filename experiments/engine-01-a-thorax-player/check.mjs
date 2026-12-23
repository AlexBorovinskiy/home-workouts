import {lstatSync,readFileSync} from 'node:fs';
import {resolve,join} from 'node:path';
import {spawnSync} from 'node:child_process';
import {inflateRawSync} from 'node:zlib';
import {digest} from 'archive.mjs';
import {need} from 'thorax.mjs';
import {projectProfile,sizes,checkProfile} from 'feed.mjs';
import {openRecording,openDemo} from 'combined-view.mjs';
import {audit} from 'audit.mjs';

function read(path,size,name) {
  const meta=lstatSync(path,{throwIfNoEntry:false});
  need(meta?.isFile(),name+'-missing');
  need(meta.size===size,name+'-size');
  const raw=readFileSync(path);
  need(raw.length===size,name+'-size');
  return raw;
}

async function predict(folder,[leg,lower,projection,coupled]) {
  const bytes=read(coupled,sizes[2],'coupled');
  const a=read(projection,sizes[1],'projection');
  const p=read(leg,sizes[0],'legs');
  const drive=await projectProfile(p,a,bytes);
  checkProfile(drive);
  // Reuse the exact published raw lower / profile check. It receives no B file.
  const qa=spawnSync(process.execPath,[join(folder,'qa.mjs'),'--drive',leg,'--lower',lower],
    {stdio:['ignore','pipe','pipe']});
  need(qa.status===0 && await digest(qa.stdout)===
    '958afd495a5516f8c2c2f67df7c55bd0865f29f6df841c2a92499f328d36ac9e','lower-proof');
  const proof=JSON.parse(qa.stdout);
  need(proof.clock===drive.clock && proof.sha===drive.sha && proof.keys===drive.legKeys &&
    proof.samples===drive.legSamples && proof.seek2BKeys===0,'lower-binding');
  return drive;
}

export async function run(folder,args) {
  if (args.length===1 && args[0]==='--controls') return (await import('controls.mjs')).controls();
  let pair;
  if (args.length===1 && args[0]==='--demo') {
    pair=await openDemo();
  } else {
    const names=['--drive','--lower','--projection','--coupled','--seek2'];
    need(args[0]==='--extended' && [9,11].includes(args.length) && args.slice(1).every((v,i)=>
      i%2?v && !v.startsWith('--'):v===names[i/2]),'arguments');
    const paths=args.filter((_,i)=>i>0 && i%2===0).map(s=>resolve(s));
    need(new Set(paths).size===paths.length,'file-alias');
    const drive=await predict(folder,paths.slice(0,4));
    const {frames,...hashes}=drive;
    const seal=Object.freeze({stage:'forecast-frozen',...hashes,objects:87,
      sourceKeys:frames.length,seek2BKeys:0,registeredFK:0,intermediateFK:0});
    if (paths.length===4) return seal;
    console.error(JSON.stringify(seal));
    pair=await openRecording(drive,()=>read(paths[4],56131164,'seek2'),inflateRawSync);
  }
  try { return await audit(pair); }
  finally {pair.dispose();}
}
