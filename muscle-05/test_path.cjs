'use strict';
// Unit vectors, two arbitrary stations and a circular obstruction. No player or donor substitute.
const assert=require('node:assert/strict');
const {test}=require('node:test');
const {rig,apply,multiply,local}=require('./path.js');
const {sub,norm}=require('./section.js');
function pose(z,p) {
  const x=Math.cos(z), y=Math.sin(z);
  return [x,y,0,0,-y,x,0,0,0,0,1,0,...p,1];
}
function sample() {
  const body=[
    [[.06,.16,.01],[0,0,-.013],[.009,0,0],.25,0],
    [[.06,.13,.01],[0,0,-.012],[.008,0,0],.25,.25]
  ];
  return {frame:pose(0,[0,0,0]),height:.45,
    envelope:{center:[0,.035,0],start:0,step:.01,radii:Array(401).fill(.034)},
    members:[{id:'sample',body,cap:[.005,.004,0]}]};
}
function near(a,b,epsilon=1e-8) {
  assert.ok(norm(sub(a,b))<epsilon,'different points');
}
test('column-major parent order, inversion and local composition',()=>{
  const femur=pose(.7,[.3,.52,-.1]),frame=pose(-.22,[.11,-.23,-.17]);
  const p=[.1,.2,.3];
  near(apply(multiply(femur,frame),p),apply(femur,apply(frame,p)));
  near(local(frame,apply(frame,p)),p);
  const basis=frame.slice();
  basis[0]*=1.07;
  basis[4]+=.023;
  near(local(basis,apply(basis,p)),p);
  basis[10]=0;
  assert.throws(()=>local(basis,p),/Singular/);
});
test('terminal centre follows the separate parent at every sample',()=>{
  const recipe=sample(), model=rig(recipe), geometry=model.surfaces[0].geometry;
  const before=JSON.stringify(recipe);
  const initial=pose(0,[0,0,0]);
  let first;
  for(let i=0;i<=200;i++) {
    const t=Math.min(i,200-i,85)/85;
    const femur=pose(1.45*t,[.03*t,-.25*t,0]);
    const alpha=.8+1.8*t;
    const delta=pose(.62*t,[.052*Math.sin(alpha),.035+.052*Math.cos(alpha),.002*t]);
    const patella=multiply(femur,delta);
    const frame=model.pose(femur,patella), points=geometry.positions;
    assert.ok(points.every(Number.isFinite));
    near(apply(frame,points.slice(-3)),apply(patella,recipe.members[0].cap));
    near(apply(frame,points.slice(-6,-3)),apply(femur,recipe.members[0].body[0][0]));
    if(i===0) first=points.slice();
    if(i===100) {
      assert.ok(norm(sub(points.slice(-3),first.slice(-3)))>.05);
      const frozen=points.slice();
      for(let j=0;j<20;j++) model.pose(femur,patella);
      assert.deepEqual(geometry.positions,frozen);
    }
    if(i===200) assert.deepEqual(points,first);
  }
  assert.equal(JSON.stringify(recipe),before);
  assert.deepEqual(initial,recipe.frame);
});
test('the guide bows around the circular obstruction at a large turn',()=>{
  const recipe=sample(), model=rig(recipe), f=recipe.frame;
  const m=pose(.15,[.008,-.015,.009]);
  model.pose(f,m);
  const {positions:p,rings,sides}=model.surfaces[0].geometry;
  const start=recipe.members[0].body.at(-1)[0],end=apply(m,recipe.members[0].cap);
  const u=(start[1]-.035)/(start[1]-end[1]);
  assert.ok(u>0 && u<1 && Math.abs(start[0]*(1-u)+end[0]*u)<.034);
  for(let i=0;i<rings*sides;i++) assert.ok(Math.hypot(p[i*3],p[i*3+1]-.035)>.034);
});
