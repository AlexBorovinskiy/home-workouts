'use strict';
// A single mesh and pose. All proposed vertex displacements are parallel.
// For det(a+u*d, b+v*d, c+w*d) all quadratic/cubic terms vanish, even
// with different u,v,w. The signed polyhedral volume is therefore affine.
// No topology, membership or motion inference. External checks are mandatory.
function prepared({xyz,triangles}) {
  const base=Float64Array.from(xyz), f=Array.from(triangles);
  if (!base.length || base.length%3 || !base.every(Number.isFinite) ||
      !f.length || f.length%3) throw Error('bad arrays');
  const n=base.length/3, edges=new Set(), adjacency=Array(n);
  for(let i=0;i<f.length;i+=3) {
    for(let k=0;k<3;k++) {
      const a=f[i+k], b=f[i+(k+1)%3], label=a+':'+b;
      if (!Number.isInteger(a) || a<0 || a>=n || a===b || edges.has(label))
        throw Error('bad oriented edge');
      edges.add(label);
      (adjacency[a]??=[]).push(b);
    }
  }
  for (let a=0;a<n;a++) {
    if (!adjacency[a]) throw Error('unused vertex');
    for(const b of adjacency[a]) if(!edges.has(b+':'+a)) throw Error('open mesh');
  }
  const todo=[0], seen=new Set(todo);
  for (let i=0;i<todo.length;i++) {
    for (const b of adjacency[todo[i]]) if (!seen.has(b)) {seen.add(b);todo.push(b);}
  }
  if(seen.size!==n) throw Error('balance connected components separately');
  return {n,base,f};
}
function volume6(v,f) {
  let total=0;
  for(let k=0;k<f.length;k+=3) {
    const a=3*f[k],b=3*f[k+1],c=3*f[k+2];
    const ax=v[a]-v[0],ay=v[a+1]-v[1],az=v[a+2]-v[2];
    const bx=v[b]-v[0],by=v[b+1]-v[1],bz=v[b+2]-v[2];
    const cx=v[c]-v[0],cy=v[c+1]-v[1],cz=v[c+2]-v[2];
    total+=ax*(by*cz-bz*cy)+ay*(bz*cx-bx*cz)+az*(bx*cy-by*cx);
  }
  return total;
}

// Requested and reserve are disjoint scalar fields, one per vertex. Pins are
// explicit. The caller chooses both fields and verifies pose-specific safety.
// The reserve's own shape is retained, scaled by a single signed coefficient.
function balanced(mesh,{axis,requested,reserve,pins,maxMove,accept}) {
  const {base,f,n}=prepared(mesh);
  if(axis.length!==3 || !axis.every(Number.isFinite) || !(Math.hypot(...axis)>0)
     || !Number.isFinite(maxMove) || maxMove<=0 || typeof accept!=='function')
    throw Error('need axis, bound and independent guard');
  const d=Float64Array.from(axis,x=>x/Math.hypot(...axis));
  if(![requested,reserve,pins].every(a=>a.length===n)) throw Error('wrong field size');
  for(let i=0;i<n;i++) {
    const u=requested[i], v=reserve[i];
    if(!Number.isFinite(u) || !Number.isFinite(v) || (u!==0 && v!==0) ||
       ![0,1,true,false].includes(pins[i]) || (pins[i] && (u!==0 || v!==0)))
      throw Error('bad field, overlap, or moving pin');
  }
  const shift=field=>Float64Array.from(base,(x,k)=>x+field[Math.floor(k/3)]*d[k%3]);
  const start=volume6(base,f);
  if(!Number.isFinite(start) || !(start>0)) throw Error('need positive volume');
  const change=volume6(shift(requested),f)-start;
  const capacity=volume6(shift(reserve),f)-start;
  if(![change,capacity].every(Number.isFinite)) throw Error('volume overflow');
  if(Math.abs(change)>start*1e-12 && Math.abs(capacity)<=start*1e-12)
    return {reason:'no reserve'};
  const factor=Math.abs(change)<=start*1e-12 ? 0 : -change/capacity;
  const field=Float64Array.from(requested,(v,i)=>v+factor*reserve[i]);
  if(!field.every(x=>Number.isFinite(x) && Math.abs(x)<=maxMove))
    return {reason:'move limit'};
  const xyz=shift(field);
  const end=volume6(xyz,f);
  if(!Number.isFinite(end) || Math.abs(end-start)>start*1e-10)
    return {reason:'volume mismatch'};
  // Fail closed on undefined, asynchronous or mutated return values.
  if(accept(xyz.slice())!==true) return {reason:'guard'};
  return {xyz,factor,relativeChange:(end-start)/start};
}
module.exports={balanced,prepared,volume6};
