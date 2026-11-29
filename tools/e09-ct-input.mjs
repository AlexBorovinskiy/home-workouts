// E09-CT-INPUT: no inference of centres, axes or contact from skin markers.
import fs from 'node:fs';
import crypto from 'node:crypto';
import {pathToFileURL} from 'node:url';
const pinned='cd0eea1102bf245dc9070102696be11c1c1de769bb7e40ea28d0bf5f942cfbf4';
const roles=['pelvis','hipR','kneeR','ankleR','hipL','kneeL','ankleL'];
const indices={LASI:23,RASI:24,LPSI:25,RPSI:26,heelL:31,toeL:32,heelR:37,toeR:38};
const str=x=>typeof x==='string'&&x.trim().length>0;
const vec=(x,n)=>Array.isArray(x)&&x.length===n&&x.every(Number.isFinite);
const require=(ok,msg)=>{if(!ok)throw Error(msg)};
export function convert(raw,s,synthetic=false){
 const sha=crypto.createHash('sha256').update(raw).digest('hex');
 require(synthetic||sha===pinned,'Unexpected raw E09 SHA256');
 require(s?.rawSha256===sha,'Sidecar raw SHA mismatch');
 require(str(s.axisEvidence)&&str(s.contactEvidence)&&str(s.phaseEvidence),'Missing axis/contact/phase evidence');
 const c=s.coordinates,r=c?.sourceToCanonical?.rotationRowMajor,t=c?.sourceToCanonical?.translationM;
 require(c?.units==='m'&&c.timeUnits==='s'&&c.handedness==='right'&&c.calibration?.scaleKnown===true&&['x','y','z'].every(k=>str(c.axes?.[k]))&&vec(r,9)&&vec(t,3),'Missing metric calibration');
 const rows=[r.slice(0,3),r.slice(3,6),r.slice(6,9)];
 const dot=(a,b)=>a.reduce((sum,x,i)=>sum+x*b[i],0);
 const [a,b,d]=rows;
 require(rows.every((x,i)=>rows.every((y,j)=>Math.abs(dot(x,y)-Number(i===j))<1e-5))&&Math.abs(dot(a,[b[1]*d[2]-b[2]*d[1],b[2]*d[0]-b[0]*d[2],b[0]*d[1]-b[1]*d[0]])-1)<1e-5,'Invalid proper rotation');
 for(const role of roles){
  const def=s.channelDefinitions?.[role];
  require(def?.kind===(role==='pelvis'?'pelvis_origin':'joint_center')&&str(def.anatomicalDefinition)&&str(def.derivation)&&['model_estimate','measured_center','reconstructed_video','synthetic'].includes(def.provenance)&& (synthetic||def.provenance!=='synthetic'),'Missing centre definition: '+role);
 }
 require(Array.isArray(s.samples)&&s.samples.length===233,'Expected 233 sidecar samples');
 const lines=raw.toString('utf8').replace(/^\uFEFF/,'').replace(/\r?\n$/,'').split(/\r?\n/);
 require(lines.length===233,'Expected 233 raw samples');
 const frames=lines.map((line,i)=>{
  const cells=line.split(',');if(cells.length===118&&cells[117].trim()==='')cells.pop();
  require(cells.length===117&&cells.every(x=>x.trim()!==''&&Number.isFinite(Number(x))),'Invalid raw row '+i);
  const sample=s.samples[i];
  require(sample?.t===i/100&&str(sample.phase)&&(i!==0||sample.phase==='standing'),'Invalid time/phase '+i);
  const markers={};
  for(const [name,j] of Object.entries(indices))markers[name]={position:cells.slice(3*j,3*j+3).map(x=>Number(x)/1000),confidence:null,occluded:null};
  for(const role of roles){require(vec(sample.centres?.[role],3),'Missing centre '+role+' at '+i);markers[role]={position:sample.centres[role],confidence:null,occluded:null};}
  for(const side of ['left','right'])require(sample.contacts?.[side]?.state==='contact'&&str(sample.contacts[side].evidence),'Planted contact not documented at '+i+' '+side);
  return {t:i/100,phase:sample.phase,markers,contacts:sample.contacts};
 });
 return {schemaVersion:'0.1',trialId:synthetic?'synthetic-fixture':'m01_s02_e09',source:{kind:synthetic?'synthetic':'measured_markers',url:synthetic?null:'https://zenodo.org/records/23104965',version:'1.0',toolVersion:'e09-ct-input/1',license:synthetic?null:'PDDL',rawSha256:sha},coordinates:c,channelDefinitions:s.channelDefinitions,provenance:{axisEvidence:s.axisEvidence,contactEvidence:s.contactEvidence,phaseEvidence:s.phaseEvidence,centres:'sidecar; not inferred from raw markers',centreUnits:'m in source axes'},frames};
}
export function selftest(){
 const raw=Buffer.from(Array(233).fill(Array(117).fill('1000').join(',')).join('\n'));
 const s={rawSha256:crypto.createHash('sha256').update(raw).digest('hex'),axisEvidence:'synthetic',contactEvidence:'synthetic',phaseEvidence:'synthetic',coordinates:{units:'m',timeUnits:'s',handedness:'right',axes:{x:'right',y:'up',z:'forward'},calibration:{scaleKnown:true},sourceToCanonical:{rotationRowMajor:[1,0,0,0,1,0,0,0,1],translationM:[0,0,0]}},channelDefinitions:Object.fromEntries(roles.map(k=>[k,{kind:k==='pelvis'?'pelvis_origin':'joint_center',anatomicalDefinition:'synthetic',derivation:'synthetic',provenance:'synthetic'}])),samples:Array.from({length:233},(_,i)=>({t:i/100,phase:i===0?'standing':'synthetic',centres:Object.fromEntries(roles.map(k=>[k,[0,0,0]])),contacts:{left:{state:'contact',evidence:'synthetic'},right:{state:'contact',evidence:'synthetic'}}}))};
 const out=convert(raw,s,true);require(out.frames.length===233&&out.frames[232].t===2.32&&out.frames[0].markers.LASI.position[0]===1,'Preservation failure');
 for(const mutate of [x=>delete x.axisEvidence,x=>delete x.channelDefinitions.hipL,x=>delete x.samples[50].contacts.left,x=>x.samples[50].t=0]){
  const bad=JSON.parse(JSON.stringify(s));mutate(bad);let rejected=false;try{convert(raw,bad,true)}catch{rejected=true}require(rejected,'Negative test failed');
 }
 console.log('Synthetic preservation and four rejection tests PASS');
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 if(process.argv[2]==='--selftest')selftest();
 else {require(process.argv.length===5,'Usage: node tools/e09-ct-input.mjs raw.txt sidecar.json output.json');const out=convert(fs.readFileSync(process.argv[2]),JSON.parse(fs.readFileSync(process.argv[3],'utf8')));fs.writeFileSync(process.argv[4],JSON.stringify(out,null,2));}
}
