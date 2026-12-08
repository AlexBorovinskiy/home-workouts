const fs=require('node:fs');
function audit(d){
 const I=()=>[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1];
 const mul=(a,b)=>Array.from({length:16},(_,i)=>{let c=i>>2,r=i%4;return [0,1,2,3].reduce((s,k)=>s+a[k*4+r]*b[c*4+k],0)});
 const T=v=>{let m=I();m.splice(12,3,...v);return m};
 const R=v=>{let t=Math.hypot(...v)*Math.PI/180;if(!t)return I();let [x,y,z]=v.map(q=>q/Math.hypot(...v)),c=Math.cos(t),s=Math.sin(t),k=1-c;return [c+x*x*k,y*x*k+z*s,z*x*k-y*s,0,x*y*k-z*s,c+y*y*k,z*y*k+x*s,0,x*z*k+y*s,y*z*k-x*s,c+z*z*k,0,0,0,0,1]};
 function run(inject){let distances=[];for(let f=0;f<d.source.frames;f++){let w=new Map([[d.joints[0].parent,I()]]);for(const j of d.joints){let p=j.pivot_parent_local_m,q=j.delta_per_frame[f],v=q.pivot_residual_mm.map((x,i)=>x/1000+p[i]);let m=mul(mul(mul(mul(w.get(j.parent),T(v)),R(q.rotvec_deg_parent_local)),T(p.map(x=>-x))),j.B);if(inject&&f===114&&j.id==='tmt_1_r')m[12]+=.001;w.set(j.child,m)}let a=w.get('metatarsal_1-r'),b=w.get('metatarsal_5-r');distances.push(1000*Math.hypot(...[12,13,14].map(i=>a[i]-b[i])))}return {frames:distances.length,rangeMm:Math.max(...distances)-Math.min(...distances),frame114Mm:distances[114],baselineMm:distances[0]}}
 let baseline=run(false),negative=run(true);return {baseline,negative,detected:negative.rangeMm>baseline.rangeMm+0.000001};
}
if(typeof module!=='undefined')module.exports=audit;
if(typeof require!=='undefined'&&require.main===module)console.log(JSON.stringify(audit(JSON.parse(fs.readFileSync(process.argv[2],'utf8'))),null,2));