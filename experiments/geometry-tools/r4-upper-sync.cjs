// Diagnostic only. Standing-world delta, column-major metres. No gate change.
const fs=require('node:fs');
const audit=function audit(L,U){
const rows=U.rows.filter(r=>r.schedule==="arms_forward_ramp"),F=L.frames;if(rows.length!==F.length)throw Error("count");
const h0=F[0].pelvis.hip_centre_right,j0=F[0].pelvis.hip_centre_left;
let max=0,worst=0,holds=0;const out=F.map((f,i)=>{
const r=rows[i],h=f.pelvis.hip_centre_right,j=f.pelvis.hip_centre_left;
if(f.t!==r.t||f.direction!==r.direction||(f.hold_until??null)!==(r.hold_until??null)||i&&f.t<=F[i-1].t)throw Error("time "+i);
if(Math.abs(f.pelvis_drop_mm-r.drop_mm)>1e-8||Math.abs(f.pelvis.trunk_pitch_deg-r.trunk_pitch_legs_deg)>1e-8)throw Error("pose "+i);
const a=-.95*r.trunk_pitch_deg*Math.PI/180,c=Math.cos(a),s=Math.sin(a);
const rot=p=>[c*p[0]-s*p[1],s*p[0]+c*p[1],p[2]],q=rot(h0),d=h.map((v,k)=>v-q[k]),v=rot(j0).map((v,k)=>v+d[k]),e=Math.hypot(...v.map((v,k)=>v-j[k]));
if(e>max){max=e;worst=i}if(r.hold_until!=null)holds++;
return {t:f.t,hold_until:r.hold_until??null,pelvis_delta:[c,s,0,0,-s,c,0,0,0,0,1,0,...d,1],leftClosureM:e};
});return {max,worst,holds,rows:out};
};
module.exports={audit};
if(require.main===module){const [l,u]=process.argv.slice(2);console.log(JSON.stringify(audit(JSON.parse(fs.readFileSync(l)),JSON.parse(fs.readFileSync(u))),null,2));}
