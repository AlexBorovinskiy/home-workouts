// Diagnostic parent-relative adapter audit; column-major metres.
import fs from 'node:fs';
import crypto from 'node:crypto';
function audit(d){
 const mul=(a,b)=>Array.from({length:16},(_,i)=>{let v=0;for(let k=0;k<4;k++)v+=a[i%4+4*k]*b[k+4*Math.floor(i/4)];return v});
 const inv=m=>{const a=Array.from({length:16},(_,i)=>i===15?1:0);for(let i=0;i<3;i++)for(let j=0;j<3;j++)a[i+4*j]=m[j+4*i];for(let i=0;i<3;i++)a[12+i]=-Array.from({length:3},(_,k)=>a[i+4*k]*m[12+k]).reduce((x,y)=>x+y,0);return a};
 const diff=(a,b)=>Math.max(...a.map((v,i)=>Math.abs(v-b[i]))), s=[1,1,-1,1],mirror=m=>m.map((v,i)=>v*s[i%4]*s[Math.floor(i/4)]);
 const pairs=[["tibia","fibula"],["tibia","talus"],["talus","calcaneus"],["calcaneus","forefoot"],["femur","tibia"],["femur","patella"]];
 const out={frames:d.frames.length,relativeMatrices:0,maxRecompose:0,maxMirror:0,fibulaFixedDrift:0,wrongOrderResidual:0};
 for(const f of d.frames)for(const [p,c] of pairs){const a=f.bones_right[p],b=f.bones_right[c],l=mul(inv(a),b),ll=mul(inv(f.bones_left[p]),f.bones_left[c]);out.relativeMatrices+=2;out.maxRecompose=Math.max(out.maxRecompose,diff(mul(a,l),b));out.maxMirror=Math.max(out.maxMirror,diff(mirror(l),ll));out.wrongOrderResidual=Math.max(out.wrongOrderResidual,diff(mul(l,a),b));if(c==="fibula")out.fibulaFixedDrift=Math.max(out.fibulaFixedDrift,diff(l,mul(inv(d.frames[0].bones_right[p]),d.frames[0].bones_right[c])));}
 return out;
}
const raw=fs.readFileSync(process.argv[2]);
const sha=crypto.createHash('sha1').update('blob '+raw.length+'\0').update(raw).digest('hex');
if(sha!=="6b5850c99be0e639ec85409c159a77dde157e106")throw Error('wrong blob '+sha);
const result=audit(JSON.parse(raw));
if(result.maxRecompose>1e-8||result.maxMirror>1e-8||result.fibulaFixedDrift>1e-8||result.wrongOrderResidual<0.01)throw Error(JSON.stringify(result));
console.log(JSON.stringify(result,null,2));
// Executed JS core, not Node CLI. Input commit 01717f7f568d9c03990b8d25de9eb3b5b095019c / experiments/ankle-recalibration/results/squat_frames_v5d_r3.json
// {"frames":85,"relativeMatrices":1020,"maxRecompose":4.8792303530831305e-11,"maxMirror":0,"fibulaFixedDrift":6.126571472364617e-12,"wrongOrderResidual":0.6528147462027947}
// Parent pairs are diagnostic, not a prescribed solver hierarchy. No contact or anatomy validation.
