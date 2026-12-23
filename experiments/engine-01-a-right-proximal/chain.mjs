// Diagnostic only. No world target, UI or private producer-factor API here.
import {Matrix4,Vector3} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {bindRig,composeMatrixPose} from '../../motion-core/kinematics.mjs';
import {donorLink} from '../engine-01-a-pelvis-femur/body.mjs';
import {need,mul,fixed} from '../engine-01-a-left-hip/basis.mjs';
import {sha} from '../engine-01-a-left-hip/input.mjs';
import {sample,samePose} from '../engine-01-a-left-chain/timeline.mjs';
import {inputs,pins,track} from './inputs.mjs';

export const slots=Object.freeze([128,19,0]);
const issued=new WeakMap();
const digest=report=>sha(JSON.stringify(report));
const max=(rows,fn)=>Math.max(...rows.map(fn));
const eye=new Matrix4().toArray();

// The full relative transform already includes placement. Identity is the
// algebraic pass-through in this two-node call, never a donor neutral.
const rig=bindRig([{id:'femur-r',restWorld:eye},{id:'tibia-r',parentId:'femur-r',restWorld:eye}]);
need(rig.byId.size===2 && !rig.joints.size &&
  rig.byId.get('tibia-r').parent===rig.byId.get('femur-r'),'knee-parent');

function rowsFor({driver,H,roles,commands}) {
  return Object.freeze(driver.clock.map(({t,pelvisDropMm},i)=>{
    const {pose,pelvis}=driver.solve(driver.sample(t),t);
    need(pose.index===i && pose.time===t && pose.u===0 && pose.held===(i===285) &&
      pose.depth===pelvisDropMm,'driver-key');
    // Distinct role objects even when the authenticated placements coincide.
    const role=id=>Object.freeze({id,world:fixed(mul(pelvis,H))});
    return Object.freeze({pose,pelvis,right:role(roles.R),left:role(roles.L),command:commands[i]});
  }));
}

// Same wiring in the real solve and the displaced-role controls. Only
// forecast() can issue a sealed result. The current 19 is consumed once.
function wire(rows,roles,ref) {
  const solveHip=donorLink(ref);
  let pending;
  function hip(i,t,parent) {
    pending=undefined;
    const k=rows[i];
    need(arguments.length===3 && Number.isInteger(i) && k && k.pose.time===t &&
      k.pose.index===i && k.pose.u===0,'hip-time');
    need(parent===k.right && parent.id===roles.R && parent.id.slot===128 &&
      parent.id.side==='R' && parent!==k.left && Object.isFrozen(parent.world.elements),'pelvis-role');
    const {rotation,sideChange,center}=k.command;
    const out=solveHip({pelvisWorld:parent.world,rotation,sideChange,center});
    pending={i,t,out};
    return out.bakedWorld;
  }
  function knee(i,t,current19) {
    const item=pending;
    pending=undefined;
    need(arguments.length===3 && item && item.i===i && item.t===t &&
      current19===item.out.bakedWorld && Object.isFrozen(current19.elements),'current-19');
    const local=rows[i].command.local;
    const pose=composeMatrixPose(rig,new Map([['femur-r',current19.elements],['tibia-r',local]]));
    need(pose.status==='solved' && pose.world.size===2 &&
      pose.world.get('femur-r').equals(current19),'knee-anchor');
    return fixed(pose.world.get('tibia-r'));
  }
  const links=Object.freeze(rows.map(({pose,right},i)=>{
    const femur=hip(i,pose.time,right), result=pending.out;
    const tibia=knee(i,pose.time,femur);
    return Object.freeze({femur,tibia,result});
  }));
  return Object.freeze({hip,knee,links});
}

function hashes(keys,samples) {
  return Object.freeze({
    bySlot:Object.freeze(Object.fromEntries(slots.map((n,j)=>[n,track(keys.map(k=>k[j]))]))),
    keys:track(keys.flat()),samples:track(samples.slice(571).flatMap(r=>r.world)),
    times:track(samples.map(s=>[s.pose.time]))
  });
}

