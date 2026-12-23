// Disposable robot scenes only. Never accepts an archive or a production profile.
import {need,error,fixed} from '../engine-01-a-left-hip/basis.mjs';
import {queries} from '../engine-01-a-left-preview/chain-view.mjs';
import {openDemo,faultDemo} from './assembly.mjs';
import {connect} from './joints.mjs';
import {robotSource} from './right-robot.mjs';
import {audit} from './audit.mjs';

function refuse(code,fn) {
  try {fn();}
  catch (e) {if (e.message===code) return; throw e;}
  throw Error('missed-'+code);
}

async function frozenTranslation() {
  const p=await faultDemo('frozen-translation');
  try {
    let end=0,deep=0,basis=0;
    for (const t of [0,4.5,2,2.25,2.5]) {
      const h=p.seek(t), a=p.left[0].matrixWorld, b=p.right[0].matrixWorld;
      for (let i=1;i<160;i++) need(error(p.left[i].matrixWorld,p.right[i].matrixWorld)<1e-8,'fault-leak');
      for (let j=0;j<12;j++) basis=Math.max(basis,Math.abs(a.elements[j]-b.elements[j]));
      if (h.held) {
        deep=Math.max(deep,error(a,b));
        need(error(a,b)>1e-8,'frozen-not-detected');
      } else end=Math.max(end,error(a,b));
    }
    need(end<1e-8 && basis<1e-8,'fault-design');
    try {await audit(p);}
    catch (e) {
      if (e.message!=='comparison') throw e;
      return {end,deep,basis,reason:e.message};
    }
    throw Error('frozen-accepted');
  } finally {p.dispose();}
}

export async function controls() {
  need(!arguments.length,'robot-only');
  const p=await openDemo();
  let wrongRole=0,copyRejected=0,shifted=0;
  const equalWrites={19:0,0:0},replayWrites={19:0,0:0};
  try {
    const {reference,commands}=robotSource(p.drive.frames,'normal');
    const L={matrix:p.right[127].matrix.clone()},R={matrix:p.right[128].matrix.clone()};
    const link=connect(reference,commands,p.drive.frames,L,R);
    for (const [q,t] of queries(p.drive.frames).entries()) {
      const hit=p.seek(t);
      if (q<571) {
        // Put equal poses on two different role objects. Perturb them one at
        // a time off-scene. Both links must follow only the R displacement.
        L.matrix.copy(p.right[127].matrix);
        R.matrix.copy(p.right[128].matrix);
        need(L.matrix.equals(R.matrix),'parent-precondition');
        refuse('current-128',()=>link.hip(hit,L));
        wrongRole++;
        const parent=link.hip(hit,R);
        need(parent.equals(p.right[19].matrix),'femur-precondition');
        refuse('current-19',()=>link.knee(hit,fixed(parent.clone())));
        refuse('current-event',()=>link.knee(hit,parent));
        copyRejected++;
        for (const o of [L,R]) {
          o.matrix.elements[12]+=.01;
          const hip=link.hip(hit,R), knee=link.knee(hit,hip);
          for (const [i,v] of [[19,hip],[0,knee]]) {
            const expected=p.right[i].matrix.clone();
            if (o===R) expected.elements[12]+=.01;
            need(error(expected,v)<1e-8,'displaced-parent');
          }
          o.matrix.copy(p.right[o===R?128:127].matrix);
        }
        shifted++;
      }
      for (const i of [19,0]) {
        const m=p.right[i].matrix;
        // A replay with exactly matching coefficients includes the hold
        // and both endpoints. An equality test alone would accept it.
        let h=p.seek(t);
        const equal=p.left[i].matrix.clone().copy(m);
        m.copy(equal);
        need(m.equals(p.right[i].matrixWorld),'equal-precondition');
        refuse('late-write-'+i,()=>p.verify(h));
        equalWrites[i]++;
        h=p.seek(t);
        m.copy(p.left[i].matrix);
        refuse('late-write-'+i,()=>p.verify(h));
        replayWrites[i]++;
      }
    }
    const stale=p.seek(2);
    L.matrix.copy(p.right[127].matrix);
    R.matrix.copy(p.right[128].matrix);
    const femur=link.hip(stale,R);
    let hit=p.seek(2.5);
    refuse('stale-time',()=>p.verify(stale));
    refuse('current-event',()=>link.knee(hit,femur));
    const name=p.right[128].name;
    p.right[128].name=p.right[127].name;
    refuse('view-128',()=>p.verify(hit));
    p.right[128].name=name;
    for (const [i,other] of [[128,127],[19,40],[0,21]]) {
      const mesh=p.right[i],g=mesh.geometry;
      mesh.geometry=p.right[other].geometry;
      refuse('scene-binding',()=>p.verify(hit));
      mesh.geometry=g;
      const world=mesh.matrixWorld;
      mesh.matrixWorld=world.clone();
      refuse('scene-binding',()=>p.verify(hit));
      mesh.matrixWorld=world;
      mesh.matrix.copy(mesh.matrix.clone());
      refuse('late-write-'+i,()=>p.verify(hit));
      hit=p.seek(2.5);
    }
    p.verify(p.pose);
    need(wrongRole===571 && shifted===571 && copyRejected===571 &&
      [0,19].every(i=>equalWrites[i]===1149 && replayWrites[i]===1149),'controls');
  } finally {p.dispose();}
  return {scope:'synthetic-two-scenes',wrongRole,copyRejected,shifted,equalWrites,replayWrites,
    frozenTranslation:await frozenTranslation(),staleRejected:true,geometrySwaps:3,worldSwaps:3,seek2BKeys:0};
}
