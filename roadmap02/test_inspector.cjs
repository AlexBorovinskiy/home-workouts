'use strict';
// No ZIP, network, DOM or donor data required. Run with Node 22+.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const vm = require('node:vm');
const html=readFileSync(join(__dirname,'inspect.html'),'utf8');
const code=html.match(/<script id="hip-core">([\s\S]*?)<\/script>/)[1];
const core=vm.runInNewContext(code+'\nInspection;', {crypto:require('node:crypto').webcrypto});
const {P,F,faces,Review,selection,checkFace,checkSlots,checkZip,buffer,render,pick}=core;
const plain=obj=>JSON.parse(JSON.stringify(obj));  // Normalize vm realms.
const eye=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1];
const face=z=>[-.01,-.01,z, .01,-.01,z, 0,.01,z];
const move=(x,y,z)=>[...eye.slice(0,12),x,y,z,1];
const cam={at:0,lock:true,yaw:0,tilt:0,zoom:1,panX:0,panY:0,anchor:[0,0,0],femur:false};
const frame={p:eye,f:eye};
function scene(p,f=face(.005),options={},frames=[frame]) {
  const out=buffer(101,101);
  render({p,f,frames},{...cam,...options},out);
  return out;
}

function rightSlots() {
  const p='["CTPelvis","fhs","pelvis","R","HIP_RIGHT.stl","mesh"]';
  const table=Array(160).fill(null);
  table[P]={id:p,geometry:p,group:'pelvis',mirrorZ:false};
  table[F]={id:'femur-r',geometry:'femur',group:'femur',mirrorZ:false};
  return table;
}

