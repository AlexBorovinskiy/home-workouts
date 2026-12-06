// Proposed r5 only; no integration pin change. Diagnostic metres, column-major.
function check(L,U){
if(L.schema.revision!==5||U.source!=="results/squat_frames_v5d_r5.json")throw Error("revision");
const F=L.frames,R=U.rows.filter(r=>r.schedule==="arms_forward_ramp");
if(F.length!==337||R.length!==F.length)throw Error("count");
const h0=F[0].pelvis.hip_centre_right,j0=F[0].pelvis.hip_centre_left;
let maxMm=0,worst=0,holds=[],maxRightMm=0;
for(let i=0;i<F.length;i++){
const f=F[i],r=R[i],h=f.pelvis.hip_centre_right,j=f.pelvis.hip_centre_left;
if(f.t!==r.t||f.direction!==r.direction||(f.hold_until??null)!==(r.hold_until??null)||(i&&f.t<=F[i-1].t)||Math.abs(f.pelvis_drop_mm-r.drop_mm)>1e-8||Math.abs(f.pelvis.trunk_pitch_deg-r.trunk_pitch_legs_deg)>1e-8)throw Error("join "+i);
if(r.hold_until!=null)holds.push([i,r.t,r.hold_until]);
const a=-.95*r.trunk_pitch_deg*Math.PI/180,c=Math.cos(a),s=Math.sin(a),rot=p=>[c*p[0]-s*p[1],s*p[0]+c*p[1],p[2]],q=rot(h0),d=h.map((v,k)=>v-q[k]),err=(p,t)=>1000*Math.hypot(...rot(p).map((v,k)=>v+d[k]-t[k]));
const e=err(j0,j);if(e>maxMm){maxMm=e;worst=i}maxRightMm=Math.max(maxRightMm,err(h0,h));
}
return {frames:F.length,maxMm,worst,maxRightMm,holds,diagnosticPass:maxMm<=1e-5};
}
function run(L,U){
const baseline=check(L,U);
const m=JSON.parse(JSON.stringify(L));m.frames[25].pelvis.hip_centre_left[2]+=.01;
const shifted=check(m,U);
const n=JSON.parse(JSON.stringify(U));n.rows.find(r=>r.schedule==="arms_forward_ramp").t+=.001;
let timeRejected=false;try{check(L,n)}catch(e){timeRejected=true}
return {baseline,shifted,timeRejected};
}

module.exports={check,run};
if(require.main===module){const fs=require('node:fs');const [l,u]=process.argv.slice(2);console.log(JSON.stringify(run(JSON.parse(fs.readFileSync(l)),JSON.parse(fs.readFileSync(u))),null,2));}
