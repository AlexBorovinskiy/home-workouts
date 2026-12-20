'use strict';
const assert=require('node:assert/strict');
const {loft,sub,cross,dot,norm,unit} = require('./section.js');
const {test} = require('node:test');
const station = (x,r,t=0) => [[x,0,0],[0,r,0],[0,0,r*.6],.2,t];
function inspect(slot) {
  const {positions:p,index:ix,tone:t}=slot;
  const point=i=>p.subarray(3*i,3*i+3);
  assert.ok(p.every(Number.isFinite));
  assert.ok(t.every(x=>x>=0 && x<=1));
  const edges=new Map();
  let volume=0;
  for(let i=0;i<ix.length;i+=3) {
    const [a,b,c]=ix.slice(i,i+3);
    const A=point(a), B=point(b), C=point(c);
    assert.ok(norm(cross(sub(B,A),sub(C,A)))>1e-12);
    volume+=dot(A,cross(B,C))/6;
    for(const [u,v] of [[a,b],[b,c],[c,a]]) {
      const key=u+','+v;
      assert.ok(!edges.has(key));
      edges.set(key,[v,u]);
    }
  }
  assert.ok(volume>0);
  for(const [v,u] of edges.values()) assert.ok(edges.has(v+','+u));
  assert.equal(p.length/3 - edges.size/2 + ix.length/3,2);
  return volume;
}
test('oriented closed surface across all sections and both caps',()=>{
  const m=loft(4,24,3);
  const a=[station(0,.01,1),station(.14,.04),station(.20,.03),station(.34,.008,1)];
  m.update(a);
  const v=inspect(m);
  const ix=m.index;
  const start=m.positions.slice();
  a[3][0][0]=.36;
  m.update(a);
  assert.equal(m.index,ix);
  assert.ok(inspect(m)>v);
  a[3][0][0]=.34;
  m.update(a);
  assert.deepEqual(m.positions,start);
});
test('refuse missing stations or degenerate directions',()=>{
  assert.throws(()=>loft(1),RangeError);
  assert.throws(()=>loft(3,5),RangeError);
  assert.throws(()=>loft(4).update([station(0,.02)]),RangeError);
  assert.throws(()=>unit([0,0,0]),/Degenerate/);
});
test('narrow ends and identically replayed sections',()=>{
  const m=loft(5);
  const base=[station(.02,.001,1),station(.10,.024),station(.17,.032),
              station(.24,.021),station(.31,.002,1)];
  m.update(base);
  const before=m.positions.slice();
  inspect(m);
  for(let i=0;i<100;i++) m.update(base);
  assert.deepEqual(before,m.positions);
});
