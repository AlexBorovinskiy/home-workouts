// Observations on the unchanged visual floor only. No contact, force,
// threshold, inferred constraints, or motion input. Never edit buffers.
import {need} from '../engine-01-a-left-hip/basis.mjs';

// Closures retain one minimum per mesh, reused only for the exact same
// placement. Evaluate the actual vertex Y, including homogeneous division.
function minimum(mesh,floor) {
  const p=mesh.geometry.getAttribute('position');
  need(p.itemSize===3 && p.count>0 && p.array instanceof Float32Array,'height-positions');
  const a=p.array, last=mesh.matrixWorld.clone();
  let result;
  return ()=>{
    const m=mesh.matrixWorld, b=m.elements;
    if (result!==undefined && last.equals(m)) return result;
    let y=Infinity;
    for (let k=0;k<a.length;k+=3) {
      const x=a[k], v=a[k+1], z=a[k+2];
      const w=1/(b[3]*x+b[7]*v+b[11]*z+b[15]);
      y=Math.min(y,(b[1]*x+b[5]*v+b[9]*z+b[13])*w);
    }
    last.copy(m);
    result=1000*(y-floor);
    need(Number.isFinite(result),'height');
    return result;
  };
}

export function observe(pair) {
  const {left,right,distal,data}=pair;
  need(distal.includes(25) && !distal.includes(24) && distal.length===15,'height-roles');
  // Compute each side separately, even for the fourteen replay-only views.
  const views=[left,right].map(objects=>{
    const heel=minimum(objects[24],data.floorY);
    const toe=minimum(objects[25],data.floorY);
    const rest=distal.filter(n=>n!==25).map(n=>minimum(objects[n],data.floorY));
    return ()=>{
      const witness=toe();
      return {heel:heel(),representative:witness,distal:Math.min(witness,...rest.map(f=>f()))};
    };
  });
  return ()=>{
    const [a,b]=views.map(read=>read());
    return {heel:Math.abs(a.heel-b.heel),representative:Math.abs(a.representative-b.representative),
      distal:Math.abs(a.distal-b.distal)};
  };
}
