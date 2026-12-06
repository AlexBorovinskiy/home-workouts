import { chromium } from 'playwright';
import {createCtAnklePlayer} from './ct-ankle-player.mjs';
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import { spawn } from 'node:child_process';
import http from 'node:http';
import { loadCTReference } from './ct-reference-input.mjs';
import {createSoftContactPlayer} from './ct-soft-contact-player.mjs';
import {checkSoftContactPlayer} from './check-ct-soft-contact-player.mjs';
import {donorThicknessProfile} from './ct-soft-contact-donor.mjs';
import {createPlantedLegGallery} from './ct-planted-leg-view.mjs';
import {loadPelvisPixelPicks} from './ct-pelvis-pixel-picks.mjs';
import {upperBodyMeshKeys} from './ct-v5d-upper-assets.mjs';
import {createReferencePlaybackPage, createVisualSquatPlaybackPage, referencePlaybackPrefix,
 referencePlaybackViews, visualSquatPlaybackPrefix,visualSquatComparisonFiles} from './ct-reference-playback.mjs';

async function loadRetargetInput() {
 const inputPath=process.env.EXERCISE_REFERENCE_CONFIG;
 if(process.env.REFERENCE_CT_SMOKE==='1' && inputPath)throw Error('Choose one reference input');
 if(process.env.REFERENCE_CT_SMOKE==='1')
  return {smoke:true,trialId:'CT-ROUND-TRIP',displacementScale:1,stepDurationS:.1};
 return inputPath?loadCTReference(inputPath):null;
}

const retargetInput=await loadRetargetInput();
const visualTrackFile=process.env.CT_VISUAL_SQUAT_TRACK;
const visualRequested=process.env.CT_VISUAL_SQUAT==='1'||Boolean(visualTrackFile);
const ankleRequested=process.env.CT_ANKLE_MODULE==='1';
const nominalStanceRequested=process.env.CT_NOMINAL_STANCE==='1';
const softContactRequested=process.env.CT_SOFT_CONTACT_STANCE==='1';
const plantedLegRequested=process.env.CT_PLANTED_LEG==='1';
const bilateralSurfaceRequested=process.env.CT_BILATERAL_SURFACE==='1';
const axialTrackFile=process.env.CT_BILATERAL_AXIAL_TRACK;
const axialRegistrationRequested=process.env.CT_AXIAL_REGISTRATION==='1';
const upperAssetsRequested=process.env.CT_V5D_UPPER_ASSETS==='1';
if([visualRequested,ankleRequested,nominalStanceRequested,softContactRequested,plantedLegRequested,bilateralSurfaceRequested,Boolean(axialTrackFile),axialRegistrationRequested,upperAssetsRequested,Boolean(retargetInput)].filter(Boolean).length>1)
 throw Error('Choose a single CT audit mode');
