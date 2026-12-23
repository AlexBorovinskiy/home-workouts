// Only authenticated raw coupled bytes can issue a credential. No JSON object,
// laboratory value, precomputed correction, expected B hash or target path.
import {openBank,seal} from '../engine-01-a-par-body/bank.mjs';
import {freeze,instant,need,pins,sourcePins} from '../engine-01-a-par-body/contract.mjs';
import {sha} from '../engine-01-a-upper-integration/profile.mjs';
import {decode} from './decoder.mjs';
import {matchHeader,provenance} from './binding.mjs';
import {project} from './project.mjs';
import {forecast} from './forecast.mjs';

const issued=new WeakMap();
export async function authenticate(raw) {
  need(arguments.length===1,'coupled-input');
  const doc=await decode(raw);
  const proof=provenance();
  matchHeader(doc,proof);
  const credential=freeze({kind:'verified-coupled/1'});
  issued.set(credential,{doc,proof});
  return credential;
}

export async function build(credential,bankBytes) {
  need(arguments.length===2 && issued.has(credential),'unverified-coupled');
  const {doc,proof}=issued.get(credential);
  const bank=await openBank(bankBytes);
  const projected=await project(bank,doc.frames);
  const {cells,sums}=forecast(bank,projected);
  const {columns,map}=projected.base;
  const receipt=freeze({
    format:'engine-01/par-b-world-source/1',scope:'source-only',status:'unregistered',
    baseline:'bb0708c8e96e2b138a01f6c20587fbdd8ad7396e',parBankSha256:seal.sha256,
    routing:'0dfe5dee7731c0127f0034a702c371fa739b035d',mapSha256:map.sha256,
    bindingSha256:proof.bindingSha256,sourcesSha256:proof.binding.sourcesSha256,
    coupledSha256:proof.binding.coupledSha256,kind:proof.binding.kind,
    clock:pins.clock,producerClock:proof.producerClock,rolesSha256:pins.roles,
    // Only the digest of the two angular metadata fields. Neither drives a world pose.
    angularSha256:sha(JSON.stringify(doc.frames.map(f=>[f.trunkDeg,f.lumbarFlexDeg]))),
    ...sums,channels:18,upper:115,protected:45,keys:571,midpoints:570,probes:8,
    keyMatrices:91360,correctedColumnsAtKeys:65665,protectedAtKeys:25695,
    protectedAcrossSamples:51705,worldMatrices:183840,conditioned:true,
    independentRightOrientation:false,producerFactors:false,registeredFK:0,
    intermediateFK:0,playerActive:false,targetRead:false,seek2BKeys:0
  });
  const channelBySlot=columns.map(({isLower,j})=>isLower?null:map.columns[j]);
  const header=Buffer.from(JSON.stringify({receipt,proof,parPins:pins,sourcePins,
    roles:bank.roles,channelBySlot,clock:projected.keys.map(instant)})+'\n');
  const bytes=Buffer.concat([header,cells]);
  return {bytes,receipt:freeze({...receipt,bytes:bytes.length,bankSha256:sha(bytes)})};
}
