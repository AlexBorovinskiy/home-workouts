'use strict';
const {track,compare}=require('./interface.cjs');
let comparisons=0, rejects=0;
function ok(x,msg='check failed') {if (!x) throw Error(msg); comparisons++;}
function close(x,y) {ok(Number.isFinite(x) && Math.abs(x-y)<1e-8, 'mismatch '+x+' vs '+y);}
function throws(fn,match) {
  try {fn();} catch (e) {
    if (!match.test(String(e))) throw e;
    rejects++;return;
  }
  throw Error('missing rejection '+match);
}
const mesh=(id,xyz,triangles=[0,1,2])=>({id,xyz,triangles});
const plus=(p,d)=>p.map((x,j)=>x+d[j]);
const move=(a,d)=>a.map((x,j)=>x+d[j%3]);
const base=[0,0,0, 6,0,0, 0,6,0];
const tri=(p)=>[...p,...plus(p,[1,0,0]),...plus(p,[0,1,0])];
const frame=(time,p,xyz=base,faces=[0,1,2])=>({
  time,source:mesh('moving',tri(p)),target:mesh('sheet',xyz,faces)
});
const options={units:'mm',times:[0,1],probes:[{vertex:0}]};
const control=(p=[2,2,1])=>[frame(0,p),frame(1,p)];
const run=(frames,opts=options)=>track(frames,opts).tracks[0];
function change(frames,fn){fn(frames[1]);return frames;}

