// Read only the caller's verified in-memory renderer, geometry functions and
// display profiles. No files, network or external code inside the VM.
const vm=require('node:vm');
const fs=require('node:fs');
const {three,geometry,layer,bodies,frame,legacyLayer}=JSON.parse(fs.readFileSync(0,'utf8'));
const ctx={};
ctx.self=ctx; ctx.window=ctx;
vm.createContext(ctx);
vm.runInContext(three,ctx);
vm.runInContext(geometry,ctx);
const T=ctx.THREE;
const matrices=Object.fromEntries(bodies.map((b,i)=>[b,new T.Matrix4().fromArray(frame.matrices[i])]));
function exportLayer(which,source) {
  const parts={};
  for(const id of Object.keys(source.profiles)) {
    const part=which==='v1'?ctx.makeSkin(T,source,id,true):ctx.makeSkin(T,source,id);
    part.update(matrices);
    const g=part.geometry;
    parts[id]={points:Array.from(g.attributes.position.array), faces:Array.from(g.index.array)};
  }
  return parts;
}
const v1=exportLayer('v1',legacyLayer);
// Reuse the standing tendon section in the exact v1 illustration. Take two
// opposite-vertex diameters of ring 1 (not the zero-area tip), then reorient
// the resulting ellipse into the common plane on the shank.
const oldRing=v1.achilles.points;
function radius(j) {
  const a=new T.Vector3().fromArray(oldRing,3*(1+j));
  const b=new T.Vector3().fromArray(oldRing,3*(1+j+16));
  return a.distanceTo(b)/2;
}
const rimRadiiM=layer.rimRadiiM=[radius(0),radius(8)];
const v2=exportLayer('v2',layer);
const divider=layer.septum.edges.map(row=>row.map(local=>new T.Vector3()
    .fromArray(local).applyMatrix4(matrices[layer.septum.body]).toArray()));
process.stdout.write(JSON.stringify({v1,v2,divider,rimRadiiM}));
