'use strict';
// Local CPU stream for screen_cycle.py. Binary buffers must never be published.
const fs=require('node:fs');
const {rig,subdivisions}=require('./path.js');
const {recipe,poses}=JSON.parse(fs.readFileSync(0,'utf8'));
const model=rig(recipe);
const {rings,sides,index}=model.surfaces[0].geometry;
const members=model.surfaces.map(s=>s.id);
if(!model.surfaces.every(s=>s.geometry.rings===rings && s.geometry.sides===sides &&
     s.geometry.index.length===index.length && s.geometry.index.every((v,i)=>v===index[i])))
  throw Error('different topology');
process.stdout.write(JSON.stringify({rings,sides,subdivisions,members,index})+'\n');
for(const [femur,patella] of poses) {
  model.pose(femur,patella);
  for (const {geometry} of model.surfaces)
    process.stdout.write(Buffer.from(geometry.positions.buffer.slice(0)));
}
