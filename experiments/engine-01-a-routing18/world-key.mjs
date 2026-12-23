// Shared arithmetic only. No credential, file I/O, UI or test signal.
// Exactly the single-key operation accepted in 0dfe5dee. Callers separately
// authenticate their own sources before reaching this stateless operation.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {sameInstant} from '../engine-01-a-par-body/join.mjs';
import {freeze,instant,matrixCheck,need} from '../engine-01-a-par-body/contract.mjs';

export function applyWorldKey(base,key,{time,ports}) {
  sameInstant(key,time);
  const world=new T.Matrix4(), delta=new T.Matrix4();
  let applications=0;
  // columns is the immutable result of the real join.route, indexed by slot.
  const matrices=[];
  function write(slot,pose) {
    need(!Object.hasOwn(matrices,slot),'duplicate-writer');
    matrices[slot]=pose;
  }
  for (const [slot,{isLower,j}] of base.columns.entries()) {
    const a=key.matrices[slot];
    if (isLower) {
      write(slot,a);
      continue;
    }
    const d=ports[base.map.columns[j]];
    need(d && Object.isFrozen(d),'missing-port');
    applications++;
    const corrected=delta.fromArray(d).multiply(world.fromArray(a)).toArray();
    matrixCheck(corrected);
    write(slot,freeze(corrected));
  }
  need(applications===115 && matrices.length===160 && !matrices.includes(undefined) &&
    new Set(matrices).size===160,'single-owner');
  return freeze({...instant(key),matrices:freeze(matrices)});
}
