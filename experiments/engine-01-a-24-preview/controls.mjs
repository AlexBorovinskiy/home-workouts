// Throwaway robot pairs only. No profile, target archive or scene argument.
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {queries} from '../engine-01-a-left-preview/chain-view.mjs';
import {openDemo,faultDemo} from './assembly.mjs';
import {slots} from './patella.mjs';
import {audit} from './audit.mjs';

function refuse(code,fn) {
  try {fn();}
  catch (e) {if (e.message===code) return; throw e;}
  throw Error('missed-'+code);
}
const diff=(a,b)=>Math.max(...a.elements.map((v,j)=>Math.abs(v-b.elements[j])));

async function fault(variant) {
  const p=await faultDemo(variant);
  try {
    const actual=p.right[41].matrixWorld, ref=p.left[41].matrixWorld;
    let end=0, deep=0, rotation=0;
    for (const t of [0,4.5,2,2.25,2.5]) {
      const hit=p.seek(t), delta=diff(actual,ref);
      for (const k of slots.slice(0,23))
        need(diff(p.left[k].matrixWorld,p.right[k].matrixWorld)<1e-8,'fault-leak');
      if (hit.held) {
        deep=Math.max(deep,delta);
        need(delta>1e-8,'insensitive-hold');
      } else end=Math.max(end,delta);
      for (let j=0;j<12;j++) rotation=Math.max(rotation,Math.abs(actual.elements[j]-ref.elements[j]));
    }
    need(end<1e-8 && (variant!=='frozen-radial' || rotation<1e-8),'fault-design');
    try {await audit(p);}
    catch (e) {
      if (e.message!=='comparison') throw e;
      return {end,deep,rotation,reason:e.message};
    }
    throw Error('accepted-'+variant);
  } finally {p.dispose();}
}

export async function controls() {
  need(!arguments.length,'robot-only');
  const p=await openDemo();
  let lateParent=0,equalReplay=0,referenceReplay=0;
  try {
    const child=p.right[41].matrix, parent=p.right[40].matrix;
    for (const t of queries(p.drive.frames)) {
      let hit=p.seek(t);
      // An exact copy in a detached replay buffer is indistinguishable
      // by coefficient comparison alone, including at both ends.
      const equal=p.left[41].matrix.clone().copy(child);
      child.copy(equal);
      need(child.equals(p.right[41].matrixWorld),'equal-write-precondition');
      refuse('late-write-41',()=>p.verify(hit));
      equalReplay++;
      hit=p.seek(t);
      child.copy(p.left[41].matrix);
      refuse('late-write-41',()=>p.verify(hit));
      referenceReplay++;
      hit=p.seek(t);
      parent.copy(parent.clone());
      refuse('late-write-40',()=>p.verify(hit));
      lateParent++;
    }
    const old=p.seek(2);
    p.seek(2.5);
    refuse('stale-time',()=>p.verify(old));
    const id=p.right[40].name;
    p.right[40].name=p.right[21].name;
    refuse('view-40',()=>p.verify(p.pose));
    p.right[40].name=id;
    const g=p.right[41].geometry;
    p.right[41].geometry=p.right[20].geometry;
    refuse('scene-binding',()=>p.verify(p.pose));
    p.right[41].geometry=g;
    // Metadata tests are restricted to the disposable synthetic cover.
    const index=g.getIndex();
    need(g.userData.localReflectionZ===true && index,'cover-precondition');
    try {
      g.userData.localReflectionZ=false;
      refuse('scene-binding',()=>p.verify(p.pose));
      g.userData.localReflectionZ=true;
      g.setIndex(null);
      refuse('scene-binding',()=>p.verify(p.pose));
    } finally {
      g.userData.localReflectionZ=true;
      g.setIndex(index);
    }
    p.verify(p.pose);
    need(lateParent===1149 && equalReplay===1149 && referenceReplay===1149,'controls');
  } finally {p.dispose();}
  return {scope:'synthetic-scene-controls',lateParent,equalReplay,referenceReplay,
    wrongParent:await fault('wrong-parent'),frozenRadial:await fault('frozen-radial'),
    staleHoldRejected:true,sideSwapRejected:true,roleRejected:true,
    reflectionRejected:true,indexRejected:true,seek2BKeys:0};
}
