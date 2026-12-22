// Fixed offline source. Check the whole Git blob, then redact the opposite
// side in the text BEFORE numerical decoding. Never open a target here.
import {readFileSync} from 'node:fs';
import {clockDigest} from '../engine-01-a-offline-player/archive.mjs';
import {projectProfile,checkProfile,size,slots} from '../engine-01-a-six-preview/six.mjs';
import {CLOCK,bytesFor,read,sha} from '../engine-01-a-left-hip/input.mjs';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {LOWER,trackHash} from '../engine-01-a-left-knee/left.mjs';
import {roles,fromRight} from './chain.mjs';

const deps={
  '../../motion-core/kinematics.mjs':'a5f3b7394efb4d3a91ca58b4060ab7b768ec623483bf53b103f3715d6759442b',
  '../../opensim-lab/vendor/three-anatomy.mjs':'100a695a1f790c119eb782ba37f86ff3fa5aefedda4dfec4b601973b14ba5f66',
  '../../unified-rig/topology.json':'fd72d8de483a798181c00e4da681d823a98e3cdd14efb6ac3eb3113435590ee8',
  '../../unified-rig/pelvis-block.json':'f0eea0cd41b0a661d833a865c3be07c4543e357c275d7c62d4a88e8403a0a72a',
  '../engine-01-a-offline-player/archive.mjs':'64a908b5290715dbe87f3d6559a663e13ca5dd916b83e333b576790192abb8f0',
  '../engine-01-a-offline-player/importer.mjs':'3c52c974d92d147df28d64621563199cda345bdc5764d309b9ca1e705f11d9af',
  '../engine-01-a-offline-player/rigfiles.mjs':'00fc10afcd7f42fc0aa30846cffc8f1816a4ad4596ce4f06e18e303040247737',
  '../engine-01-a-offline-player/weld.mjs':'392dcfc485b1513c14e153ffe91f25a49a5a1f13f8195aacd7455cd65cc0290d',
  '../engine-01-a-offline-player/sacrum.mjs':'f5078417ed8c23a812b665907e6befff1da21546cc4bdb7e2e1041ab8d795171',
  '../engine-01-a-offline-player/knee.mjs':'692a17c2ee5140cf8390df3e0ee59308845c0af35a57370cab4d834c75d7129a',
  '../engine-01-a-left-chain/timeline.mjs':'7ef0efb2ff6c5379cf724b66115fa6b3415bfd0be904bc70421c99001d28a449',
  '../engine-01-a-left-hip/input.mjs':'1c9756873b8bee055e346d3abd3115ec1fa65b4c1936c48357402bb705075718',
  '../engine-01-a-left-hip/basis.mjs':'3993f10dff6d840f949f8840d72b25076f6fb6115690117df73a95a7de7c7c1e',
  '../engine-01-a-left-knee/left.mjs':'22c754a976f15d7de3d73c2a6817d120003f8eb6fd2a90235b16492d1ba9edfb',
  '../engine-01-a-left-knee/geometry.mjs':'da6e808dbee999fd15324f0c1f534d28b6cefba90370635dd58d6daf73183bfc',
  '../engine-01-a-left-preview/profile.mjs':'494c2970301853696efdd404b4cd976aa8ab8dcc01515287d2efab85c580d77e',
  '../engine-01-a-left-preview/chain-view.mjs':'d407d84189b7efc0dc021ad0ed4dbd83b25b511e2a13f9274dabbeaef338d439',
  '../engine-01-a-six-preview/six.mjs':'862b46259265f35f7cf79a83495fdd4ed40f35a1417fc507d478034298074a86',
  '../engine-01-a-six-preview/format.mjs':'4c9a7fe48fc2d579f6695ccf838eb368b98536426eaa014a63c354acf2a40812'
};
export const pins=Object.freeze({
  base:'386ad96dde3f9a5cde181a6230133991792050b6',
  core:'63a1954bfad0e5ec25b329adfa90b109fb534c81',
  drive:'cd73ee5a4ffd4d2b7182da9562262db782c85347d55a51aac92ece10c31c64c0',
  computed21:'01d4657060377d3aaaef5d479c1c44351d261a8a1a0344794097491c953bb638',
  generator:'52660aa992b9c9d488b968d9b26e6b4e219cdadf',
  lowerCommit:'a2c8f24fe61dac1e30ce4fa865d0f4fda32fd661',lowerBlob:LOWER,
  lowerSha256:'faeaa581dd84ad8caebdfa7d514c1320e2cf4888076027dd8aaae10220191443',
  maskedSha256:'42da1823ecf9b18ed5cc3c1add5b0531e7015cca09cf6ba63070f3953424f712',
  clock:CLOCK,
  right:Object.freeze({
    tibia:'c4aa34b2480cb550538902c25ab61e72b43558338187ed3a7ecc54c6a5c688d7',
    talus:'803c74488037b7fe42a48e39864249358ff3f5f1557f07402db59f99c823a0af',
    calcaneus:'b636de0a93c3e30f425194cdc95a102e5428ac2cd1b6f04265eb3c7ead6b7569',
    forefoot:'8dc43974630c23e9656f3a42ff8f4f7a1a7855386df19dcea08e2311a38e992e'
  })
});

