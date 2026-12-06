// Diagnostic adapter contract, column-major metres, tolerance 1e-8 (not a project gate).
import fs from 'node:fs';
import crypto from 'node:crypto';
function audit(d){
 const names=["tibia","fibula","talus","calcaneus","forefoot","femur","patella"], out={frames:d.frames.length,matrices:0,issues:[],maxOrth:0,maxDet:0,maxMirror:0,maxAffine:0};
 for(let i=0;i<d.frames.length;i++){const f=d.frames[i];for(const side of ["right","left"]){const b=f["bones_"+side];if(Object.keys(b).sort().join()!==[...names].sort().join())out.issues.push([i,side,"keys"]);for(const n of names){const m=b[n];if(!Array.isArray(m)||m.length!==16||!m.every(Number.isFinite)){out.issues.push([i,side,n,"shape"]);continue;}out.matrices++;const a=Math.max(Math.abs(m[3]),Math.abs(m[7]),Math.abs(m[11]),Math.abs(m[15]-1));out.maxAffine=Math.max(out.maxAffine,a);let e=0;for(let j=0;j<3;j++)for(let k=0;k<3;k++)e=Math.max(e,Math.abs([0,1,2].reduce((s,l)=>s+m[4*j+l]*m[4*k+l],0)-(j===k?1:0)));const det=m[0]*(m[5]*m[10]-m[9]*m[6])-m[4]*(m[1]*m[10]-m[9]*m[2])+m[8]*(m[1]*m[6]-m[5]*m[2]);out.maxOrth=Math.max(out.maxOrth,e);out.maxDet=Math.max(out.maxDet,Math.abs(det-1));if(a>1e-8||e>1e-8||Math.abs(det-1)>1e-8)out.issues.push([i,side,n,"not rigid"]);if(side==="left"){const q=f.bones_right[n];if(q?.length===16){const s=[1,1,-1,1];const z=Math.max(...m.map((v,k)=>Math.abs(v-q[k]*s[k%4]*s[Math.floor(k/4)])));out.maxMirror=Math.max(out.maxMirror,z);if(z>1e-8)out.issues.push([i,side,n,"mirror"]);}}}}}return out;
}
const raw=fs.readFileSync(process.argv[2]);
if(crypto.createHash('sha1').update('blob '+raw.length+'\0').update(raw).digest('hex')!== '5d55cad41ce1251c4898c166f3fc7ea5927209f3')throw Error('wrong input blob');
const result=audit(JSON.parse(raw));console.log(JSON.stringify(result,null,2));if(result.issues.length)process.exitCode=1;
// Input a8f9c91ea43f1bb393fa35e50f4b77c4da915847/experiments/ankle-recalibration/results/squat_frames_v5d_r4.json
// Executed JS core and mutation controls: {"result":{"frames":337,"matrices":4718,"issues":[],"maxOrth":5.829314808636354e-11,"maxDet":5.031730587745642e-11,"maxMirror":0,"maxAffine":0},"controls":[{"label":"scale","detected":true},{"label":"row-major","detected":true},{"label":"reflection","detected":true}]}
// Node CLI not run.
