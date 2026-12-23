import {size as previousSize,profileSha as previousSha,proof as p} from '../engine-01-a-24-preview/patella-format.mjs';

// Private projection only. No recording, world output track, right femur
// translation or mesh. A single clock is inherited from the exact 24 input.
export const proof=Object.freeze({
  format:'engine-01/conditional-26/1',base:'865db89d70e4f7ebb665656d2fc764feefc3003a',
  previous:'668e580521a627cbe2868c0498fb06f442399cb1',previousSize,previousSha,
  producer:p.producer,lowerBlob:p.lowerBlob,lowerSha256:p.lowerSha256,core:p.core,clock:p.clock,
  sourceSeal:'0d1c08dcf3c8336d208c1f86a9765bcae836d5d010bd748915b2c0ac83069388',
  sourceProfile:'ae36661f5f94fc11c7a230f39c9a29539089a5323a8b2a5ce77fdb81ac551326',
  registry:'12982873ac6f52d21fbfa7c687bba6ce39dc90af',
  role128:'7ab88e248d93e8f6f2bbbde24f513656983781badad0d0482afcd97aab153927',
  orientation:'6910bf0a59473dc7cb64ac5928627b8303a3278e2578a004ecaaefde08248f17',
  centers:'d29b8b274e2d64f0e1507f940b8b954bdbe8625e5e3c164ec198cc1d5a264055',
  offsets:'b398fa4a230fa07fb657467637be600d92a64f3f0c50c8c7557b0874a9afb9ba',
  knee:'f15aa1fc6956e61e27f3c5b72ee402bc02daaf7230922e3b4a84b07c348fbd40',
  reference:'435098ca2161ed5392f65e543189952e335ff829fbbeb2c590499cb1a469c08b',
  series:'ffe76ca20b4c131e926c4f3aa99db220aa0204340b327d2ff65795aeef099e8e',
  previousKeys:'d99edc2a24aea6da41b2a93ab3c697a89498748f8960c4558d8e4d731966c330',
  previousSamples:'d8ad4d4c68cc355dce7ff8928b345f3cac7f0a277ca89ef6ee1fed8901ff9888',
  rightKeys:'daec363e04ec7881969803083fe893abf42cb087a6b3e2c3fe3a06fb29fff542',
  rightSamples:'6a9d88baecda2153a39f2aa348e9f7bd753d163bb0dff9d6dc610e31cea5aa67',
  role:'128:pelvis/R -> 19:femur-r -> 0:tibia-r',
  axes:'+X forward,+Y up,+Z right',units:'m',layout:'column-major',
  fields:'Float64LE P0,F0,p,f,c + 571 x (world U9,center3,d3,full knee L16)'
});
export const header=JSON.stringify(proof)+'\n', offset=header.length+previousSize;
export const start=offset+41*8, size=start+571*31*8;
export const profileSha='a9acbb49c30584d7e877818970dd6966909e579a7dcfa6d06171a638f05d6ced';
export const frame=Object.freeze({parent:'pelvis',child:'femur_r',side:'r',
  axes:proof.axes,units:proof.units,layout:proof.layout});
