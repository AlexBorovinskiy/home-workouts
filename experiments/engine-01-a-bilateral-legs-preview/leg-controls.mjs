// Disposable synthetic counterfactuals. No file, profile or B argument.
import {Matrix4} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {need,error} from '../engine-01-a-left-hip/basis.mjs';
import {openDemo,faultDemo} from './leg-view.mjs';
import {connect,distribute} from './right-links.mjs';
import {added} from './leg-roles.mjs';
import {robotMount,robotCommands} from './leg-robot.mjs';
import {observers} from './leg-audit.mjs';

function refuse(code,fn) {
  try {fn();}
  catch (e) {if (e.message===code) return; throw e;}
  throw Error('missed-'+code);
}
function transfer(p) {
  const clock=p.drive.frames;
  const tibia={matrix:new Matrix4()},femur={matrix:new Matrix4()};
  const commands=robotCommands(clock);
  const solve=connect(robotMount,commands,clock,tibia,femur);
  // Perturb the incoming local in its own parent's X direction for 2
  // and 3. For 4 perturb the finished representative at the display edge.
  function perturb(j) {
    const rows=commands.map(row=>Object.freeze(row.map((a,i)=>{
      if (j!==i) return a;
      const b=a.slice();
      b[12]+=.01;
      return Object.freeze(b);
    })));
    return connect(robotMount,Object.freeze(rows),clock,tibia,femur);
  }
  const moved={2:perturb(0),3:perturb(1)};
  let checks=0,maxErrorMm=0;
  for (const {t} of clock) {
    const hit=p.seek(t);
    tibia.matrix.copy(p.right[0].matrix);
    femur.matrix.copy(p.right[19].matrix);
    refuse('leg-provider',()=>solve(hit,p.right[0],femur));
    refuse('leg-provider',()=>solve(hit,tibia,p.right[19]));
    refuse('leg-clock',()=>solve({...hit,index:(hit.index+1)%571},tibia,femur));
    for (const parent of [0,19,2,3,4]) {
      const anchor=parent===0?tibia:parent===19?femur:null;
      const original=anchor?.matrix.elements[12];
      if (anchor) anchor.matrix.elements[12]+=.01;
      const row=(moved[parent]??solve)(hit,tibia,femur);
      const direction=moved[parent]?p.right[parent===2?0:2].matrix.elements:[1,0,0];
      if (anchor) anchor.matrix.elements[12]=original;
      distribute(n=>row[n],(n,value)=>{
        const changed=parent===0?n!==20:parent===19?n===20:n>=parent && n<=18;
        const placed=value.clone();
        if (parent===4 && n===4) placed.elements[12]+=.01;
        const expected=p.right[n].matrix.clone();
        if (changed) for (let k=0;k<3;k++) expected.elements[12+k]+=.01*direction[k];
        maxErrorMm=Math.max(maxErrorMm,1000*error(placed,expected));
        need(error(placed,expected)<1e-12 && (error(placed,p.left[n].matrix)>1e-8)===changed,
          'wrong-branch-'+parent);
        checks++;
        return placed;
      });
    }
  }
  return {keys:571,checks,maxErrorMm};
}

function equalWrites(p) {
  let rejected=0;
  for (const t of [0,1.787301,2,2.25,2.5,2.500001,4.5]) {
    for (const n of [0,19,...added.map(r=>r.slot)]) {
      const hit=p.seek(t),m=p.right[n].matrix;
      // Even an exact equal-valued second write, followed by a fresh world
      // update, cannot pass as an original result from the current event.
      m.copy(m.clone());
      p.scene.updateMatrixWorld(true);
      refuse('late-write-'+n,()=>p.verify(hit));
      rejected++;
    }
  }
  const old=p.seek(2.25);
  p.seek(2.25);
  refuse('stale-time',()=>p.verify(old));
  return rejected;
}

export function floorControls(pair) {
  const readers=observers(pair);
  const saved=pair.pose.time;
  let probes=0;
  for (const t of [0,2.25,4.5]) for (const side of ['L','R']) for (const heel of [true,false]) {
    pair.seek(t);
    const group=side==='L'?pair.distal:pair.rightDistal;
    const other=side==='L'?'R':'L';
    const before=readers[other]();
    for (const n of heel?[group[0]-1]:group) pair.right[n].matrixWorld.elements[13]+=.01;
    const a=readers[side](), b=readers[other]();
    need(Object.keys(b).every(k=>b[k]===before[k]) &&
      Object.keys(a).every(k=>Math.abs(a[k]-((k==='heel')===heel?10:0))<1e-8),'floor-separation');
    probes++;
  }
  pair.seek(saved);
  return probes;
}

async function wrong(variant,first) {
  const pair=await faultDemo(variant);
  try {
    let end=0,inside=0;
    for (const t of [0,2,2.25,2.5,4.5]) {
      const h=pair.seek(t), delta=error(pair.right[first].matrix,pair.left[first].matrix);
      if (h.held) {
        need(delta>1e-8,'fault-not-detected');
        inside=Math.max(inside,delta);
      } else end=Math.max(end,delta);
      need([0,1,19,21,41].every(i=>error(pair.right[i].matrix,pair.left[i].matrix)<1e-8),
        'fault-leak');
    }
    need(end<1e-8,'control-ends');
    return {variant,first,end,inside};
  } finally {pair.dispose();}
}

export async function controls() {
  need(!arguments.length,'robot-only');
  const p=await openDemo();
  try {
    const shifts=transfer(p);
    const equal=equalWrites(p);
    const floor=floorControls(p);
    const faults=[];
    for (const [v,n] of [['wrong-side',2],['fixed-transfer',3],['fixed-radius',20]])
      faults.push(await wrong(v,n));
    return {kind:'demo',shifts,equal,floor,faults,seek2BKeys:0};
  } finally {p.dispose();}
}
