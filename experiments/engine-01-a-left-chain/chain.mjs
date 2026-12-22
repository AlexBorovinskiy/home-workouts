// Source-only join. No target parameter and no way to register a caller's pose as a forecast.
import {readFileSync} from 'node:fs';
import {clockDigest} from '../engine-01-a-offline-player/archive.mjs';
import {forecast as hipForecast,verify as verifyHip} from '../engine-01-a-left-hip/source.mjs';
import {CLOCK,bytesFor,doubles,sha} from '../engine-01-a-left-hip/input.mjs';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {kneeStep,trackHash} from '../engine-01-a-left-knee/left.mjs';
import {sample,slots,samePose} from './timeline.mjs';

const versions = {
  '../engine-01-a-left-hip/source.mjs':'db66062e0d116a5e2765c3f17aff248423e0b0c8139a3feb25f3a44d1daa109b',
  '../engine-01-a-left-hip/input.mjs':'1c9756873b8bee055e346d3abd3115ec1fa65b4c1936c48357402bb705075718',
  '../engine-01-a-left-hip/basis.mjs':'3993f10dff6d840f949f8840d72b25076f6fb6115690117df73a95a7de7c7c1e',
  '../engine-01-a-left-knee/left.mjs':'22c754a976f15d7de3d73c2a6817d120003f8eb6fd2a90235b16492d1ba9edfb',
  '../engine-01-a-offline-player/knee.mjs':'692a17c2ee5140cf8390df3e0ee59308845c0af35a57370cab4d834c75d7129a'
};
const issued = new WeakMap();
export function verify(chain) {
  need(issued.has(chain),'unsealed-chain');
}

// Do not call the isolated knee loader: that loader intentionally uses bones_left.femur.
// Authenticate the complete bytes, discard all left tables before numerical decoding,
// then retain only the derived, mirrored local knee steps on the verified clock.
async function knees(folder,clock) {
  const raw = bytesFor('lower',folder).toString('utf8');
  const input = raw.replace(/"bones_left": \{[^{}]*\}/g,'"withheld": true')
    .replace(/"bones_right": \{[^{}]*\}/g,block=>{
      const femur = block.match(/"femur": \[[^\]]+\]/)[0];
      const tibia = block.match(/"tibia": \[[^\]]+\]/)[0];
      return '"knee": {'+femur+','+tibia+'}';
    });
  need(!/"bones_(left|right)"/.test(input),'unmasked-bones');
  const rows = JSON.parse(input).frames;
  const times = rows.map(k=>({t:k.t,phase:k.direction,pelvisDropMm:k.pelvis_drop_mm,holdUntil:k.hold_until}));
  need(await clockDigest(times)===CLOCK && rows.length===clock.length && rows.every((r,i)=>
    r.withheld && r.t===clock[i].t && r.hold_until===clock[i].holdUntil),'knee-clock');
  need(trackHash(rows.map(r=>r.knee.femur))==='eb8f73bab265c291bdc90ff49e2f969e373a1760d161242df72b3dac65421513' &&
    trackHash(rows.map(r=>r.knee.tibia))==='c4aa34b2480cb550538902c25ab61e72b43558338187ed3a7ecc54c6a5c688d7',
    'right-knee-tracks');
  const steps = rows.map(({knee:r})=>kneeStep(r.femur,r.tibia));
  need(trackHash(steps.map(s=>s.local))===
    'b19645fdba6ccca36b5fa4cde88b6aad9cafc0ebf4b417b97146f14ada3617d0','knee-local');
  return Object.freeze(steps);
}

// Match the actual immutable objects produced for this key, even on equal-valued return rows.
function wire(rows,clock,steps) {
  function advance(i,t,role127,world40) {
    need(arguments.length===4 && Number.isInteger(i) && i>=0 && i<rows.length,'key-arguments');
    const row = rows[i];
    need(t===clock[i].t && row.pose.time===t && row.pose.index===i && row.pose.u===0 &&
      row.pose.held===(i===285),'key-time');
    need(role127===row.q && role127.slot===127 && role127.side==='L' && role127.body==='pelvis','role-127');
    need(world40===row.child && Object.isFrozen(world40.elements),'computed-40');
    const out = steps[i].compose(world40);
    need(out.local===steps[i].local && out.anchor.every((x,j)=>Object.is(x,world40.elements[j])),'knee-input');
    return out.child;
  }
  const keys = Object.freeze(rows.map((r,i)=>Object.freeze([
    r.sacrum.elements,r.q.world.elements,r.p.world.elements,r.child.elements,
    advance(i,clock[i].t,r.q,r.child)
  ])));
  return Object.freeze({keys,advance});
}

export async function forecast(profile,folder) {
  need(arguments.length===2 && [profile,folder].every(s=>typeof s==='string' && s.length),'profile-required');
  for (const [file,pin] of Object.entries(versions)) {
    need(sha(readFileSync(new URL(file,import.meta.url)))===pin,'module-version');
  }
  const hip = await hipForecast(profile,folder);
  verifyHip(hip);
  const {clock,rows} = hip;
  need(hip.reportSha256==='98c35981f34ad4f8ef6ced9d0e61064fe2e3fe723c6e09f68335e636e5843f21' &&
    rows.length===571 && rows.every((r,i)=>r.child===hip.children[i] && r.p.slot===128 &&
      r.p.side==='R' && Object.isFrozen(r.sacrum.elements) && Object.isFrozen(r.q.world.elements)),
    'hip-source');
  const steps = await knees(folder,clock);
  const {keys,advance} = wire(rows,clock,steps);
  const samples = await sample(clock,keys);
  need(rows.every((r,i)=>samePose(r.pose,samples[i].pose)),'driver-clock');
  const bySlot = Object.freeze(Object.fromEntries(slots.map((id,j)=>[id,trackHash(keys.map(k=>k[j]))])));
  const report = Object.freeze({scope:'conditional-left-chain',status:'unregistered',slots,
    hipBase:'648c168a6640bb4516b30a06d9a83daa87b62373',kneeBase:'bbadb1abeefa09a558b432fa77afaa97e8b9602d',
    hipSourceSha256:versions['../engine-01-a-left-hip/source.mjs'],
    kneeSourceSha256:versions['../engine-01-a-left-knee/left.mjs'],
    hipReportSha256:hip.reportSha256,profileFields:hip.report.fieldsSha256,clockSha256:CLOCK,
    producer:hip.report.producer,orientationSha256:hip.report.orientationSha256,
    external:'right lower orientation and right knee relative pose',kneeLocalSha256:trackHash(steps.map(s=>s.local)),
    keys:keys.length,worldMidpoints:570,worldProbes:8,seekOrders:3,seekQueries:samples.length*3,
    queryTimesSha256:doubles(samples.map(s=>s.pose.time)),
    bySlot,keySha256:trackHash(keys.flat()),sampleSha256:trackHash(samples.slice(571).flatMap(s=>s.world)),
    root:'UNKNOWN',nativeLeftMount:'UNKNOWN',registeredFK:0,intermediateFK:0,verdict:null});
  const result = Object.freeze({hip,keys,advance,samples,report,reportSha256:sha(JSON.stringify(report))});
  issued.set(result,steps);
  return result;
}

// Only after sealing. Counterfactuals use the identical gate; none can issue a forecast.
export async function diagnostics(chain) {
  need(arguments.length===1,'diagnostic-arguments');
  verify(chain);
  const {controls} = await import('./controls.mjs');
  return controls(chain,issued.get(chain),wire);
}
