// ENGINEER-GEOMETRY-01 v0.1; Node.js CLI, mm, row-major local-to-world rigid matrices.
// Input: {toleranceMm, contacts:[{id,segment,point,plane:{origin,normal}}],frames:[{t,active:[id],matrices:{segment:[16 numbers]}}]}
// Fixed world support planes; each activation starts a new tangential reference.
// Optional rigid preflight; explicit row-major input, no automatic reflection repair.
function rigidPreflight(m,tol){
 let e=0;
 for(let i=0;i<3;i++)for(let j=0;j<3;j++){let s=0;for(let k=0;k<3;k++)s+=m[4*i+k]*m[4*j+k];e=Math.max(e,Math.abs(s-(i===j?1:0)));}
 const [a,b,c,,d,e1,f,,g,h,i]=m;
 const det=a*(e1*i-f*h)-b*(d*i-f*g)+c*(d*h-e1*g);
 return e<=tol&&Math.abs(det-1)<=tol;
}
function validate(d){
 const rt=d.rigidTolerance;if(rt!==undefined&&(!Number.isFinite(rt)||rt<=0||rt>=1))throw Error('invalid rigidTolerance');
 const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0), sub=(a,b)=>a.map((x,i)=>x-b[i]), norm=a=>Math.hypot(...a);
 const vec=a=>Array.isArray(a)&&a.length===3&&a.every(Number.isFinite);
 const tol=d.toleranceMm;if(!Number.isFinite(tol)||tol<0||!d.frames.length||!d.contacts.length)throw Error("invalid input");
 const ids=new Set(), refs=new Map();
 for(const c of d.contacts){if(ids.has(c.id)||!vec(c.point)||!vec(c.plane.origin)||!vec(c.plane.normal)||Math.abs(norm(c.plane.normal)-1)>1e-8)throw Error("invalid contact");ids.add(c.id);}
 let prev=-Infinity;
 return d.frames.map(f=>{
 if(!Number.isFinite(f.t)||f.t<=prev||!Array.isArray(f.active)||f.active.some(x=>!ids.has(x)))throw Error("invalid frame");prev=f.t;
 const rows=d.contacts.map(c=>{
 const m=f.matrices[c.segment];if(!Array.isArray(m)||m.length!==16||!m.every(Number.isFinite)||m.slice(12).some((x,i)=>Math.abs(x-[0,0,0,1][i])>1e-8))throw Error("invalid matrix");
 if(rt!==undefined&&!rigidPreflight(m,rt))throw Error("non-rigid matrix: "+c.segment+" at "+f.t);
 const p=[0,1,2].map(i=>dot(m.slice(i*4,i*4+3),c.point)+m[i*4+3]);
 const n=c.plane.normal, gap=dot(sub(p,c.plane.origin),n), active=f.active.includes(c.id);
 if(!active)refs.delete(c.id);else if(!refs.has(c.id))refs.set(c.id,p);
 const delta=active?sub(p,refs.get(c.id)):[0,0,0], slip=norm(delta.map((x,i)=>x-dot(delta,n)*n[i]));
 const penetration=Math.max(0,-gap), lift=active?Math.max(0,gap):0, closure=active?Math.hypot(gap,slip):null;
 return {id:c.id,active,world:p,gap,penetration,lift,slip,closure,fail:penetration>tol||lift>tol||slip>tol};
 });
 return {t:f.t,activeCount:rows.filter(r=>r.active).length,fail:rows.some(r=>r.fail),maxClosure:Math.max(0,...rows.map(r=>r.closure??0)),contacts:rows};
 });
}
function selftest(){
 const mat=(x,y,z)=>[1,0,0,x,0,1,0,y,0,0,1,z,0,0,0,1];
 const contacts=["L","R","HL","HR"].map(id=>({id,segment:id,point:[0,0,0],plane:{origin:[0,0,0],normal:[0,1,0]}}));
 const base={L:mat(0,0,0),R:mat(0,0,100),HL:mat(500,0,0),HR:mat(500,0,100)};
 const run=(change,active=["L","R","HL","HR"])=>validate({toleranceMm:0.1,contacts,frames:[{t:0,active:contacts.map(c=>c.id),matrices:base},{t:1,active,matrices:{...base,...change}}]})[1];
 const tests=[["fixed",run({}),false],["slide",run({HL:mat(502,0,0)}),true],["lift",run({R:mat(0,2,100)}),true],["penetration",run({L:mat(0,-2,0)}),true],["release",run({R:mat(0,2,100)},["L","HL","HR"]),false],["inactive penetration",run({R:mat(0,-2,100)},["L","HL","HR"]),true]];
 return tests.map(([name,r,expected])=>({name,expected,actual:r.fail,pass:r.fail===expected,maxClosure:r.maxClosure}));
}

 // Independent expected contact schedule: half-open intervals [start,end), final end must exceed final frame time.
