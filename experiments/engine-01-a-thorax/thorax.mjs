// Diagnostic par baseline. No seek2 poses or coupled corrections are inputs.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {bindRig, composeMatrixPose} from '../../motion-core/kinematics.mjs';
import {clockDigest, digest} from '../engine-01-a-offline-player/archive.mjs';
import {worldPlayback, worldSampler} from '../engine-01-a-offline-player/importer.mjs';

export const SOURCE_SHA = '513f0977c8f4a2e9a964a66838d2e46fb52bbc3e690935e6dc26490cdaff7eb6';
export const CLOCK_SHA = 'b77da7556469667d4b1221ef7d1b88c0cb2758b0534754010e0dd5ed893dfeb3';
export const PATH = Object.freeze([107, 106, 105, 104, 103, 102, 111]); // S1 boundary … L1 → T12
export const CHEST = Object.freeze([...range(108,119), ...range(135,159)]);
export const SLOTS = Object.freeze([...range(102,106), ...CHEST]);

function range(lo, hi) {
  return Array.from({length:hi-lo+1}, (_,i)=>lo+i);
}
export function need(ok, code) {
  if (!ok) throw new Error(code);
}
function fixed(m) {
  need(m.elements.every(Number.isFinite),'nonfinite-pose');
  Object.freeze(m.elements);
  return Object.freeze(m);
}
const shift = ([x,y,z=0], sign=1) => new T.Matrix4().makeTranslation(sign*x,sign*y,sign*z);
const turn = radians => new T.Matrix4().makeRotationZ(radians);
const rad = T.MathUtils.degToRad;

// 368d3b45 c07s/build.py:21–31, 72–79. The trunk pivot uses the exported L1,
// not a fitted end point. Each lumbar frame is based at the start of its segment.
function frames(row, geometry) {
  const links = [{at:row.mid, pitch:rad(row.pitch)}];
  let [x,y] = row.s1, angle = Math.atan2(...geometry.direction) + rad(row.pitch);
  for (const step of row.levels) {
    angle += rad(step);
    links.push({at:[x,y], pitch:angle});
    x += geometry.length/5 * Math.sin(angle);
    y += geometry.length/5 * Math.cos(angle);
  }
  need(links.length === 6 && Math.hypot(x-row.l1[0],y-row.l1[1]) < 1e-12, 'lp2-chain');
  links.push({at:row.l1, pitch:rad(row.up)});
  return links;
}

export async function createThoraxSource(bytes) {
  need(arguments.length === 1 && bytes instanceof Uint8Array, 'one-source');
  const raw = new Uint8Array(bytes);
  need(await digest(raw) === SOURCE_SHA, 'source-identity');
  const input = JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(raw));
  const {placement, clock, drive} = input;
  need(input.units === 'm,deg,s' && input.layout === 'column-major' &&
    input.axes === '+X forward,+Y up,+Z right','frame-convention');
  need(clock.length === 571 && drive.length === 571 && await clockDigest(clock) === CLOCK_SHA,'clock');
  const name = slot => placement[slot].label;
  need(PATH.map(name).join('/') ===
    'sacrum/lumbar5/lumbar4/lumbar3/lumbar2/lumbar1/thoracic12','link-order');
  const timeline = worldPlayback(T,[],clock); // Timing only. No recorded matrices.
  const interpolate = worldSampler(T);
  const reference = frames(input.reference,input);
  const placementMatrix = slot => new T.Matrix4().fromArray(placement[slot].world);
  const basis = PATH.map((slot,i)=>shift(reference[i].at,-1).multiply(placementMatrix(slot)));
  const inverse = basis.map(m=>m.clone().invert());
  const t12inv = placementMatrix(111).invert();
  const mounts = CHEST.filter(k=>k!==111).map(k=>[k,t12inv.clone().multiply(placementMatrix(k))]);
  const ids = Object.freeze(Object.fromEntries(SLOTS.map(k=>[k,placement[k].id])));
  // Identity binds pass the complete local transforms through the matrix core.
  // The c05 placements above are transport references, never anatomical neutrals.
  const rig = bindRig(PATH.map((slot,i)=>({id:name(slot), parentId:i ? name(PATH[i-1]) : null,
    restWorld:new T.Matrix4().toArray()})));

  function key(index) {
    const links = frames(drive[index],input);
    const angles = links.map((link,i)=>reference[i].pitch-link.pitch);
    const anchor = shift(links[0].at).multiply(turn(angles[0])).multiply(basis[0]);
    const deltas = new Map([[name(107),anchor.toArray()]]);
    const locals = {};
    for (let i=1; i<PATH.length; i++) {
      // G_i = T(at_i) R_i. L_i = B_parent^-1 G_parent^-1 G_i B_i.
      const parent = links[i-1].at;
      const distance = [0,1,2].map(j=>(links[i].at[j] ?? 0)-(parent[j] ?? 0));
      const local = inverse[i-1].clone().multiply(turn(-angles[i-1]))
        .multiply(shift(distance)).multiply(turn(angles[i])).multiply(basis[i]);
      locals[PATH[i]] = fixed(local);
      deltas.set(name(PATH[i]),local.toArray());
    }
    const solved = composeMatrixPose(rig,deltas);
    need(solved.status === 'solved' && solved.world.size === PATH.length,'core');
    const world = {};
    for (const slot of PATH.slice(1)) world[slot] = fixed(solved.world.get(name(slot)));
    for (const [slot,mount] of mounts) world[slot] = fixed(world[111].clone().multiply(mount));
    return {world:Object.freeze(world), locals:Object.freeze(locals), anchor:fixed(anchor)};
  }

  function sample(time) {
    need(arguments.length === 1 && Number.isFinite(time) && time >= 0 && time <= timeline.end, 'time');
    const pose = timeline.seek(time), a = key(pose.index);
    if (pose.u === 0) {
      const mode = clock[pose.index].t === time ? 'key' : 'hold';
      return Object.freeze({...pose, mode, ...a});
    }
    // Preserve the original per-instance world interpolation after the key solve.
    // A rigid T12 attachment at interpolated times would alter the player convention.
    const b = key(pose.index+1), world = {};
    for (const slot of SLOTS) {
      world[slot] = fixed(interpolate(new T.Matrix4(),a.world[slot].elements,b.world[slot].elements,pose.u));
    }
    return Object.freeze({...pose,mode:'world-interpolation',world:Object.freeze(world),locals:null,anchor:null});
  }

  const {builder,lp2,r5,c05,table} = input;
  const provenance = Object.freeze({builder,lp2,r5,c05,table,clock:CLOCK_SHA,source:SOURCE_SHA});
  return Object.freeze({scope:'par-base', status:'unregistered', provenance, ids, sample,
    clock:Object.freeze(clock.map(Object.freeze)), registeredFK:0, intermediateFK:0, seek2BKeys:0});
}
