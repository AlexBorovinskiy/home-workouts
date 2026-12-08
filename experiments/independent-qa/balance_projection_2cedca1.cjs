// Source blob b2e783dd0c8aa84bf91e7481cb3e3ce5fdc49532; node balance_projection.cjs balance_compare.json
const fs=require('node:fs');
function audit(d){return Object.entries(d).map(([name,v])=>{const h=v.heel_back_x_mm,t=v.toe_tip_x_mm,x=v.com_x_mm; if(!(t>h))throw Error("invalid interval"); const f=(x-h)/(t-h);return {name,f,margin_mm:Math.min(x-h,t-x),inside:f>=0&&f<=1,fraction_error:Math.abs(f-v.com_fraction_of_bony_foot_length),target_error_mm:v.support?x-1000*v.support.new_x:null,depth_mm:v.pelvis_drop_bottom_mm}})}
const d=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
const out=audit(d);
const bad=structuredClone(d);bad["FL 42 %"].com_x_mm=bad["FL 42 %"].heel_back_x_mm-1;
const neg=audit(bad)[2];
console.log(JSON.stringify({out,neg},null,2));
if(neg.inside||out.some(v=>v.fraction_error>1e-9))process.exitCode=1;
