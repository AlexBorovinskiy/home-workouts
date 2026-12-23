// These two public metadata files are the original blobs at 6cce7c4.
// They are not fields to be supplied or edited by the person running QA.
import {readFileSync} from 'node:fs';
import {basename} from 'node:path';
import {freeze,need,pins,sourcePins,clockCheck,instant} from '../engine-01-a-par-body/contract.mjs';
import {sha} from '../engine-01-a-upper-integration/profile.mjs';
import {COUPLED_SHA,COUPLED_BYTES,exact} from './decoder.mjs';

const bindingSha256='897820ba198dac3e96e984b623cc9ff719bbdbe1b5c2e9329745bb4f10acc4e9';
const sourcesSha256='6f190670abebb3924b45c50bcdf80c65ddd3209066cdfa3336ca18351cf028aa';
const producerClock='3bcaf59fc7f451f3f619cc6b0ae63206cbe5a7e70a118cc2fa94815bbc6b6fa9';
const sourceCommit='11dbf0775f897bb01ce171909bed1a906b8f1b26';

function metadata(name,hash) {
  const bytes=readFileSync(new URL(name+'.json',import.meta.url));
  need(sha(bytes)===hash,'metadata-hash');
  return JSON.parse(bytes.toString('utf8'));
}

// Preserve the meaning of replaySha256: it identifies the producer's par A.
// It is NOT a pathname, the B target hash or the computed A bank hash.
export function provenance() {
  const b=metadata('par_binding',bindingSha256);
  const m=metadata('par_sources',sourcesSha256);
  need(exact(b,['schema','sourcesSha256','builder','generator','kind','replaySha256','coupledSha256']) &&
    b.schema==='motion01.par-bundle/1' && b.sourcesSha256===sourcesSha256 &&
    b.builder===pins.builder && b.generator===sourcePins.producer && b.kind==='sensitivity' &&
    b.replaySha256===pins.par && b.coupledSha256===COUPLED_SHA,'bundle');
  need(m.schema==='motion01.par-sources/1' && m.keys===571 && m.sourceCommit===sourceCommit &&
    m.lower.blob===sourcePins.lowerBlob,'source-manifest');
  const inputs={'replay-data.js':b.replaySha256,builder:b.builder};
  for (const key of ['lower','ramp','lp']) inputs[basename(m[key].path)]=m[key].blob;
  return freeze({binding:freeze(b),bindingSha256,sourceCommit,inputs:freeze(inputs),
    release:'6cce7c4bc7c740054083758b78b2b685918fd142',producerClock,
    summary:'75021854b4f8ee3dbacc0713495a73fec3bb7efb',profile:'par',rhythmGain:1,
    coupledBytes:COUPLED_BYTES});
}

export function matchHeader(doc,proof) {
  const {binding:b,inputs}=proof;
  need(doc.sourceCommit===b.generator && doc.kind===b.kind && doc.baseReplaySha256===b.replaySha256 &&
    doc.assumptions[2].startsWith('rhythm gain 1 x (') &&
    exact(doc.inputs,Object.keys(inputs)) && Object.keys(inputs).every(k=>doc.inputs[k]===inputs[k]),
    'manifest-inputs');
}

// par_base.py hashes Python compact JSON with float timing values (2.0).
// clockDigest hashes the same keys as JS numbers (2). This conversion is
// only defined for the pinned clock. It never alters the stored numbers.
export async function checkClocks(rows) {
  await clockCheck(rows);
  const timing=rows.map(instant);
  const python=JSON.stringify(timing).replace(/:([-0-9]+)(?=[,}])/g,':$1.0');
  need(sha(python)===producerClock && timing.filter(k=>Object.hasOwn(k,'holdUntil')).length===1,
    'producer-clock');
}
