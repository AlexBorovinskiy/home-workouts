// Authenticated par sensitivity input only. The optional target is a separate, later call.
import {inflateRawSync} from 'node:zlib';
import {digest, openArchive} from '../engine-01-a-offline-player/archive.mjs';
import {createThoraxSource, CLOCK_SHA, SOURCE_SHA, CHEST, SLOTS, need} from './thorax.mjs';
import {exact, forecastWorld, compareWorld} from './coupled-world.mjs';

// 75021854.../results/shoulder01_coupled_summary_par_gain1.0.json and par_binding.json.
export const COUPLED_BYTES = 2191786;
export const COUPLED_SHA = '6aa3895605c80203cda9750f851ebafbf99212cf2d153120c78db805dc99975a';
const generator = '52660aa992b9c9d488b968d9b26e6b4e219cdadf';
const inputs = {
  'replay-data.js':'d7bbda7e7f5c13cee52cf670ec9ba0e657feba956e6c377d794a8bc01c08d662',
  'squat_frames_glideBs3par.json':'643b9b0ca99fe01cfcf00577054637bb0aa9ea2f',
  'trunk_arms_glideBs3par.json':'183cf8ec791235d2ee717efc020c150ad0237bbd',
  'lumbopelvic_glideBs3par_lp2.json':'25e3f991596a0315fa88af70d2e71460b161cb2f',
  builder:'368d3b457df0e29b4f6a1fcdadd59a3671d813f2'
};

export function checkHeader(doc) {
  need(exact(doc,['schema','kind','sourceCommit','baseReplaySha256','inputs','assumptions',
    'balance','frames']),'payload-fields');
  need(doc.schema==='shoulder01.coupled/1' && doc.kind==='sensitivity' &&
    doc.sourceCommit===generator && doc.baseReplaySha256===inputs['replay-data.js'],'payload-binding');
  need(exact(doc.inputs,Object.keys(inputs)) &&
    Object.entries(inputs).every(([k,v])=>doc.inputs[k]===v),'input-pins');
  need(Array.isArray(doc.assumptions) && doc.assumptions.length===6 &&
    [...doc.assumptions,doc.balance].every(v=>typeof v==='string' && v.trim()),'assumptions');
}

export async function createCoupledForecast(projection,coupled) {
  need(arguments.length===2,'source-count');
  need(coupled instanceof Uint8Array && coupled.byteLength===COUPLED_BYTES,'coupled-size');
  const raw = new Uint8Array(coupled);
  need(await digest(raw)===COUPLED_SHA,'coupled-identity');
  const doc = JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(raw));
  checkHeader(doc);
  // The accepted source checks the exact projection and clock before any key solve.
  const base = await createThoraxSource(projection);
  need(base.scope==='par-base' && base.provenance.builder===inputs.builder &&
    base.provenance.source===SOURCE_SHA && base.provenance.clock===CLOCK_SHA,'base-provenance');
  const forecast = forecastWorld(base,doc.frames);
  const {keys,midpoints,probes} = forecast.batches;
  const receipt = Object.freeze({scope:'par-coupled-world',status:'unregistered',
    kind:doc.kind,profile:'par',rhythmGain:1,generator,builder:inputs.builder,
    baseReplaySha256:doc.baseReplaySha256,projectionSha256:SOURCE_SHA,coupledSha256:COUPLED_SHA,
    clock:CLOCK_SHA,keySha256:forecast.keySha256,allSha256:forecast.allSha256,
    predictedKeys:keys.length,midpoints:midpoints.length,probes:probes.length,
    matrices:(keys.length+midpoints.length+probes.length)*SLOTS.length,
    thoraxSlots:CHEST.length,lumbarSlots:5,shoulderSlots:0,registeredFK:0,intermediateFK:0});

  // No file path or target getter is available to the forecast. The geometry iterator stays unopened.
  async function compareSeek2(zip) {
    const target = await openArchive(zip,'seek2',inflateRawSync);
    need(target.clockHash===CLOCK_SHA &&
      target.sourceHash==='69deacda28a168d7d07e015e8d9882bb394ceaee33ac492a90e56aadc2840cae',
      'target-binding');
    return {sha256:target.sourceHash,results:compareWorld(forecast,base.ids,target)};
  }
  return Object.freeze({receipt,compareSeek2});
}
