// Pure keyed operations only. A value returned from here cannot authorize
// export. Only inlet.mjs can obtain both authenticated inputs and seal bytes.
import {Matrix4} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {bindRig,composeMatrixPose} from '../../motion-core/kinematics.mjs';
import {checkBank} from '../engine-01-a-par-body/bank.mjs';
import {route} from '../engine-01-a-par-body/join.mjs';
import {all,freeze,instant,need} from '../engine-01-a-par-body/contract.mjs';
import {describeSlots} from '../engine-01-a-upper-integration/channels.mjs';
import {applyWorldKey} from '../engine-01-a-routing18/world-key.mjs';
import {checkRows,COUPLED_BYTES,COUPLED_SHA} from './decoder.mjs';
import {checkClocks} from './binding.mjs';

const identity=new Matrix4().toArray();
const same=(a,b)=>a.every((x,i)=>x===b[i]);
const separate=['L.C','L.S','L.H','R.C','R.S','R.H'];
const arms=['L','R'].flatMap(s=>['C','S','H','radius','ulna','K'].map(k=>s+'.'+k));
const rig=bindRig(arms.map(id=>({id,restWorld:identity})));

// shoulder_coupled.py:235–246, rotation rows and determinant, in addition
// to the core validity checks. No projection back to SO(3) or axis fitting.
function rigid(a) {
  const m=new Matrix4().fromArray(a);
  need(a[3]===0 && a[7]===0 && a[11]===0 && a[15]===1 &&
    Math.abs(m.determinant()-1)<1e-9,'world-layout');
  for (let i=0;i<3;i++) for (let j=i;j<3;j++) {
    const d=a[i]*a[j]+a[i+4]*a[j+4]+a[i+8]*a[j+8];
    need(Math.abs(d-Number(i===j))<1e-9,'world-rigidity');
  }
}

export function layout(bank) {
  checkBank(bank);
  const bottom=[],upper=[];
  for (const [k,owner] of bank.roles) (owner==='conditioned'?bottom:upper).push(k);
  const columns=route(bottom,upper);
  const map=describeSlots(upper);
  const names=Array.from(new Set(map.columns));
  need(!map.active && map.requiredBytes===COUPLED_BYTES && map.requiredSha256===COUPLED_SHA &&
    names.length===18 && arms.every(id=>names.includes(id)),'route-binding');
  return freeze({columns,map,bottom:freeze(bottom),upper:freeze(upper),names:freeze(names)});
}

// Check the actual nested field by reference before any products. A swap
// of two equally valued JSON arrays must still fail at this boundary.
export function checkPorts(delta,ports,names) {
  need(Object.keys(ports).length===18 && names.every(id=>Object.hasOwn(ports,id)) &&
    new Set(Object.values(ports)).size===18,'port-coverage');
  for (const id of names) {
    const [group,part]=id.split('.');
    need(ports[id]===(part?delta[group][part]:delta[group]),'port-identity');
  }
}

export function validateRows(clock,frames,names) {
  checkRows(clock,frames);
  const rows=frames.map((row,i)=>{
    const ports={};
    for (const [root,value] of Object.entries(row.delta)) {
      if (Array.isArray(value)) ports[root]=freeze(value);
      else for (const [part,m] of Object.entries(value)) ports[root+'.'+part]=freeze(m);
    }
    checkPorts(row.delta,ports,names);
    for (const id of names) {
      const m=ports[id];
      rigid(m);
      if (i===0) need(m.every((x,j)=>Math.abs(x-identity[j])<=1e-9),'world-closure');
    }
    // checkRows runs the core for the six central groups. All twelve side
    // matrices now enter the same core guard, with no inferred anatomy.
    const pose=composeMatrixPose(rig,arms.map(id=>[id,ports[id]]));
    need(pose.status==='solved' && arms.every(id=>same(pose.world.get(id).elements,ports[id])),
      'arm-rigid');
    return freeze({time:freeze(instant(row)),ports:freeze(ports)});
  });
  for (let i=0;i<285;i++) {
    need(names.every(id=>same(rows[i].ports[id],rows[570-i].ports[id])),'world-return');
  }
  // par_coupled.py:74–76. Do not impose inequality on H/radius/ulna/K or T/L1.
  need(separate.every(id=>rows.some(({ports})=>!same(ports[id],ports.T))),'missing-relative');
  return freeze(rows);
}

export async function project(bank,frames) {
  const base=layout(bank);
  await checkClocks(bank.frames);
  const rows=validateRows(bank.frames,frames,base.names);
  await checkClocks(rows.map(r=>r.time));
  const changed=new Set();
  const keys=bank.frames.map((a,i)=>{
    const key=applyWorldKey(base,a,rows[i]);
    for (const k of base.bottom) need(key.matrices[k]===a.matrices[k],'protected-key');
    for (const k of base.upper) {
      need(key.matrices[k]!==a.matrices[k],'upper-writer');
      if (!same(key.matrices[k],a.matrices[k])) changed.add(base.map.columns[base.columns[k].j]);
    }
    return key;
  });
  need(base.names.every(id=>changed.has(id)),'unchanged-group');
  need(all.every(k=>same(keys[0].matrices[k],keys[570].matrices[k])),'cycle-open');
  return freeze({kind:'unsealed-world-keys/1',base,keys:freeze(keys)});
}
