// Pinned v5d interface audit; column-major, metres, Z reflection.
import fs from 'node:fs';
import crypto from 'node:crypto';
function audit(d){
 const s=[1,1,-1,1], bones=["tibia","fibula","talus","calcaneus","forefoot","femur"], mirror=m=>m.map((v,i)=>v*s[i%4]*s[Math.floor(i/4)]), diff=(a,b)=>Math.max(...a.map((v,i)=>Math.abs(v-b[i]))), dot=(a,b)=>a.reduce((z,v,i)=>z+v*b[i],0);
 if(d.schema.name!=="claude-squat-frames/1")throw Error("schema");
 const o={frames:d.frames.length,pairs:0,maxMirror:0,maxOrth:0,maxDet:0,maxAffine:0,maxClosure:0,maxForefoot:0,maxHipMirror:0,minDt:Infinity,nonIncreasing:0};
 for(let i=0;i<d.frames.length;i++){const f=d.frames[i], first=d.frames[0];if(i){const dt=f.t-d.frames[i-1].t;o.minDt=Math.min(o.minDt,dt);if(dt<=0)o.nonIncreasing++;}
 o.maxHipMirror=Math.max(o.maxHipMirror,diff(f.pelvis.hip_centre_left,f.pelvis.hip_centre_right.map((v,j)=>v*s[j])));
 for(const b of bones){const r=f.bones_right[b],l=f.bones_left[b];for(const m of [r,l]){if(!Array.isArray(m)||m.length!==16||!m.every(Number.isFinite))throw Error("matrix");const c=[m.slice(0,3),m.slice(4,7),m.slice(8,11)];for(let j=0;j<3;j++)for(let k=0;k<3;k++)o.maxOrth=Math.max(o.maxOrth,Math.abs(dot(c[j],c[k])-Number(j===k)));const [a,u,v]=c;o.maxDet=Math.max(o.maxDet,Math.abs(dot(a,[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]])-1));o.maxAffine=Math.max(o.maxAffine,Math.abs(m[3]),Math.abs(m[7]),Math.abs(m[11]),Math.abs(m[15]-1));}
 o.pairs++;o.maxMirror=Math.max(o.maxMirror,diff(l,mirror(r)));if(b==="forefoot")o.maxForefoot=Math.max(o.maxForefoot,diff(r,first.bones_right[b]),diff(l,first.bones_left[b]));if(i===d.frames.length-1)o.maxClosure=Math.max(o.maxClosure,diff(r,first.bones_right[b]),diff(l,first.bones_left[b]));}}
 return o;
}
const raw=fs.readFileSync(process.argv[2]);
const sha=crypto.createHash('sha1').update('blob '+raw.length+'\0').update(raw).digest('hex');
if(sha!=='029b97bcea2cd73259e8834932c45685007d9f3b')throw Error('wrong blob '+sha);
const d=JSON.parse(raw); const result=audit(d); const bad=JSON.parse(raw);bad.frames[0].bones_left.femur[14]+=0.01;const negative=audit(bad).maxMirror;if(negative<0.0099)throw Error('negative control');console.log(JSON.stringify({result,negative},null,2));
// Executed JS core (not Node CLI): {"ref":"e916a3f97b679174ab06eac203f23420c1eff95d","pin":"029b97bcea2cd73259e8834932c45685007d9f3b","path":"experiments/ankle-recalibration/results/squat_frames_v5d.json","result":{"frames":87,"pairs":522,"maxMirror":0,"maxOrth":5.829314808636354e-11,"maxDet":5.0317083832851495e-11,"maxAffine":0,"maxClosure":0,"maxForefoot":0,"maxHipMirror":0,"minDt":-0.00015489455169870325,"nonIncreasing":2},"negative":0.01}
// Diagnostic only; no mesh contact, anatomical or clinical validation.
