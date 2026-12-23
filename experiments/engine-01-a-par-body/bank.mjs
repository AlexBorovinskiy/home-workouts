// Browser and Node use exactly the same offline, precomputed key bank.
// No replay input, target fallback or interpolation by local joints.
import {digest} from '../engine-01-a-offline-player/archive.mjs';
import {freeze,need,pins,sourcePins,rolesCheck,clockCheck,matrixCheck} from './contract.mjs';

export const seal=freeze({
  size:11766093,sha256:'629e1c097bd065b8ecfa5cab23543ee6d0ea6961877e8fc9c398db02b6666917',
  keySha256:'90232374bfc99ed7108d212da5479cdcaf24fefc50a79d7a7ca634c4b03bdab6',
  forecastSha256:'ebaf06d8b47813d5c0f12026fd19bb894d897ae35b3f97169130a5877028d28d'
});
const issued=new WeakSet();
export function checkBank(b) {
  need(issued.has(b),'unverified-bank');
}

export async function openBank(bytes) {
  need(arguments.length===1 && bytes instanceof Uint8Array && bytes.byteLength===seal.size &&
    new Uint8Array(new Uint16Array([1]).buffer)[0]===1,'bank-input');
  // Snapshot before the first await. No caller can change the verified bytes.
  const raw=new Uint8Array(bytes);
  need(await digest(raw)===seal.sha256,'bank-identity');
  const n=raw.indexOf(10);
  need(n===seal.size-1-571*160*16*8,'bank-size');
  const head=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(raw.subarray(0,n)));
  const {clock,roles,keySha256,forecastSha256}=head;
  need(JSON.stringify(head.pins)===JSON.stringify(pins) &&
    JSON.stringify(head.sourcePins)===JSON.stringify(sourcePins) &&
    keySha256===seal.keySha256 && forecastSha256===seal.forecastSha256 &&
    await digest(raw.subarray(n+1))===keySha256,'bank-provenance');
  await rolesCheck(roles);
  await clockCheck(clock);
  const cells=new Float64Array(raw.slice(n+1).buffer);
  let pos=0;
  const frames=freeze(clock.map(k=>freeze({...k,matrices:freeze(roles.map(()=>{
    const a=Array.from(cells.subarray(pos,pos+16));
    matrixCheck(a);
    pos+=16;
    return freeze(a);
  }))})));
  need(pos===cells.length,'columns');
  const receipt=freeze({stage:'forecast-frozen',scope:'par-a-body',status:'unregistered',
    upper:pins.upper,legs:pins.legs,clock:pins.clock,table:pins.table,rolesSha256:pins.roles,
    ...sourcePins,profile:seal.sha256,keySha256,forecastSha256,
    keys:571,midpoints:570,probes:8,upperCount:115,lowerCount:45,roles:160,
    keyMatrices:91360,worldSamples:92480,matrices:183840,targetRead:false});
  const bank=freeze({receipt,frames,roles:freeze(roles.map(freeze))});
  issued.add(bank);
  return bank;
}
