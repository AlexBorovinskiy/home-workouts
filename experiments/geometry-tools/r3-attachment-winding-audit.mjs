// Real r3 matrices; synthetic attachment triangle, NOT actual mesh geometry.
import fs from 'node:fs';
import crypto from 'node:crypto';
function audit(d){
 const S=v=>[v[0],v[1],-v[2]], axial=v=>S(v).map(x=>-x), sub=(a,b)=>a.map((x,i)=>x-b[i]), cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]], norm=v=>Math.hypot(...v), err=(a,b)=>norm(sub(a,b));
 const point=(m,p)=>[0,1,2].map(i=>m[i]*p[0]+m[i+4]*p[1]+m[i+8]*p[2]+m[i+12]);
 const p=[[.013,.027,.041],[.043,.031,.052],[.018,.064,.039]];
 const normal=q=>cross(sub(q[1],q[0]),sub(q[2],q[0]));
 let o={pairs:0,pointErrorM:0,windingNormalErrorM2:0,axialErrorM2:0,wrongWindingResidualM2:0};
 for(const f of d.frames)for(const k of Object.keys(f.bones_right)){
 const a=f.bones_right[k],b=f.bones_left[k];if(!b)throw Error(k);
 const q=p.map(v=>point(a,v)), l=p.map(v=>point(b,S(v)));
 for(let i=0;i<3;i++)o.pointErrorM=Math.max(o.pointErrorM,err(S(q[i]),l[i]));
 const n=normal(q), nl=normal(l), flipped=normal([l[0],l[2],l[1]]);
 o.axialErrorM2=Math.max(o.axialErrorM2,err(axial(n),nl));
 o.windingNormalErrorM2=Math.max(o.windingNormalErrorM2,err(S(n),flipped));
 o.wrongWindingResidualM2=Math.max(o.wrongWindingResidualM2,err(S(n),nl));o.pairs++;
 }
 if(o.pairs!==595||o.pointErrorM>1e-10||o.windingNormalErrorM2>1e-12||o.axialErrorM2>1e-12||o.wrongWindingResidualM2<1e-4)throw Error(JSON.stringify(o));return o;
}
const raw=fs.readFileSync(process.argv[2]);
const sha=crypto.createHash('sha1').update('blob '+raw.length+'\0').update(raw).digest('hex');
if(sha!=='6b5850c99be0e639ec85409c159a77dde157e106')throw Error('wrong blob '+sha);
console.log(JSON.stringify(audit(JSON.parse(raw)),null,2));
// Input 01717f7f568d9c03990b8d25de9eb3b5b095019c/experiments/ankle-recalibration/results/squat_frames_v5d_r3.json
// Executed JS core: {"pairs":595,"pointErrorM":0,"windingNormalErrorM2":0,"axialErrorM2":0,"wrongWindingResidualM2":0.0023439709896965954}
// Node CLI not run. Synthetic points, no actual mesh or anatomical validation.
