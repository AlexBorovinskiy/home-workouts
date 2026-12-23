// Isolated consumers of the synthetic scene. No path or profile parameters.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {openDemo,shiftedDemo,indices} from './scenes.mjs';
import {queries} from '../engine-01-a-left-preview/chain-view.mjs';
import {observe} from '../engine-01-a-nine-preview/floor.mjs';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {distal,followers,checkRayOrder} from './roles.mjs';

const equal=(a,b)=>a.elements.every((x,j)=>Object.is(x,b.elements[j]));
function refusal(code,action) {
  try {action();}
  catch (err) {if (err.message===code) return;throw err;}
  throw new Error('missed-'+code);
}

// A geometry permutation can preserve both the entire set and its lowest
// vertex. A different intervention can change the distal minimum with the
// heel fixed. Neither value is used for placement or as a clinical gate.
function witness(p) {
  const right=p.right.map(o=>({geometry:o.geometry,matrixWorld:o.matrixWorld.clone()}));
  const measure=observe({...p,left:p.right,right});
  const initial=measure();
  need(initial.heel===0 && initial.representative===0 && initial.distal===0,'floor-control');
  const tilt=new T.Matrix4().makeRotationZ(-Math.PI/36);
  const center=new T.Vector3().setFromMatrixPosition(right[24].matrixWorld);
  const aboutHeel=new T.Matrix4().makeTranslation(center.x,center.y,center.z)
    .multiply(tilt).multiply(new T.Matrix4().makeTranslation(-center.x,-center.y,-center.z));
  for (const i of distal) right[i].matrixWorld.premultiply(aboutHeel);
  const delta=measure();
  need(delta.heel===0 && delta.distal>0,'fixed-heel');
  return delta;
}

function swapChecks(p) {
  let count=0;
  checkRayOrder(p.right);
  for (const first of [30,35]) {
    for (let a=first;a<first+5;a++) for (let b=a+1;b<first+5;b++) {
      const x=p.right[a], y=p.right[b];
      const swap=()=>{[x.geometry,y.geometry]=[y.geometry,x.geometry];};
      need(x.geometry!==y.geometry && equal(x.matrixWorld,y.matrixWorld),'swap-precondition');
      const before=observe(p)();
      swap();
      try {
        const after=observe(p)();
        need(after.heel===before.heel && after.distal===before.distal &&
          after.representative===before.representative,'swap-floor');
        refusal('scene-binding',()=>p.verify(p.pose));
        refusal('distal-order',()=>checkRayOrder(p.right));
        count++;
      } finally {swap();}
      p.verify(p.pose);
    }
  }
  return count;
}

export async function controls() {
  need(arguments.length===0,'demo-only');
  const p=await openDemo();
  let shifted;
  try {
    p.seek(2.25);
    const sameFloorSwaps=swapChecks(p), fixedHeelMm=witness(p);
    let equalWrites=0;
    for (const {slot} of followers) {
      for (const t of [0,1.123456,2.25,2.500001,4.5]) {
        const hit=p.seek(t);
        // Exact equality is forced only on the two working robot consumers.
        p.left[slot].matrix.copy(p.right[slot].matrix);
        p.data.scene.updateMatrixWorld(true);
        p.right[slot].matrix.copy(p.left[slot].matrix);
        p.scene.updateMatrixWorld(true);
        need(equal(p.left[slot].matrixWorld,p.right[slot].matrixWorld),'not-equal');
        refusal('distal-write-'+slot,()=>p.verify(hit));
        equalWrites++;
      }
    }
    const previous=p.seek(2.25);
    p.seek(2.25);
    refusal('stale-time',()=>p.verify(previous));
    p.right[25].matrix.copy(p.right[26].matrix);
    refusal('foot-write-25',()=>p.verify(p.pose));

    shifted=await shiftedDemo();
    let comparisons=0,maxShiftErrorMm=0;
    const affected=[21,22,23,24,...distal];
    for (const t of queries(p.drive.frames)) {
      const a=p.seek(t), b=shifted.seek(t);
      need(a.index===b.index && a.u===b.u && a.held===b.held,'control-clock');
      for (const i of indices) {
        need(equal(p.left[i].matrixWorld,shifted.left[i].matrixWorld),'control-left');
        if (!affected.includes(i))
          need(equal(p.right[i].matrixWorld,shifted.right[i].matrixWorld),'control-context');
      }
      for (const {slot:i} of followers) {
        const A=p.right[i].matrixWorld.elements, B=shifted.right[i].matrixWorld.elements;
        need(equal(shifted.right[25].matrixWorld,shifted.right[i].matrixWorld) &&
          !equal(shifted.left[i].matrixWorld,shifted.right[i].matrixWorld) &&
          B.every((x,j)=>j===12 || x===A[j]),'control-source');
        maxShiftErrorMm=Math.max(maxShiftErrorMm,Math.abs((B[12]-A[12])*1000-10));
        comparisons++;
      }
    }
    need(sameFloorSwaps===20 && equalWrites===70 && comparisons===16086 &&
      maxShiftErrorMm<1e-9,'incomplete-controls');
    return {kind:'synthetic-controls',sameFloorSwaps,equalWrites,fixedHeelMm,
      shiftMm:10,comparisons,maxShiftErrorMm,staleEventRejected:true,late25Rejected:true,seek2BKeys:0};
  } finally {
    p.dispose();
    shifted?.dispose();
  }
}
