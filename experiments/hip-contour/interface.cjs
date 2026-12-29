'use strict';
// A source vertex and a material point on another triangle mesh.
// No donor data. All coordinates in a common, right-handed mm frame.
const finite = Number.isFinite;
const vec = a => Array.isArray(a) || (ArrayBuffer.isView(a) && !(a instanceof DataView));
const index = (i,n) => Number.isSafeInteger(i) && i >= 0 && i < n;
const check = (v,msg) => { if (!v) throw Error(msg); };
const sub = (a,b) => [a[0]-b[0], a[1]-b[1], a[2]-b[2]];
const dot = (a,b) => a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
const cross = (a,b) => [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]];
const norm = a => Math.hypot(...a);
const unit = a => { const length=norm(a); return a.map(x=>x/length); };
const triple = (v,i) => [v[3*i],v[3*i+1],v[3*i+2]];
const same = (v,w) => vec(v) && v.length===w.length && w.every((x,j)=>x===v[j]);

function validate(mesh,ref) {
  const {id,xyz,triangles:f}=mesh;
  check(typeof id==='string' && id.trim().length && vec(xyz) && vec(f) &&
    xyz.length>=9 && xyz.length%3===0 && f.length>0 && f.length%3===0, 'bad mesh');
  for (const x of xyz) check(finite(x),'nonfinite coordinate');
  if (ref) {
    check(id===ref.id && xyz.length===ref.size && same(f,ref.faces),'mesh identity or topology changed');
    return ref;
  }
  for (let k=0;k<f.length;k+=3) {
    const [a,b,c]=triple(f,k/3);
    check([a,b,c].every(j=>index(j,xyz.length/3)) && a!==b && a!==c && c!==b,'invalid triangle indices');
  }
  return {id,size:xyz.length,faces:Array.from(f)};
}

function triangle(mesh,face) {
  const corners=triple(mesh.triangles,face);
  const pts=corners.map(j=>triple(mesh.xyz,j));
  const [a,b,c]=pts, u=sub(b,a), v=sub(c,a), w=sub(c,b);
  const n=cross(u,v), det=dot(n,n);
  const scale2=Math.max(dot(u,u),dot(v,v),dot(w,w));
  check(finite(det) && det>1e-24*scale2*scale2,'degenerate target triangle');
  const low=[],high=[];
  for (let d=0;d<3;d++) {
    low.push(Math.min(a[d],b[d],c[d]));
    high.push(Math.max(a[d],b[d],c[d]));
  }
  return {face,corners,pts,u,v,n,det,low,high};
}

function interpolate({pts:[a,b,c]},weights) {
  return a.map((x,j)=>weights[0]*x+weights[1]*b[j]+weights[2]*c[j]);
}

// A plane-interior projection or the best projection on the three closed edges.
function closest(p,t) {
  const {pts,u,v,n,det}=t;
  const d=sub(p,pts[0]);
  const x=dot(cross(d,v),n)/det, y=dot(cross(u,d),n)/det;
  const z=1-x-y;
  if (x>=0 && y>=0 && z>=0) {
    const weights=[z,x,y];
    return {weights,mm:norm(sub(p,interpolate(t,weights)))};
  }
  let best=null;
  for (let i=0;i<3;i++) {
    const k=(i+1)%3, edge=sub(pts[k],pts[i]);
    const r=Math.min(1,Math.max(0,dot(sub(p,pts[i]),edge)/dot(edge,edge)));
    const weights=[0,0,0];
    weights[i]=1-r; weights[k]=r;
    const mm=norm(sub(p,interpolate(t,weights)));
    if (!best || mm<best.mm) best={weights,mm};
  }
  return best;
}

function nearest(p,triangles,tie) {
  let min=Infinity, candidates=[];
  for (const t of triangles) {
    // Conservative coordinate-wise AABB lower bound. Keep all possible ties.
    let lower=0;
    for (let d=0;d<3;d++) lower=Math.max(lower,t.low[d]-p[d],p[d]-t.high[d]);
    if (lower>min+tie) continue;
    const hit=closest(p,t);
    check(finite(hit.mm),'nonfinite projection');
    if (hit.mm>min+tie) continue;
    if (hit.mm<min) {
      min=hit.mm;
      candidates=candidates.filter(c=>c.mm<=min+tie);
    }
    candidates.push({...hit,face:t.face,corners:t.corners.slice()});
  }
  const first=candidates.find(c=>c.mm===min);
  check(first && finite(min),'no valid projection');
  return {...first,ties:candidates.length};
}

function resolve(anchor,triangles) {
  const {face,corners,weights}=anchor;
  check(index(face,triangles.length) && same(corners,triangles[face].corners),'anchor face or winding mismatch');
  check(vec(weights) && weights.length===3,'bad anchor');
  const a=Array.from(weights),sum=a[0]+a[1]+a[2];
  check(a.every(x=>finite(x) && x>=0 && x<=1) && Math.abs(sum-1)<=1e-12,'bad weights');
  return {face,corners:Array.from(corners),weights:a.map(x=>x/sum)};
}

