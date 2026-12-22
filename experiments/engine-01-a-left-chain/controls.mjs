// Diagnostic interventions on disposable rows, never an input mode or a source of forecasts.
import {Matrix4} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {mirror} from '../engine-01-a-left-knee/left.mjs';
import {error,fixed,inverse,mul,need,originMm,parent,transport} from '../engine-01-a-left-hip/basis.mjs';

const mat = values=>new Matrix4().fromArray(values);
const S = new Matrix4().makeScale(1,1,-1);
function measure(actual,expected) {
  let maxAbs=0,maxOriginMm=0,endsMax=0,detected=0;
  for (const [i,m] of actual.entries()) {
    const e = error(m,expected[i]);
    maxAbs = Math.max(maxAbs,e);
    maxOriginMm = Math.max(maxOriginMm,originMm(m,expected[i]));
    if (i===0 || i===actual.length-1) endsMax = Math.max(endsMax,e);
    if (e>1e-8) detected++;
  }
  return {maxAbs,maxOriginMm,endsMax,detected};
}

export function controls(chain,steps,wire) {
  const {rows,reference:ref,clock} = chain.hip;
  const baseline = j=>chain.keys.map(k=>mat(k[j]));
  const femur = baseline(3), tibia = baseline(4);
  function compare(result,H) {
    return {
      femur:measure(result.keys.map(k=>mat(k[3])),femur.map(m=>mul(H,m))),
      tibia:measure(result.keys.map(k=>mat(k[4])),tibia.map(m=>mul(H,m)))
    };
  }
  const move = (p,H)=>parent(p.side,mul(H,p.world));
  const join = altered=>wire(altered,clock,steps);

  // Change only role 127 after the common body. Keep 107, 128, right motion and clock fixed.
  const shift = new Matrix4().makeTranslation(.010,0,0);
  const displaced = rows.map(row=>{
    const q = move(row.q,shift);
    return {...row,q,child:ref.link.solve(q,row.local)};
  });
  const moved = join(displaced);
  let bypassRejected=0,originTransferErrorMm=0;
  for (const [i,key] of moved.keys.entries()) {
    need(key[0]===chain.keys[i][0] && key[2]===chain.keys[i][2],'other-parent-moved');
    for (const j of [1,3,4]) {
      const gap = originMm(mat(key[j]),mat(chain.keys[i][j]));
      originTransferErrorMm = Math.max(originTransferErrorMm,Math.abs(gap-10));
    }
    try {
      moved.advance(i,clock[i].t,displaced[i].q,rows[i].child);
    } catch (e) {
      if (e.message!=='computed-40') throw e;
      bypassRejected++;
    }
  }
  const shiftCheck = {...compare(moved,shift),originTransferErrorMm,bypassRejected};

  // Preserve the initial left placement in this mutation only. The true mount is still from r5.
  const invD0 = inverse(rows[0].local), E0 = mul(ref.link.C,rows[0].local,S);
  const diagonal = join(rows.map(row=>({...row,
    child:fixed(mul(row.q.world,S,row.local,invD0,S,E0))})));
  const badHip = compare(diagonal,new Matrix4());

  // A copied right knee increment with the same endpoints, attached to the computed 40.
  const local0 = mat(steps[0].local), invR0 = inverse(mirror(local0));
  const badKnee = measure(steps.map((s,i)=>mul(rows[i].child,mirror(mat(s.local)),invR0,local0)),tibia);

  // Relabel the whole world. The local child reflection and both local increments stay fixed.
  const H = mul(new Matrix4().makeTranslation(.13,-.16,.31),
    new Matrix4().makeRotationY(.64),new Matrix4().makeRotationX(-.32));
  function relocated(plane) {
    const link = transport(move(ref.right,H),move(ref.left,H),ref.D,plane,S);
    const altered = rows.map(row=>{
      const q = move(row.q,H);
      return {...row,sacrum:mul(H,row.sacrum),p:move(row.p,H),q,child:link.solve(q,row.local)};
    });
    return compare(join(altered),H);
  }
  return {shiftCheck,badHip,badKnee,transportedPlane:relocated(mul(H,S,inverse(H))),fixedPlane:relocated(S)};
}