// Interior, above, below, all edges, vertices, out-of-bounds.
for (const [p,mm] of [[[2,2,3],3],[[2,2,-3],3],[[5,5,0],Math.sqrt(8)],
    [[6,0,0],0],[[-2,-1,0],Math.sqrt(5)],[[1,-4,0],4],[[-7,1,0],7],
    [[2,1,0],0],[[0,8,2],Math.sqrt(8)]]) {
  const x=run(control(p));ok(x.mode==='INITIAL_NEAREST');
  close(x.samples[0].nearestMm,mm);close(x.samples[1].fixedMm,mm);
}
// Independent characterization of projections on a convex triangle.
// If (p-q) dot (v-q)<=0 at all vertices v, q minimizes the distance.
let state=7;
const rand=()=>((state=state*16807%2147483647)/2147483647);
for(let j=0;j<512;j++) {
  const p=[15*rand()-4,15*rand()-4,6*rand()-3];
  const r=run(control(p)), w=r.anchor.weights;
  close(w[0]+w[1]+w[2],1);ok(w.every(x=>x>=0));
  const q=[6*w[1],6*w[2],0],d=p.map((x,i)=>x-q[i]);
  for(let k=0;k<9;k+=3)ok(d.reduce((s,x,i)=>s+x*(base[k+i]-q[i]),0)<1e-8);
  close(r.samples[0].nearestMm,Math.hypot(...d));
}
// A continuous surface. Every closest-point distance is 1, but a material pair
// slides 40. Cycle contains the plateau, interpolated instants and both ends.
const panel=[0,0,0, 60,0,0, 0,10,0, 60,10,0];
const cells=[0,1,2, 1,3,2];
const shift=t=>20*Math.min(t,4.5-t,2);
const times=Array.from({length:271},(_,k)=>k/60);
function* series(clock,transform) {
  for (const t of clock) {
    const x=frame(t,[4+shift(t),4,1],panel,cells);
    if(transform)for(const m of [x.source,x.target])m.xyz=transform(m.xyz,t);
    yield x;
  }
}
function spin(arr,t) {
  const result=new Float64Array(arr.length),a=Math.cos(t),b=Math.sin(t);
  for(let j=0;j<arr.length;j+=3) {
    const [x,y,z]=arr.slice(j,j+3);
    result[j]=z*a-x*b+32;result[j+1]=x*a+z*b+3*t;result[j+2]=y-14;
  }
  return result;
}
const opts={...options,times,probes:[{vertex:0},{vertex:1}]};
const x=track(series(times),opts), y=track(series(times,spin),opts);
ok(x.attachment==='UNKNOWN' && x.count===271 && x.tracks.length===2);
for (let i=0;i<2;i++) {
  const a=x.tracks[i].samples,b=y.tracks[i].samples;
  for(let j=0;j<times.length;j++) {
    const s=shift(times[j]);
    close(a[j].nearestMm,1);close(a[j].fixedMm,Math.hypot(1,s));
    close(a[j].normalDeltaMm,0);close(a[j].inPlaneDeltaMm,s);
    for(const field of ['nearestMm','fixedMm','inPlaneDeltaMm','normalDeltaMm','nearestLowerBoundMm'])
      close(a[j][field],b[j][field]);
    ok(a[j].nearestLowerBoundMm<=a[j].fixedMm-a[0].fixedMm+1e-9);
  }
  ok(a[0].nearestFace!==a[120].nearestFace);
}
for (const grid of [times.filter((_,k)=>k%2===0),[0,.21,1.3,1.95,2,2.1,2.5,2.6,4.5]]) {
  const out=run(series(grid),{...options,times:new Float64Array(grid)});
  for(const s of out.samples)close(s.inPlaneDeltaMm,shift(s.time));
}
// Normal motion alone, local strain in the target, and mirrored winding.
for (const sign of [-1,1]) {
  const f=sign===1?[0,1,2]:[0,2,1];
  const a=run([frame(0,[1,2,3],base,f),frame(1,[2,2,7],[0,0,0,12,0,0,0,6,0],f)]);
  close(a.samples[1].normalDeltaMm,sign*4);
  close(a.samples[1].inPlaneDeltaMm,0);close(a.samples[1].nearestLowerBoundMm,4);
}
const tangent=run([frame(0,[2,2,1]),frame(1,[3,2,1])]);
close(tangent.samples[1].inPlaneDeltaMm,1);
const mobile=run([frame(0,[1,1,2]),frame(1,[4,1,5],move(base,[3,0,3]))]);
close(mobile.samples[1].fixedMm,2);
const tie=[0,1].map(t=>frame(t,[30,5,2],panel,cells));
const unknown=run(tie);
ok(unknown.mode==='AMBIGUOUS_INITIAL_FACE' && unknown.anchor===null);
ok(unknown.samples.every(a=>a.nearestFace===null && a.ties===2 && a.fixedMm===null && a.normalDeltaMm===null));
const supplied={face:1,corners:[1,3,2],weights:[.25,.25,.5]};
const explicit=anchor=>({...options,probes:[{vertex:0,anchor}]});
const anchored=run(tie,explicit(supplied));
ok(anchored.mode==='SUPPLIED');close(anchored.samples[1].nearestMm,2);
close(anchored.samples[1].fixedMm,Math.hypot(2,2.5));
const original=JSON.stringify(tie);
track(tie,explicit(supplied));ok(JSON.stringify(tie)===original);
// Three almost equidistant planes: exclude the plane outside the true min + tolerance.
const layered=[1+1.6e-6,1+.8e-6,1].flatMap(z=>move(base,[0,0,z]));
const hit=run([0,1].map(t=>frame(t,[1,1,0],layered,[0,1,2,3,4,5,6,7,8])),{...options,tieMm:1e-6});
ok(hit.samples[0].ties===2);close(hit.samples[0].nearestMm,1);
// Rejection controls keep missing and ambiguous information separate from a real zero.
for(const [fn,re] of [
  [f=>f.time=.9,/time/],[f=>f.target.id='another',/identity/],
  [f=>f.source.triangles=[0,2,1],/topology/],[f=>f.target.triangles=[1,0,2],/topology/],
  [f=>f.target.xyz=[0,0,0,1,0,0,2,0,0],/degenerate/],
  [f=>f.target.xyz=[0,0,0,1,0,0,1,1e-14,0],/degenerate/],
  [f=>f.target.xyz=[...base,1,2,3],/topology/],
  [f=>f.source.xyz[0]=NaN,/nonfinite/],[f=>f.target.xyz=[0,0],/bad mesh/]
])throws(()=>run(change(control(),fn)),re);
for(const [override,re] of [
  [{units:'m'},/require mm/],[{tieMm:-1},/tolerance/],[{times:[0,0]},/clock/],
  [{times:[0,1,2]},/incomplete/],[{probes:[]},/unique/],
  [{probes:[{vertex:0},{vertex:0}]},/unique/],[{probes:[{vertex:9}]},/vertex/]
])throws(()=>run(control(),{...options,...override}),re);
throws(()=>run([frame(0,[1,1,2],base,[0,1,9]),frame(1,[1,1,2])]),/indices/);
throws(()=>run([frame(0,[1,1,2],base,[0,1,1]),frame(1,[1,1,2])]),/indices/);
throws(()=>run(tie,explicit(null)),/missing/);
throws(()=>run(tie,explicit({...supplied,weights:[.9,.2,-.1]})),/weights/);
throws(()=>run(tie,explicit({...supplied,corners:[1,2,3]})),/winding/);
throws(()=>run(tie,explicit({...supplied,face:2})),/face/);
throws(()=>run(tie,explicit({...supplied,weights:[1,0,.1]})),/weights/);
// Changed rest partner, unchanged nearest gap. A candidate-only rebind would hide the effect.
const offsetFrames=()=>[0,1].map(t=>frame(t,[44,4,1],panel,cells));
const initFrames=()=>[0,1].map(t=>frame(t,[4,4,1],panel,cells));
const pair=compare(initFrames(),offsetFrames(),options);
ok(pair.before.tracks[0].anchor.face===0 && pair.after.tracks[0].anchor.face===0);
ok(pair.after.tracks[0].samples[0].nearestFace===1);
close(pair.changes[0].samples[0].nearestChangeMm,0);
close(pair.changes[0].samples[0].fixedChangeMm,Math.hypot(40,1)-1);
close(pair.changes[0].samples[0].localChangeMm[0],40);
throws(()=>compare(tie,initFrames(),options),/ambiguous/);
const renumbered=offsetFrames().map(x=>({...x,target:mesh('sheet',panel,[1,3,2,0,1,2])}));
throws(()=>compare(initFrames(),renumbered,options),/topology/);
const swapped=offsetFrames().map(x=>({...x,source:{...x.source,id:'opposite-side'}}));
throws(()=>compare(initFrames(),swapped,options),/identity/);
const still=compare(series(times),series(times,spin),opts);
for (const row of still.changes)for(const d of row.samples) {
  close(d.nearestChangeMm,0);close(d.fixedChangeMm,0);
  d.localChangeMm.forEach(v=>close(v,0));
}
// Scalene non-axis-aligned triangles in 3D. Generate interior points whose
// barycentric coordinates are known by construction. The same query must
// reject the three more remote triangles under all tested translations.
for(let trial=0;trial<128;trial++) {
  const x=rand()*.45+.02, y=rand()*.45+.02, z=1-x-y;
  const height=rand()*8-4;
  const a=[-2,-1,0,4,.1,0,.4,2,0];
  const p=[-2*z+4*x+.4*y,-z+.1*x+2*y,height];
  const sheet=[...move(a,[0,0,30]),...a,...move(a,[0,0,-13]),...move(a,[21,5,4])];
  const pose=rand()*7, xyz=spin(sheet,pose);
  const frames=[0,1].map(t=>frame(t,Array.from(spin(p,pose)),xyz,new Uint32Array([0,1,2,3,4,5,6,7,8,9,10,11])));
  const a0=run(frames);
  close(a0.samples[0].nearestMm,Math.abs(height));ok(a0.anchor.face===1);
  [z,x,y].forEach((w,i)=>close(a0.anchor.weights[i],w));
  close(a0.samples[0].localMm[2],height);
}
console.log(JSON.stringify({comparisons,rejects,clock:times.length,
  minGap:x.tracks[0].samples[120].nearestMm,material:x.tracks[0].samples[120].fixedMm,
  inPlane:x.tracks[0].samples[120].inPlaneDeltaMm}));
