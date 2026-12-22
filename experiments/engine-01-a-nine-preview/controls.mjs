// Isolated synthetic mutations on working views, never on the source files.
import {openDemo,controlDemo,indices} from './comparison.mjs';
import {audit} from './audit.mjs';
import {foot} from './nine.mjs';
import {queries} from '../engine-01-a-left-preview/chain-view.mjs';
import {need} from '../engine-01-a-left-hip/basis.mjs';

const equal=(a,b)=>a.elements.every((x,j)=>Object.is(x,b.elements[j]));
async function refusal(code,action) {
  try {await action();}
  catch (err) {if (err.message===code) return code;throw err;}
  throw new Error('missed-'+code);
}

export async function controls() {
  need(!arguments.length,'demo-only');
  const p=await openDemo();
  let shifted;
  try {
    shifted=await controlDemo('shift');
    let count=0,maxShiftErrorMm=0,minStaleMm=Infinity;
    const moved=[21,22,...foot];
    for (const t of queries(p.drive.frames)) {
      const a=p.seek(t), b=shifted.seek(t);
      need(a.index===b.index && a.u===b.u && a.held===b.held,'control-clock');
      need(indices.every(i=>equal(p.left[i].matrixWorld,shifted.left[i].matrixWorld)),'control-left');
      need(indices.every(i=>moved.includes(i) || equal(p.right[i].matrixWorld,shifted.right[i].matrixWorld)),
        'control-context');
      for (const i of moved) {
        const baseline=p.right[i].matrixWorld.elements, changed=shifted.right[i].matrixWorld.elements;
        need(changed.every((v,j)=>j===12 || v===baseline[j]),'control-components');
        maxShiftErrorMm=Math.max(maxShiftErrorMm,Math.abs((changed[12]-baseline[12])*1000-10));
        if (foot.includes(i)) minStaleMm=Math.min(minStaleMm,1000*Math.abs(changed[12]-
          shifted.left[i].matrixWorld.elements[12]));
      }
      count++;
    }
    need(count===1149 && maxShiftErrorMm<1e-9 && minStaleMm>9.999999,'stale-foot');
    const equalReplay={},staleReplay={};
    for (const i of foot) {
      for (const t of [2,2.25,2.500001,1.123456]) {
        const hit=p.seek(t);
        // Force exact numeric equality just in the two demo consumers.
        p.left[i].matrix.copy(p.right[i].matrix);
        p.data.scene.updateMatrixWorld(true);
        p.right[i].matrix.copy(p.left[i].matrix);
        p.scene.updateMatrixWorld(true);
        need(equal(p.left[i].matrixWorld,p.right[i].matrixWorld),'control-equality');
        equalReplay[i]=await refusal('foot-write-'+i,()=>p.verify(hit));
      }
      const held=shifted.seek(2.25);
      shifted.right[i].matrix.copy(shifted.left[i].matrix);
      shifted.scene.updateMatrixWorld(true);
      staleReplay[i]=await refusal('foot-write-'+i,()=>shifted.verify(held));
    }
    const hit=p.seek(2.5);
    p.right[21].matrix.elements[12]+=.01;
    p.scene.updateMatrixWorld(true);
    const late21=await refusal('parent-write',()=>p.verify(hit));
    const rejected={};
    for (const variant of ['no-mirror','wrong-parent']) {
      const broken=await controlDemo(variant);
      try {
        p.seek(2);
        broken.seek(2);
        if (variant==='wrong-parent') need(equal(broken.right[23].matrix,p.right[23].matrix) &&
          !equal(broken.right[24].matrix,p.right[24].matrix),'wrong-branch-control');
        rejected[variant]=await refusal('comparison',()=>audit(broken));
      } finally {broken.dispose();}
    }
    return {kind:'synthetic-controls',count,shiftMm:10,maxShiftErrorMm,minStaleMm,
      equalReplay,equalWriteChecks:12,staleReplay,late21,rejected,seek2BKeys:0};
  } finally {
    p.dispose();
    shifted?.dispose();
  }
}
