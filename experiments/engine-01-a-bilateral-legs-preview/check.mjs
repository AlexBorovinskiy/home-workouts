// Single packaged and checkout entry. Seal and emit the forecast before
// opening any comparison path. No option can promote a synthetic profile.
import {inflateRawSync} from 'node:zlib';
import {resolve} from 'node:path';
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {need,error,originMm} from '../engine-01-a-left-hip/basis.mjs';
import {read} from '../engine-01-a-left-hip/input.mjs';
import {clockOf} from '../engine-01-a-right-proximal/inputs.mjs';
import {worldSampler} from '../engine-01-a-offline-player/importer.mjs';
import {queries,hashRows} from '../engine-01-a-left-preview/chain-view.mjs';
import {proof,header,offset,start,size} from './legs-format.mjs';
import {projection,rightRows} from './producer.mjs';
import {added} from './leg-roles.mjs';
import {projectProfile,checkProfile,slots} from './legs.mjs';
import {openDemo,openRecording} from './leg-view.mjs';
import {audit,orders} from './leg-audit.mjs';
import {controls} from './leg-controls.mjs';

async function receipt(path,lower) {
  const raw=read(path,size);
  const {bytes,variation,fixedResidual}=await projection(lower,raw.subarray(header.length,offset));
  need(bytes.equals(raw.subarray(start)),'lower-projection');
  const drive=await projectProfile(raw);
  const {frames,...sums}=drive;
  const seal=Object.freeze({stage:'forecast-frozen',base:proof.base,producer:proof.producer,
    blob:proof.lowerBlob,lower:proof.lowerSha256,table:proof.table,atlas:proof.atlasBlob,
    mount:proof.mount,fixedResidual,variation,series:proof.series,core:proof.core,commands:frames.length,
    ...sums,calculatedKeys:571*45,worldSamples:578*45,seek2BKeys:0,canonicalWorld:true,
    producerFactors:false,independentOrientation:false,registeredFK:0,intermediateFK:0,contactPhysics:false});
  return {drive,seal};
}

// A conditioned reproduction check against the same lower bank. Re-open
// it after sealing. Never call this an independent B comparison.
async function compareLower(drive,path) {
  checkProfile(drive);
  const raw=rightRows(path);
  const groups=['keys','midpoints','probes'].map(group=>({group,matrices:0,maxAbs:0,maxOriginMm:0}));
  const ref=raw.map((k,i)=>{
    const clock=clockOf(k);
    need(Object.keys(clock).every(n=>drive.frames[i][n]===clock[n]),'comparison-clock');
    return added.map(r=>k.bones_right[r.channel]);
  });
  const times=queries(drive.frames);
  const sample=worldSampler(T),a=new T.Matrix4(),b=new T.Matrix4();
  for (const [pass,order] of orders(times).entries()) {
    const measured=Array(1149);
    for (const q of order) {
      const t=times[q],group=groups[q<571?0:q<1141?1:2];
      let i=0;
      while (i<570 && raw[i+1].t<=t) i++;
      const from=raw[i].hold_until??raw[i].t;
      const u=t>from?(t-from)/(raw[i+1].t-from):0;
      need((i===285 && u===0)===(t>=2 && t<=2.5),'comparison-hold');
      measured[q]=added.map(({slot},j)=>{
        const n=slots.indexOf(slot);
        sample(a,ref[i][j],ref[i+1]?.[j],u);
        sample(b,drive.frames[i].matrices[n],drive.frames[i+1]?.matrices[n],u);
        group.maxAbs=Math.max(group.maxAbs,error(a,b));
        group.maxOriginMm=Math.max(group.maxOriginMm,originMm(a,b));
        if (!pass) group.matrices++;
        return new T.Matrix4().multiply(b).toArray();
      });
    }
    need(await hashRows(measured.slice(0,571))===drive.addedKeys &&
      await hashRows(measured.slice(571))===drive.addedSamples,'comparison-seal');
  }
  need(groups.every(g=>g.maxAbs<1e-8),'comparison');
  return {scope:'same-source-right-lower',conditioned:true,independent:false,groups,orders:3,
    keys:drive.addedKeys,samples:drive.addedSamples,seek2BKeys:0,registeredFK:0,intermediateFK:0};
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
      (args.length===4 || args.length===5 && c==='--compare-lower' ||
       args.length===6 && c==='--seek2' && file(archive)),'arguments');
    const files=[path,lower,archive].filter(Boolean).map(p=>resolve(p));
    need(new Set(files).size===files.length,'file-alias');
    const {drive,seal}=await receipt(path,lower);
    if (!c) return seal;
    console.error(JSON.stringify(seal));
    if (c==='--compare-lower') return compareLower(drive,lower);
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
