// Node-only checks of the integrated view. No user input or archive access.
import {openDemo,shiftedDemo,indices} from './comparison.mjs';
import {audit} from './audit.mjs';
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
    shifted=await shiftedDemo();
    let count=0,maxShiftErrorMm=0,minStaleMm=Infinity;
    for (const time of queries(p.drive.frames)) {
      const a=p.seek(time), b=shifted.seek(time);
      need(a.index===b.index && a.u===b.u && a.held===b.held,'control-clock');
      need(indices.every(i=>equal(p.left[i].matrixWorld,shifted.left[i].matrixWorld)),'control-left');
      need(indices.every(i=>i===21 || i===22 ||
        equal(p.right[i].matrixWorld,shifted.right[i].matrixWorld)),'control-context');
      for (const i of [21,22]) {
        const baseline=p.right[i].matrixWorld.elements, changed=shifted.right[i].matrixWorld.elements;
        need(changed.every((v,j)=>j===12 || v===baseline[j]),'control-components');
        maxShiftErrorMm=Math.max(maxShiftErrorMm,Math.abs((changed[12]-baseline[12])*1000-10));
      }
      minStaleMm=Math.min(minStaleMm,1000*Math.abs(shifted.right[22].matrixWorld.elements[12]-
        shifted.left[22].matrixWorld.elements[12]));
      count++;
    }
    need(count===1149 && maxShiftErrorMm<1e-9 && minStaleMm>9.999999,'stale-22');

    // Force bit identity only in the robot's working consumer, then substitute
    // that value. Its provenance must still fail before any numerical test.
    const hit=p.seek(2.25);
    p.left[22].matrix.copy(p.right[22].matrix);
    p.data.scene.updateMatrixWorld(true);
    p.right[22].matrix.copy(p.left[22].matrix);
    p.scene.updateMatrixWorld(true);
    need(equal(p.left[22].matrixWorld,p.right[22].matrixWorld),'control-equality');
    const equalReplay=await refusal('child-write',()=>p.verify(hit));
    const next=p.seek(2.500001);
    p.right[21].matrix.elements[12]+=.01;
    p.scene.updateMatrixWorld(true);
    const late21=await refusal('parent-write',()=>p.verify(next));
    const held=shifted.seek(2.25);
    shifted.right[22].matrix.copy(shifted.left[22].matrix);
    shifted.scene.updateMatrixWorld(true);
    const staleReplay=await refusal('child-write',()=>shifted.verify(held));
    const mismatch=await refusal('comparison',()=>audit(shifted));
    return {kind:'synthetic-controls',count,shiftMm:10,maxShiftErrorMm,minStaleMm,
      equalReplay,late21,staleReplay,mismatch,seek2BKeys:0};
  } finally {
    p.dispose();
    shifted?.dispose();
  }
}