export function clockOf(k) {
  return Object.freeze({t:k.t,phase:k.direction,pelvisDropMm:k.pelvis_drop_mm,holdUntil:k.hold_until});
}
export async function checkClock(clock,drive) {
  need(clock.length===571 && clock[285].t===2 && clock[285].holdUntil===2.5 &&
    clock[0].t===0 && clock[570].t===4.5 && clock.every((k,i)=>
      k.phase===(i<=285?'descent':'ascent') && k.holdUntil===(i===285?2.5:undefined) &&
      (!i || k.t>clock[i-1].t) &&
      ['t','phase','pelvisDropMm','holdUntil'].every(field=>k[field]===drive.frames[i][field])) &&
    await clockDigest(clock)===CLOCK && drive.clock===CLOCK,'source-clock');
}

function project(raw) {
  const text=raw.toString('utf8').replace(/"bones_left": \{[^{}]*\}/g,'"withheld": true');
  need(sha(text)===pins.maskedSha256 && !text.includes('"bones_left"'),'left-not-withheld');
  const {schema:s,timing:t,frames}=JSON.parse(text);
  need(s.name==='claude-squat-frames/1' && s.revision===7 && s.timing_mode==='path' &&
    s.frame==='symmetric world (data_sym): metres, +X anterior, +Y up, +Z right, pelvic plane z=0' &&
    s.matrices==='4x4 local->world, column-major; right: donor-reference local buffers; left: buffers S*p (S=diag(1,1,-1), reversed winding), matrix S*M*S' &&
    s.bones.tibia==='TIBIA_RIGHT' && s.bones.talus==='TALUS_RIGHT' &&
    s.bones.calcaneus==='CALCANEUS_RIGHT' &&
    s.bones.forefoot==='NAVICULAR, CUBOID, CUNEIFORMS, METATARSALS, PHALANGES (rigid block, planted)' &&
    t.T_DOWN===2 && t.T_HOLD===.5 && t.T_UP===2,'producer-format');
  const right=Object.freeze(frames.map(k=>{
    need(k.withheld===true && k.bones_right && !Object.hasOwn(k.bones_right,'navicular'),'group-route');
    return Object.freeze(roles.map(r=>{
      const v=k.bones_right[r.channel];
      need(Array.isArray(v) && v.length===16 && v.every(Number.isFinite),'missing-'+r.channel);
      return Object.freeze(v);
    }));
  }));
  for (const [j,r] of roles.entries()) {
    need(trackHash(right.map(row=>row[j]))===pins.right[r.channel],'track-'+r.channel);
  }
  return {clock:Object.freeze(frames.map(clockOf)),right};
}

export async function inputs(profile,folder) {
  need(arguments.length===2 && profile && folder,'source-required');
  for (const [path,hash] of Object.entries(deps)) {
    need(sha(readFileSync(new URL(path,import.meta.url)))===hash,'dependency-version');
  }
  let raw,bytes;
  try {raw=bytesFor('lower',folder);} catch {throw new Error('lower-file-or-identity');}
  need(sha(raw)===pins.lowerSha256 && LOWER==='643b9b0ca99fe01cfcf00577054637bb0aa9ea2f','lower-pin');
  const {clock,right}=project(raw);
  try {bytes=read(profile,size);} catch {throw new Error('profile-file-or-size');}
  const drive=await projectProfile(bytes);
  checkProfile(drive);
  need(drive.sha===pins.drive && slots[4]===21 && drive.frames.length===571,'drive-21');
  await checkClock(clock,drive);
  const parents=Object.freeze(drive.frames.map(k=>k.matrices[4]));
  need(parents.every(Object.isFrozen) && trackHash(parents)===pins.computed21,'parent-track');
  const factors=Object.freeze(right.map(fromRight));
  return Object.freeze({clock,right,parents,factors});
}
