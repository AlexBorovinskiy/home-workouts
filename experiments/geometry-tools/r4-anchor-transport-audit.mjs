// Diagnostic only: anchor consistency across saved r4 frames, not anatomical validation.
import fs from 'node:fs';
import crypto from 'node:crypto';
function audit(d){
 const p=(m,v)=>[0,1,2].map(i=>m[i]*v[0]+m[i+4]*v[1]+m[i+8]*v[2]+m[i+12]);
 const inv=(m,v)=>[0,4,8].map(j=>[0,1,2].reduce((s,i)=>s+m[j+i]*(v[i]-m[12+i]),0));
 const dist=(a,b)=>Math.hypot(...a.map((x,i)=>x-b[i]))*1000;
 const f0=d.frames[0], out={frames:d.frames.length,checks:0,maxMm:{},worst:{},negativeMm:0};
 for(const side of ["right","left"]){
 const key="bones_"+side, mirror=v=>side==="right"?v:[v[0],v[1],-v[2]];
 for(const [bone,anchor] of [["femur","hip"],["femur","knee"],["tibia","knee"]]){
 const target=f=>anchor==="hip"?f.pelvis["hip_centre_"+side]:mirror(f.knee_centre_right);
 const local=inv(f0[key][bone],target(f0)), name=side+"_"+bone+"_"+anchor;out.maxMm[name]=0;
 for(let i=0;i<d.frames.length;i++){const f=d.frames[i],e=dist(p(f[key][bone],local),target(f));out.checks++;if(e>out.maxMm[name]){out.maxMm[name]=e;out.worst[name]=i;}}
 if(side==="right"&&bone==="tibia"){const m=[...d.frames[20][key][bone]];m[12]+=.01;out.negativeMm=dist(p(m,local),target(d.frames[20]));}
 }
 }return out;
}
const raw=fs.readFileSync(process.argv[2]);
if(crypto.createHash('sha1').update('blob '+raw.length+'\0').update(raw).digest('hex')!=='5d55cad41ce1251c4898c166f3fc7ea5927209f3')throw Error('wrong input blob');
const result=audit(JSON.parse(raw));
if(result.checks!==2022||Math.abs(result.negativeMm-10)>1e-5)throw Error('control failed');
console.log(JSON.stringify(result,null,2));
// Input commit a8f9c91ea43f1bb393fa35e50f4b77c4da915847, experiments/ankle-recalibration/results/squat_frames_v5d_r4.json
// Executed JS core: {"frames":337,"checks":2022,"maxMm":{"right_femur_hip":1.2821905963974397e-9,"right_femur_knee":6.37217472780676e-9,"right_tibia_knee":1.2825697321776786e-9,"left_femur_hip":1.2821905963974397e-9,"left_femur_knee":6.37217472780676e-9,"left_tibia_knee":1.2825697321776786e-9},"worst":{"right_femur_hip":5,"right_femur_knee":153,"right_tibia_knee":114,"left_femur_hip":5,"left_femur_knee":153,"left_tibia_knee":114},"negativeMm":10.000000000931653}
// Node CLI not run. Anchors inferred from standing; rigid transpose inverse.
