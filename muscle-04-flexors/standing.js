// Use the original Three.js and makeSkin from the SHA-verified B archive.
const fs = require('node:fs');
const vm = require('node:vm');
const {three, geometry, bodies, frame, layer, extra} = JSON.parse(fs.readFileSync(0,'utf-8'));
const context = {};
context.window = context.self = context;
vm.createContext(context);
for (const source of [three, geometry]) vm.runInContext(source, context);
const T = context.THREE;
const pose = Object.fromEntries(bodies.map((id,i)=>[id,new T.Matrix4().fromArray(frame.matrices[i])]));
const renderLayer = {...layer, profiles:{...layer.profiles, ...extra.profiles}};
const shells = {};
for (const id of Object.keys(renderLayer.profiles)) {
  const part = context.makeSkin(T,renderLayer,id);
  part.update(pose);
  const g = part.geometry;
  shells[id] = {points:Array.from(g.attributes.position.array), faces:Array.from(g.index.array)};
}
const divider = layer.septum.edges.map(pair=>pair.map(local=>new T.Vector3()
  .fromArray(local).applyMatrix4(pose[layer.septum.body]).toArray()));
process.stdout.write(JSON.stringify({shells, divider}));
