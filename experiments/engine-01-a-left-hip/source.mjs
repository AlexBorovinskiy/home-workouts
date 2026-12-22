// The target is outside this module. All transport bases are fixed before the first par key.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {weldSolver} from '../engine-01-a-offline-player/weld.mjs';
import {worldPlayback} from '../engine-01-a-offline-player/importer.mjs';
import {CLOCK,doubles,sha,source} from './input.mjs';
import {error,fixed,inverse,linear,mul,need,originMm,parent,rightLocal,transport} from './basis.mjs';

const matrix = cols => new T.Matrix4().fromArray(cols);
const vec = a => new T.Vector3().fromArray(a);
const mirror = new T.Matrix4().makeScale(1,1,-1);
const issued = new WeakSet();
export function verify(forecast) {
  need(issued.has(forecast),'unsealed-forecast');
}

// Only the final world keys are sampled. This never interpolates joint motion.
export function playback(clock,worlds) {
  const mesh = {matrix:new T.Matrix4()};
  const player = worldPlayback(T,[mesh],clock.map((k,i)=>({...k,matrices:[worlds[i].elements]})));
  const at = t=>{
    const hit = player.seek(t), hold = t>=2 && t<=2.5;
    need(hit.time===t && hit.held===hold && (!hold ||
      (hit.index===285 && hit.u===0 && mesh.matrix.equals(worlds[285]))),'hold');
    if (t>2.5 && t<clock[286].t) need(hit.u===(t-2.5)/(clock[286].t-2.5),'hold-release');
    return fixed(mesh.matrix.clone());
  };
  return Object.freeze([
    ...clock.slice(1).map((k,i)=>at((clock[i].t+k.t)/2)),
    ...[1.999999,2.000001,2.25,2.499999,2.5,2.500001,2.55,(2.5+clock[286].t)/2].map(at)
  ]);
}

export async function forecast(profile,folder) {
  need(arguments.length===2,'source-arguments');
  const {driver,f,placedL,stance,keys,orientationSha256} = await source(profile,folder);
  const weld = await weldSolver();
  const mount = weld(new T.Matrix4()).world;
  // Exact frame conversion, not a fit to motion. At the reference:
  // W107* = A S_donor, Wbody* = W107* K, P* = Q* = A placed.
  const toSerialized = placed=>mul(inverse(mount),inverse(matrix(f.donorSacrum)),matrix(placed));
  const H_R = toSerialized(f.pelvisPlaced), H_L = toSerialized(placedL);
  const bodyRef = weld(driver.reference).world;
  const right = parent('R',mul(bodyRef,H_R)), left = parent('L',mul(bodyRef,H_L));
  const pivot = vec(f.socketM);
  const socket = pivot.clone().applyMatrix4(inverse(matrix(f.pelvisRest)));
  const D = fixed(rightLocal(right,socket,pivot,new T.Vector3(),stance.u));
  const link = transport(right,left,D,mirror,mirror);
  const F = fixed(mul(right.world,D)), G = fixed(mul(left.world,link.leftMount));
  const reference = Object.freeze({right,left,D,F,G,link});
  need(error(G,mul(mirror,F,mirror))<1e-12,'reference-change');

  const baseSide = vec(f.r5RightM).sub(vec(f.r5MidM));
  const fromReference = inverse(linear(right.world));
  let maxBasis=0,maxCenterMm=0,maxSideMm=0;
  const rows = Object.freeze(keys.map((k,i)=>{
    const {pose,sacrum,pelvis} = driver.solve(driver.sample(k.t),k.t);
    need(pose.index===i && pose.time===k.t && pose.u===0 && pose.held===(i===285) &&
      pose.depth===k.pelvisDropMm,'exact-driver-key');
    const p = parent('R',mul(pelvis,H_R)), q = parent('L',mul(pelvis,H_L));
    // Offset of the right centre relative to the bilateral midpoint. Preserve even the
    // small lateral variation. No translation of either femur enters the calculation.
    const inherited = baseSide.clone().applyMatrix4(mul(linear(p.world),fromReference));
    const d = vec(k.center).sub(vec(f.drive[i].midM)).sub(inherited);
    need(Math.abs(d.x)<1e-12 && Math.abs(d.y)<1e-12,'side-axis');
    const local = fixed(rightLocal(p,socket,pivot,d,k.u));
    const child = link.solve(q,local);
    // Diagnostics only. Never update C, the socket or the mount from these quantities.
    maxBasis = Math.max(maxBasis,error(mul(q.world,link.C),mul(mirror,p.world)));
    const expectedCenter = vec(k.center).applyMatrix4(mirror);
    const placedCenter = pivot.clone().applyMatrix4(mirror).applyMatrix4(child);
    maxCenterMm = Math.max(maxCenterMm,1000*placedCenter.distanceTo(expectedCenter));
    maxSideMm = Math.max(maxSideMm,1000*d.length());
    // Keep the exact driver output for downstream links. No second stream or resampling.
    return Object.freeze({pose,sacrum,p,q,local,child});
  }));
  need(maxBasis<1e-12 && maxCenterMm<1e-9,'source-closure');
  const clock = driver.clock;
  const children = Object.freeze(rows.map(r=>r.child)), samples = playback(clock,children);
  const hash = ms=>doubles(ms.flatMap(m=>m.elements));
  const hashes = Object.freeze({basisSha256:hash([link.C]),mountSha256:hash([link.leftMount]),
    parentSha256:hash(rows.map(r=>r.q.world)),childSha256:hash(children),sampleSha256:hash(samples)});
  const report = Object.freeze({scope:'conditional-left-baked-femur',status:'unregistered',
    producer:'52660aa992b9c9d488b968d9b26e6b4e219cdadf',external:'bones_right.femur:3x3',
    orientationSha256,fieldsSha256:driver.inputSha,clock:CLOCK,hashes,keys:children.length,
    worldPlaybackOnly:samples.length,maxBasis,maxCenterMm,maxSideMm,
    parentChangeVsDiagonal:error(link.C,mirror),weldToSerializedOriginMm:originMm(bodyRef,right.world),
    namedParent:'pelvis',leftInstance:127,childInstance:40,nativeLeftMount:'UNKNOWN',
    parent40:'UNKNOWN',root:'UNKNOWN',registeredFK:0,intermediateFK:0,verdict:null});
  const result = Object.freeze({clock,reference,rows,children,samples,report,reportSha256:sha(JSON.stringify(report))});
  issued.add(result);
  return result;
}