function validateExpected(d){
 const ids=new Set(d.contacts.map(c=>c.id)), schedule=d.expectedSchedule;
 if(!Array.isArray(schedule)||!schedule.length)throw Error("missing independent expectedSchedule");
 for(let i=0;i<schedule.length;i++){const s=schedule[i];if(!Number.isFinite(s.start)||!Number.isFinite(s.end)||s.start>=s.end||!Array.isArray(s.active)||!s.active.length||new Set(s.active).size!==s.active.length||s.active.some(x=>!ids.has(x))||(i&&s.start!==schedule[i-1].end))throw Error("invalid expectedSchedule");}
 const mismatches=d.frames.map(f=>{const s=schedule.find(s=>f.t>=s.start&&f.t<s.end);if(!s)throw Error("uncovered frame");if(!Array.isArray(f.active)||new Set(f.active).size!==f.active.length||f.active.some(x=>!ids.has(x)))throw Error("invalid declared contacts");return {expected:s.active,missing:s.active.filter(x=>!f.active.includes(x)),unexpected:f.active.filter(x=>!s.active.includes(x))};});
 const rows=validate({...d,frames:d.frames.map((f,i)=>({...f,active:mismatches[i].expected}))});
 return rows.map((r,i)=>({...r,...mismatches[i],fail:r.fail||!!(mismatches[i].missing.length||mismatches[i].unexpected.length)}));
}
function scheduleTests(){
 const ids=["L","R","HL","HR"], mat=y=>[1,0,0,0,0,1,0,y,0,0,1,0,0,0,0,1], contacts=ids.map(id=>({id,segment:id,point:[0,0,0],plane:{origin:[0,0,0],normal:[0,1,0]}})), base=Object.fromEntries(ids.map(id=>[id,mat(0)])), reduced=ids.filter(x=>x!=="HL");
 const run=(release,allowed)=>{const d={toleranceMm:.1,contacts,expectedSchedule:allowed?[{start:0,end:1,active:ids},{start:1,end:2,active:reduced},{start:2,end:3,active:ids}]:[{start:0,end:3,active:ids}],frames:[{t:0,active:ids,matrices:base},{t:1,active:release?reduced:ids,matrices:release?{...base,HL:mat(10)}:base},{t:2,active:ids,matrices:base}]};return validateExpected(d)[1];};
 return [["fixed",run(false,false),false],["hidden lift",run(true,false),true],["authorized release",run(true,true),false],["unexpected contact",run(false,true),true]].map(([name,r,expected])=>({name,pass:r.fail===expected,missing:r.missing,unexpected:r.unexpected,lift:r.contacts.find(c=>c.id==="HL").lift}));
}
function rigidTests(){
 const base=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1];
 const cases=[["identity",base,true],["rotation",[0,-1,0,0,1,0,0,0,0,0,1,0,0,0,0,1],true],...[[0,-1],[0,2],[1,.1]].map(([i,v])=>{const m=base.slice();m[i]=v;return ["mutation "+i+"="+v,m,false]})];
 return cases.map(([name,m,expected])=>{let actual=true;try{validateExpected({rigidTolerance:1e-6,toleranceMm:.1,contacts:[{id:"A",segment:"A",point:[0,0,0],plane:{origin:[0,0,0],normal:[0,1,0]}}],expectedSchedule:[{start:0,end:1,active:["A"]}],frames:[{t:0,active:["A"],matrices:{A:m}}]});}catch(e){if(!String(e).includes("non-rigid matrix"))throw e;actual=false;}return {name,expected,actual,pass:expected===actual};});
}
if(typeof require!=="undefined"&&require.main===module){const fs=require("fs");const out=process.argv[2]==="--selftest"?[...selftest(),...scheduleTests(),...rigidTests()]:validateExpected(JSON.parse(fs.readFileSync(process.argv[2],"utf8")));console.log(JSON.stringify(out,null,2));if(out.some(x=>x.pass===false||x.fail===true))process.exitCode=1;}