test('wrong archive digest fails before any parser',async()=>{
  await assert.rejects(checkZip(new TextEncoder().encode('PK not the pinned archive')),/SHA-256/);
});
test('right slots are mandatory even for a similar name or mirrored mesh',()=>{
  const table=rightSlots(), p=table[P].id;
  checkSlots(table);
  for (const [slot,change] of [[P,{id:p.replace('RIGHT','LEFT')}],[P,{mirrorZ:true}],
                                [F,{id:'femur-l'}],[F,{mirrorZ:true}]]) {
    const wrong=table.slice();
    wrong[slot]={...wrong[slot],...change};
    assert.throws(()=>checkSlots(wrong));
  }
});
test('the three requested samples fail closed on a wrong key, hold, phase or matrix',()=>{
  function fixture() {
    const frames=new Array(481);
    for(const [k,t] of [[0,0],[71,.5954892224107803],[240,2]]) {
      const matrices=Array(160).fill(null);
      matrices[P]=eye.slice();matrices[F]=eye.slice();
      frames[k]={t,phase:'descent',matrices};
    }
    frames[240].holdUntil=2.5;
    return {schema:'claude-v5d-ct-replay-v1',modelRevision:5,sourceCommit:core.pin.sourceCommit,
      frames,meshes:rightSlots()};
  }
  assert.deepEqual(plain(core.poses(fixture()).map(f=>f.key)),[0,71,240]);
  for(const alter of [
    d=>d.frames.pop(),d=>d.frames[71].t+=.001,d=>d.frames[240].holdUntil=2.25,
    d=>d.frames[71].phase='ascent',d=>d.frames[0].matrices[F][0]=NaN,
    d=>d.frames[240].matrices[P].pop(),d=>d.sourceCommit='wrong'
  ]) {
    const d=fixture();alter(d);
    assert.throws(()=>core.poses(d));
  }
});
test('P128 only, zero-based, no left, fractional or invalid face',()=>{
  assert.equal(checkFace(selection(0)),0);
  assert.equal(checkFace(selection(faces-1)),faces-1);
  for (const x of [-1,faces,1.2,'1',NaN,Infinity,null]) assert.throws(()=>selection(x));
  const a=new Review();
  for(const change of [{side:'left'},{slot:F},{slot:127},{face:-1}])
    assert.throws(()=>a.mark({...selection(2),...change},'inner'));
  assert.throws(()=>a.mark(selection(7),'auto'));
  assert.equal(a.values.size,0);
});
test('only manual labels, separate reviews, empty UNKNOWN survives JSON',()=>{
  const a=new Review(),b=new Review();
  const empty={inner:[],outer:[],UNKNOWN:[]};
  assert.deepEqual(plain(a.report('1').labels),empty);
  a.mark(selection(15),'outer');a.mark(selection(7),'inner');a.mark(selection(3),'inner');
  a.mark(selection(7),'inner');
  const doc=plain(a.report('1'));
  assert.deepEqual(doc.labels,{inner:[3,7],outer:[15],UNKNOWN:[]});
  assert.equal(doc.side,'right');assert.equal(doc.slot,128);assert.equal(doc.indexBase,0);
  assert.equal(doc.reviewer,'1');assert.equal(doc.source.zipSha256,core.pin.zipSha256);
  assert.equal(doc.schema,'roadmap02.right-acetabulum/1');
  assert.deepEqual(plain(b.report('2').labels),empty);
  assert.throws(()=>a.report(''));
});
test('relabel, removal and undo preserve exclusivity',()=>{
  const a=new Review(),p=selection(0);
  a.mark(p,'inner');a.mark(p,'outer');a.mark(p,'UNKNOWN');
  assert.deepEqual(plain(a.groups()),{inner:[],outer:[],UNKNOWN:[0]});
  a.mark(p,null);assert.equal(a.values.size,0);
  for(const k of ['UNKNOWN','outer','inner']) {a.undo();assert.equal(a.values.get(0),k);}
  a.undo();assert.equal(a.values.size,0);
});
test('the same original face survives several angles, scales and vertex winding',()=>{
  const off=face(0).map((v,i)=>i%3===0?v+.22:v);
  const t=face(0),rev=[...t.slice(3,6),...t.slice(0,3),...t.slice(6)];
  for(const yaw of [0,45,75,-30]) for(const tilt of [0,-28]) for(const zoom of [.75,2.5])
    for(const tri of [t,rev]) {
      const out=scene([...off,...tri],undefined,{yaw,tilt,zoom});
      assert.equal(pick(out,50.1,50.9).face,1);
    }
});
test('front only, ties blocked, no picking through femur or background',()=>{
  const out=scene([...face(0),...face(.002)]);
  assert.equal(pick(out,50,50).face,1);
  assert.equal(pick(scene([...face(.002),...face(0)]),50,50).face,0);
  for(const p of [[-1,0],[0,0],[101,50],[50,101],[NaN,10]]) assert.equal(pick(out,...p),null);
  assert.equal(pick(scene([...face(0),...face(0)]),50,50),null);
  assert.equal(pick(scene(face(0),face(.002),{femur:true}),50,50),null);
  assert.equal(pick(scene(face(0),face(-.002),{femur:true}),50,50).face,0);
});
test('visible depth varies within a single triangle, including a tied pixel',()=>{
  const slope=face(0);
  slope[2]=-.005;slope[5]=.005;
  const out=scene(face(0),slope,{femur:true});
  assert.equal(pick(out,48,50).face,0);
  assert.equal(pick(out,50,50),null);
  assert.equal(pick(out,52,50),null);
  assert.equal(out.id[50*101+50],-3);
  assert.equal(out.id[50*101+52],-2);
});
test('pelvis lock retains the original face and applies relative femur motion',()=>{
  const p=[0,1,0,0,-1,0,0,0,0,0,1,0,.07,-.14,.03,1];
  const frames=[frame,{p,f:p},{p,f:move(.22,-.14,.03)}];
  const sample=at=>scene(face(0),face(.003),{at,lock:true,femur:true},frames);
  assert.equal(pick(sample(1),50,50),null);
  assert.equal(pick(sample(2),50,50).face,0);
  for(const lock of [true,false]) {
    const out=scene(face(0),face(.003),{at:1,lock},frames);
    assert.equal(pick(out,50,50).face,0);
  }
});
