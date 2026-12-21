'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {loft,add,mul,cross,unit}=require('../section.js');
const {weight,propose,pair,TIP,support,SIDES}=require('./approach.cjs');
const identity=Object.freeze([1,0,0,0, 0,1,0,0, 0,0,1,0, 0,0,0,1]);

test('a triangle interior can obstruct the loft with no interior vertices',()=>{
  const a=[[-2,-1,0,1],[2,-1,0,1],[0,2,0,1]];
  const b=[[-2,1,1,0],[2,1,1,0],[0,-2,1,0]];
  const constraints=[];
  pair(a,b,(gap,w)=>constraints.push([gap,w]));
  assert.equal(constraints.length,6);
  assert.ok(constraints.every(([h,w])=>h===1 && w===1));
  pair(a,b.map(([x,y,z,w])=>[x+8,y,z,w]),()=>assert.fail('separated triangles'));
});

test('varying projected weights are barycentric and the edge fan keeps its tip',()=>{
  const a=[[0,0,0,0],[1,0,0,1],[0,1,0,1]];
  const b=[[.1,.1,2,0],[.5,.1,1,0],[.1,.5,1,0]];
  let lift=0;
  pair(a,b,(gap,w)=>{lift=Math.max(lift,gap/w);});
  assert.ok(Math.abs(lift-10)<1e-12);
  for(let i=0;i<TIP-1;i++) {
    if(i<46*SIDES) assert.equal(weight(i),0);
    if(i>=63*SIDES) assert.equal(weight(i),1);
    if(i>0) assert.ok(weight(i)>=weight(i-1));
  }
  assert.equal(weight(TIP-1),0);
  assert.equal(weight(TIP),0);
});

function wedge() {
  // Four faces, exact centroid of the upper face at the origin.
  return {closed:true,points:[[-.02,-.01,0],[.02,-.01,0],[0,.02,0],[0,0,-.018]],
    triangles:[[0,1,2],[0,3,1],[1,3,2],[2,3,0]]};
}
function strip(direction,spacing=.003) {
  const up=unit(direction),width=[0,.004,0],depth=mul(unit(cross(width,up)),.0015);
  const stations=Array.from({length:23},(_,i)=>[mul(up,(22-i)*3*spacing),width,depth,0,0]);
  const geometry=loft(23,SIDES,3);
  geometry.update(stations);
  return {id:'VM',geometry};
}
test('hidden on unavailable, invalid, mismatched or unsafe data, no accidental VL change',()=>{
  const region=support(wedge(),0,[0,0,0]), m=strip([1,0,.2]);
  assert.throws(()=>support(wedge(),2,[0,0,0]),/wrong cap/);
  assert.throws(()=>support({...wedge(),closed:false},0,[0,0,0]),/no surface/);
  assert.throws(()=>support(null,0,[0,0,0]),/no surface/);
  const other=identity.slice();
  other[12]=.01;
  for(const [item,pose,r,reason] of [
      [m,identity,null,'no surface'],[{...m,id:'VL'},identity,region,'control only'],
      [m,other,region,'wrong parent'],
      [strip([0,0,-1]),identity,region,'no exterior arrival'],
      [strip([1,0,-.6],.0002),identity,region,'blocked fixed point']]) {
    const result=propose(item,identity,pose,r);
    assert.equal(result.visible,false);
    assert.equal(result.reason,reason);
    assert.equal(result.pending,undefined);
  }
});

test('offsets affect only allowed rings of a copy and preserve the selected contact',()=>{
  const plate=wedge(), region=support(plate,0,[0,0,0]);
  const m=strip([1,0,-.21]), p=m.geometry.positions, before=p.slice();
  const trial=propose(m,identity,identity,region);
  assert.equal(trial.reason,null);
  assert.equal(trial.visible,false);
  assert.deepEqual(before,p);
  assert.deepEqual(before.slice(0,46*24*3),trial.pending.slice(0,46*24*3));
  assert.deepEqual(before.slice(-6),trial.pending.slice(-6));
  assert.notDeepEqual(before,trial.pending);
  assert.ok(trial.lift>0 && trial.lift<=trial.bound);
  const xyz=(buf,i)=>Array.from(buf.slice(i*3,i*3+3));
  const delta=add(xyz(trial.pending,TIP-2),mul(xyz(before,TIP-2),-1));
  for(let i=0;i<TIP+1;i++) {
    const want=add(xyz(before,i),mul(delta,weight(i)));
    assert.ok(xyz(trial.pending,i).every((x,j)=>Math.abs(want[j]-x)<1e-7));
  }
  const other=propose(m,identity,identity,region);
  assert.deepEqual(other.pending,trial.pending);
});