// The triangle frame co-rotates with the target and is recomputed at every step.
// Orientation is by index order. A signed normal value does not classify inside/outside.
function local(delta,t) {
  const x=unit(t.u),z=unit(t.n),y=cross(z,x);
  return [dot(delta,x),dot(delta,y),dot(delta,z)];
}

// Frames can be a generator. The caller supplies the complete expected clock in seconds.
// No input is changed. No landmark label, transfer of force or attachment is inferred.
function track(frames,options) {
  const {times,probes,units,tieMm=1e-8}=options;
  check(units==='mm' && finite(tieMm) && tieMm>=0,'require mm and a finite tie tolerance');
  check(vec(times) && times.length>=2,'missing clock');
  const expected=Array.from(times);
  check(expected.every((x,k)=>finite(x) && (!k || x>expected[k-1])),'bad clock');
  check(Array.isArray(probes) && probes.length>0 && new Set(probes.map(p=>p.vertex)).size===probes.length,
        'need unique probes');
  const tracks=probes.map(({vertex})=>({vertex,samples:[]}));
  let sRef,tRef,k=0;
  for (const {time,source,target} of frames) {
    check(k<expected.length && time===expected[k],'time mismatch');
    sRef=validate(source,sRef);
    tRef=validate(target,tRef);
    check(sRef.id!==tRef.id,'identical tissue labels');
    const tris=Array.from({length:tRef.faces.length/3},(_,j)=>triangle(target,j));
    for (let i=0;i<tracks.length;i++) {
      const row=tracks[i];
      if (!k) check(index(row.vertex,source.xyz.length/3) && sRef.faces.includes(row.vertex),'unattached vertex index');
      const p=triple(source.xyz,row.vertex);
      const near=nearest(p,tris,tieMm);
      if (!k) {
        const supplied=Object.prototype.hasOwnProperty.call(probes[i],'anchor');
        if (supplied) {
          check(probes[i].anchor && typeof probes[i].anchor==='object','missing supplied anchor');
          row.anchor=resolve(probes[i].anchor,tris);
          row.mode='SUPPLIED';
        } else if (near.ties===1) {
          row.anchor=resolve(near,tris);
          row.mode='INITIAL_NEAREST';
        } else {
          row.anchor=null;
          row.mode='AMBIGUOUS_INITIAL_FACE';
        }
      }
      const sample={time,nearestMm:near.mm,nearestFace:near.ties>1?null:near.face,ties:near.ties,
                    fixedMm:null,localMm:null,normalDeltaMm:null,inPlaneDeltaMm:null,nearestLowerBoundMm:null};
      if (row.anchor) {
        const t=tris[row.anchor.face];
        const diff=sub(p,interpolate(t,row.anchor.weights));
        const loc=local(diff,t);
        const fixed=norm(diff), init=row.samples[0];
        const change=sub(loc,init?init.localMm:loc);
        const baseline=init?init.fixedMm:fixed;
        check(finite(fixed) && fixed+1e-8>=near.mm && Math.abs(norm(loc)-fixed)<1e-8,
              'invalid fixed-pair residual');
        Object.assign(sample,{fixedMm:fixed,localMm:loc,normalDeltaMm:change[2],
          inPlaneDeltaMm:Math.hypot(change[0],change[1]),nearestLowerBoundMm:near.mm-baseline});
        check([sample.inPlaneDeltaMm,sample.normalDeltaMm,sample.nearestLowerBoundMm].every(finite),
              'nonfinite residual change');
      }
      row.samples.push(sample);
    }
    k++;
  }
  check(k===expected.length,'incomplete clock');
  return {source:sRef.id,target:tRef.id,units,count:k,tieMm,attachment:'UNKNOWN',tracks};
}

// Compare homologous versions without silently replacing the initial reference
// partner with a different closest point in the candidate. A caller must first
// establish vertex correspondence. Equal index arrays alone cannot prove it.
function compare(reference,candidate,options) {
  const refs={};
  function* capture(stream) {
    for (const frame of stream) {
      if (!refs.source) {
        refs.source=validate(frame.source);
        refs.target=validate(frame.target);
      } else {
        validate(frame.source,refs.source);
        validate(frame.target,refs.target);
      }
      yield frame;
    }
  }
  const clock={...options,times:Array.from(options.times)};
  const before=track(capture(reference),clock);
  const frozen=before.tracks.map(({vertex,anchor})=>{
    check(anchor!==null,'ambiguous reference partner');
    return {vertex,anchor};
  });
  const after=track(capture(candidate),{...clock,probes:frozen});
  const changes=before.tracks.map((ref,i)=>{
    const alt=after.tracks[i];
    const samples=ref.samples.map((a,j)=>{
      const b=alt.samples[j];
      return {time:a.time,nearestChangeMm:b.nearestMm-a.nearestMm,
        fixedChangeMm:b.fixedMm-a.fixedMm,
        localChangeMm:sub(b.localMm,a.localMm)};
    });
    return {vertex:ref.vertex,samples};
  });
  return {before,after,changes};
}
module.exports={track,compare};