export function verify(chain) {
  need(issued.has(chain),'forecast-required');
  need(chain.reportSha256===digest(chain.report) &&
    digest(hashes(chain.keys,chain.samples))===digest(chain.report.hashes),'forecast-change');
}

export async function forecast(profile,lower) {
  need(arguments.length===2,'source-arguments');
  const source=await inputs(profile,lower);
  const {driver,roles,ref,commands}=source;
  const rows=rowsFor(source), clock=driver.clock;
  const local=track(commands.map(k=>k.local)), offsets=track(commands.map(k=>k.sideChange));
  need(local==='f15aa1fc6956e61e27f3c5b72ee402bc02daaf7230922e3b4a84b07c348fbd40' &&
    offsets==='b398fa4a230fa07fb657467637be600d92a64f3f0c50c8c7557b0874a9afb9ba','input-commands');
  const {hip,knee,links}=wire(rows,roles,ref);
  const keys=Object.freeze(links.map(({femur,tibia},i)=>
    Object.freeze([rows[i].right.world.elements,femur.elements,tibia.elements])));
  const samples=await sample(clock,keys);
  need(rows.every((k,i)=>samePose(k.pose,samples[i].pose)) && samples.length===1149 &&
    keys[0].every((a,j)=>a.every((v,n)=>Object.is(v,keys[570][j][n]))),'timeline-return');
  const sums=hashes(keys,samples);
  need(sums.bySlot[128]===pins.role128 && samples.filter(s=>s.pose.held).length===6,'parent-or-hold');
  const socket=new Vector3(...ref.p);
  const weldedGap=({right,pelvis})=>1000*socket.clone().applyMatrix4(right.world)
    .distanceTo(socket.clone().applyMatrix4(pelvis));
  const report=Object.freeze({
    scope:'conditional-right-proximal',status:'unregistered',pins,slots,
    pelvisRole:'pelvis/R',pelvisBasis:'closed-bilateral-r',sourceScope:driver.provenance.scope,
    fields:driver.inputSha,completeArchives:false,clock:driver.clock.length,
    hip:'CT + external right lower 3x3',knee:'full relative right lower',local,offsets,
    units:'m',layout:'Float64LE column-major',keys:571,midpoints:570,probes:8,
    orders:3,seeks:3447,held:6,worldPlaybackOnly:578,returned:true,hashes:sums,
    maxCTClosureMm:max(links,s=>s.result.pivotMm),maxCenterGapMm:max(links,s=>s.result.sourceCenterGapMm),
    maxOrientationError:max(links,s=>s.result.orientationError),maxWeldToRoleAtSocketMm:max(rows,weldedGap),
    movingKneeTranslations:new Set(commands.map(k=>JSON.stringify(k.local.slice(12,15)))).size,
    root:'UNKNOWN',N128:'UNKNOWN',parent19:'UNKNOWN',producerFactors:false,
    independentOrientation:false,registeredFK:0,intermediateFK:0,verdict:null
  });
  const reportSha256=digest(report);
  // Source-only run on Node 22.16.0 and 24.22.3 before either comparison.
  need(reportSha256==='0d1c08dcf3c8336d208c1f86a9765bcae836d5d010bd748915b2c0ac83069388',
    'forecast-identity');
  const result=Object.freeze({clock,keys,samples,report,reportSha256,hip,knee,
    right:Object.freeze(rows.map(r=>r.right))});
  issued.set(result,{source,rows,links});
  verify(result);
  return result;
}

// Counterfactual data stays outside the sealed predictions.
export async function diagnostics(chain) {
  verify(chain);
  const {controls}=await import('./controls.mjs');
  const result=controls(chain,issued.get(chain),wire);
  verify(chain);
  return result;
}
