'use strict';
// Orthographic hip silhouette diagnostics, pelvis-local millimetres. No model data.
// X positive towards the model's left, Y superior, Z anterior. Input: one side
// at a time; exclude unrelated objects (hands, opposite thigh, trunk) first.
// For the same anatomical view on each side we reflect X BEFORE applying yaw.
// The support value is max(outward X * cos(yaw) + Z * sin(yaw)), not depth.
// Mesh IDs must identify tissues. Non-indexed faces can use consecutive indices.
function trace(meshes, options) {
  const {side, low, count, step = 1, yaw = 0, tie = 1e-6} = options;
  if (!['R','L'].includes(side) || !Number.isInteger(count) || count < 3 ||
      count > 10000 || ![low,step,yaw,tie].every(Number.isFinite) ||
      !(step > 0) || tie < 0 || !Number.isFinite(low + count * step) ||
      !Array.isArray(meshes) || !meshes.length) throw Error('bad grid or side');
  const a = yaw * Math.PI / 180;
  const dx = (side === 'R' ? -1 : 1) * Math.cos(a), dz = Math.sin(a);
  const hits = Array.from({length:count}, () => []);
  const seen = new Set();
  for (const {id, xyz, triangles} of meshes) {
    if (typeof id !== 'string' || !id || seen.has(id)) throw Error('need distinct names');
    seen.add(id);
    if (!xyz.length || !triangles.length || xyz.length % 3 || triangles.length % 3)
      throw Error('bad triple count');
    for (const x of xyz) if (!Number.isFinite(x)) throw Error('bad vertex');
    const n = xyz.length / 3, support = new Float64Array(n);
    for (let i=0; i<n; i++) support[i] = xyz[3*i]*dx + xyz[3*i+2]*dz;
    const best = new Array(count);
    function record(k,i,j,t) {
      const w = support[i] + t*(support[j]-support[i]);
      if (!Number.isFinite(w)) throw Error('projection overflow');
      if (!best[k] || w > best[k].w) best[k] = {id,w,i,j,t};
    }
    // A cut of a triangle is a segment (or a whole face). Linear support
    // attains its maximum at an edge crossing, even for an oblique view.
    function edge(i,j) {
      if (xyz[3*i+1] > xyz[3*j+1]) [i,j] = [j,i];
      const y0 = xyz[3*i+1], y1 = xyz[3*j+1];
      const start = Math.max(0, Math.ceil((y0-low)/step - 1e-9));
      const stop = Math.min(count-1, Math.floor((y1-low)/step + 1e-9));
      for (let k=start; k<=stop; k++) {
        if (y0 === y1) { record(k,i,j,0); record(k,i,j,1); }
        else record(k,i,j,Math.min(1,Math.max(0,(low+k*step-y0)/(y1-y0))));
      }
    }
    for (let h=0; h<triangles.length; h+=3) {
      const i=triangles[h], j=triangles[h+1], k=triangles[h+2];
      if (![i,j,k].every(v => Number.isInteger(v) && v>=0 && v<n) ||
          i===j || j===k || k===i) throw Error('bad indices');
      edge(i,j); edge(j,k); edge(k,i);
    }
    best.forEach((v,k) => hits[k].push(v));
  }
  return hits.map((run,k) => {
    if (!run.length) return null;
    run.sort((a,b) => b.w-a.w || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0));
    const winner=run[0], owners=run.filter(x => winner.w-x.w<=tie);
    const next=run[owners.length];
    // Margin is a 2D support change if all co-owners are removed. It does
    // not measure a 3D gap and never proves contact.
    return {y:low+k*step, w:winner.w, owners, next:next?.id ?? null,
            margin:next ? winner.w-next.w : null};
  });
}

// Signed deviation from a chord through flanking rows. Positive is an
// outward bulge, negative is a notch. Skip windows with missing samples.
// Never silently treat absent data or only one visible tissue as zero gap.
function relief(rows, radius) {
  if (!Number.isInteger(radius) || radius<1 || 2*radius>=rows.length)
    throw Error('radius is an integer number of rows');
  const absent=[0];
  for (const r of rows) absent.push(absent.at(-1)+(r ? 0 : 1));
  let ridge=null, notch=null, valid=0;
  const values=rows.map((r,k) => {
    const l=k-radius, h=k+radius;
    if (l<0 || h>=rows.length || absent[h+1]!==absent[l]) return null;
    const chord=.5*(rows[l].w+rows[h].w);
    const delta=r.w-chord;
    const sample={k,delta,below:rows[l], here:r, above:rows[h]};
    if (!ridge || delta>ridge.delta) ridge=sample;
    if (!notch || delta<notch.delta) notch=sample;
    valid++;
    return delta;
  });
  return {valid, missing:rows.length-2*radius-valid, values,
          ridge:ridge?.delta>0 ? ridge : null, notch:notch?.delta<0 ? notch : null};
}
module.exports={trace,relief};