const pixelConfig=process.env.CT_PELVIS_PIXEL_PICKS;
if(pixelConfig&&!retargetInput?.smoke)throw Error('CT pelvis pixel picks require REFERENCE_CT_SMOKE=1');
const requireComplete=process.env.REFERENCE_CT_REQUIRE_COMPLETE==='1';
const measuredInput=['measured_markers','reconstructed_video'].includes(retargetInput?.kind);
if(requireComplete&&!measuredInput)throw Error('A non-synthetic reference config is required for the measured CI run');
const output = path.resolve(process.env.CT_QA_OUTPUT_DIR||'qa-results');
await fs.mkdir(output,{recursive:true});
const logs=[];
const log=(...x)=>{const s=x.map(v=>typeof v==='string'?v:JSON.stringify(v)).join(' ');logs.push(new Date().toISOString()+' '+s);console.log(s)};
const actionMessage=message=>message.replaceAll('%','%25').replaceAll('\r','%0D').replaceAll('\n','%0A');
const server=spawn('python3',['-m','http.server','8765','--bind','127.0.0.1'],{stdio:'ignore'});
let browser,page,monitor;
let pelvisCaptureError;
const origin='http://127.0.0.1:8765';
const statuses=['status','ctStatus','cacheInfo','fhsStorage','thoraxStatus','pelvisStatus','femurStatus','lowerStatus','skullStatus','shoulderStatus','armFitStatus','rigStatus','axisStatus','depthStatus','depthBatchStatus','reportStatus'];
async function snapshot(){return page.evaluate(ids=>Object.fromEntries(ids.map(id=>[id,document.getElementById(id)?.textContent?.trim()||''])),statuses)}
async function savePelvisPixelCandidates(){
 const resultFile=path.join(output,'ct-pelvis-pixel-candidates.json');
 let report;
 try{
  const {manifestSha256,reference,annotations,missingLabels}=await loadPelvisPixelPicks(pixelConfig);
  const placements=await page.evaluate(picks=>picks.map(({label,view,pixel,evidence})=>{
   const annotation={label,file:view.file,meshId:view.meshId,sourceSha256:view.source.sha256,pixel,evidence};
   try{
    const hit=window.__unifiedSurfaceQA.raycastIsolatedPelvisPixel(view,pixel,label);
    return hit?{...annotation,hit}:{...annotation,error:'Pixel ray did not hit the named mesh'};
   }catch(error){return {...annotation,error:error.message};}
  }),annotations);
  report={status:'anatomical_review_pending',manifestSha256,reference,missingLabels,placements};
  const count=placements.filter(placement=>placement.hit).length;
  const summary=`${count}/${placements.length} annotated pixels hit the named mesh. Anatomical review pending.`;
  log('CT PELVIS PIXELS',summary);
  if(process.env.GITHUB_STEP_SUMMARY)console.log('::notice title=CT pelvis pixel replay::'+summary);
 }catch(error){
  report={status:'pixel_replay_failed',error:error.message};
  log('CT PELVIS PIXELS',error.message);
  if(process.env.GITHUB_STEP_SUMMARY)console.log('::warning title=CT pelvis pixel replay::'+actionMessage(error.message));
 }
 await fs.writeFile(resultFile,JSON.stringify(report,null,2));
}
async function waitServer(){
 for(let i=0;i<60;i++){
  const ok=await new Promise(resolve=>{
   const req=http.get(origin+'/',{agent:false},res=>{res.on('error',()=>resolve(false));res.on('end',()=>resolve(res.statusCode===200));res.resume()});
   req.on('error',()=>resolve(false));req.setTimeout(3000,()=>req.destroy());
  });
  if(ok)return;
  await new Promise(r=>setTimeout(r,500));
 }
 throw Error('Local HTTP server failed');
}
async function saveCtAnkle(){
 const {ctAnkle,pictures}=await page.evaluate(()=>window.__squatReserveAudit({ankleModule:true}));
 if(!ctAnkle?.sides?.l||!ctAnkle?.sides?.r||!Array.isArray(pictures))throw Error('No bilateral CT ankle replay');
 const folder=path.join(output,'ankle');
 await fs.mkdir(folder,{recursive:true});
 await fs.writeFile(path.join(folder,'ct-ankle.json'),JSON.stringify(ctAnkle,null,2));
 for(const {name,data} of pictures){
  if(typeof data!=='string'||data.length<1000||!/^ankle-[rl]-(ankle|subtalar)-(side|front)-(before|after)-[0-9]{3}\.jpg$/.test(name))
   throw Error('Invalid CT ankle frame '+name);
  await fs.writeFile(path.join(folder,name),Buffer.from(data,'base64'));
 }
 await fs.writeFile(path.join(folder,'ct-ankle.html'),createCtAnklePlayer(ctAnkle));
 const summary=Object.fromEntries(Object.entries(ctAnkle.sides).map(([side,row])=>[side,
  Object.fromEntries(Object.entries(row.motions).map(([joint,m])=>[joint,{
   range:m.range,checked:m.sampleCount,before:m.beforeHitFrames,after:m.afterHitFrames,
   independence:m.maxIndependenceError,neutral:m.neutralError,
  }]))]));
 log('CT ANKLE',summary);
 if(process.env.GITHUB_STEP_SUMMARY)
  console.log('::notice title=Isolated CT ankle::'+actionMessage(JSON.stringify(summary)));
}
async function savePlantedCtLeg(){
 const folder=path.join(output,'planted-leg');
 await fs.mkdir(folder,{recursive:true});
 const seed=JSON.parse(await fs.readFile('.qa-cache/planted-leg-stance.json','utf8'));
 const {plantedLeg,pictures}=await page.evaluate(plantedLeg=>window.__squatReserveAudit({plantedLeg}),seed);
 if(!plantedLeg?.sides?.r||!plantedLeg.sides.l||!pictures?.length)throw Error('Missing bilateral fixed-foot evidence');
 await fs.writeFile(path.join(folder,'planted-leg.json'),JSON.stringify(plantedLeg,null,2));
 const views=Object.values(plantedLeg.sides).flatMap(side=>side.views.map(view=>view.file));
 const remaining=new Set(views);
 if(remaining.size!==views.length)throw Error('Duplicate fixed-foot views');
 for(const {name,data} of pictures){
  if(!remaining.delete(name)||!/^planted-[rl]-[a-z-]+\.jpg$/.test(name)||
     typeof data!=='string'||data.length<1000)throw Error('Invalid fixed-foot render '+name);
  await fs.writeFile(path.join(folder,name),Buffer.from(data,'base64'));
 }
 if(remaining.size)throw Error('Missing fixed-foot renders '+[...remaining].join(', '));
 await fs.writeFile(path.join(folder,'planted-leg.html'),createPlantedLegGallery(plantedLeg));
 for(const side of ['r','l']){
  const {track,acceptedRangeDeg,standingAnkleDeg,firstBlocked}=plantedLeg.sides[side];
  if(track)await fs.writeFile(path.join(folder,`planted-leg-${side}-track.json`),JSON.stringify(track));
  log('PLANTED LEG',side,{standingAnkleDeg,acceptedRangeDeg,
   firstBlocked:Object.fromEntries(Object.entries(firstBlocked).map(([direction,row])=>
    [direction,row&&{angleDeg:row.angleDeg,reason:row.firstFailure,pairs:row.intersectionPairs}]))});
 }
}
async function saveBilateralSurface(){
 const folder=path.join(output,'bilateral-surface');
 await fs.mkdir(folder,{recursive:true});
 const [candidate,knee,hip]=await Promise.all(['bilateral-articulation','ct-knee','ct-hip'].map(async name=>
  JSON.parse(await fs.readFile('.qa-cache/'+name+'.json','utf8'))));
 const {report,pictures,gallery,track}=await page.evaluate(ctBilateralSurface=>
  window.__squatReserveAudit({ctBilateralSurface}),{candidate,knee,hip});
 if(report.schema!=='ct-bilateral-surface-v1'||report.samples.length!==9||pictures.length!==45||gallery.length!==45)
  throw Error('Incomplete bilateral CT surface replay or visual evidence');
 await fs.writeFile(path.join(folder,'bilateral-surface.json'),JSON.stringify({...report,gallery},null,2));
 if(track)await fs.writeFile(path.join(folder,'bilateral-track.json'),JSON.stringify(track));
 const expected=new Set(gallery.map(item=>item.file));
 for(const {name,data} of pictures){
  if(!expected.delete(name)||!/^bilateral-[0-9]{3}-(front|side|oblique|hips|knees)\.jpg$/.test(name)||
     typeof data!=='string'||data.length<1000)throw Error('Invalid bilateral CT render '+name);
  await fs.writeFile(path.join(folder,name),Buffer.from(data,'base64'));
 }
 if(expected.size)throw Error('Incomplete bilateral CT renders');
 const summary={rigReference:report.rigReference,sampled:report.samples.length,
  accepted:report.samples.filter(sample=>sample.accepted).length,
  firstRejected:report.firstRejected,pairTestsPerSample:report.pairTestsPerSample,trackFrames:track?.frames.length??0};
 await fs.writeFile(path.join(folder,'summary.json'),JSON.stringify(summary,null,2));
 log('BILATERAL CT SURFACES',summary);
 if(process.env.GITHUB_STEP_SUMMARY)
  console.log('::notice title=Bilateral CT surfaces::'+actionMessage(JSON.stringify(summary)));
}
async function saveNominalStance(){
 const folder=path.join(output,'nominal-stance');
 await fs.mkdir(folder,{recursive:true});
 const {nominalStance,pictures}=await page.evaluate(()=>window.__squatReserveAudit({nominalStance:true}));
 if(!Array.isArray(nominalStance?.trials))
  throw Error('Missing nominal-stance report');
 await fs.writeFile(path.join(folder,'nominal-stance.json'),JSON.stringify(nominalStance,null,2));
 if(!Array.isArray(pictures))throw Error('Invalid nominal-stance pictures');
 const expected=['baseline','candidate'].flatMap(group=>
  ['front','side','oblique'].map(view=>`${group}-${view}.jpg`));
 const written=new Set();
 for(const {name,data} of pictures){
  if(!expected.includes(name)||written.has(name)||typeof data!=='string')
   throw Error('Invalid nominal-stance picture '+name);
  const image=Buffer.from(data,'base64');
  if(image.length<4||image[0]!==0xff||image[1]!==0xd8||image.at(-2)!==0xff||image.at(-1)!==0xd9)
   throw Error('Invalid nominal-stance JPEG '+name);
  await fs.writeFile(path.join(folder,name),image);
  written.add(name);
 }
 const {kind,referenceSequence,trials,selected,comparison,partial,surfaceSensitivity,coupledStance}=nominalStance;
 const chosen=trials.find(trial=>trial.id===selected);
 const coupled=coupledStance?.trials.find(trial=>trial.id===coupledStance.geometryCandidate);
 const summary={
  kind,referenceSequence,
  status:chosen?(chosen.balanceProxyPass?'stance-selected':'geometry-only-stance'):
   coupled?(coupled.balanceProxyPass?'coupled-stance-selected':'coupled-geometry-only-stance'):'no-valid-stance',
  trialCount:trials.length,
  geometryPassCount:trials.filter(trial=>trial.geometryPass===true).length,
  balanceProxyPassCount:trials.filter(trial=>trial.balanceProxyPass===true).length,
  geometryAndBalancePassCount:trials.filter(trial=>trial.geometryPass===true&&trial.balanceProxyPass===true).length,
  selected:selected??null,comparison,
  ...(surfaceSensitivity?{surfaceSensitivity:{trialCount:surfaceSensitivity.trials.length,best:surfaceSensitivity.best,
   geometryCandidate:surfaceSensitivity.geometryCandidate}}:{}),
  ...(coupledStance?{coupledStance:{trialCount:coupledStance.trials.length,best:coupledStance.best,
   geometryCandidate:coupledStance.geometryCandidate,geometryPassCount:coupledStance.trials.filter(trial=>trial.geometryPass).length,
   grid:Object.fromEntries(Object.entries(coupledStance.grid.sides).map(([side,{sampleCount,clearCount,collisionCount}])=>
    [side,{sampleCount,clearCount,collisionCount}]))}}:{}),
  partialReported:partial!=null,
  images:expected.filter(name=>written.has(name)),
 };
 await fs.writeFile(path.join(folder,'summary.json'),JSON.stringify(summary,null,2));
 log('CT NOMINAL STANCE',summary);
 if(process.env.GITHUB_STEP_SUMMARY)
  console.log('::notice title=Nominal CT squat stance::'+actionMessage(JSON.stringify(summary)));
 const missing=expected.filter(name=>!written.has(name));
 if(missing.length)throw Error('Missing nominal-stance comparison JPEGs: '+missing.join(', '));
}
async function saveSoftContactStance(){
 const directory=path.join(output,'soft-contact-stance');
 await fs.mkdir(directory,{recursive:true});
 const inputs=path.resolve('.qa-cache/soft-contact-stance');
 const input=async filename=>JSON.parse(await fs.readFile(path.join(inputs,filename),'utf8'));
 const [nominalStance,visualSquat,visualTrack,controls]=await Promise.all(
  ['nominal-stance.json','visual-squat.json','visual-squat-track.json','controls.json'].map(input));
 const strictStance=process.env.CT_SOFT_CONTACT_STANCE_STRICT==='1' ?
  (await input('soft-contact-stance.json')).fit.trials : null;
 let donorStance;
 if(process.env.CT_SOFT_CONTACT_STANCE_DONOR==='1'){
  const [rays,seeds]=await Promise.all([input('plantar-rays.json'),input('strict-stance-seeds.json')]);
  if(rays.workflowSourceCommit!==controls.donorPlantarRays.sourceCommit)
   throw Error('Wrong native donor measurement source');
  donorStance={thicknessMm:donorThicknessProfile(rays),trials:seeds.fit.trials,
   provenance:{...controls.donorPlantarRays,scope:rays.scope,patchRelease:rays.patchRelease,
    mt1:"Bone-to-skin distance includes the sesamoid path. No separate sesamoid height is added."}};
 }
 log('SOFT CONTACT: evaluate CT poses');
 const {softContactStance:report,pictures}=await page.evaluate(softContactStance=>
  window.__squatReserveAudit({softContactStance}),{nominalStance,visualSquat,visualTrack,strictStance,donorStance});
 if(report?.regions?.length!==6||!Array.isArray(report.replay)||report.replay.length<6)
  throw Error('Missing bilateral soft-contact replay');
 report.controls=controls;
 await fs.writeFile(path.join(directory,'soft-contact-stance.json'),JSON.stringify(report,null,2));
 const files=new Set(report.views.map(view=>view.file));
 if(files.size!==report.views.length||files.size===0)throw Error('Invalid soft-contact view manifest');
 for(const {name,data} of pictures){
  if(!files.delete(name)||!/^[a-z0-9-]+\.jpg$/.test(name)||typeof data!=='string')throw Error('Invalid soft-contact picture '+name);
  const image=Buffer.from(data,'base64');
  if(image[0]!==0xff||image[1]!==0xd8||image.at(-2)!==0xff||image.at(-1)!==0xd9)
   throw Error('Invalid soft-contact JPEG '+name);
  await fs.writeFile(path.join(directory,name),image);
 }
 if(files.size)throw Error('Missing soft-contact views '+[...files].join(', '));
 const player=path.join(directory,'soft-contact-stance.html');
 await fs.writeFile(player,createSoftContactPlayer(report));
 await page.close();
 await checkSoftContactPlayer(browser,directory);
 log('SOFT CONTACT: exported', {poses:report.replay.length,views:report.views.length});
}
async function saveVisualSquat(){
 const visualDir=path.join(output,'visual-squat');
 await fs.mkdir(visualDir,{recursive:true});
 log('VISUAL: render CT geometry');
 const audit=await page.evaluate(()=>window.__squatReserveAudit({visualSquat:true}));
 const {pictures,visualSquat,visualSquatTrack}=audit;
 log('VISUAL: CT geometry rendered', {images:pictures?.length,frames:visualSquat?.frames?.length,
  maxHipTurnDegPerFrame:visualSquat?.maxHipTurnDegPerFrame});
 if(!Array.isArray(visualSquat?.frames)||!Array.isArray(pictures)||!visualSquatTrack)
  throw Error('CT visual motion produced no frame sequence');
 const {frames}=visualSquat;
 await fs.writeFile(path.join(visualDir,'visual-squat.json'),JSON.stringify(visualSquat,null,2));
 await fs.writeFile(path.join(visualDir,'visual-squat-track.json'),JSON.stringify(visualSquatTrack));
 if(!Number.isFinite(visualSquat.maxHipTurnDegPerFrame)||visualSquat.maxHipTurnDegPerFrame>10)
  throw Error('Abrupt femur turn between visual squat frames: '+visualSquat.maxHipTurnDegPerFrame+' degrees');
 const phases=frames.map(frame=>frame.phase);
 const order=['standing','descent','bottom','ascent','return'];
 const phaseOrder=phases.filter((phase,i)=>i===0||phase!==phases[i-1]);
 if(phaseOrder.join()!==order.join()&&phaseOrder.join()!==[...order.slice(0,-1),'standing'].join())
  throw Error('Expected standing, descent, bottom, ascent and a return to standing. Got '+phaseOrder.join(', '));
 if(!visualSquat.complete||frames[0].t!==0||frames.some(({t},i)=>!Number.isFinite(t)||(i>0&&t<=frames[i-1].t)))
  throw Error('Invalid visual squat timestamps');
 const bitmaps=new Map(pictures.map(picture=>[picture.name,picture.data]));
 const imageFiles=frames.flatMap((_,i)=>referencePlaybackViews.map(({name})=>visualSquatPlaybackPrefix(i)+'-'+name+'.jpg'));
 imageFiles.push('visual-squat-bottom-side.jpg','visual-squat-bottom-oblique.jpg',...visualSquatComparisonFiles(visualSquat.comparison));
 for(const file of imageFiles){
  const encoded=bitmaps.get(file);
  if(typeof encoded!=='string'||encoded.length<1000)throw Error('Missing CT visual squat frame '+file);
  await fs.writeFile(path.join(visualDir,file),Buffer.from(encoded,'base64'));
 }
 const htmlName='visual-squat.html';
 await fs.writeFile(path.join(visualDir,htmlName),createVisualSquatPlaybackPage('CT-VISUAL-SQUAT-182',frames,visualSquat.comparison));
 const {kind,durationS,maxDepthMm,maxKneeDeg,closureError,maxHipTurnDegPerFrame,maxFootErrorMm,maxAnkleAnchorErrorMm,
  intersectionFrames,crossLegIntersectionFrames,hipOutsideEnvelopeFrames,ankleOutsideEnvelopeFrames}=visualSquat;
 const visualSummary={kind,frameCount:frames.length,durationS,maxDepthMm,maxKneeDeg,closureError,maxHipTurnDegPerFrame,
  maxFootErrorMm,maxAnkleAnchorErrorMm,intersectionFrames,crossLegIntersectionFrames,
  hipOutsideEnvelopeFrames,ankleOutsideEnvelopeFrames,bottom:visualSquat.bottom};
 log('VISUAL SQUAT',visualSummary);
 if(process.env.GITHUB_STEP_SUMMARY)
  console.log('::notice title=VISUAL-FIRST CT squat::'+actionMessage(JSON.stringify(visualSummary)));
}
async function checkVisualOrbit(trackFile=visualTrackFile){
 const track=JSON.parse(await fs.readFile(trackFile,'utf8'));
 const controls=page.locator('#visual-squat-controls');
 await page.bringToFront();
 await controls.locator('[data-file]').setInputFiles(path.resolve(trackFile));
 const previewState=()=>page.evaluate(()=>window.__unifiedSurfaceQA.getVisualSquatPreviewState());
 await page.waitForFunction(()=>window.__unifiedSurfaceQA.getVisualSquatPreviewState().active,null,{timeout:60000});
 await page.locator('header [data-view="front"]').evaluate(button=>button.click());
 const front=(await previewState()).camera;
 await page.locator('header [data-view="side"]').evaluate(button=>button.click());
 const side=(await previewState()).camera;
 if(front.every((value,i)=>value===side[i]))throw Error('Live CT camera preset did not change');
 const canvas=page.locator('#canvas');
 await canvas.scrollIntoViewIfNeeded();
 const box=await canvas.boundingBox();
 const x=box.x+box.width/2,y=box.y+box.height/2;
 await page.mouse.move(x,y);
 await page.mouse.down();
 await page.mouse.move(x+70,y+20,{steps:4});
 await page.mouse.up();
 const moved=(await previewState()).camera;
 if(moved.every((value,i)=>Math.abs(value-side[i])<.01))throw Error('Dragging did not orbit the CT model');
 await controls.locator('[data-play]').evaluate(button=>button.click());
 await page.waitForFunction(last=>window.__unifiedSurfaceQA.getVisualSquatPreviewState().index===last,track.frames.length-1,
  {timeout:60000,polling:100});
 const checked=['live CT file load','live CT preset and drag orbit','live CT playback through the final frame'];
 await fs.writeFile(path.join(output,'native-check.json'),JSON.stringify({checked,frameCount:track.frames.length},null,2));
 if(process.env.GITHUB_STEP_SUMMARY)console.log('::notice title=VISUAL-FIRST live orbit::'+checked.join(', '));
}
async function saveBilateralAxialTrack(){
 const folder=path.join(output,'bilateral-axial');
 await fs.mkdir(folder,{recursive:true});
 const track=JSON.parse(await fs.readFile(axialTrackFile,'utf8'));
 const lumbarTrial=process.env.CT_BILATERAL_LUMBAR_TRIAL==='1';
 const {report,candidate,pictures,views}=await page.evaluate(
  args=>window.__squatReserveAudit(args),{axial:track,lumbarTrial},
 );
 if(report.schema!=='ct-bilateral-axial-surface-v1'||report.tracks.rigid.length!==track.frames.length||
    views.length!==track.frames.length*4||pictures.length!==views.length)throw Error('Incomplete axial CT replay');
 const names=new Set(views.map(view=>view.file));
 for(const {name,data} of pictures){
  if(!names.delete(name)||!/^axial-[0-9]{3}-(front|side|oblique|lumbar)\.jpg$/.test(name)||
     typeof data!=='string'||data.length<1000)throw Error('Invalid axial CT render '+name);
  await fs.writeFile(path.join(folder,name),Buffer.from(data,'base64'));
 }
 if(names.size)throw Error('Missing axial CT views');
 await fs.writeFile(path.join(folder,'axial-surface.json'),JSON.stringify({...report,views},null,2));
 const candidateFile=path.join(folder,'ct-bilateral-lumbar-track.json');
 if(lumbarTrial){
  if(candidate?.frames.length!==track.frames.length||report.tracks.flexed?.length!==track.frames.length)
   throw Error('Incomplete registered lumbar comparison');
  await fs.writeFile(candidateFile,JSON.stringify(candidate)+'\n');
 }
 await checkVisualOrbit(lumbarTrial?candidateFile:axialTrackFile);
 await fs.copyFile(path.join(output,'native-check.json'),path.join(folder,'native-check.json'));
}
async function saveAxialRegistration(){
 const folder=path.join(output,'axial-registration');
 await fs.mkdir(folder,{recursive:true});
 const [standing,published]=await Promise.all(['ct-bilateral-axial-track','axial-surface'].map(async name=>
  JSON.parse(await fs.readFile(path.join('.qa-cache',name+'.json'),'utf8'))));
 const {report,pictures}=await page.evaluate(axialRegistration=>window.__squatReserveAudit({axialRegistration}),{standing,published});
 if(report.schema!=='ct-axial-registration-v1'||report.views.length!==15||pictures.length!==15)
  throw Error('Incomplete axial registration audit');
 const names=new Set(report.views.map(view=>view.file));
 for(const {name,data} of pictures){
  if(!names.delete(name)||!/^registration-(donor|registered|standing)-(sagittal|posterior|oblique|l2l1|l5s1)\.jpg$/.test(name)||
     typeof data!=='string'||data.length<1000)throw Error('Invalid axial registration render '+name);
  await fs.writeFile(path.join(folder,name),Buffer.from(data,'base64'));
 }
 if(names.size)throw Error('Missing axial registration views');
 await fs.writeFile(path.join(folder,'axial-registration.json'),JSON.stringify(report,null,2));
}
async function saveV5dUpperAssets(){
 const folder=path.join(output,'v5d-upper-assets');
 await fs.mkdir(path.join(folder,'meshes'),{recursive:true});
 const [standing,published]=await Promise.all(['ct-bilateral-axial-track','axial-surface'].map(async name=>
  JSON.parse(await fs.readFile(path.join('.qa-cache',name+'.json'),'utf8'))));
 const expected=upperBodyMeshKeys(standing);
 const sizes=new Map();
 await page.exposeFunction('__writeCtV5dUpperChunk',async({file,offset,base64})=>{
  if(!/^meshes\/[01][0-9]{2}\.(f32|u16|u32)$/.test(file)||offset!==(sizes.get(file)??0)||
     typeof base64!=='string'||base64.length>700000)throw Error('Invalid upper body CT chunk');
  const bytes=Buffer.from(base64,'base64');
  if(!bytes.length||bytes.length>512*1024)throw Error('Invalid upper body CT transfer size');
  await fs.writeFile(path.join(folder,file),bytes,{flag:offset?'a':'w'});
  sizes.set(file,offset+bytes.length);
 });
 const {manifest,appendages}=await page.evaluate(v5dUpperAssets=>window.__squatReserveAudit({v5dUpperAssets}),{standing,published});
 if(manifest.schema!=='ct-v5d-upper-assets-v1'||manifest.rigReference!==standing.rigReference||
    manifest.archivedAxialRegistrationsVerified!==9||manifest.meshes.length!==expected.length||
    JSON.stringify(manifest.meshKeys)!==JSON.stringify(expected))throw Error('Unexpected registered upper body CT manifest');
 if(appendages?.schema!=='ct-v5d-r4-appendage-reference-v1'||appendages.rigReference!==standing.rigReference)
  throw Error('Unexpected registered upper-body attachment reference');
 async function checkFile(file,size,digest){
  if(sizes.get(file)!==size)throw Error('Incomplete registered CT asset '+file);
  const bytes=await fs.readFile(path.join(folder,file));
  if(bytes.length!==size||createHash('sha256').update(bytes).digest('hex')!==digest)throw Error('Invalid CT asset digest '+file);
  sizes.delete(file);
 }
 for(const [i,row] of manifest.meshes.entries()){
  if(row.id!==expected[i])throw Error('Unexpected upper body CT mesh order');
  await checkFile(row.positionsFile,row.positionCount*12,row.positionsSha256);
  if(row.indexCount)await checkFile(row.indicesFile,row.indexCount*(row.indexType==='u16'?2:4),row.indicesSha256);
 }
 if(sizes.size)throw Error('Unexpected CT geometry file');
 await fs.writeFile(path.join(folder,'upper-assets.json'),JSON.stringify(manifest,null,2)+'\n');
 await fs.writeFile(path.join(folder,'appendage-reference.json'),JSON.stringify(appendages,null,2)+'\n');
 log('V5D UPPER ASSETS',manifest.meshes.length,'registered meshes,',manifest.archivedAxialRegistrationsVerified,'matched axial hashes');
}
async function runBrowserQA(){
 await waitServer();
 browser=await chromium.launch({headless:true,args:['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-dev-shm-usage']});
 const context=await browser.newContext({viewport:{width:1100,height:900},acceptDownloads:true});
 page=await context.newPage();
 if(measuredInput){
  const checkpoint=path.join(output,'reference-checkpoint.ndjson');
  await fs.writeFile(checkpoint,'');
  await page.exposeFunction('__writeCTReferenceCheckpoint',row=>fs.appendFile(checkpoint,JSON.stringify(row)+'\n'));
 }
 page.on('pageerror',e=>log('PAGE ERROR',e.message));
 page.on('console',m=>{if(['error','warning'].includes(m.type())||m.text().startsWith('STANCE ')||m.text().startsWith('SOFT CONTACT STANCE '))log('CONSOLE',m.type(),m.text().slice(0,800))});
 page.on('requestfailed',r=>log('REQUEST FAILED',r.url(),r.failure()?.errorText));
 page.on('crash',()=>log('PAGE CRASHED'));
 // Seed the same IndexedDB key used by the app, before any model initialization.
 await page.route(origin+'/__qa_bootstrap',r=>r.fulfill({status:200,contentType:'text/html',body:'<!doctype html><title>QA bootstrap</title>'}));
 await page.goto(origin+'/__qa_bootstrap',{waitUntil:'domcontentloaded',timeout:60000});
 await page.evaluate(async()=>{
  const response=await fetch('/.qa-cache/fhs.zip');if(!response.ok)throw Error('FHS HTTP '+response.status);
  const blob=await response.blob();if(blob.size<1000)throw Error('Empty FHS');
  await new Promise((resolve,reject)=>{
   const req=indexedDB.open('home-workouts-fhs-data',1);
   req.onupgradeneeded=()=>{if(!req.result.objectStoreNames.contains('archive'))req.result.createObjectStore('archive')};
   req.onerror=()=>reject(req.error);
   req.onsuccess=()=>{const db=req.result,tx=db.transaction('archive','readwrite');tx.oncomplete=()=>{db.close();resolve()};tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error||Error('IDB aborted'));tx.objectStore('archive').put({blob,name:'FHS_dataset_4.x.zip'},'fhs-2026-scientific-zip')};
  });
 });
 log('FHS seeded');
 const auditSource=await fs.readFile(new URL('./squat-reserve-audit.js',import.meta.url),'utf8');
 const rigURL=origin+'/unified-rig/ankle-qa-ct.html';
 const auditFlags=[retargetInput?.smoke?'pelvis-landmarks':'',visualRequested||axialTrackFile?'visual-squat':''].filter(Boolean);
 const auditURL=auditFlags.length?rigURL+'?'+auditFlags.join('&'):rigURL;
 await page.route(auditURL,async route=>{const html=await fs.readFile(path.resolve('unified-rig/ankle-qa-ct.html'),'utf8');if(!html.includes('</script></body></html>'))throw Error('Audit injection target missing');await route.fulfill({status:200,contentType:'text/html',body:html.replace('</script></body></html>',auditSource+'\n</script></body></html>')})});
 await page.goto(auditURL,{waitUntil:'domcontentloaded',timeout:120000});
 let previous='';
 monitor=setInterval(async()=>{try{const s=JSON.stringify(await snapshot());if(s!==previous){previous=s;log('PROGRESS',s)}}catch{}},20000);
 await page.waitForFunction(()=>{const b=document.getElementById('depthBatch');return !!window.__unifiedSurfaceQA?.rigReport&&b&&!b.disabled},{},{timeout:20*60*1000,polling:2000});
 log('RIG READY',await snapshot());
 if(upperAssetsRequested){
  await saveV5dUpperAssets();
  return;
 }
 if(axialRegistrationRequested){
  await saveAxialRegistration();
  return;
 }
 if(axialTrackFile){
  await saveBilateralAxialTrack();
  return;
 }
 if(bilateralSurfaceRequested){
  await saveBilateralSurface();
  return;
 }
 if(plantedLegRequested){
  await savePlantedCtLeg();
  return;
 }
 if(softContactRequested){
  await saveSoftContactStance();
  return;
 }
 if(nominalStanceRequested){
  await saveNominalStance();
  return;
 }
 if(ankleRequested){
  await saveCtAnkle();
  return;
 }
 if(visualRequested){
  if(visualTrackFile)await checkVisualOrbit();
  else await saveVisualSquat();
  return;
 }
 if(retargetInput?.smoke){
  const picker=page.locator('#ct-pelvis-landmark-picker');
  try{
   await picker.evaluate(panel=>{panel.open=true;panel.querySelector('[data-start]').click()},undefined,{timeout:5000});
   const canvas=picker.locator('[data-canvas] canvas');
   if(!(await canvas.count()))throw Error(await picker.locator('[data-status]').innerText());
   for(const view of ['front','back','oblique']){
    // Read the framebuffer in the same task as the view's synchronous
    // render, without waiting for layout stability in the full rig page.
    const image=await picker.evaluate((panel,name)=>{
     panel.querySelector(`[data-view="${name}"]`).click();
     return panel.querySelector('[data-canvas] canvas').toDataURL('image/png');
    },view,{timeout:15000});
    const pngPrefix='data:image/png;base64,';
    if(!image.startsWith(pngPrefix))throw Error('Missing CT pelvis PNG for '+view);
    await fs.writeFile(path.join(output,`ct-pelvis-unmarked-${view}.png`),Buffer.from(image.slice(pngPrefix.length),'base64'));
   }
   const isolated=await page.evaluate(()=>window.__unifiedSurfaceQA.captureIsolatedPelvisViews());
   const names=['left','right'].flatMap(side=>['lateral','medial-oblique'].map(view=>`ct-pelvis-${side}-${view}.png`));
   if(isolated.images.length!==names.length||names.some(name=>!isolated.images.some(image=>image.file===name)))
    throw Error('Incomplete isolated pelvis views');
   for(const {file,dataUrl} of isolated.images){
    const pngPrefix='data:image/png;base64,';
    if(!dataUrl.startsWith(pngPrefix))throw Error('Missing isolated CT pelvis PNG for '+file);
    await fs.writeFile(path.join(output,file),Buffer.from(dataUrl.slice(pngPrefix.length),'base64'));
   }
   await fs.writeFile(path.join(output,'ct-pelvis-isolated-views.json'),JSON.stringify(isolated.manifest,null,2));
   if(pixelConfig)await savePelvisPixelCandidates();
   log('CT PELVIS PICKER surface views captured');
   if(process.env.GITHUB_STEP_SUMMARY)
    console.log('::notice title=CT pelvis surfaces::Registered front, back, oblique and four isolated views captured with pixel replay manifest.');
  }catch(error){
   pelvisCaptureError=error;
   log('CT PELVIS PICKER',error.stack||String(error));
   if(process.env.GITHUB_STEP_SUMMARY)console.log('::error title=CT pelvis surfaces::'+actionMessage(error.message));
  }finally{
   if(await picker.count())await picker.evaluate(panel=>{panel.open=false});
  }
 }
 await page.locator('#depthBatch').click({timeout:60000});
 await page.waitForFunction(()=>{const b=document.getElementById('depthBatchStop');const s=document.getElementById('depthBatchStatus')?.textContent||'';return b?.disabled&&(/Сравнение:|Серия:/.test(s));},{},{timeout:25*60*1000,polling:2000});
 const report=await page.locator('#reportPreview').inputValue();
 await fs.writeFile(path.join(output,'report.json'),report);
 const parsed=JSON.parse(report);
 // Export the app's ZIP without invoking OS-level sharing.
 if(await page.locator('#reportShare').isDisabled()) await page.locator('#reportPrepare').click();
 await page.waitForFunction(()=>!document.getElementById('reportShare').disabled,{},{timeout:120000});
 await page.evaluate(()=>{Object.defineProperty(navigator,'share',{value:undefined,configurable:true})});
 const [download]=await Promise.all([page.waitForEvent('download',{timeout:120000}),page.locator('#reportShare').click()]);
 await download.saveAs(path.join(output,'unified-rig-qa-1.8.3.zip'));
 const comparison=parsed.tests?.['knee-depth-comparison']?.result;
 const axis=parsed.tests?.['axis-candidate']?.result;
 const cases=parsed.cases||[];
 const summary={complete:comparison?.complete===true,caseCount:cases.length,validation:axis?.validation,acceptedForPreview:axis?.acceptedForPreview,error:comparison?.error,load:parsed.load};
 await fs.writeFile(path.join(output,'summary.json'),JSON.stringify(summary,null,2));
 log('QA SUMMARY',summary);
 if(!summary.complete||cases.length!==12||axis?.validation?.length!==6)throw Error('Incomplete comparison; artifacts preserved');















 log('RESERVE SQUAT AUDIT START');
 const auditInput=measuredInput?{...retargetInput,capturePlayback:true}:retargetInput;
 const audit=await page.evaluate(input=>window.__squatReserveAudit(input),auditInput);
 const {pictures,...reportData}=audit;
 await fs.writeFile(path.join(output,'squat-reserve-audit.json'),JSON.stringify(reportData,null,2));
 for(const p of pictures)await fs.writeFile(path.join(output,p.name),Buffer.from(p.data,'base64'));
 if(reportData.retargetReport){
  const {kind,trialId,rows,sourceFrameCount,smokeFrameCount,probeFrameCount,cycle}=reportData.retargetReport;
  await fs.writeFile(path.join(output,'reference-retarget.json'),JSON.stringify({
   ...reportData.retargetReport,source:retargetInput.source,scaleMethod:retargetInput.scaleMethod,
   provenance:retargetInput.provenance,channelMap:retargetInput.channelMap,channelDefinitions:retargetInput.channelDefinitions,
   landmarkReview:retargetInput.landmarkReview,footLandmarkReview:retargetInput.footLandmarkReview,preflight:retargetInput.preflight
  },null,2));
  if(reportData.retargetReport.pelvisMarkerTrajectory){
   await fs.writeFile(path.join(output,'ct-pelvis-markers.json'),
    JSON.stringify(reportData.retargetReport.pelvisMarkerTrajectory,null,2));
  }
  if(cycle?.complete){
   const frameFiles=new Set(pictures.map(picture=>picture.name));
   const hasAllImages=retargetInput.frames.every((_,i)=>referencePlaybackViews.every(({name})=>
    frameFiles.has(referencePlaybackPrefix(i)+'-'+name+'.jpg')));
   if(!hasAllImages)throw Error('Full reference replay is missing rendered frames');
   await fs.writeFile(path.join(output,'reference-playback.html'),createReferencePlaybackPage(trialId,retargetInput.frames));
  }
  const roundTrip=retargetInput.smoke?rows.slice(0,smokeFrameCount):rows;
  const evaluatedCount=retargetInput.smoke?smokeFrameCount:sourceFrameCount;
  const accepted=roundTrip.filter(row=>row.accepted).length;
  const angles=roundTrip.flatMap(row=>row.segments?.map(segment=>segment.errorDeg)??[]).filter(Number.isFinite);
  const angleText=angles.length?Math.max(...angles).toFixed(2)+' degrees':'unavailable';
  const pelvisErrors=roundTrip.map(row=>row.pelvisOrientationErrorDeg).filter(Number.isFinite);
  const pelvisText=pelvisErrors.length?` Max pelvis orientation residual ${Math.max(...pelvisErrors).toFixed(6)} degrees.`:'';
  const annotatedRows=retargetInput.smoke?roundTrip:rows.filter(row=>!row.accepted);
  const outcomes=annotatedRows.map(row=>row.t+' s '+(row.accepted?'gates passed':row.reason)+
   (Number.isFinite(row.footErrorMm)?' (foot error '+row.footErrorMm.toFixed(2)+' mm)':'')).join(', ');
  const message=`${kind} ${trialId}: ${accepted}/${evaluatedCount} passed existing rig gates; max segment error ${angleText}.${pelvisText} ${outcomes}`;
  log('REFERENCE RETARGET',message);
  if(process.env.GITHUB_STEP_SUMMARY)console.log('::notice title=Reference retarget::'+message.replaceAll('%','%25').replaceAll('\r','%0D').replaceAll('\n','%0A'));
  if(retargetInput.smoke){
   const pelvisMoved=roundTrip.some(row=>row.targetPelvisAngleDeg>.1&&Number.isFinite(row.pelvisOrientationErrorDeg));
   if(accepted!==smokeFrameCount || !angles.length || !pelvisMoved ||
      pelvisErrors.length!==smokeFrameCount || Math.max(...pelvisErrors)>1e-4)
    throw Error('CT round-trip retarget smoke did not pass; see reference-retarget.json');
   const probe=rows.slice(smokeFrameCount),passed=probe.filter(row=>row.accepted),firstRejected=probe.find(row=>!row.accepted);
   const maxAngle=passed.at(-1)?.targetPelvisAngleDeg?.toFixed(2)??'unavailable';
   const rejection=firstRejected?` First rejection at ${firstRejected.targetPelvisAngleDeg?.toFixed(2)??'unknown'}°: ${firstRejected.reason}.`:'';
   const retries=probe.filter(row=>row.balanceRecovery);
   const firstRecovery=retries.find(row=>row.balanceRecovery.accepted);
   const recovered=retries.filter(row=>row.balanceRecovery.accepted).length;
   const recovery=firstRecovery?` First recovered target ${firstRecovery.targetPelvisAngleDeg.toFixed(2)}°.`:'';
   const summary=`${passed.length}/${probeFrameCount} angle steps passed; highest accepted ${maxAngle}°.${rejection} Balance retry recovered ${recovered}/${retries.length} attempted steps.${recovery}`;
   log('SYNTHETIC PELVIS PROBE',summary);
   if(process.env.GITHUB_STEP_SUMMARY)console.log('::notice title=Synthetic pelvis probe::'+summary);
  }
 }
 if(process.env.GITHUB_STEP_SUMMARY){
  const descent=reportData.frames.filter(frame=>frame.phase==='descent'&&frame.diagnosticPass);
  const ascent=reportData.frames.filter(frame=>frame.phase==='ascent'&&frame.diagnosticPass);
  const rejected=reportData.frames.find(frame=>!frame.diagnosticPass);
  const reached=descent.at(-1);
  const shankAngles=frame=>frame?frame.balance.legs.map(leg=>leg.s+' '+leg.shinForwardDeg.toFixed(1)+'°').join(', '):'unavailable';
  const leveledShankReach=Object.entries(reportData.leveledShankReach).map(([reserve,sides])=>
   reserve+'° reserve: '+Object.entries(sides).map(([side,fit])=>side+' '+(fit?fit.forwardDeg.toFixed(1)+'°':'unavailable')).join(', '));
  const sixDegreeStances=reportData.reserveAttempts.filter(x=>x.reserve===6).map(x=>
   x.source+' '+x.widthMm.toFixed(0)+' mm / '+(x.ok&&x.balanceOK?'pass':'reject')+
   (x.source.includes('-width-cap')?', foot '+x.maxMm.toFixed(1)+' mm, balance '+
    x.worstMarginMm.toFixed(1)+' mm, geometry '+(x.geometryFailures.join(', ')||'pass'):''));
  const accepted=reportData.frames.filter(frame=>frame.diagnosticPass);
  const maxFootError=accepted.length?Math.max(...accepted.flatMap(frame=>Object.values(frame.legs).map(leg=>leg.maxLandmarkErrorMm))):null;
  const minProxyMargin=accepted.length?Math.min(...accepted.map(frame=>frame.balance.worstMarginMm)):null;
  const minFixedProxyMargin=accepted.length?Math.min(...accepted.map(frame=>frame.fixedSupportMarginMm)):null;
  const rejectedFoot=rejected?Object.entries(rejected.legs).flatMap(([side,leg])=>
   leg.landmarkHeightMm.map((height,i)=>({side,height,slide:leg.landmarkSlideMm[i],name:['heel','first metatarsal','fifth metatarsal'][i]}))
  ).sort((a,b)=>Math.hypot(b.height,b.slide)-Math.hypot(a.height,a.slide))[0]:null;
  const lines=[
   '## Squat kinematics',
   '',
   '- Standing candidate: '+reportData.selectedSource,
   '- Stance probes (accepted excursion and depth): '+reportData.reserveProbes.map(probe=>
    probe.source+' '+probe.acceptedKneeDeg+'° / '+probe.depthMm.toFixed(1)+' mm').join(', '),
   '- Accepted descent samples: '+descent.length,
   '- Accepted ascent samples: '+ascent.length,
   '- Complete sampled cycle: '+(reportData.cycleComplete?'yes':'no'),
   '- Returned to the initial standing pose: '+(reportData.returnedToStart?'yes':'no'),
   '- Accepted depth (mm): '+(reportData.acceptedDepthMm?.toFixed(1)??'unavailable'),
   '- Last accepted descent knee targets: '+(reached?JSON.stringify(reached.kneeTargetDeg):'unavailable'),
   '- Signed forward shank angles, standing → deepest accepted descent: '+shankAngles(reportData.frames[0])+' → '+shankAngles(reached),
   '- Closest unilateral level-foot angles to vertical: '+leveledShankReach.join(' | '),
   '- Standing foot plane pitch change by surface sample: '+Object.entries(reportData.solePlaneSensitivity)
    .map(([side,rows])=>side+' '+rows.map(row=>Math.round(row.fraction*100)+'% '+row.pitchDeltaDeg.toFixed(1)+'°').join(', ')).join(' | '),
   '- Six-degree reserve stance trials (achieved widths): '+sixDegreeStances.join(', '),
   '- Maximum foot landmark error in accepted frames (mm): '+(maxFootError?.toFixed(2)??'unavailable'),
   '- Minimum balance proxy margin in accepted frames (mm): '+(minProxyMargin?.toFixed(2)??'unavailable'),
   '- Minimum margin against the fixed standing footprint (mm): '+(minFixedProxyMargin?.toFixed(2)??'unavailable'),
   '- First rejected frame: '+(rejected?rejected.phase+' at '+JSON.stringify(rejected.kneeTargetDeg)+
    ' degrees, foot error '+Math.max(...Object.values(rejected.legs).map(leg=>leg.maxLandmarkErrorMm)).toFixed(2)+
    ' mm, proxy margin '+rejected.balance.worstMarginMm.toFixed(2)+' mm':'none'),
   '- Most displaced landmark at rejection: '+(rejectedFoot?
    rejectedFoot.side+' '+rejectedFoot.name+', height '+rejectedFoot.height.toFixed(1)+' mm, slide '+rejectedFoot.slide.toFixed(1)+' mm':'none'),
   '- Active solver bounds at rejection: '+(rejected?.solver.activeBounds?.map(b=>
    b.name+' '+b.end+' '+b.limit+' ('+b.value.toFixed(1)+')').join(', ')||'none reported'),
   '',
   'The full artifact includes landmarks, balance proxies, collision checks and three rendered viewpoints. These samples do not establish continuous contact or dynamic balance.',
   ''
  ];
  await fs.appendFile(process.env.GITHUB_STEP_SUMMARY,lines.join('\n'));
  const annotation=lines.filter(line=>line.startsWith('- ')).join('\n')
   .replaceAll('%','%25').replaceAll('\r','%0D').replaceAll('\n','%0A');
  console.log('::notice title=Squat kinematics::'+annotation);
 }
 log('RESERVE SQUAT SUMMARY',{...reportData,stepAttempts:reportData.stepAttempts.map(x=>({phase:x.phase,target:x.target,delta:x.delta,best:x.alternatives[0]})),groundCandidates:reportData.groundCandidates.map(x=>({score:x.score,heelHeightMismatchMm:x.heelHeightMismatchMm,widthMm:x.widthMm})),jointAttempts:reportData.jointAttempts.map(({variables,angles,...x})=>x),standingAttempts:reportData.standingAttempts.map(x=>({ok:x.ok,max:x.sol.max,score:x.pair.score,balanceOK:x.balanceOK,postureScore:x.postureScore,marginMm:x.checks.balance.nominal.marginMm,worstMarginMm:x.checks.balance.worstMarginMm,lean:x.lean,root:x.sol.v.slice(0,3)})),pictures:pictures.length});
 if(!reportData.frames.length||pictures.length<3)throw Error('Incomplete knee-driven squat diagnostic');
 if(pelvisCaptureError)throw Error('CT pelvis views were not captured. See the CT pelvis surfaces annotation.');
 if(requireComplete&&!reportData.retargetReport?.cycle?.complete)
  throw Error('Measured cycle did not pass the complete-cycle checks; see reference-retarget.json');
}
try {
 await runBrowserQA();
}catch(e){
 log('FAIL',e.stack||String(e));process.exitCode=1;
 if(process.env.GITHUB_STEP_SUMMARY)console.log('::error title=CT browser QA::'+actionMessage(e.message));
}
finally{
 clearInterval(monitor);
 if(page&&!page.isClosed()){try{await fs.writeFile(path.join(output,'status.json'),JSON.stringify(await snapshot(),null,2));await page.screenshot({path:path.join(output,'final-page.png'),fullPage:false,timeout:20000})}catch(e){log('Final snapshot failed',String(e))}}
 await fs.writeFile(path.join(output,'browser.log'),logs.join('\n'));
 await browser?.close();server.kill();
}
