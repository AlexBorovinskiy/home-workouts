// ENGINEER-GEOMETRY-01 v0.1; Node.js CLI, mm, row-major local-to-world rigid matrices.
// Input: {toleranceMm, contacts:[{id,segment,point,plane:{origin,normal}}],frames:[{t,active:[id],matrices:{segment:[16 numbers]}}]}
// Fixed world support planes; each activation starts a new tangential reference.
function validate(d){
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
if(typeof require!=="undefined"&&require.main===module){const fs=require("fs");const out=process.argv[2]==="--selftest"?selftest():validate(JSON.parse(fs.readFileSync(process.argv[2],"utf8")));console.log(JSON.stringify(out,null,2));if(out.some(x=>x.pass===false||x.fail===true))process.exitCode=1;}
