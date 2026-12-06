
window.__squatReserveAudit=async(reference=null)=>{
 const {applySquatRoot,hipMotion,pelvisRotationTargets}=await import("/qa/ct-pelvis-motion.mjs");
 const model=rigModel,ref=headData.sequences.find(s=>s.id===model.reference).frames[0];
 if(reference?.v5dUpperAssets){
  const {standing,published}=reference.v5dUpperAssets;
  if(!rigActive()||model.reference!==standing.rigReference)throw Error("Upper body CT reference mismatch");
  const {exportCtV5dUpperAssets}=await import("/qa/ct-v5d-upper-assets.mjs");
  const {captureCtV5dR4AppendageReference}=await import("/qa/ct-v5d-r4-appendages.mjs");
  const {deriveVisualSquatGirdleAxes}=await import("/qa/ct-visual-squat-girdle.mjs");
  $("#sequence").value=model.reference;choose();
  const appendages=captureCtV5dR4AppendageReference(THREE,{track:standing,joints:top.joints,meshes,
   jointPoint:joint=>rigJointPoint(joint,ref,rigLastArms,rigLastFrame),
   acPoint:side=>model.ac.get(side).point.clone().applyMatrix4(rigLastFrame.upper).toArray(),
   girdleAxes:deriveVisualSquatGirdleAxes(THREE,headData)});
  const manifest=await exportCtV5dUpperAssets({meshes,standing,published,writeChunk:window.__writeCtV5dUpperChunk});
  return {manifest,appendages};
 }
 if(reference?.visualSquat||reference?.ankleModule||reference?.nominalStance||reference?.softContactStance||reference?.plantedLeg){
  const guard=()=>{if(model!==rigModel||!rigActive())throw Error("Integrated rig changed during visual setup")};
  guard();
  axisModel=await axisFit(model,guard);
  $("#kneeAxis").checked=true;$("#kneeFix").checked=false;
 }
 if(!model?.hipLimit||!$("#hipLimitFix").checked)throw Error("Integrated rig inactive");
 if(reference?.ctBilateralSurface||reference?.axial||reference?.axialRegistration){
  if(!rigActive())throw Error("Integrated CT rig inactive");
 }else if(!axisModel||!$("#kneeAxis").checked)throw Error("Calibrated knee axis inactive");
 const {MeshBVH}=await import("https://cdn.jsdelivr.net/npm/three-mesh-bvh@0.9.5/build/index.module.js");collisionSelfTest(MeshBVH);depthSelfTest(MeshBVH);
 if(reference?.axialRegistration){
  const {compareCtAxialRegistration}=await import("/qa/ct-axial-registration.mjs");
  const {standing,published}=reference.axialRegistration;
  if(ctReport?.reference!==model.reference)throw Error("Axial donor registration reference mismatch");
  const donorToWorld=new THREE.Matrix4().makeTranslation(...ctReport.commonTranslationM)
   .multiply(new THREE.Matrix4().fromArray(ctReport.axes));
  async function loadDonor(mesh){
   const {body,group,side}=mesh.userData;
   let file,url;
   if(group==="CTPelvis"){
    const source=hipCTSources.find(candidate=>candidate.side===side);
    if(!source)throw Error("Missing donor hip source "+side);
    file=source.file;url=hipCTBase+source.dir+"/"+file+"?download=true";
   }else{
    const index=ctNames.indexOf(body);
    if(index<0)throw Error("Missing donor axial source "+body);
    file=ctFileCandidates(index)[0];url=ctBase+file+"?download=true";
   }
   const bytes=await ctCachedBytes(url);
   const digest=await crypto.subtle.digest("SHA-256",bytes);
   const stlSha256=Array.from(new Uint8Array(digest),byte=>byte.toString(16).padStart(2,"0")).join("");
   const geometry=ctLoader.parse(bytes);
   geometry.scale(.001,.001,.001);
   return {mesh:new THREE.Mesh(geometry,mesh.material),source:{file,url,stlSha256}};
  }
  const savedLinks=jointRoot.visible;
  jointRoot.visible=false;
  try{
   return await compareCtAxialRegistration({THREE,meshes,standing,published,donorToWorld,
    reference:model.reference,loadDonor,scene,camera,orbit,reportImage,
    registeredWorld:o=>ctFrame(ref,o.userData.body).multiply(new THREE.Matrix4().makeScale(...o.userData.scale)),
    buildTree:o=>collisionTree(o,MeshBVH),testPair:collisionHit,locateDepth:depthLines});
  }finally{jointRoot.visible=savedLinks;}
 }
 if(reference?.axial){
  const {auditCtBilateralAxialSurfaces}=await import("/qa/ct-bilateral-axial-surface.mjs");
  const {renderCtBilateralAxialTrack}=await import("/qa/ct-bilateral-axial-view.mjs");
  const track=reference.axial;
  if(track.rigReference!==model.reference)throw Error("Axial CT reference mismatch");
  const tracks={rigid:track};
  if(reference.lumbarTrial){
   const {buildCtBilateralLumbarTrack,ctBilateralLumbarJointOrder}=await import("/qa/ct-bilateral-lumbar-flex.mjs");
   const {visualSquatMeshKey}=await import("/qa/ct-visual-squat-orbit.mjs");
   const ids=new Map(track.meshKeys.map((key,i)=>[key,i]));
   const axialGroups=new Set(["CTNeck","CTThorax","CTSkull"]);
   const axialMeshes=meshes.filter(o=>o.isMesh&&axialGroups.has(o.userData.group)&&ids.has(visualSquatMeshKey(o)));
   const standingAnchorsM=Object.fromEntries(ctBilateralLumbarJointOrder(model.order).map(({parent,joint})=>{
    const candidates=axialMeshes.filter(o=>o.userData.body===parent);
    if(candidates.length!==1)throw Error("Missing unique parent mesh for registered lumbar anchor "+joint);
    const o=candidates[0],registered=model.anchors.get(joint)?.a;
    if(!registered)throw Error("Missing registered lumbar joint "+joint);
    const rest=ctFrame(ref,parent).multiply(new THREE.Matrix4().makeScale(...o.userData.scale));
    const standing=new THREE.Matrix4().fromArray(track.frames[0].matrices[ids.get(visualSquatMeshKey(o))]);
    const point=registered.clone().applyMatrix4(standing.multiply(rest.invert()));
    return [joint,point.toArray()];
   }));
   tracks.flexed=buildCtBilateralLumbarTrack({rigidTrack:track,jointOrder:model.order,standingAnchorsM,maxFlexDeg:2});
  }
  const report=await auditCtBilateralAxialSurfaces({THREE,meshes,tracks,
   buildTree:o=>collisionTree(o,MeshBVH),testPair:collisionHit,locateDepth:depthLines});
  const savedLinks=jointRoot.visible;
  jointRoot.visible=false;
  try{
   return {report,candidate:tracks.flexed,...renderCtBilateralAxialTrack({
    THREE,scene,camera,orbit,meshes,reportImage,track:tracks.flexed??track,
   })};
  }finally{jointRoot.visible=savedLinks;}
 }
 if(reference?.ctBilateralSurface){
  const {auditCtBilateralSurfaces}=await import("/qa/ct-bilateral-articulation-surface.mjs");
  const {renderCtBilateralReview}=await import("/qa/ct-bilateral-articulation-view.mjs");
  const {candidate,knee,hip}=reference.ctBilateralSurface;
  const report=await auditCtBilateralSurfaces({
   THREE,candidate,knee,hip,meshes,reference:model.reference,
   restToWorld:o=>ctFrame(ref,o.userData.body).multiply(new THREE.Matrix4().makeScale(...o.userData.scale)),
   buildTree:o=>collisionTree(o,MeshBVH),testPair:collisionHit,buildHipQuery:side=>hipLimitQuery(ref,side,MeshBVH),
  });
  const savedLinks=jointRoot.visible;
  jointRoot.visible=false;
  try{
   const {pictures,gallery,track}=renderCtBilateralReview({THREE,scene,camera,orbit,meshes,reportImage,candidate,samples:report.samples});
   return {report,pictures,gallery,track};
  }finally{jointRoot.visible=savedLinks;}
 }
 const {ctAnkleProfile,ctTalocruralMotion,ctSubtalarProfile,sampleCtSubtalarGlideMm,ctSubtalarMotion,ctCalibratedSubtalarMotion,ctFibulaMotion,ctFibulaResidual}=await import("/qa/ct-ankle-motion.mjs");
 const contexts={};
 const rad=Math.PI/180,neutral=rigDeltaModel(model,ref),original=rigDeltaModel,sides={},pictures=[];
 const frames=headData.sequences.flatMap(s=>s.frames.map((f,i)=>({f,sequence:s.id,frame:i+1,r:rigDeltaModel(model,f)})));
 const relative=(r,p,b)=>r.moves.get(p).clone().invert().multiply(r.moves.get(b)),matError=(a,b)=>Math.max(...a.elements.map((v,i)=>Math.abs(v-b.elements[i])));
 const quant=(v,q)=>v.slice().sort((a,b)=>a-b)[Math.floor((v.length-1)*q)];
 function mesh(side,prefix){const out=meshes.filter(o=>o.isMesh&&o.userData.group==="CTLower"&&o.userData.side===side.toUpperCase()&&(o.userData.file||"").startsWith(prefix+"_"));if(out.length!==1)throw Error("Missing or ambiguous "+side+" "+prefix);return out[0]}
 function world(o,r,f=ref){
  const w=collisionWorld(o,ref,f,r),kind=(o.userData.file||"").replace(/_(RIGHT|LEFT)\.stl$/i,""),x=r.lowerExtras?.get(o.userData.side?.toLowerCase());
  if(!x||o.userData.group!=="CTLower")return w;
  if(kind==="FIBULA")return w.premultiply(x.fibDelta);
  if(!["TIBIA","FIBULA","TALUS","CALCANEUS","PATELLA"].includes(kind))return w.premultiply(x.midDelta);
  return w;
 }
 function twist(m,axis){const q=new THREE.Quaternion().setFromRotationMatrix(m).normalize();let t=2*Math.atan2(q.x*axis.x+q.y*axis.y+q.z*axis.z,q.w);if(t>Math.PI)t-=2*Math.PI;if(t< -Math.PI)t+=2*Math.PI;return t}
 function applyHinge(r,side,motion){
  const parent=r.moves.get("tibia_"+side),old=r.moves.get("talus_"+side),target=parent.clone().multiply(motion.delta),delta=target.clone().multiply(old.clone().invert());
  for(const b of ["talus_","calcn_","toes_"]){const body=b+side,m=r.moves.get(body);if(m)m.premultiply(delta);const j=model.order.find(x=>x.child===body);if(j&&r.joints.has(j.joint)){if(b==="talus_")r.joints.set(j.joint,motion.talarPivot.clone().applyMatrix4(parent));else r.joints.get(j.joint).applyMatrix4(delta)}}
  return r;
 }



 // Test isolated talocalcaneal rotation in the CT reference pose. The
 // successfully tested ankle candidate is retained at its exact zero transform.
 // The entire calcn/toes subtree is moved rigidly: not a complete foot model.
 function applySub(r,side,pivot,motion){
  const parent=r.moves.get("talus_"+side),old=r.moves.get("calcn_"+side),target=parent.clone().multiply(motion),delta=target.clone().multiply(old.clone().invert());
  for(const b of ["calcn_","toes_"]){
   const body=b+side,m=r.moves.get(body);m.premultiply(delta);
   const j=model.order.find(x=>x.child===body);
   if(j&&r.joints.has(j.joint)){if(b==="calcn_")r.joints.set(j.joint,pivot.clone().applyMatrix4(target));else r.joints.get(j.joint).applyMatrix4(delta)}
  }return r;
 }
 function tri(g,i){const p=g.getAttribute("position"),idx=g.index;return new THREE.Triangle(...[0,1,2].map(j=>new THREE.Vector3().fromBufferAttribute(p,idx?idx.getX(i*3+j):i*3+j)))}
 function samples(g,w,n){
  const pool=[];let area=0;
  for(let i=0;i<(g.index?g.index.count:g.getAttribute("position").count)/3;i++){
   const t=tri(g,i),v=new THREE.Triangle(t.a.clone().applyMatrix4(w),t.b.clone().applyMatrix4(w),t.c.clone().applyMatrix4(w)),weight=v.getArea()*1e6;if(weight<1e-8)continue;
   area+=weight;pool.push({t,end:area,n:t.getNormal(new THREE.Vector3())});
  }
  const out=[];let j=0;
  for(let i=0;i<n;i++){const at=(i+.5)*area/n;while(j<pool.length-1&&pool[j].end<at)j++;const {t,n:normal}=pool[j],u=Math.sqrt(((i+1)*.6180339887498949)%1),v=((i+1)*.4142135623730951)%1;out.push({p:t.a.clone().multiplyScalar(1-u).addScaledVector(t.b,u*(1-v)).addScaledVector(t.c,u*v),n:normal,weight:area/n})}return out;
 }
 for(const side of ["r","l"]){
  const os=new Map(),gs=new Map();
  try{
   for(const o of meshes.filter(o=>o.isMesh&&o.userData.group==="CTLower"&&o.userData.side===side.toUpperCase())){
    const kind=(o.userData.file||"").replace(/_(RIGHT|LEFT)\.stl$/i,"");if(kind==="PATELLA")continue;
    if(os.has(kind))throw Error("Duplicate "+kind);os.set(kind,o);gs.set(kind,collisionTree(o,MeshBVH));
   }
   if(os.size!==19)throw Error("Unexpected mesh count "+os.size);
   const nw=new Map([...os].map(([k,o])=>[k,world(o,neutral)])),pts=k=>armWorldPoints(os.get(k),ref,8000),calc=pts("CALCANEUS"),talus=pts("TALUS"),m1=pts("METATARSAL_1"),m5=pts("METATARSAL_5");
   // Construct approximate FOOT frame (not laboratory standing frame).
   // Infer plantar support landmarks from low-y subsets, use first/fifth
   // metatarsal head positions to distinguish medial/lateral.
   const soleRegions=[rigRegion(calc,"x",false,.35),rigRegion(m1,"x",true,.25),rigRegion(m5,"x",true,.25)];
   const soleLandmarks=fraction=>soleRegions.map(p=>rigCenter(rigRegion(p,"y",false,fraction)));
   const [heel,medHead,latHead]=soleLandmarks(.12),fore=medHead.clone().add(latHead).multiplyScalar(.5);
   const forward=fore.clone().sub(heel).normalize(),medial=medHead.clone().sub(latHead);medial.addScaledVector(forward,-medial.dot(forward)).normalize();
   const up=forward.clone().cross(medial).normalize();if(up.y<0)up.negate();
   if(up.y<.5||forward.x<.5||Math.abs(medial.z)<.5)throw Error("Unexpected foot anatomical frame "+side);
   const anchor=model.anchors.get("subtalar_"+side).a.clone(),oldAnchor=model.anchors.get("subtalar_"+side).old.clone();
   function near(p,a,b,ws){
    const aw=ws.get(a),bw=ws.get(b),q=p.clone().applyMatrix4(aw).applyMatrix4(bw.clone().invert()),v=gs.get(b).boundsTree.closestPointToPoint(q,{});
    if(!v)throw Error("No nearest point "+a+" "+b);return {q,v,d:q.clone().applyMatrix4(bw).distanceTo(v.point.clone().applyMatrix4(bw))*1000}
   }
   const contactPairs=[["CALCANEUS","TALUS"],["TALUS","CALCANEUS"],["NAVICULAR","TALUS"],["TALUS","NAVICULAR"],["CALCANEUS","CUBOID"],["CUBOID","CALCANEUS"]];
   const patch=[],centroids=[];
   for(const [a,b] of contactPairs){
    const pos=gs.get(a).getAttribute("position"),w=nw.get(a),cells=new Map();
    for(let i=0;i<pos.count;i++){
     const p=new THREE.Vector3().fromBufferAttribute(pos,i),v=p.clone().applyMatrix4(w),key=v.toArray().map(q=>Math.floor(q/.00125)).join(":");if(!cells.has(key))cells.set(key,{p,v});
    }
    const pp=[...cells.values()].map(x=>({...x,d:near(x.p,a,b,nw).d})).filter(x=>x.d<=4);
    if(pp.length<20)throw Error("Insufficient neutral contact patch "+a+" "+b);
    const ap=pp.map(x=>x.v.dot(forward)),split=quant(ap,.5),groups=(a==="CALCANEUS"&&b==="TALUS"||a==="TALUS"&&b==="CALCANEUS")?["posterior","anterior"]:["all"];
    if(a==="CALCANEUS"&&b==="TALUS"){
     for(const label of groups){const rows=pp.filter(x=>label==="posterior"?x.v.dot(forward)<=split:x.v.dot(forward)>split);centroids.push({label,point:rows.reduce((s,x)=>s.add(x.v),new THREE.Vector3()).multiplyScalar(1/rows.length)})}
    }
    for(const label of groups){const rows=pp.filter(x=>label==="all"||(label==="posterior"?x.v.dot(forward)<=split:x.v.dot(forward)>split));patch.push({id:a+"→"+b+":"+label,a,b,points:rows.map(x=>x.p),baseline:rows.map(x=>x.d)})}
   }
   // Geometric proxy between two neutral proximity regions, NOT a segmented
   // tarsal sinus or measured rotation centre. The original anchor is retained.
   const c=centroids[0].point.clone().add(centroids[1].point).multiplyScalar(.5);
   const footAxis=(incl,dev)=>forward.clone().multiplyScalar(Math.cos(incl*rad)*Math.cos(dev*rad)).addScaledVector(medial,Math.cos(incl*rad)*Math.sin(dev*rad)).addScaledVector(up,Math.sin(incl*rad)).normalize();
   const candidates=[
    {id:"anchor-42-23",center:anchor,axis:footAxis(42,23),inclination:42,deviation:23},
    {id:"contact-42-23",center:c,axis:footAxis(42,23),inclination:42,deviation:23},
    {id:"contact-42-6",center:c,axis:footAxis(42.6,6.1),inclination:42.6,deviation:6.1},
    {id:"contact-22-35",center:c,axis:footAxis(22.4,35.2),inclination:22.4,deviation:35.2}
   ];
   // Positive angle = inversion: plantar normal rotates toward medial side.
   for(const k of candidates){const sole=up.clone().negate();if(sole.clone().applyAxisAngle(k.axis,10*rad).dot(medial)<0)k.axis.negate();k.signCheck=sole.clone().applyAxisAngle(k.axis,10*rad).dot(medial);if(k.signCheck<=0)throw Error("Inversion sign")}
   const fixed=["TIBIA","FIBULA","TALUS"],moving=[...os.keys()].filter(k=>!fixed.includes(k)),pairs=fixed.flatMap(a=>moving.map(b=>[a,b]));
   for(const b of moving.filter(b=>b!=="CALCANEUS"))pairs.push(["CALCANEUS",b]);
   const sampleMap=new Map(),fineMap=new Map();
   for(const k of ["CALCANEUS","TALUS","NAVICULAR","CUBOID"]){sampleMap.set(k,samples(gs.get(k),nw.get(k),2400));fineMap.set(k,samples(gs.get(k),nw.get(k),4800))}
   function stat(v){return {n:v.length,min:Math.min(...v),p05:quant(v,.05),median:quant(v,.5),p95:quant(v,.95),within4:v.filter(x=>x<=4).length/v.length}}
   const basePatch=Object.fromEntries(patch.map(p=>[p.id,stat(p.baseline)]));
   function evaluate(r,f=ref,full=true,fine=false){
    const ws=new Map([...os].map(([k,o])=>[k,world(o,r,f)])),hits=[];
    for(const [a,b] of pairs)if(collisionHit(gs.get(a),gs.get(b),ws.get(a),ws.get(b)))hits.push(a+"–"+b);
    if(!full)return {hits};
    const gaps=Object.fromEntries(patch.map(p=>[p.id,stat(p.points.map(x=>near(x,p.a,p.b,ws).d))]));
    const bands={};let normalChecks=0;
    const norm=new Map([...ws].map(([k,w])=>[k,new THREE.Matrix3().getNormalMatrix(w)]));
    for(const [a,b] of contactPairs){
     const aw=ws.get(a),bw=ws.get(b),inverse=bw.clone().invert(),ab=inverse.clone().multiply(aw),g=gs.get(b),cuts=[2,3,4,6],acc=cuts.map(cut=>({cut,areaMm2:0,ap:0,ml:0,si:0}));
     for(const s of (fine?fineMap:sampleMap).get(a)){
      const q=s.p.clone().applyMatrix4(ab),v=g.boundsTree.closestPointToPoint(q,{});if(!v||!Number.isInteger(v.faceIndex))throw Error("Missing face index");
      const p=s.p.clone().applyMatrix4(aw),delta=v.point.clone().applyMatrix4(bw).sub(p),d=delta.length()*1000;if(d>6||d<1e-6)continue;
      const t=tri(g,v.faceIndex);if(t.closestPointToPoint(q,new THREE.Vector3()).distanceTo(v.point)>1e-6)throw Error("Nearest face mismatch");normalChecks++;
      const na=s.n.clone().applyNormalMatrix(norm.get(a)),nb=t.getNormal(new THREE.Vector3()).applyNormalMatrix(norm.get(b));delta.normalize();
      if(na.dot(nb)>-.5||na.dot(delta)<.3||nb.dot(delta)>-.3)continue;
      const local=p.clone().applyMatrix4(r.moves.get("talus_"+side).clone().invert()).sub(c);
      for(const z of acc)if(d<=z.cut){z.areaMm2+=s.weight;z.ap+=s.weight*local.dot(forward)*1000;z.ml+=s.weight*local.dot(medial)*1000;z.si+=s.weight*local.dot(up)*1000}
     }
     for(const z of acc){z.centroidMm=z.areaMm2?[z.ap/z.areaMm2,z.si/z.areaMm2,z.ml/z.areaMm2]:null;delete z.ap;delete z.ml;delete z.si}bands[a+"→"+b]=acc;
    }
    return {hits,gaps,bands,normalChecks};
   }
   const base=evaluate(neutral),baseFine=evaluate(neutral,ref,true,true),area=(v,k)=>v.bands[k].find(x=>x.cut===4).areaMm2,baseArea=Object.fromEntries(Object.keys(base.bands).map(k=>[k,area(base,k)]));


   const subProfile=ctSubtalarProfile(side),[lo,hi]=subProfile.range;
   const k=candidates.find(x=>x.id==="contact-42-6");
   function patchCenter(a,b){
    const p=patch.find(x=>x.a===a&&x.b===b);if(!p)throw Error("Missing midfoot patch "+a);
    return p.points.reduce((v,x)=>v.add(x.clone().applyMatrix4(nw.get(a))),new THREE.Vector3()).multiplyScalar(1/p.points.length);
   }
   const tn=patchCenter("NAVICULAR","TALUS"),cc=patchCenter("CUBOID","CALCANEUS"),pivot=tn.clone().add(cc).multiplyScalar(.5);
   const span=tn.distanceTo(cc)*1000;
   if(span<10||span>70)throw Error("Unexpected midfoot pivot proxy separation "+span);
   // Single extra transform of navicular, cuboid, cuneiforms, metatarsals,
   // phalanges. Relative mobility among those bones remains intentionally absent.
   // Rotation fraction about subtalar axis, and small translations along foot axes,
   // are sensitivity parameters only, not measured physiology.

   const ap=ctAnkleProfile(side),ac=vec(ap.center),ax=vec(ap.axis).normalize(),[al,ah]=ap.range;
   const src=frames.map(x=>new THREE.Quaternion().setFromRotationMatrix(relative(x.r,"tibia_"+side,"talus_"+side)).normalize()).sort((a,b)=>Math.abs(a.w)-Math.abs(b.w))[0];
   const sourceAxis=new THREE.Vector3(src.x,src.y,src.z).normalize();if(sourceAxis.z<0)sourceAxis.negate();
   const tib=armWorldPoints(os.get("TIBIA"),ref,6000),tup=rigCenter(rigRegion(tib,"y",true,.12)).sub(rigCenter(rigRegion(tib,"y",false,.12))).normalize();
   const anterior=new THREE.Vector3(1,0,0).addScaledVector(tup,-tup.x).normalize(),lateral=anterior.clone().cross(tup).normalize().multiplyScalar(side==="r"?1:-1);
   const fib=armWorldPoints(os.get("FIBULA"),ref,10000);
   const head=rigCenter(rigRegion(fib,"y",true,.07)),tip=rigCenter(rigRegion(fib,"y",false,.07));
   const expectedPivot=vec(side==="r"?[.04131828902952476,-.912664275637475,.18689142116181065]:[.04243567694447707,-.9119870476067755,-.16925700818470152]);
   if(expectedPivot.distanceTo(pivot)>1e-8)throw Error("Frozen pivot mismatch");
   if(k.center.distanceTo(vec(subProfile.center))>1e-8||k.axis.distanceTo(vec(subProfile.axis))>1e-8)throw Error("Frozen subtalar axis mismatch");
   const ratio=side==="r"?.3:0; // use the actually ranked #26 profiles
   const ankleAt=d=>ctTalocruralMotion(THREE,side,d);
   const fibMotion=(degrees,fibulaScale)=>ctFibulaMotion(THREE,{side,degrees,fibulaScale,head,tip,anterior,lateral});
   let testedLo=lo;
   const extended=new Map([[lo,sampleCtSubtalarGlideMm(THREE,side,lo)]]);
   function supportedGlide(s){
    if(s>=lo)return sampleCtSubtalarGlideMm(THREE,side,s);
    const i=Math.floor(s),j=Math.ceil(s);
    if(!extended.has(i)||!extended.has(j))throw Error("Missing validated extension knot "+side+" "+s);
    return extended.get(i).clone().lerp(extended.get(j),s-i);
   }
   const subtalarAt=(angleDeg,glide)=>ctSubtalarMotion(THREE,{pivot:k.center,axis:k.axis,angleDeg,glide});
   const calibratedSubtalarAt=angle=>ctCalibratedSubtalarMotion(THREE,side,angle)??
    subtalarAt(angle,supportedGlide(angle).multiplyScalar(.001));
   function talusForPlantedCalcaneus(calcaneus,sub){
    return calcaneus.clone().multiply(calibratedSubtalarAt(sub).invert());
   }
   function visualFibularOffset(tibia,angle){
    const d=Math.max(al,Math.min(ah,angle));
    return tibia.clone().multiply(fibMotion(d,ankleAt(d).fibulaScale)).multiply(tibia.clone().invert());
   }
   function applyLower(r,d,s,trialGlide=null,useGlide=true){
    const v=ankleAt(d);if(!v||(!trialGlide&&s<testedLo-1e-6)||s>hi+1e-6)throw Error("Unsupported lower angle "+side+" "+d+" "+s);
    const talocrural=useGlide?v:{delta:axisAround(ac,ax,d*rad),talarPivot:ac};
    applyHinge(r,side,talocrural);
    const t=r.moves.get("tibia_"+side),fibDelta=useGlide?
     t.clone().multiply(fibMotion(d,v.fibulaScale)).multiply(t.clone().invert()):new THREE.Matrix4();
    const subtalar=!useGlide?subtalarAt(s,new THREE.Vector3()):
     trialGlide?subtalarAt(s,trialGlide.clone().multiplyScalar(.001)):calibratedSubtalarAt(s);
    applySub(r,side,k.center,subtalar);
    const cm=r.moves.get("calcn_"+side),midDelta=cm.clone().multiply(axisAround(pivot,k.axis,s*ratio*rad)).multiply(cm.clone().invert());
    if(!r.lowerExtras)r.lowerExtras=new Map();r.lowerExtras.set(side,{fibDelta,midDelta});
    const j=model.order.find(x=>x.child==="toes_"+side);if(j&&r.joints.has(j.joint))r.joints.get(j.joint).applyMatrix4(midDelta);
    return r;
   }
   function sourceAngles(r){
    return {ankle:twist(relative(r,"tibia_"+side,"talus_"+side),sourceAxis)/rad,sub:twist(relative(r,"talus_"+side,"calcn_"+side),k.axis)/rad};
   }
   contexts[side]={applyLower,sourceAngles,range:[al,ah],subRange:[lo,hi],ratio};
   // The prior 63 crossing pairs + tibia/fibula, and all adjacent knee
   // mesh versus lower mesh pairs (including new independent fibula).
   const extra=[["FEMUR",collisionMesh("femur_"+side)],["PATELLA",collisionMesh("patella_"+side)]];
   for(const [name,o] of extra){if(!o)throw Error("Missing "+name);os.set(name,o);gs.set(name,collisionTree(o,MeshBVH))}
   pairs.push(["TIBIA","FIBULA"],...extra.flatMap(([a])=>[...os.keys()].filter(b=>!["FEMUR","PATELLA"].includes(b)).map(b=>[a,b])));
   // Evaluate collision only, no optimization. Preserve actual frame hip/knee.
   const distalPairs=pairs.filter(([a,b])=>![a,b].some(name=>name==="FEMUR"||name==="PATELLA"));
   function hitList(r,f=ref,checks=pairs){
    const ws=new Map([...os].map(([n,o])=>[n,world(o,r,f)])),hits=[];
    for(const [a,b] of checks)if(collisionHit(gs.get(a),gs.get(b),ws.get(a),ws.get(b)))hits.push(a+"–"+b);
    return hits;
   }

   // The lower edge -15° was an experiment boundary, not a demonstrated
   // collision stop. Try only a bounded diagnostic continuation; do not use
   // an extrapolated transform in the squat unless its sampled poses pass.
   const extension={originalRange:[lo,hi],targetLo:-35,testAnkleDeg:[...new Set([0,8,15,ah])].filter(x=>x>=al&&x<=ah),steps:[],stop:null};
   const directions=[];
   for(const x of [-1,0,1])for(const y of [-1,0,1])for(const z of [-1,0,1])if(x||y||z)directions.push(forward.clone().multiplyScalar(x).addScaledVector(medial,y).addScaledVector(up,z).normalize());
   function extensionHit(d,s,g){
    const r=applyLower(original(model,ref),d,s,g),ws=new Map([...os].map(([n,o])=>[n,world(o,r)]));
    for(const [a,b] of pairs)if(collisionHit(gs.get(a),gs.get(b),ws.get(a),ws.get(b)))return a+"–"+b;
    return null;
   }
   const extensionTarget=reference?.plantedLeg?lo:extension.targetLo;
   for(let d=lo-1;d>=extensionTarget;d--){
    const prev=extended.get(d+1),prior=extended.get(d+2),proposals=[prev.clone()];
    if(prior)proposals.push(prev.clone().multiplyScalar(2).sub(prior));
    for(const step of [.125,.25,.5])for(const v of directions)proposals.push(prev.clone().addScaledVector(v,step));
    proposals.sort((a,b)=>a.distanceToSquared(prev)-b.distanceToSquared(prev));
    let chosen=null,checked=0,firstHit=null;
    for(const p of proposals){
     if(p.length()>3+1e-9||Math.abs(p.dot(up))>1.25+1e-9||p.distanceTo(prev)>.5+1e-9)continue;
     checked++;let fail=null;
     for(const t of [1,.25,.5,.75]){
      const g=prev.clone().lerp(p,t),s=d+1-t;
      for(const ankle of extension.testAnkleDeg){const hit=extensionHit(ankle,s,g);if(hit){fail={ankle,subtalar:s,pair:hit};break}}
      if(fail)break;
     }
     if(!fail){chosen=p;break}if(!firstHit)firstHit=fail;
    }
    extension.steps.push({deg:d,checked,accepted:!!chosen,glideMm:chosen?.toArray()??null,firstHit});
    if(!chosen){extension.stop={deg:d,firstHit};break}
    extended.set(d,chosen);testedLo=d;
    if(d%3===0)await new Promise(r=>setTimeout(r,0));
   }
   extension.sampledRange=[testedLo,hi];extension.interpolation="linear extension; quarter-degree samples at four ankle angles; not clinical ROM or continuous proof";
   console.log("STANCE EXTENSION "+side+" "+JSON.stringify({range:extension.sampledRange,stop:extension.stop,ankle:extension.testAnkleDeg,steps:extension.steps.map(x=>[x.deg,x.checked,x.accepted])}));
   contexts[side]={...contexts[side],subRange:[testedLo,hi],extension,os,gs,hitList,
    distalHits:r=>hitList(r,ref,distalPairs),heel,medHead,latHead,up,forward,medial,ac,ax,k,pivot,
    contact(r,[h,m,l]=[heel,medHead,latHead]){const cm=r.moves.get("calcn_"+side),x=r.lowerExtras.get(side);return [h.clone().applyMatrix4(cm),m.clone().applyMatrix4(cm).applyMatrix4(x.midDelta),l.clone().applyMatrix4(cm).applyMatrix4(x.midDelta)]},
    soleLandmarks,soleRegions,talusForPlantedCalcaneus,calibratedSubtalarAt,visualFibularOffset,fibularAnchors:{head,tip,anterior,lateral},
    footMeshes:[...os].filter(([n])=>!["TIBIA","FIBULA","TALUS","FEMUR","PATELLA"].includes(n)).map(([name,o])=>({name,o,points:ctPoints(o.geometry,4000)}))
   };
  }catch(e){for(const g of gs.values()){g.boundsTree=null;g.dispose()}throw e}
 }
 const sideNames=["r","l"],I=new THREE.Vector3(0,1,0),results=[],captures=[];
 const clamp=(v,l,h)=>Math.max(l,Math.min(h,v));
 const pelvisCenter=vec(hipCenterProfile.r).add(vec(hipCenterProfile.l)).multiplyScalar(.5);
 const spineBaseJoint=model.order.find(j=>j.parent==="sacrum"&&j.child==="lumbar5")?.joint;
 const spinePivot=neutral.joints.get(spineBaseJoint);
 const heelY=sideNames.map(s=>contexts[s].heel.y),foreY=sideNames.map(s=>(contexts[s].medHead.y+contexts[s].latHead.y)/2);
 // Establish a horizontal plane using heel/first/fifth metatarsal landmarks,
 // retaining their original horizontal heel locations and foot yaw as closely as possible.
 // Bone landmark plane, not sole/soft-tissue surface.
 let floorY=(heelY.reduce((a,b)=>a+b,0)+foreY.reduce((a,b)=>a+b,0))/4;
 for(const s of sideNames){
  const c=contexts[s],q=new THREE.Quaternion().setFromUnitVectors(c.up,I),H=c.heel.clone();H.y=floorY;
  c.targets=[H,...[c.medHead,c.latHead].map(p=>p.clone().sub(c.heel).applyQuaternion(q).add(H))];
  c.limits=[[-25,100],[-30,30],[-25,25],[0,120],c.range,c.subRange]; // engineering search bounds, not normative ROM
 }
 function translatedRoot(x,y,lean=0,z=0,pelvisRotation=null){
  return applySquatRoot(THREE,original(model,ref),model.order,[x,y,z],pelvisCenter,lean*rad,
   pelvisRotation,pelvisRotation?spinePivot:pelvisCenter);
 }
 function leg(r,s,p){
  const c=contexts[s],hc=vec(hipCenterProfile[s]),fit=axisModel.sides[s],root=r.moves.get("pelvis");
  // x,y,z hip rotations expressed as a single quaternion, with positive
  // sagittal flexion around +z (anterior +x, vertical +y).
  const hipQ=new THREE.Quaternion().setFromEuler(new THREE.Euler(p[1]*rad,p[2]*rad,p[0]*rad,"ZXY"));
  const f=hipMotion(THREE,root,hc,hipQ);
  r.moves.set("femur_"+s,f);
  const t=f.clone().multiply(axisAround(fit.geom.center,fit.ctAxis,p[3]*rad));
  for(const b of ["tibia_","talus_","calcn_","toes_"])r.moves.set(b+s,t.clone());
  r.moves.set("patella_"+s,tetherPatella(s,r,axisModel,p[3]*rad));
  for(const b of ["femur_","tibia_","patella_","talus_","calcn_","toes_"]){
   const j=model.order.find(j=>j.child===b+s);if(!j)continue;
   const a=b==="femur_"?hc:b==="tibia_"?fit.geom.center:b==="patella_"?fit.geom.patCenter:model.anchors.get(j.joint).a;
   const m=b==="femur_"?root:b==="tibia_"?f:r.moves.get(b+s);
   r.joints.set(j.joint,a.clone().applyMatrix4(m));
  }
  c.applyLower(r,p[4],p[5]);return hipQ;
 }
 function solveLinear(A,b){
  const n=b.length,m=A.map((r,i)=>[...r,b[i]]);
  for(let i=0;i<n;i++){
   let j=i;for(let k=i+1;k<n;k++)if(Math.abs(m[k][i])>Math.abs(m[j][i]))j=k;
   if(Math.abs(m[j][i])<1e-12)return null;
   [m[i],m[j]]=[m[j],m[i]];let d=m[i][i];for(let k=i;k<=n;k++)m[i][k]/=d;
   for(let k=0;k<n;k++)if(k!==i){const d=m[k][i];for(let l=i;l<=n;l++)m[k][l]-=d*m[i][l]}
  }return m.map(r=>r[n]);
 }

 // First calibrate each whole leg orientation by matching the *actual*
 // moving foot landmark basis to horizontal. No change of bone geometry.
 function basis(points){
  const [h,m,l]=points,x=m.clone().add(l).multiplyScalar(.5).sub(h).normalize();
  const y=x.clone().cross(m.clone().sub(l)).normalize();if(y.y<0)y.negate();
  const z=x.clone().cross(y).normalize();return new THREE.Matrix4().makeBasis(x,y,z);
 }
 function levelLeg(s,knee,ankle,sub,yaw=0){
  const c=contexts[s],r=translatedRoot(0,0),p=[0,0,0,knee,ankle,sub];leg(r,s,p);
  const B=basis(c.contact(r)),target=new THREE.Matrix4().makeRotationY(yaw*rad).multiply(basis(c.targets)),Q=new THREE.Quaternion().setFromRotationMatrix(target.clone().multiply(B.clone().invert())).normalize(),E=new THREE.Euler().setFromQuaternion(Q,"ZXY");
  p[0]=E.z/rad;p[1]=E.x/rad;p[2]=E.y/rad;
  const t=translatedRoot(0,0);leg(t,s,p);
  const pts=c.contact(t),K=axisModel.sides[s].geom.center.clone().applyMatrix4(t.moves.get("femur_"+s)),A=c.ac.clone().applyMatrix4(t.moves.get("tibia_"+s)),shin=K.sub(A).normalize();
  const forward=pts[1].clone().add(pts[2]).multiplyScalar(.5).sub(pts[0]);
  forward.y=0;forward.normalize();
  return {p,yaw,points:pts.map(v=>v.toArray()),heel:pts[0].toArray(),shinTiltDeg:Math.acos(clamp(shin.y,-1,1))/rad,shinForwardDeg:Math.atan2(shin.dot(forward),shin.y)/rad};
 }
 const flatten=(root,legs)=>[...root,...sideNames.flatMap(s=>[legs[s][0],legs[s][1],legs[s][2],legs[s][4],legs[s][5]])];
 function decode(v,knee){
  return {root:v.slice(0,3).map(x=>x/1000),legs:Object.fromEntries(sideNames.map((s,i)=>{const p=v.slice(3+5*i,8+5*i);return [s,[p[0],p[1],p[2],typeof knee==='number'?knee:knee[s],p[3],p[4]]]}))};
 }
 function poseVector(v,knee,lean=0,pelvisRotation=null){
  const p=decode(v,knee),r=translatedRoot(p.root[0],p.root[1],lean,p.root[2],pelvisRotation);
  for(const s of sideNames)leg(r,s,p.legs[s]);
  return {r,...p};
 }
 const referenceRoles={r:["hipR","kneeR","ankleR","heelR","toeR"],l:["hipL","kneeL","ankleL","heelL","toeL"]};
 const referenceSegments=Object.values(referenceRoles).flatMap(([hip,knee,ankle])=>[[hip,knee],[knee,ankle]]);
 const ankleJoints=reference?Object.fromEntries(sideNames.map(side=>[
  side,model.order.find(joint=>joint.child==="talus_"+side)?.joint
 ])):null;
 function retargetPoints(r){
  const points={};
  for(const side of sideNames){
   const [hip,knee,ankle,heel,toe]=referenceRoles[side];
   const [h,medial,lateral]=contexts[side].contact(r);
   points[hip]=vec(hipCenterProfile[side]).applyMatrix4(r.moves.get("pelvis")).toArray();
   points[knee]=axisModel.sides[side].geom.center.clone().applyMatrix4(r.moves.get("femur_"+side)).toArray();
   points[ankle]=r.joints.get(ankleJoints[side]).toArray();
   points[heel]=h.toArray();
   points[toe]=medial.clone().add(lateral).multiplyScalar(.5).toArray();
  }
  points.pelvis=vec(points.hipR).add(vec(points.hipL)).multiplyScalar(.5).toArray();
  return points;
 }
 function solveBoth(knee,seed,previous,standing=false){
  const bounds=[[-450,450],[-500,150],[-100,100],...sideNames.flatMap(s=>[...contexts[s].limits.slice(0,3),contexts[s].range,contexts[s].subRange])];
  const n=bounds.length,project=v=>v.map((x,i)=>clamp(x,...bounds[i]));
  const anchor=previous.slice();
  function measure(v){
   const p=poseVector(v,knee),errors=sideNames.flatMap(s=>contexts[s].contact(p.r).flatMap((w,i)=>w.clone().sub(contexts[s].targets[i]).multiplyScalar(1000).toArray()));
   const max=Math.max(...Array.from({length:6},(_,i)=>Math.hypot(...errors.slice(3*i,3*i+3))));
   // Continuity and symmetry are weak preferences, never replace foot residual.
   const reg=v.map((x,i)=>(x-anchor[i])*(i<3?.008:.025));
   const sym=[(v[3]-v[8])*.08,(v[4]+v[9])*.08,(v[5]+v[10])*.08,v[2]*.04];
   return {vector:[...errors,...reg,...sym],max};
  }
  const score=w=>w.vector.reduce((sum,x)=>sum+x*x,0);
  let v=project(seed),w=measure(v),lambda=.1,iterations=0;
  for(;iterations<100;iterations++){
   const J=Array.from({length:w.vector.length},()=>Array(n).fill(0));
   for(let k=0;k<n;k++){
    const q=v.slice(),eps=k<3?.5:.15;q[k]+=v[k]+eps<=bounds[k][1]?eps:-eps;
    const z=measure(q),d=q[k]-v[k];for(let l=0;l<J.length;l++)J[l][k]=(z.vector[l]-w.vector[l])/d;
   }
   const A=Array.from({length:n},(_,i)=>Array.from({length:n},(_,j)=>J.reduce((sum,row)=>sum+row[i]*row[j],0)+(i===j?lambda:0)));
   const b=Array.from({length:n},(_,i)=>-J.reduce((sum,row,j)=>sum+row[i]*w.vector[j],0)),step=solveLinear(A,b);
   if(!step)break;
   // Active-set correction: freeze coordinates whose descent direction points
   // outside the bound, then resolve remaining degrees of freedom.
   for(let k=0;k<n;k++)if((v[k]<=bounds[k][0]+1e-7&&step[k]<0)||(v[k]>=bounds[k][1]-1e-7&&step[k]>0)){
    for(let l=0;l<n;l++){A[k][l]=0;A[l][k]=0}A[k][k]=1;b[k]=0;
   }
   const delta=solveLinear(A,b);if(!delta)break;
   const q=project(v.map((x,i)=>x+clamp(delta[i],i<3?-25:-8,i<3?25:8))),z=measure(q);
   if(score(z)<score(w)-1e-9){v=q;w=z;lambda=Math.max(.0001,lambda*.4)}else lambda=Math.min(1e7,lambda*4);
   if(w.max<.5||lambda>=1e7)break;
  }
  return {v,max:w.max,score:score(w),iterations};
 }
 const hipQueries=Object.fromEntries(sideNames.map(s=>[s,hipLimitQuery(ref,s,MeshBVH)]));
 const cross=[];
 for(const [na,oa] of contexts.r.os)for(const [nb,ob] of contexts.l.os)cross.push([na,oa,nb,ob]);

 // Engineering quasi-static mass proxy, NOT a measured subject COM.
 // Mass distributions bracket an illustrative upper-body fraction; centers
 // use hip/skull and joint-to-joint lines, not segment volume or tissue mass.
 const skullPoints=model.surfaces.get("skull");
 const headRef=skullPoints?.length?rigCenter(skullPoints):new THREE.Vector3().setFromMatrixPosition(ctFrame(ref,"skull"));
 if(headRef.distanceTo(pelvisCenter)<.35||headRef.distanceTo(pelvisCenter)>1.2)throw Error("Unexpected head/pelvis span");
 const upRef=headRef.clone().sub(pelvisCenter).normalize();
 function hull(points){
  const p=points.map(v=>[v.x,v.z]).sort((a,b)=>a[0]-b[0]||a[1]-b[1]);
  const cross=(a,b,c)=>(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]);
  function half(v){const o=[];for(const q of v){while(o.length>=2&&cross(o.at(-2),o.at(-1),q)<=0)o.pop();o.push(q)}return o}
  const l=half(p),u=half(p.slice().reverse());return [...l.slice(0,-1),...u.slice(0,-1)];
 }
 function margin(poly,v){
  if(poly.length<3)throw Error("Degenerate support polygon");
  return Math.min(...poly.map((a,i)=>{const b=poly[(i+1)%poly.length],dx=b[0]-a[0],dz=b[1]-a[1];return (dx*(v.z-a[1])-dz*(v.x-a[0]))/Math.hypot(dx,dz)*1000}));
 }
 function balance(r){
  const points=sideNames.flatMap(s=>contexts[s].contact(r)),poly=hull(points),center=points.reduce((v,p)=>v.add(p),new THREE.Vector3()).multiplyScalar(1/points.length);
  const hip=pelvisCenter.clone().applyMatrix4(r.moves.get("pelvis")),head=headRef.clone().applyMatrix4(r.moves.get("skull")),torso=head.clone().sub(hip).normalize();
  const legs=sideNames.map(s=>{
   const c=contexts[s],H=vec(hipCenterProfile[s]).applyMatrix4(r.moves.get("pelvis")),K=axisModel.sides[s].geom.center.clone().applyMatrix4(r.moves.get("femur_"+s)),A=c.ac.clone().applyMatrix4(r.moves.get("tibia_"+s)),F=c.contact(r).reduce((v,p)=>v.add(p),new THREE.Vector3()).multiplyScalar(1/3);
   const femur=H.clone().sub(K).normalize(),shin=K.clone().sub(A).normalize(),foot=c.contact(r),forward=foot[1].clone().add(foot[2]).multiplyScalar(.5).sub(foot[0]);forward.y=0;forward.normalize();
   const lateral=new THREE.Vector3(-forward.z,0,forward.x),kneeOffset=K.clone().sub(A);
   const shinForwardDeg=Math.atan2(shin.dot(forward),shin.y)/rad;
   return {s,H,K,A,F,thigh:H.clone().lerp(K,.43),shank:K.clone().lerp(A,.43),femurTiltDeg:Math.acos(clamp(femur.y,-1,1))/rad,shinTiltDeg:Math.acos(clamp(shin.y,-1,1))/rad,shinForwardDeg,kneeLateralMm:kneeOffset.dot(lateral)*1000,kneeForwardMm:kneeOffset.dot(forward)*1000};
  });
  const proxies=[["lightUpper",.55,.50],["nominal",.60,.55],["heavyUpper",.65,.60]].map(([id,w,frac])=>{
   const v=hip.clone().lerp(head,frac).multiplyScalar(w),legMass=(1-w)/2;
   for(const l of legs)v.addScaledVector(l.thigh,legMass*.70).addScaledVector(l.shank,legMass*.225).addScaledVector(l.F,legMass*.075);
   return {id,point:v.toArray(),marginMm:margin(poly,v),apFromSupportCenterMm:(v.x-center.x)*1000,mlFromSupportCenterMm:(v.z-center.z)*1000};
  });
  return {supportPolygonXZ:poly,center:center.toArray(),hip:hip.toArray(),head:head.toArray(),hipMarginMm:margin(poly,hip),torsoTiltDeg:Math.acos(clamp(torso.y,-1,1))/rad,nominal:proxies[1],worstMarginMm:Math.min(...proxies.map(x=>x.marginMm)),proxies,legs:legs.map(({s,femurTiltDeg,shinTiltDeg,shinForwardDeg,kneeLateralMm,kneeForwardMm})=>({s,femurTiltDeg,shinTiltDeg,shinForwardDeg,kneeLateralMm,kneeForwardMm}))};
 }
 function postureRank(b,standing=false){
  // Reject an outside nominal projection separately; rank positive margin,
  // reserve and near-upright standing geometry instead of mixing in the old
  // unrelated orientation-seed score. These are engineering heuristics.
  const outside=Math.max(0,-b.worstMarginMm);
  const center=Math.hypot(b.nominal.apFromSupportCenterMm,b.nominal.mlFromSupportCenterMm);
  return 10*outside+.15*center+(standing?.8*b.torsoTiltDeg+.35*b.legs.reduce((n,l)=>n+l.femurTiltDeg+l.shinTiltDeg,0):0);
 }
 function selectLean(v,knee,preferred,standing=false){
  const opts=standing?[0,5,10]:[...new Set([0,10,20,30,40,50,60,preferred])];
  const candidates=opts.map(lean=>{const p=poseVector(v,knee,lean),b=balance(p.r);return {p,b,lean,score:postureRank(b,standing)+.45*Math.abs(lean-preferred)}});
  candidates.sort((a,b)=>Number(b.b.nominal.marginMm>=0)-Number(a.b.nominal.marginMm>=0)||a.score-b.score);
  return candidates[0];
 }

 // Jointly choose a standing configuration and its support locations.
 // During calibration actual foot placement may vary, then is frozen.
 // Pelvis translation is a gauge: x,z=0, floor at mean landmark height.
 function stancePose(v){
  const knee={r:v[10],l:v[11]},q=[0,0,0,...v.slice(0,10)],p=poseVector(q,knee,v[12]);
  return {...p,knee,q,lean:v[12]};
 }
 function stanceResidual(v,widthGoal,yawGoal,cfg={}){
  const p=stancePose(v),pts=sideNames.flatMap(s=>contexts[s].contact(p.r));
  const soft=cfg.supportFit?.(p.r),y=soft?.floorY??pts.reduce((t,x)=>t+x.y,0)/pts.length;
  const supportErrors=soft?.residualMm??pts.map(x=>(x.y-y)*1000);
  const b=balance(p.r),R=pts[0],L=pts[3],width=Math.abs(R.z-L.z)*1000;
  const forward=sideNames.map((s,i)=>{const h=pts[3*i],mid=pts[3*i+1].clone().add(pts[3*i+2]).multiplyScalar(.5);return Math.atan2(mid.z-h.z,mid.x-h.x)/rad});
  const balancePenalty=b.proxies.map(x=>Math.max(0,12-x.marginMm)*1.5);
  const stanceSign=Math.sign(contexts.r.heel.z-contexts.l.heel.z);
  const signedWidthMm=(R.z-L.z)*stanceSign*1000,crossed=Math.max(0,160-signedWidthMm);
  const signedYawDeg=forward.map((angle,i)=>angle*stanceSign*(i===0?1:-1));
  const errors=[...supportErrors.map(gap=>gap*(cfg.flatWeight??2)),...balancePenalty,
    ...(cfg.padFitResidual?.(soft,b,{signedWidthMm,signedYawDeg})??[]),
    .12*b.nominal.apFromSupportCenterMm,.15*b.nominal.mlFromSupportCenterMm,
    (cfg.widthWeight??.25)*(width-widthGoal),.6*(R.x-L.x)*1000,2*crossed,
    (cfg.widthCapWeight??0)*Math.max(0,width-(cfg.widthCapMm??470)),
    ...supportErrors.map(gap=>(cfg.supportCapWeight??0)*Math.max(0,Math.abs(gap)-4.5)),
    (cfg.yawWeight??.8)*(forward[0]-yawGoal*stanceSign),(cfg.yawWeight??.8)*(forward[1]+yawGoal*stanceSign),
    ...b.legs.flatMap(l=>[.35*l.femurTiltDeg,.35*l.shinTiltDeg,.10*l.kneeLateralMm,.12*l.kneeForwardMm]),
    .5*v[12],.2*(v[10]+v[11]),.6*(v[10]-v[11]),...b.legs.map(l=>(cfg.forwardWeight??0)*Math.max(0,-l.kneeForwardMm))];
  return {errors,p,b,width,forward,y,flatMaxMm:Math.max(...supportErrors.map(Math.abs)),pts,soft};
 }
 function fitStance(seed,widthGoal,yawGoal,cfg={}){
  const bounds=[...sideNames.flatMap(s=>[...contexts[s].limits.slice(0,3),[contexts[s].range[0],contexts[s].range[1]-(cfg.reserve??0)],cfg.subtalarRangeBySide?.[s]??contexts[s].subRange]),[0,15],[0,15],[0,10]],n=bounds.length;
  const project=v=>v.map((x,i)=>clamp(x,...bounds[i])),score=w=>w.errors.reduce((s,x)=>s+x*x,0);
  let v=project(seed),w=stanceResidual(v,widthGoal,yawGoal,cfg),lambda=.1,iterations=0;
  for(;iterations<(cfg.maxIterations??120);iterations++){
   const J=Array.from({length:w.errors.length},()=>Array(n).fill(0));
   for(let k=0;k<n;k++){
    const lo=Math.max(bounds[k][0],v[k]-.15),hi=Math.min(bounds[k][1],v[k]+.15);
    if(hi-lo<1e-9)continue;
    const A=v.slice(),B=v.slice();A[k]=lo;B[k]=hi;
    const x=stanceResidual(A,widthGoal,yawGoal,cfg),z=stanceResidual(B,widthGoal,yawGoal,cfg);
    for(let j=0;j<J.length;j++)J[j][k]=(z.errors[j]-x.errors[j])/(hi-lo);
   }
   const A=Array.from({length:n},(_,i)=>Array.from({length:n},(_,j)=>J.reduce((s,r)=>s+r[i]*r[j],0)+(i===j?lambda:0)));
   const b=Array.from({length:n},(_,i)=>-J.reduce((s,r,j)=>s+r[i]*w.errors[j],0)),raw=solveLinear(A,b);
   if(!raw)break;
   for(let k=0;k<n;k++)if((v[k]<=bounds[k][0]+1e-7&&raw[k]<0)||(v[k]>=bounds[k][1]-1e-7&&raw[k]>0)){
    for(let l=0;l<n;l++){A[k][l]=0;A[l][k]=0}A[k][k]=1;b[k]=0;
   }
   const d=solveLinear(A,b);if(!d)break;
   const q=project(v.map((x,i)=>x+clamp(d[i],-6,6))),z=stanceResidual(q,widthGoal,yawGoal,cfg);
   if(score(z)<score(w)-1e-8){v=q;w=z;lambda=Math.max(.0001,lambda*.4)}else lambda=Math.min(1e7,lambda*4);
   if(lambda>=1e7||Math.max(...d.map(Math.abs))<1e-5)break;
  }
  return {v,w,score:score(w),iterations};
 }

 // Fixed support and simultaneous lower-body / torso optimization.
 // Step limits are explicit engineering continuity constraints, not
 // normative biomechanics. All bounds from the prior joint audit remain.
 const balanceReserveTargetMm=5,balanceReserveWeight=2.5;
 const balanceRecoveryReserveMm=.5,balanceRecoveryWeight=32;
 const balanceReserveResidual=({marginMm})=>balanceReserveWeight*Math.max(0,balanceReserveTargetMm-marginMm);
 const fixedProxyMargins=(polygon,proxies)=>proxies.map(({id,point})=>({id,marginMm:margin(polygon,vec(point))}));
 function solveMotion(knee,seed,previous,previousBalance,initial,progress,step,direction,contactPenalty=0,track=null,supportResidual=null){
  const n=track?16:14,cap=step/2.5,globalBounds=[[-450,450],[-500,150],[-100,100],...sideNames.flatMap(s=>[...contexts[s].limits.slice(0,3),contexts[s].range,contexts[s].subRange]),[0,track?45:Math.min(45,initial[13]+.75*progress)]];
  const stepLimits=[20,18,5,4,3,4,4,3,4,3,4,4,3,3].map(x=>x*cap);
  if(track){
   globalBounds.push(...sideNames.map((s,i)=>[contexts[s].limits[3][0],Math.min(contexts[s].limits[3][1],initial[14+i]+45)]));
   stepLimits.push(step,step);
  }
  const bounds=globalBounds.map(([lo,hi],j)=>[Math.max(lo,previous[j]-stepLimits[j]),Math.min(hi,previous[j]+stepLimits[j])]);
  // If a step is too small to satisfy the envelope, the candidate is infeasible.
  if(bounds.some(([lo,hi])=>lo>hi))return null;
  const project=v=>v.map((x,j)=>clamp(x,...bounds[j]));
  const preferred=initial[13]+.45*progress;
  function measure(v){
   const fittedKnee=track?{r:v[14],l:v[15]}:knee;
   const p=poseVector(v.slice(0,13),fittedKnee,v[13],track?.pelvisRotation),b=balance(p.r);
   // The reference acceptance gate also checks the original planted hull.
   // Its reserve must not be supplied by drift of the moving foot points.
   const fixedMargins=track?fixedProxyMargins(track.fixedSupportPolygon,b.proxies):[];
   const raw=sideNames.flatMap(s=>contexts[s].contact(p.r).flatMap((w,j)=>w.clone().sub(contexts[s].targets[j]).multiplyScalar(1000).toArray()));
   const landmarkDistances=Array.from({length:6},(_,j)=>Math.hypot(...raw.slice(j*3,j*3+3)));
   const max=Math.max(...landmarkDistances);
   const balanceRecovery=track?.recoverBalance?[...b.proxies,...fixedMargins].map(({marginMm})=>
    balanceRecoveryWeight*Math.max(0,balanceRecoveryReserveMm-marginMm)):[];
   const errors=[...raw.map(x=>x*2),...landmarkDistances.map(d=>contactPenalty*Math.max(0,d-4.5)),
    ...(supportResidual?.(p.r)??[]),
    ...b.proxies.map(balanceReserveResidual),...fixedMargins.map(balanceReserveResidual),...balanceRecovery,
    .045*b.nominal.apFromSupportCenterMm,.10*b.nominal.mlFromSupportCenterMm,
    ...v.map((x,j)=>(x-previous[j])*(j<3?.18:j===13?1.2:.55)),
    ...(track?[
     ...track.residual(retargetPoints(p.r)),
     10*Math.max(0,v[13]-track.maxTrunkLean(v))
    ]:[
     .5*(v[13]-preferred),
     ...b.legs.flatMap((l,j)=>[.16*Math.max(0,direction*(previousBalance.legs[j].kneeForwardMm-l.kneeForwardMm)),.10*(l.kneeLateralMm-previousBalance.legs[j].kneeLateralMm)])
    ]),
    2*Math.max(0,direction*(v[1]-previous[1])-1),
    .35*Math.max(0,Math.abs(v[0]-previous[0])-10*cap)];
   return {p,b,errors,max,fixedMargins};
  }
  const score=w=>w.errors.reduce((s,x)=>s+x*x,0);
  let v=project(seed),w=measure(v),lambda=.1,iterations=0;
  for(;iterations<100;iterations++){
   const J=Array.from({length:w.errors.length},()=>Array(n).fill(0));
   for(let k=0;k<n;k++){
    const eps=k<3?.5:.1,lo=Math.max(bounds[k][0],v[k]-eps),hi=Math.min(bounds[k][1],v[k]+eps);
    if(hi-lo<1e-9)continue;
    const A=v.slice(),B=v.slice();A[k]=lo;B[k]=hi;
    const x=measure(A),z=measure(B);
    for(let j=0;j<J.length;j++)J[j][k]=(z.errors[j]-x.errors[j])/(hi-lo);
   }
   const A=Array.from({length:n},(_,j)=>Array.from({length:n},(_,k)=>J.reduce((s,r)=>s+r[j]*r[k],0)+(j===k?lambda:0)));
   const b=Array.from({length:n},(_,j)=>-J.reduce((s,r,k)=>s+r[j]*w.errors[k],0)),raw=solveLinear(A,b);if(!raw)break;
   for(let j=0;j<n;j++)if((v[j]<=bounds[j][0]+1e-7&&raw[j]<0)||(v[j]>=bounds[j][1]-1e-7&&raw[j]>0)){
    for(let k=0;k<n;k++){A[j][k]=0;A[k][j]=0}A[j][j]=1;b[j]=0;
   }
   const d=solveLinear(A,b);if(!d)break;
   const q=project(v.map((x,j)=>x+clamp(d[j],j<3?-10:-3,j<3?10:3))),z=measure(q);
   if(score(z)<score(w)-1e-8){v=q;w=z;lambda=Math.max(.0001,lambda*.4)}else lambda=Math.min(1e7,lambda*4);
   if(lambda>=1e7||Math.max(...d.map(Math.abs))<1e-6)break;
  }
  const labels=["pelvis X","pelvis Y","pelvis Z",...sideNames.flatMap(side=>
   ["hip flexion","hip frontal","hip rotation","ankle","subtalar"].map(joint=>side+" "+joint)),"trunk lean"];
  if(track)labels.push("r knee","l knee");
  const activeBounds=bounds.flatMap(([lo,hi],i)=>{
   const end=Math.abs(v[i]-lo)<1e-6?0:Math.abs(v[i]-hi)<1e-6?1:null;
   return end===null?[]:[{name:labels[i],end:end===0?"lower":"upper",value:v[i],
    limit:Math.abs(bounds[i][end]-globalBounds[i][end])<1e-6?"range":"step"}];
  });
  return {v,max:w.max,score:score(w),iterations,bounds,activeBounds,contactPenalty,margin:w.b.nominal.marginMm,worst:w.b.worstMarginMm,
   ...(track?{fixedMarginMm:Math.min(...w.fixedMargins.map(proxy=>proxy.marginMm))}:{})};
 }
 function inspect(r,parameters){
  const legResults={},crossHits=[];
  for(const s of sideNames){
   const c=contexts[s],p=parameters[s],points=c.contact(r),q=new THREE.Quaternion().setFromEuler(new THREE.Euler(p[1]*rad,p[2]*rad,p[0]*rad,"ZXY")),hip=hipQueries[s].classify(q);
   const vertices=c.footMeshes.flatMap(({o,points})=>{const w=world(o,r);return points.map(p=>p.clone().applyMatrix4(w))});
   const boneMin=Math.min(...vertices.map(v=>v.y));
   legResults[s]={angles:{hipFlex:p[0],hipX:p[1],hipY:p[2],knee:p[3],ankle:p[4],subtalar:p[5]},hipAllowed:hip.allowed,hipReason:hip.reason,hipRadiusMm:hip.maxRadiusMm,hits:c.hitList(r),maxLandmarkErrorMm:Math.max(...points.map((p,i)=>p.distanceTo(c.targets[i])*1000)),landmarkHeightMm:points.map(p=>(p.y-floorY)*1000),landmarkSlideMm:points.map((p,i)=>Math.hypot(p.x-c.targets[i].x,p.z-c.targets[i].z)*1000),sampledBoneMinRelativeToLandmarkPlaneMm:(boneMin-floorY)*1000};
  }
  const ws={r:new Map(),l:new Map()},boxes={r:new Map(),l:new Map()};
  for(const s of sideNames)for(const [n,o] of contexts[s].os){const w=world(o,r);ws[s].set(n,w);const g=contexts[s].gs.get(n);g.computeBoundingBox();boxes[s].set(n,g.boundingBox.clone().applyMatrix4(w))}
  for(const [a,oa,b,ob] of cross)if(boxes.r.get(a).intersectsBox(boxes.l.get(b))&&collisionHit(contexts.r.gs.get(a),contexts.l.gs.get(b),ws.r.get(a),ws.l.get(b)))crossHits.push(a+"_R–"+b+"_L");
  return {legs:legResults,crossHits,balance:balance(r)};
 }

 let groundCandidates=[];
 try{
  if(reference?.plantedLeg){
   const {buildPlantedCtLegTrack,plantedLegSeed,scanPlantedCtLeg}=await import("/qa/ct-planted-leg-audit.mjs");
   const {renderPlantedCtLegGallery}=await import("/qa/ct-planted-leg-view.mjs");
   const {applySoftContactMorphology,contactMatricesFromTrack,contactModes,softContactThresholds}=
    await import("/qa/ct-soft-contact-stance.mjs");
   const {visualSquatMeshKey}=await import("/qa/ct-visual-squat-orbit.mjs");
   const seed=reference.plantedLeg,comparison=seed.fit?.comparison,trial=comparison?.diagnostics;
   if(seed.rigReference!==model.reference||seed.fit.selected!==plantedLegSeed.id||trial?.id!==plantedLegSeed.id||
      trial.calibrationModel!=="nominal"||!trial.passed||comparison.morphology!=="vhm-donor-median")
    throw Error("Pinned original-range donor stance does not match the CT rig");
   const posed=()=>poseVector([0,0,0,...sideNames.flatMap(side=>{
    const p=trial.parameters[side];return [...p.slice(0,3),p[4],p[5]];
   })],trial.knees,trial.leanDeg).r;
   const planted=posed(),plantedFloor=comparison.floorY;
   const archived=new Map(comparison.meshKeys.map((key,i)=>[key,comparison.matrices[i]]));
   const regions=applySoftContactMorphology(seed.regions,comparison.morphology,seed.calibration.morphologiesMm);
   const out={schema:"ct-planted-leg-v1",rigReference:model.reference,source:plantedLegSeed,
    frame:"Column-major local-to-world CT matrices in metres, +X anterior, +Y superior, +Z right.",
    planeYM:plantedFloor,method:"Single side externally held at the verified planted foot. Invert the calibrated subtalar and talocrural transforms to place the shin, keep the calibrated knee hinge angle fixed and carry the exact standing patellofemoral relation. No pelvis, whole-body balance, or local force solve.",
    referenceTerms:{donorZero:"0° in the registered donor joint profile",standingZero:"Pinned planted pose; axis angle retains its donor-based value",range:"Original tested angle envelopes, not physiological ROM."},
    registration:lowerCTReport,sides:{}};
   for(const side of sideNames){
    const c=contexts[side],fit=axisModel.sides[side],p=trial.parameters[side];
    const kindEntries=[...c.os].map(([name,o])=>({name,o,key:visualSquatMeshKey(o)})).sort((a,b)=>a.key.localeCompare(b.key));
    const meshKeys=kindEntries.map(row=>row.key);
    const plantedMatrices=kindEntries.map(({key})=>{
     const expected=archived.get(key);
     if(!expected||expected.length!==16||!expected.every(Number.isFinite))
      throw Error("Missing planted donor control matrix "+key);
     return new THREE.Matrix4().fromArray(expected);
    });
    const priorRebuildError=Object.fromEntries(kindEntries.map(({name,o},i)=>[name,matError(world(o,planted),plantedMatrices[i])]));
    const plantedMove=name=>{
     const index=kindEntries.findIndex(row=>row.name===name),o=kindEntries[index].o;
     const rest=ctFrame(ref,o.userData.body).multiply(new THREE.Matrix4().makeScale(...o.userData.scale));
     return plantedMatrices[index].clone().multiply(rest.invert());
    };
    const fixedCalcaneus=plantedMove("CALCANEUS");
    const fixedTibia=plantedMove("TIBIA"),fixedFemur=plantedMove("FEMUR"),fixedPatella=plantedMove("PATELLA");
    const footSet=new Set(c.footMeshes.map(({o})=>o));
    const fixedIndices=kindEntries.flatMap(({o},i)=>footSet.has(o)?[i]:[]);
    let minBone=Infinity;
    for (const i of fixedIndices){
     const positions=kindEntries[i].o.geometry.getAttribute("position");
     const m=plantedMatrices[i].elements;
     for(let j=0;j<positions.count;j++) minBone=Math.min(minBone,
      m[1]*positions.getX(j)+m[5]*positions.getY(j)+m[9]*positions.getZ(j)+m[13]);
    }
    const rigidBoneGapMm=(minBone-plantedFloor)*1000;
    const sideRegions=regions.filter(row=>row.side===side);
    const modes=contactModes(sideRegions,contactMatricesFromTrack(sideRegions,meshKeys,plantedMatrices.map(m=>m.toArray())),
     plantedFloor,trial.compression);
    const gaps=modes.compressed.map(row=>({id:row.id,region:row.region,gapMm:row.soft.minGapMm,
     penetrationMm:row.soft.penetrationMm,compression:row.compression,remainingThicknessMm:row.thicknessMm}));
    const active=gaps.filter(row=>Math.abs(row.gapMm)<=seed.calibration.activePatchThresholdMm);
    const softSupport=active.some(row=>row.region==="heel")&&active.some(row=>row.region!=="heel")&&
     gaps.every(row=>row.gapMm<=softContactThresholds.gapMm&&row.penetrationMm<=softContactThresholds.penetrationMm);
    const kneeDelta=axisAround(fit.geom.center,fit.ctAxis,p[3]*rad);
    const baselineKneeError=matError(fixedFemur.clone().invert().multiply(fixedTibia),kneeDelta);
    if(baselineKneeError>1e-10)throw Error("Planted seed knee hinge mismatch "+side+" "+baselineKneeError);
    const patellaInFemur=fixedFemur.clone().invert().multiply(fixedPatella);
    const standingKnee=fit.geom.center.clone().applyMatrix4(fixedFemur);
    const [heel,medial,lateral]=c.contact(planted);
    const forward=medial.clone().lerp(lateral,.5).sub(heel).setY(0).normalize();
    const tendon=tetherProfile[side];
    const tendonLength=r=>vec(tendon.tub).applyMatrix4(r.moves.get("tibia_"+side))
     .distanceTo(vec(tendon.inf).applyMatrix4(r.moves.get("patella_"+side)));
    const standingTendon=vec(tendon.tub).applyMatrix4(fixedTibia).distanceTo(vec(tendon.inf).applyMatrix4(fixedPatella));
    const motors=["femur","tibia","talus","calcn"].map(name=>name+"_"+side);
    const inspectPose=(solution,angle)=>{
     const r=posed();
     r.moves.set(motors[0],solution.femur);
     r.moves.set(motors[1],solution.tibia);
     r.moves.set("patella_"+side,solution.femur.clone().multiply(patellaInFemur));
     c.applyLower(r,angle,p[5]);
     const matrices=kindEntries.map(({o})=>world(o,r));
     const matrixError=Math.max(...fixedIndices.map(i=>matError(matrices[i],plantedMatrices[i])));
     const standingMatrixError=angle===p[4]?Math.max(...matrices.map((m,i)=>matError(m,plantedMatrices[i]))):0;
     const fitError=Math.max(matError(r.moves.get(motors[2]),solution.talus),matError(r.moves.get(motors[3]),solution.calcaneus),
      matError(relative(r,motors[0],motors[1]),kneeDelta));
     const knee=fit.geom.center.clone().applyMatrix4(solution.femur);
     const kneeAttachmentMm=knee.distanceTo(fit.geom.center.clone().applyMatrix4(solution.tibia))*1000;
     const tendonChangeMm=Math.abs(tendonLength(r)-standingTendon)*1000;
     const hits=new Set(c.hitList(r));
     for(const [a,b] of [["TIBIA","TALUS"],["FIBULA","TALUS"],["FEMUR","PATELLA"]]){
      if(collisionHit(c.gs.get(a),c.gs.get(b),world(c.os.get(a),r),world(c.os.get(b),r)))hits.add(a+"–"+b);
     }
     if(matrixError<=1e-10)for(const i of fixedIndices)matrices[i]=plantedMatrices[i];
     return {gates:{standingReference:standingMatrixError<=1e-10,linkedAttachment:fitError<=1e-10&&kneeAttachmentMm<=1e-6&&tendonChangeMm<=1e-6,
       exactPlantedFoot:matrixError<=1e-10, boneClearance:rigidBoneGapMm>=-softContactThresholds.penetrationMm,
       fixedSoftSupport:softSupport, meshIntersections:hits.size===0},
      linkedMatrixError:fitError,prePinFootMatrixError:matrixError,standingMatrixError,kneeAttachmentMm,tendonChangeMm,intersectionPairs:[...hits],
      kneeCenterM:knee.toArray(),kneeForwardMm:knee.clone().sub(standingKnee).dot(forward)*1000,
      kneeDisplacementMm:knee.distanceTo(standingKnee)*1000,
      ankleAxis:{centerM:c.ac.clone().applyMatrix4(solution.tibia).toArray(),direction:c.ax.clone().transformDirection(solution.tibia).toArray()},
      subtalarAxis:{centerM:c.k.center.clone().applyMatrix4(solution.talus).toArray(),direction:c.k.axis.clone().transformDirection(solution.talus).toArray()},
      kneeAxis:{centerM:knee.toArray(),direction:fit.ctAxis.clone().transformDirection(solution.femur).toArray()},
      jointMatrices:Object.fromEntries(motors.map(body=>[body,r.moves.get(body).toArray()])),
      matrices:matrices.map(m=>m.toArray())};
    };
    const tested=scanPlantedCtLeg(THREE,{side,plantedCalcaneus:fixedCalcaneus,
     ankleDeg:p[4],subtalarDeg:p[5],kneeDelta,inspect:inspectPose});
    const track=buildPlantedCtLegTrack(model.reference,meshKeys,tested.samples,p[4]);
    out.sides[side]={...tested,meshKeys,footMeshKeys:fixedIndices.map(i=>meshKeys[i]),track,heldKneeDeg:p[3],priorRebuildError,baselineKneeError,
     support:{rigidBoneGapMm,rigidBoneContact:rigidBoneGapMm<=seed.calibration.activePatchThresholdMm,
      fixedSoftSupport:softSupport,activePatchIds:active.map(row=>row.id),gaps}};
    const savedLinks=jointRoot.visible;
    jointRoot.visible=false;
    try{
     const gallery=renderPlantedCtLegGallery({THREE,scene,camera,orbit,meshes,reportImage,
      side,trackRows:out.sides[side],floorY:plantedFloor,regions:sideRegions,modes});
     out.sides[side].views=gallery.views;
     pictures.push(...gallery.pictures);
    }finally{jointRoot.visible=savedLinks;}
   }
   return {plantedLeg:out,pictures};
  }
  if(reference?.ankleModule){
   const {auditCtAnkle}=await import("/qa/ct-ankle-audit.mjs");
   const colors={TIBIA:0xbca8f7,FIBULA:0x8fd4f5,TALUS:0xf5ba65,CALCANEUS:0xa6deb3},originalColors=new Map();
   const closeup=async(body,point,direction)=>{
    rigDeltaModel=(m,f,skipKnee=false,skipHip=false)=>m===model&&f===ref&&!skipKnee&&!skipHip?body:original(m,f,skipKnee,skipHip);
    apply(0);
    for(const o of meshes){
     const visibleMesh=o.isMesh&&o.userData.group==="CTLower"&&o.userData.side===direction.side&&
      /^(TIBIA|FIBULA|TALUS|CALCANEUS)_/.test(o.userData.file||"");
     o.visible=visibleMesh;
     if(visibleMesh){
      if(!originalColors.has(o))originalColors.set(o,o.material.color.clone());
      o.material.color.setHex(colors[o.userData.file.split("_")[0]]);
      world(o,body).decompose(o.position,o.quaternion,o.scale);
     }
    }
    orbit.target.copy(point);camera.position.copy(point).addScaledVector(vec(direction.view).normalize(),.38);orbit.update();
    return reportImage(direction.filename,direction.caption);
   };
   window.__visualSquatCapturing=true;
   try{
    $("#sequence").value=model.reference;choose();$("#region").value="all";$("#links").checked=false;
    const audit=await auditCtAnkle({THREE,contexts,neutral,referenceSequence:model.reference,makePose:()=>original(model,ref),
     world,collisionHit,depthLines,closeup});
    audit.ctAnkle.registration=lowerCTReport;
    return audit;
   }finally{
    delete window.__visualSquatCapturing;
    for(const [mesh,color] of originalColors)mesh.material.color.copy(color);
    rigDeltaModel=original;apply(0);visibility();fit();
   }
  }
  if(reference?.softContactStance){
   const {contact}=await import("/experiments/soft-contact/contact.mjs");
   const {softContactRegions,softContactThresholds,registerSoftContactRegion,contactModes,contactMatricesFromTrack,
    fitBoundedSoftContact,softContactLimits,probeSoftContactSensitivity,moderateCompression,
    applySoftContactMorphology,softContactMorphologies}=await import("/qa/ct-soft-contact-stance.mjs");
   const {captureVisualSquatMeshTransforms,visualSquatMeshKey}=await import("/qa/ct-visual-squat-orbit.mjs");
   const {runSoftContactMotion}=await import("/qa/ct-soft-contact-motion.mjs");
   const {strictStanceStarts,tightenedSubtalarRanges,strictStanceResidual}=await import("/qa/ct-soft-contact-strict.mjs");
   const {donorMorphologyId,donorStanceStarts,donorMotionStarts}=await import("/qa/ct-soft-contact-donor.mjs");
   const {renderSoftContactComparison}=await import("/qa/ct-soft-contact-view.mjs");
   const {nominalStance,visualSquat,visualTrack,strictStance,donorStance}=reference.softContactStance;
   const source={
    prototype:"c85a79e48a55b07ce60ab4cfbc649c393f506728",
    nominalPreview:"ce46f315fe2471a7bdf5346a370e48c21c47085a",
    visualPreview:"f3a0694a55a4380742a4ca317df8c3c4feabed3c",
    ownerIssueComment:"7368232689",anatomyIssueComment:"7346127658"
   };
   const nominalTrial=nominalStance?.surfaceSensitivity?.trials.find(t=>t.id==="tangent-21");
   const coupledTrial=nominalStance?.coupledStance?.trials.find(t=>t.id==="coupled-tangent-12");
   if(nominalStance?.referenceSequence!==model.reference||nominalStance.comparison.candidate!==coupledTrial?.id||
    !nominalTrial||visualTrack?.rigReference!==model.reference||visualSquat?.frames.length!==visualTrack.frames.length||
    !Number.isFinite(visualTrack.floorY)||visualTrack.frames.some((f,i)=>f.t!==visualSquat.frames[i].t)){
    throw Error("Pinned nominal and visual squat inputs do not match the loaded CT rig");
   }
   const nominalRanges=Object.fromEntries(sideNames.map(s=>[s,ctSubtalarProfile(s).range]));
   const historicalRanges=Object.fromEntries(sideNames.map(s=>[s,contexts[s].subRange]));
   const shoulderWidthMm=model.ac.get("R").point.distanceTo(model.ac.get("L").point)*1000;
   const widthRangeMm=[shoulderWidthMm,1.30*shoulderWidthMm];
   const stanceSign=Math.sign(contexts.r.heel.z-contexts.l.heel.z);
   const historicalFloor=floorY;
   const baselineTargets=Object.fromEntries(sideNames.map(s=>[s,contexts[s].targets]));
   const regions=[];
   const patchMeshes=new Map(),restMatrixByKey=new Map();
   for(const side of sideNames){
    const c=contexts[side],anchors={heel:c.heel,mt1:c.medHead,mt5:c.latHead};
    for(const [region,spec] of Object.entries(softContactRegions)){
     const mesh=c.os.get(spec.mesh),meshKey=visualSquatMeshKey(mesh),rawRestMatrix=world(mesh,neutral);
     const patch=registerSoftContactRegion({THREE,side,region,mesh,meshKey,rawRestMatrix,landmark:anchors[region],up:c.up});
     const positions=mesh.geometry.getAttribute("position").array;
     const digest=await crypto.subtle.digest("SHA-256",positions);
     patch.sourcePositionsSha256=Array.from(new Uint8Array(digest),byte=>byte.toString(16).padStart(2,"0")).join("");
     patch.zone=patch.region;
     regions.push(patch);patchMeshes.set(meshKey,mesh);
     restMatrixByKey.set(meshKey,new THREE.Matrix4().makeScale(...patch.meshScale.map(v=>1/v)));
    }
   }
   // Display captures use the same matrix fingerprint as the numeric replay.
   const lowerMeshes=meshes.filter(o=>o.isMesh&&o.userData.group==="CTLower");
   const capture=rig=>{
    rigDeltaModel=(m,f,skipKnee=false,skipHip=false)=>m===model&&f===ref&&!skipKnee&&!skipHip?rig:original(m,f,skipKnee,skipHip);
    apply(0);
    for(const bone of lowerMeshes)world(bone,rig).decompose(bone.position,bone.quaternion,bone.scale);
    return captureVisualSquatMeshTransforms(meshes);
   };
   const contactMatrices=rig=>Object.fromEntries(regions.map(({bone})=>
    [bone,world(patchMeshes.get(bone),rig).multiply(restMatrixByKey.get(bone)).toArray()]));
   const morphologies=donorStance ?
    {...softContactMorphologies,[donorMorphologyId]:donorStance.thicknessMm} : softContactMorphologies;
   const morphologyIds=Object.keys(morphologies);
   const patchProfiles=Object.fromEntries(morphologyIds.map(id=>[id,applySoftContactMorphology(regions,id,morphologies)]));
   const buildPose=(id,ground,track,diagnostics,{standing=null,compression=moderateCompression(regions),sensitivity=false,morphology="nominal"}={})=>{
    const {meshKeys,matrices}=track,regionContactMatrices=contactMatricesFromTrack(regions,meshKeys,matrices);
    const modes=contactModes(patchProfiles[morphology],regionContactMatrices,ground,compression,standing);
    return {id,floorY:ground,meshKeys,matrices,regionContactMatrices,modes,morphology,
     contactSummary:Object.fromEntries(Object.entries(modes).map(([label,rows])=>[label,softContactLimits(rows)])),diagnostics,
     ...(sensitivity?{sensitivity:probeSoftContactSensitivity(regions,regionContactMatrices,ground),
      floorRefit:fitBoundedSoftContact(patchProfiles[morphology],regionContactMatrices),
      morphologySensitivity:Object.fromEntries(morphologyIds.map(profile=>[profile,
       fitBoundedSoftContact(patchProfiles[profile],regionContactMatrices)]))}:{})};
   };
   const kneeCaps=rig=>sideNames.filter(s=>{
    const {os,gs}=contexts[s];
    return collisionHit(gs.get("FEMUR"),gs.get("PATELLA"),world(os.get("FEMUR"),rig),world(os.get("PATELLA"),rig));
   });
   const boneFloor=(side,rig,ground)=>{
    let min=Infinity,meshKey=null;
    for(const {o} of contexts[side].footMeshes){
     const m=world(o,rig).elements,p=o.geometry.getAttribute("position");
     for(let i=0;i<p.count;i++){
      const y=m[1]*p.getX(i)+m[5]*p.getY(i)+m[9]*p.getZ(i)+m[13];
      if(y<min){min=y;meshKey=visualSquatMeshKey(o);}
     }
    }
    return {minGapMm:(min-ground)*1000,meshKey};
   };
   const activeSurface=(rows,ground,proxies)=>{
    const thresholdMm=.25;
    const active=rows.map(r=>({id:r.id,side:r.side,region:r.region,
     points:r.surfaceVerticesM.filter(v=>Math.abs(v[1]-ground)*1000<=thresholdMm)})).filter(r=>r.points.length);
    const p=hull(active.flatMap(r=>r.points.map(vec)));
    const margins=proxies.map(({id,point})=>({id,marginMm:p.length>=3?margin(p,vec(point)):null}));
    const bilateralSupport=sideNames.every(s=>active.some(r=>r.side===s&&r.region==="heel")&&
     active.some(r=>r.side===s&&r.region!=="heel"));
    const worstMarginMm=p.length>=3?Math.min(...margins.map(x=>x.marginMm)):null;
    return {thresholdMm,registeredPatchIds:active.map(r=>r.id),bilateralSupport,polygonXZ:p,proxyMargins:margins,worstMarginMm};
   };
   const fromTrial=t=>poseVector([0,0,0,...sideNames.flatMap(s=>{
    const p=t.parameters[s];return [...p.slice(0,3),p[4],p[5]];
   })],t.knees,t.leanDeg);
   const oldDiagnostics=(t,representation)=>({
    source:"nominal-stance",representation,sourceTrialId:t.id,sourceBoneResidualMm:t.flatMaxMm,
    parameters:t.parameters,ankleReserveDeg:Object.fromEntries(sideNames.map(s=>[s,contexts[s].range[1]-t.parameters[s][4]])),
    checks:t.checks,patellaHits:t.patellaHits,distalHits:t.distalHits,jointFlags:t.rejections,
    balanceProxyMm:t.checks.balance.worstMarginMm
   });
   window.__visualSquatCapturing=true;
   try{
    $("#sequence").value=model.reference;choose();$("#region").value="all";$("#links").checked=false;visibility();
    const replay=[
     buildPose("nominal-tangent-21",nominalTrial.floorY,capture(fromTrial(nominalTrial).r),oldDiagnostics(nominalTrial,"reconstructed from pinned joint vectors"),{sensitivity:true}),
     buildPose("coupled-tangent-12",coupledTrial.floorY,nominalStance.tracks.candidate,oldDiagnostics(coupledTrial,"exact pinned bone matrices"),{sensitivity:true})
    ];
    const phaseIndices=[0,Math.round(visualTrack.frames.length/4),Math.floor(visualTrack.frames.length/2),Math.floor(3*visualTrack.frames.length/4)];
    let visualStanding;
    for(const [i,phase] of ["standing","mid-descent","bottom","mid-ascent"].entries()){
     const index=phaseIndices[i],track=visualTrack.frames[index],row=visualSquat.frames[index];
     const pose=buildPose("squat-"+phase,visualTrack.floorY,{meshKeys:visualTrack.meshKeys,matrices:track.matrices},
      {source:"visual-squat",representation:"exact pinned bone matrices",index,t:row.t,phase:row.phase,depthMm:row.depthMm,
       jointFlags:{ankle:row.anklesOutsideEnvelope,hip:row.hipsOutsideEnvelope},kneeDeg:row.kneeDeg,
       ankleTwistDeg:Object.fromEntries(sideNames.map(s=>[s,row.ankleFit[s].ct.twistDeg])),
       intersectionPairs:row.intersectionPairs,balanceProxyMm:row.fixedMarginMm??row.checks.balance.worstMarginMm},
      {standing:visualStanding,sensitivity:true});
     visualStanding??=pose.modes;replay.push(pose);
    }
    const fitRows=[];
    const settings=[6,3,0].flatMap(reserve=>[1.1,1.25].flatMap(widthScale=>[16,24].map(yaw=>({reserve,widthScale,yaw}))));
    const configurations=donorStance?donorStanceStarts(donorStance.trials).map(({seed:seedTrial,pads,reserve:reserveGoal})=>({
     morphology:donorMorphologyId,calibrationModel:"nominal",ranges:nominalRanges,seedTrial,pads,
     method:"donor-reference-shape",reserveGoal
    })):strictStance?strictStanceStarts(strictStance).map(({seed:seedTrial,pads,method})=>({
     morphology:seedTrial.morphology,calibrationModel:"nominal",ranges:nominalRanges,seedTrial,pads,method
    })):morphologyIds.flatMap(morphology=>[
     {morphology,calibrationModel:"nominal",ranges:nominalRanges,seedTrial:nominalTrial},
     {morphology,calibrationModel:"sampled-stance",ranges:historicalRanges,seedTrial:coupledTrial}
    ]);
    for(const {morphology,calibrationModel,ranges,seedTrial,pads,method,reserveGoal} of configurations){
     const patches=patchProfiles[morphology],preferredCompression=moderateCompression(patches);
     const supportFit=rig=>fitBoundedSoftContact(patches,contactMatrices(rig),undefined,{preferredCompression});
     const padFitResidual=(soft,b,geometry)=>{
      // Predict balance on the actual low points. The final gate independently
      // uses the vertices touching the floor, excluding any unsupported pad.
      const polygon=hull(soft.contactPointsM.filter((_,i)=>!pads||pads.includes(soft.intervals[i].id)).map(vec));
      if(pads){
       const activeMarginMm=polygon.length>=3 ? Math.min(...b.proxies.map(({point})=>margin(polygon,vec(point)))) : -100;
       return strictStanceResidual({soft,geometry,pads,contactMarginMm:.25,widthRangeMm,activeMarginMm,
        originalMarginMm:b.worstMarginMm});
      }
      return b.proxies.map(({point})=>3*Math.max(0,5-(polygon.length>=3?margin(polygon,vec(point)):-25)));
     };
     const search=method?[{reserve:reserveGoal??0,widthScale:clamp(seedTrial.widthMm/shoulderWidthMm,1.10,donorStance?1.295:1.26),
      yaw:clamp((Math.abs(seedTrial.yawDeg.r)+Math.abs(seedTrial.yawDeg.l))/2,10,26)}]:settings;
     for(const [index,{reserve,widthScale,yaw}] of search.entries()){
      let seed=[...sideNames.flatMap(s=>{
       const p=seedTrial.parameters[s];return [...p.slice(0,3),p[4],p[5]];
      }),seedTrial.knees.r,seedTrial.knees.l,seedTrial.leanDeg];
      if(yaw===16&&widthScale===1.25)for(const i of [10,11])seed[i]=Math.max(4,seed[i]);
      if(donorStance&&reserve>=4)for(const i of [10,11])seed[i]=Math.max(3,seed[i]);
      const widthGoal=widthScale*shoulderWidthMm;
      let fitted;
      const continuation=[];
      const stageRanges=method&&!donorStance?
       tightenedSubtalarRanges(nominalRanges,historicalRanges,method):[ranges];
      for(const [stage,subtalarRangeBySide] of stageRanges.entries()){
       fitted=fitStance(seed,widthGoal,yaw,{reserve,subtalarRangeBySide,supportFit,padFitResidual,
        flatWeight:method?4:25,widthWeight:method ? .35 : .7,widthCapWeight:2,widthCapMm:widthRangeMm[1]-3,
        yawWeight:method ? .5 : 1.75,forwardWeight:.18,maxIterations:stage===stageRanges.length-1?120:75});
       seed=fitted.v;
       if(method)continuation.push({subtalarRangeBySide,score:fitted.score,iterations:fitted.iterations,
        widthMm:fitted.w.width,floorY:fitted.w.y,shellResidualMm:fitted.w.soft.residualMm,parameters:fitted.w.p.legs});
      }
      const {p,soft,width,forward,pts}=fitted.w,rig=p.r;
      floorY=soft.floorY;
      for(const [i,s] of sideNames.entries())contexts[s].targets=pts.slice(i*3,i*3+3).map(v=>v.clone().setY(floorY));
      const checks=inspect(rig,p.legs),patellaHits=kneeCaps(rig),signedWidthMm=(pts[0].z-pts[3].z)*stanceSign*1000;
      const distalHits=Object.fromEntries(sideNames.map(s=>[s,contexts[s].distalHits(rig)]));
      const fullBoneFloor=Object.fromEntries(sideNames.map(s=>[s,boneFloor(s,rig,floorY)]));
      const modes=contactModes(patches,contactMatrices(rig),floorY,soft.compression);
      const support=softContactLimits(modes.compressed);
      const active=activeSurface(modes.compressed,floorY,checks.balance.proxies);
      const jointGates=Object.fromEntries(sideNames.map(s=>{
       const [,,,,ankle,sub]=p.legs[s],c=contexts[s],above=(v,lo,hi)=>lo-1e-8<=v&&v<=hi+1e-8;
       return [s,{ankleAllowed:above(ankle,...c.range),subtalarAllowed:above(sub,...ranges[s]),
        hipAllowed:checks.legs[s].hipAllowed,meshHits:checks.legs[s].hits,distalMeshHits:distalHits[s],
        ankleReserveDeg:c.range[1]-ankle}];
      }));
      const gates={
       supportProximity:support.supportPass,
       boneFloor:sideNames.every(s=>fullBoneFloor[s].minGapMm>=-softContactThresholds.penetrationMm),
       bilateralSupport:active.bilateralSupport,
       activeBalance:active.worstMarginMm!==null&&active.worstMarginMm>=0,
       originalBalance:checks.balance.worstMarginMm>=0,
       width:signedWidthMm>=widthRangeMm[0]-1e-8&&signedWidthMm<=widthRangeMm[1]+1e-8,
       heading:forward.every((angle,i)=>angle*stanceSign*(i===0?1:-1)>=0&&Math.abs(angle)<=30),
       geometry:patellaHits.length===0&&checks.crossHits.length===0&&Object.values(jointGates).every(g=>
        g.ankleAllowed&&g.subtalarAllowed&&g.hipAllowed&&!g.meshHits.length&&!g.distalMeshHits.length)
      };
      const id=method ?
       morphology+"-nominal-"+(donorStance?"":"strict-")+(fitRows.length+1) :
       morphology+"-"+calibrationModel+"-"+(index+1);
      const row={id,morphology,calibrationModel,reserveSeedDeg:reserve,parameters:p.legs,
       knees:p.knee,leanDeg:p.lean,floorY,widthMm:width,signedWidthMm,yawDeg:{r:forward[0],l:forward[1]},
       support,active,checks,jointGates,patellaHits,fullBoneFloor,compression:soft.compression,floorIntervals:soft.intervals,
       score:fitted.score,gates,passed:Object.values(gates).every(Boolean),
       ...(method?{method,targetPads:pads,sourceTrialId:seedTrial.id,continuation}:{})};
      fitRows.push({p,row,ranges,patches});
      console.log("SOFT CONTACT STANCE "+JSON.stringify({id:row.id,reserve,passed:row.passed,support,activeMargin:active.worstMarginMm,gates,parameters:p.legs}));
      await new Promise(resolve=>setTimeout(resolve,0));
     }
    }
    const jointReserve=trial=>Math.min(...Object.values(trial.row.jointGates).map(g=>g.ankleReserveDeg));
    const rank=(a,b)=>Number(b.row.passed)-Number(a.row.passed)||
     Object.values(a.row.gates).filter(x=>!x).length-Object.values(b.row.gates).filter(x=>!x).length||
     jointReserve(b)-jointReserve(a)||a.row.score-b.row.score;
    const sorted=fitRows.slice().sort(rank);
    const qualified=sorted.filter(x=>x.row.passed);
    const favored=qualified.find(x=>x.row.calibrationModel==="nominal"&&x.row.morphology==="nominal")??
     qualified.find(x=>x.row.calibrationModel==="nominal")??qualified[0];
    const reserveStudy=donorStance?{
     bestQualified:qualified[0]?{id:qualified[0].row.id,widthMm:qualified[0].row.widthMm,
      minimumAnkleReserveDeg:jointReserve(qualified[0])}:null,
     targets:[0,2,4,6].map(target=>{
      const samples=fitRows.filter(x=>x.row.reserveSeedDeg===target);
      return {requestedDeg:target,checked:samples.length,qualified:samples.filter(x=>x.row.passed).length};
     })
    }:null;
    const starts=new Map();
    for(const trial of [favored,...qualified].filter(Boolean)){
     const key=trial.row.morphology+"/"+trial.row.calibrationModel;
     if(!starts.has(key))starts.set(key,trial);
    }
    const motionTrials=[];
    const motionStarts=donorStance?donorMotionStarts(qualified):[...starts.values()];
    for(const candidate of motionStarts){
     floorY=candidate.row.floorY;
     for(const side of sideNames)contexts[side].targets=baselineTargets[side];
     const motion=await runSoftContactMotion({
      selected:{pose:candidate.p,floorY,compression:candidate.row.compression,subtalarRanges:candidate.ranges},regions:candidate.patches,
      getContact:(rig,c,ground)=>contact(candidate.patches,contactMatrices(rig),c,ground),contexts,point:vec,solveMotion,
      poseVector,inspect,kneeCaps,capture,
      boneFloor:rig=>Math.min(...sideNames.map(side=>boneFloor(side,rig,floorY).minGapMm))
     });
     motionTrials.push({candidate,motion});
     if(!donorStance&&candidate.row.calibrationModel==="nominal"&&motion.returnedToStanding&&
        motion.peakKneeDeg>=motion.targetKneeDeg)break;
    }
    const bestMotion=motionTrials.slice().sort((a,b)=>
     Number(Boolean(b.motion.returnedToStanding))-Number(Boolean(a.motion.returnedToStanding))||
     (b.motion.peakKneeDeg??0)-(a.motion.peakKneeDeg??0)||
     Number(b.candidate.row.calibrationModel==="nominal")-Number(a.candidate.row.calibrationModel==="nominal")||
     (b.motion.depthMm??0)-(a.motion.depthMm??0))[0];
    const selected=bestMotion?.motion.peakKneeDeg>0?bestMotion.candidate:favored;
    const shown=selected??sorted[0];
    const pose=buildPose(selected?"soft-stance":"soft-stance-candidate",shown.row.floorY,capture(shown.p.r),shown.row,
     {compression:shown.row.compression,sensitivity:true,morphology:shown.row.morphology});
    const fitReport={trials:fitRows.map(({row})=>row),selected:selected?.row.id??null,comparison:pose,
     ...(reserveStudy?{reserveStudy}:{}),
     motionComparisons:motionTrials.map(({candidate,motion})=>({stance:candidate.row.id,status:motion.status,
      sourceTrialId:candidate.row.sourceTrialId??null,stanceWidthMm:candidate.row.widthMm,stanceMinAnkleReserveDeg:jointReserve(candidate),
      returnMethod:motion.returnMethod??null,
      returnedToStanding:motion.returnedToStanding??false,peakKneeDeg:motion.peakKneeDeg??0,depthMm:motion.depthMm??0})),
     status:selected?"qualified-soft-contact-stance":"diagnostic-candidate"};
    const motionPoses=[];
    if(selected){
     floorY=selected.row.floorY;
     fitReport.motion=motionTrials.find(trial=>trial.candidate===selected).motion;
     const {frames,peakKneeDeg,returnedToStanding}=fitReport.motion;
     if(peakKneeDeg>0){
      const peak=frames.findIndex(f=>f.kneeExcursionDeg===peakKneeDeg);
      for(const [index,frame] of frames.entries()){
       const id=index===0?"motion-standing":index===peak?"motion-peak":
        returnedToStanding&&index===frames.length-1?"motion-return":"motion-"+String(index).padStart(3,"0");
       const {track,...diagnostics}=frame;
       const compression=Object.fromEntries(frame.regionChecks.map(r=>[r.id,r.compression]));
       motionPoses.push(buildPose(id,floorY,track,diagnostics,{compression,standing:pose.modes,morphology:selected.row.morphology}));
      }
     }
     fitReport.motion.poses=motionPoses;
    }
    const {pictures,views}=await renderSoftContactComparison({THREE,scene,camera,orbit,meshes,reportImage,regions,poses:[...replay,pose,...motionPoses],
     restore:()=>{rigDeltaModel=original;apply(0);visibility();fit();}});
    return {pictures,softContactStance:{kind:"paired CT plantar soft-contact sensitivity and stance fit",version:1,
     rigReference:model.reference,source,registration:{...lowerCTReport,donorToReferenceM:{
      axes:ctReport.axes,commonTranslationM:ctReport.commonTranslationM,source:ctReport.source}},regions,replay,fit:fitReport,views,
     calibration:{units:"metres; positive gap is above floor, column-major local-to-world",nominalRanges,historicalRanges,
      talocruralRanges:Object.fromEntries(sideNames.map(s=>[s,contexts[s].range])),widthRangeMm,
      supportThresholds:softContactThresholds,activePatchThresholdMm:.25,morphologiesMm:morphologies,
      ...(donorStance?{donorShapeSensitivity:{...donorStance.provenance,startingReservesDeg:[0,2,4,6],
       referenceThickness:"Side-specific bone-to-skin medians from one CT acquisition. Reused as a fixed geometric reference across the sensitivity run. Reference loading and compressibility were not measured."}}:{}),
      footRegistration:"BoneHub Visible Human Male CT. Plantar cap from original triangle vertices sharing validated rig matrices. Positions SHA256 describes the parsed mesh buffer.",
      pressureModel:"Uniform extrusion along each registered patch normal, thickness t0*(1-c); no loads or donor soft segmentation inferred.",
      sensitivity:"Three population-informed thickness profiles and 16 heel/forefoot compression pairs per pose. Displayed replay compression fixed at heel 0.4 and forefoot 0.3 across all poses.",
      stanceFit:"Common nonpenetrating floor fitted only for new standing poses, preferring moderate compression within any exact common interval. Morphologies are fixed by region for both feet throughout each round trip. Original joint and BVH checks applied. Projection computed against points within 0.25 mm of floor and original proxy hull separately."
     }}};
   }finally{
    delete window.__visualSquatCapturing;
    for(const side of sideNames)contexts[side].targets=baselineTargets[side];
    floorY=historicalFloor;
    rigDeltaModel=original;apply(0);visibility();fit();
   }
  }
  if(reference?.nominalStance){
   const {visualSquatStance}=await import("/qa/ct-visual-squat.mjs");
   const {captureVisualSquatMeshTransforms}=await import("/qa/ct-visual-squat-orbit.mjs");
   const {fitPlantarTangentPlane}=await import("/qa/ct-plantar-support.mjs");
   const {scanCtAnkleCoupling}=await import("/qa/ct-ankle-coupling-grid.mjs");
   const baseline=poseVector(visualSquatStance.v,visualSquatStance.knee,visualSquatStance.lean,new THREE.Matrix4());
   const baselineId="published-visual-stance";
   const nominalRanges=Object.fromEntries(sideNames.map(side=>[side,ctSubtalarProfile(side).range]));
   const stanceRanges=Object.fromEntries(sideNames.map(side=>[side,contexts[side].subRange]));
   const checkDistal=(side,ankle,subtalar)=>{
    const c=contexts[side],rig=original(model,ref);
    c.applyLower(rig,ankle,subtalar);
    return c.distalHits(rig);
   };
   const coupling=scanCtAnkleCoupling({ranges:Object.fromEntries(sideNames.map(side=>[side,{
    ankle:contexts[side].range,subtalar:stanceRanges[side],nominalSubtalarMin:nominalRanges[side][0],
   }])),check:checkDistal});
   const shoulderWidthMm=model.ac.get("R").point.distanceTo(model.ac.get("L").point)*1000;
   const widthRangeMm=[shoulderWidthMm,1.3*shoulderWidthMm];
   const stanceSign=Math.sign(contexts.r.heel.z-contexts.l.heel.z);
   const kneeStart=5;
   const originalContacts=Object.fromEntries(sideNames.map(s=>[s,contexts[s].contact]));
   const seedTargets=Object.fromEntries(sideNames.map(s=>[s,contexts[s].targets]));
   const soleOrientation=([heel,medial,lateral])=>{
    const forward=medial.clone().lerp(lateral,.5).sub(heel).normalize();
    const normal=forward.clone().cross(medial.clone().sub(lateral)).normalize();
    if(normal.y<0)normal.negate();
    return {normal:normal.toArray(),rollDeg:Math.atan2(normal.z,normal.y)/rad,
     pitchDeg:Math.atan2(forward.y,Math.hypot(forward.x,forward.z))/rad,
     yawDeg:Math.atan2(forward.z,forward.x)/rad};
   };
   const referenceSole=Object.fromEntries(sideNames.map(side=>{
    const c=contexts[side];
    const landmarks=[c.heel,c.medHead,c.latHead],published=c.contact(baseline.r);
    const calc=baseline.r.moves.get("calcn_"+side),mid=baseline.r.lowerExtras.get(side).midDelta;
    const placed=c.soleRegions.map((region,i)=>region.map(p=>{
     const point=p.clone().applyMatrix4(calc);
     return i===0?point:point.applyMatrix4(mid);
    }));
    const tangent=(regions,anchors)=>{
     const fit=fitPlantarTangentPlane({regions,landmarks:anchors});
     return {normal:fit.normal.toArray(),pointsM:fit.points.map(p=>p.toArray()),spreadMm:fit.spreadMm,deviationDeg:fit.deviationDeg,
      rollDeg:Math.atan2(fit.normal.z,fit.normal.y)/rad,proxyRollDeg:soleOrientation(anchors).rollDeg};
    };
    return [side,{donor:soleOrientation(landmarks),published:soleOrientation(published),
     tangent:{kind:"sampled CT bone tangency, three named plantar regions",donor:tangent(c.soleRegions,landmarks),published:tangent(placed,published)},
     samplingSensitivity:[.05,.12,.25].map(fraction=>({fraction,orientation:soleOrientation(c.soleLandmarks(fraction))}))}];
   }));
   const nativeHeading=Object.fromEntries(sideNames.map(side=>{
    const [heel,a,b]=contexts[side].targets,forward=a.clone().lerp(b,.5).sub(heel);
    return [side,Math.atan2(forward.z,forward.x)/rad];
   }));
   const grid=[6,0].flatMap(reserve=>[1,1.15,1.3].flatMap(widthScale=>[10,20].flatMap(yawGoal=>
    [[5,-5],[10,-10]].map(seed=>({reserve,widthScale,yawGoal,seed})))));
   const stanceGrid=[6,3,0].flatMap(reserve=>[1.15,1.3].flatMap(widthScale=>[16,24].map(yawGoal=>({reserve,widthScale,yawGoal}))));
   const configs=["landmarks","tangency"].flatMap(supportModel=>[
    ...grid.map((cfg,index)=>({...cfg,index,supportModel,calibrationModel:"nominal"})),
    ...stanceGrid.map((cfg,index)=>({...cfg,index,supportModel,calibrationModel:"sampled-stance"})),
   ]);
   const fits=[];
   const fitCfg={flatWeight:5,forwardWeight:.18,widthWeight:.7,widthCapWeight:2,widthCapMm:widthRangeMm[1]-3,
    yawWeight:1.75,subtalarRangeBySide:nominalRanges};
   const kneeCaps=(rig)=>sideNames.filter(side=>{
    const {os,gs}=contexts[side],f=os.get("FEMUR"),p=os.get("PATELLA");
    return collisionHit(gs.get("FEMUR"),gs.get("PATELLA"),world(f,rig),world(p,rig));
   });
   for(const {index,supportModel,calibrationModel,reserve,widthScale,yawGoal,seed} of configs){
    const useStance=calibrationModel==="sampled-stance";
    for(const side of sideNames){
     const c=contexts[side];
     c.targets=seedTargets[side];
     const anchors=supportModel==="tangency"?referenceSole[side].tangent.donor.pointsM.map(vec):undefined;
     c.contact=(rig,points=anchors)=>originalContacts[side](rig,points);
    }
    const seeds=Object.fromEntries(sideNames.map(side=>[side,useStance?baseline.legs[side].slice(4):seed]));
    const seedLegs=sideNames.map(side=>{
     const signedYaw=yawGoal*stanceSign*(side==="r"?1:-1);
     const [a,s]=seeds[side];
     const {p}=levelLeg(side,kneeStart,Math.min(a,contexts[side].range[1]-reserve),s,nativeHeading[side]-signedYaw);
     return p;
    });
    const variables=[...seedLegs.flatMap(p=>[...p.slice(0,3),p[4],p[5]]),kneeStart,kneeStart,5];
    const widthGoal=widthScale*shoulderWidthMm;
    const fitted=fitStance(variables,widthGoal,yawGoal,{...fitCfg,reserve,
     subtalarRangeBySide:useStance?stanceRanges:nominalRanges}),{w}=fitted;
    const {p}=w;
    floorY=w.y;
    for(const [i,side] of sideNames.entries())contexts[side].targets=w.pts.slice(i*3,i*3+3).map(v=>v.clone().setY(floorY));
    const checks=inspect(p.r,p.legs),patellaHits=kneeCaps(p.r);
    const signedWidth=(w.pts[0].z-w.pts[3].z)*stanceSign*1000;
    const supportPts=Object.fromEntries(sideNames.map(s=>[s,contexts[s].contact(p.r).map(v=>v.toArray())]));
    const supportProjection=Object.fromEntries(sideNames.map(s=>[s,contexts[s].targets.map(v=>v.toArray())]));
    const margin=checks.balance.worstMarginMm;
    const rejections=[];
    if(signedWidth<widthRangeMm[0]-1e-8||signedWidth>widthRangeMm[1]+1e-8)rejections.push("stance width or side order");
    if(w.forward.some((angle,i)=>angle*stanceSign*(i===0?1:-1)<0||Math.abs(angle)>30))rejections.push("foot heading");
    if(w.flatMaxMm>5)rejections.push("plantar support landmarks");
    if(checks.crossHits.length)rejections.push("cross-leg intersections");
    if(patellaHits.length)rejections.push("femur–patella intersection");
    for(const side of sideNames){
     const leg=checks.legs[side];
     if(!leg.hipAllowed)rejections.push(side+" hip envelope");
     if(leg.hits.length)rejections.push(side+" mesh intersections");
    }
    const trialPrefix=useStance?(supportModel==="tangency"?"coupled-tangent-":"coupled-"):(supportModel==="tangency"?"tangent-":"nominal-");
    const distalHits=useStance?Object.fromEntries(sideNames.map(s=>[s,contexts[s].distalHits(p.r)])):null;
    const row={id:trialPrefix+(index+1),supportModel,calibrationModel,widthGoalMm:widthGoal,
     yawGoalDeg:yawGoal,seedAnkleSubtalarDeg:seeds,reserveSeedDeg:reserve,
     widthMm:w.width,signedWidthMm:signedWidth,yawDeg:Object.fromEntries(sideNames.map((s,i)=>[s,w.forward[i]])),flatMaxMm:w.flatMaxMm,floorY,
     parameters:p.legs,knees:p.knee,leanDeg:p.lean,supportPts,supportProjection,checks,patellaHits,distalHits,iterations:fitted.iterations,score:fitted.score,
     geometryPass:rejections.length===0,balanceProxyPass:margin>=0,rejections};
    fits.push({row,pose:p});
    console.log("NOMINAL STANCE "+JSON.stringify({id:row.id,widthMm:row.widthMm,flatMaxMm:row.flatMaxMm,margin,rejections,parameters:p.legs}));
    await new Promise(resolve=>setTimeout(resolve,0));
   }
   for(const side of sideNames)contexts[side].contact=originalContacts[side];
   const rank=(a,b)=>a.row.rejections.length-b.row.rejections.length||Number(b.row.balanceProxyPass)-Number(a.row.balanceProxyPass)||a.row.score-b.row.score;
   const fittedLandmarks=fits.filter(({row})=>row.calibrationModel==="nominal"&&row.supportModel==="landmarks").sort(rank);
   const fittedTangency=fits.filter(({row})=>row.calibrationModel==="nominal"&&row.supportModel==="tangency").sort(rank);
   const fittedStance=fits.filter(({row})=>row.calibrationModel==="sampled-stance").sort(rank);
   const bestPrimary=fittedLandmarks[0],bestSensitivity=fittedTangency[0];
   const bestStance=fittedStance[0];
   const closest=bestPrimary.row.geometryPass?bestPrimary:bestStance.row.geometryPass?bestStance:fits.slice().sort(rank)[0];
   const comparison={baseline:baselineId,candidate:closest.row.id};
   const views=[],tracks={};
   const cameras=[["front",[1,.025,0]],["side",[0,.025,1]],["oblique",[1,.06,1]]];
   window.__visualSquatCapturing=true;
   try{
    $("#sequence").value=model.reference;choose();$("#region").value="all";$("#links").checked=false;
    const lowerMeshes=meshes.filter(o=>o.isMesh&&o.userData.group==="CTLower");
    const capture=(label,pose,ground,caption)=>{
     const rig=pose.r;
     rigDeltaModel=(m,f,skipKnee=false,skipHip=false)=>m===model&&f===ref&&!skipKnee&&!skipHip?rig:original(m,f,skipKnee,skipHip);
     apply(0);
     for(const bone of lowerMeshes)world(bone,rig).decompose(bone.position,bone.quaternion,bone.scale);
     tracks[label]=captureVisualSquatMeshTransforms(meshes);
     const center=pelvisCenter.clone().applyMatrix4(rig.moves.get("pelvis"));
     center.y=ground+.91;
     const grid=new THREE.GridHelper(1.7,17,0x72809a,0x39435c);
     grid.position.y=ground;scene.add(grid);
     try{
      for(const [view,direction] of cameras){
       const distance=Math.max(3,2/camera.aspect);
       orbit.target.copy(center);camera.position.copy(center).addScaledVector(vec(direction).normalize(),distance);orbit.update();
       const filename=label+"-"+view+".jpg";
       pictures.push(reportImage(filename,caption));
       views.push({filename,targetM:center.toArray(),positionM:camera.position.toArray(),verticalFovDeg:camera.fov,floorYM:ground});
      }
     }finally{scene.remove(grid);grid.geometry.dispose();grid.material.dispose();}
    };
    capture("baseline",baseline,visualSquatStance.floorY,"Опубликованная стойка");
    const caption=closest.row.calibrationModel==="sampled-stance"?(closest.row.geometryPass?"Проверенная опорная поза КТ":"Совместное движение стопы · диагностика"):
     closest.row.supportModel==="tangency"?"Проба по касательным костным точкам · диагностика":
      closest.row.geometryPass?"Стойка в исходных диапазонах":"Проба в исходных диапазонах · диагностика";
    capture("candidate",closest.pose,closest.row.floorY,caption);
   }finally{
    delete window.__visualSquatCapturing;
    rigDeltaModel=original;apply(0);visibility();fit();
   }
   const trials=fittedLandmarks.map(({row})=>row);
   const surfaceSensitivity={kind:"tangent surface landmarks substituted for the same three anatomical regions",trials:fittedTangency.map(({row})=>row),
    best:bestSensitivity.row.id,geometryCandidate:bestSensitivity.row.geometryPass?bestSensitivity.row.id:null};
   return {pictures,nominalStance:{kind:"CT stance sensitivity with nominal joint ranges",referenceSequence:model.reference,
    calibration:{space:"CT metres, +X anterior, +Y superior, +Z right",ankleDeg:Object.fromEntries(sideNames.map(s=>[s,contexts[s].range])),
     subtalarDeg:nominalRanges,shoulderWidthMm,shoulderWidthLandmark:"AC joint center distance used as a biacromial proxy",widthRangeMm,
     stanceSign,ankleReserveSeedsDeg:[6,0],footHeading:"heel to midpoint of first and fifth metatarsal heads",
     contactThresholdMm:5,referenceSole},
    trials,selected:bestPrimary.row.geometryPass?bestPrimary.row.id:null,surfaceSensitivity,
    coupledStance:{kind:"sampled CT ankle and subtalar combinations in historical stance interval",ranges:stanceRanges,grid:coupling,
     trials:fittedStance.map(({row})=>row),best:bestStance.row.id,geometryCandidate:bestStance.row.geometryPass?bestStance.row.id:null},
    comparison,views,tracks}};
  }
  if(reference?.visualSquat){
   const {visualSquatDuration,visualSquatFps,visualSquatSample,plantedPelvisTranslation,
    plantedFemurRotation,visualSquatFramePrefix,visualSquatStance,visualSquatSteering}=await import("/qa/ct-visual-squat.mjs");
   const {captureVisualSquatMeshTransforms}=await import("/qa/ct-visual-squat-orbit.mjs");
   const {applyVisualSquatUpper,captureVisualSquatUpperAnchors,createVisualSquatUpper}=
    await import("/qa/ct-visual-squat-upper.mjs");
   const {visualAnkleOrientation,visualAnkleRoll}=await import("/qa/ct-visual-squat-ankle.mjs");
   const {fitPlantedCtAnkle,closePlantedKnees}=await import("/qa/ct-planted-ankle.mjs");
   const {applyVisualLumbarFlexion}=await import("/qa/ct-visual-squat-lumbar.mjs");
   const {createVisualAnkleContactCheck,createVisualKneeContactCheck,createCtTibiofibularCheck}=await import("/qa/ct-visual-squat-contacts.mjs");
   const {deriveVisualSquatGirdleAxes,solveVisualSquatGirdle}=await import("/qa/ct-visual-squat-girdle.mjs");
   const track={version:1,rigReference:model.reference,meshKeys:[],frames:[]};
   const frozen=visualSquatStance;
   floorY=frozen.floorY;
   const standingPose=poseVector(frozen.v,frozen.knee,frozen.lean,new THREE.Matrix4());
   const start=new THREE.Vector3(...standingPose.root);
   const accepted={depth:124,back:.115,steeringScale:.5};
   // Replay the published joint-refined baseline for the aligned before views.
   const beforeProfile={depth:120,back:.17,steeringScale:.5,finalLean:39,pitchCorrectionDeg:-7,distributedLumbar:true,
    ankleFit:{r:{subtalarShift:3,roll:1,fibularGlide:false},l:{subtalarShift:9,roll:1,fibularGlide:true}}};
   const beforeGirdle=[5,15];
   const support=sideNames.map(side=>{
    const context=contexts[side],knee=axisModel.sides[side],r=standingPose.r;
    const hipCenter=vec(hipCenterProfile[side]);
    const tibia=r.moves.get("tibia_"+side);
    const ankle=r.joints.get(ankleJoints[side]).clone();
    // The condylar axis stays well defined near extension, where the
    // projected knee-center direction can rotate sharply about the limb.
    const standingAxis=knee.ctAxis.clone().transformDirection(r.moves.get("femur_"+side));
    const [heel,firstMetatarsal,fifthMetatarsal]=context.contact(r);
    const forward=firstMetatarsal.clone().lerp(fifthMetatarsal,.5).sub(heel).normalize();
    const joints=Object.fromEntries(model.order.filter(({child})=>child.endsWith("_"+side))
     .map(({child,joint})=>[child,joint]));
    return {side,context,knee,hipCenter,ankle,standingAxis,forward,joints,
     ankleInTibia:ankle.clone().applyMatrix4(tibia.clone().invert()),
     standingAnkleRelative:tibia.clone().invert().multiply(r.moves.get("talus_"+side)),
     ankleContact:createVisualAnkleContactCheck({geometries:context.gs,
      points:name=>ctPoints(context.gs.get(name),1800),standingWorld:name=>world(context.os.get(name),r),collisionHit}),
     kneeContact:createVisualKneeContactCheck({geometries:context.gs,
      points:name=>ctPoints(context.gs.get(name),2800),standingWorld:name=>world(context.os.get(name),r),collisionHit}),
     tibiofibularCheck:createCtTibiofibularCheck({geometries:context.gs,
      points:name=>ctPoints(context.gs.get(name),2800),standingWorld:name=>world(context.os.get(name),r)}),
     standingTibiaInverse:tibia.clone().invert()};
   });
   const floorTargets=Object.fromEntries(support.map(({side,context})=>{
    context.targets=context.contact(standingPose.r).map(point=>point.setY(floorY));
    return [side,context.targets.map(point=>point.toArray())];
   }));
   const startChecks=inspect(standingPose.r,standingPose.legs);
   const standing={x:start.x,y:start.y,z:start.z,lean:frozen.lean,knee:frozen.knee,
    targets:floorTargets,balance:startChecks.balance,legs:startChecks.legs};
   for(const {context} of support)context.targets=context.contact(standingPose.r);
   const footprint=hull(sideNames.flatMap(side=>contexts[side].targets));

   function recoveryRamp(progress,from){
    const t=clamp((progress-from)/(1-from),0,1);
    return t*t*t*(10+t*(-15+6*t));
   }
   function visualPose(progress,profile,previous){
    const {depth,back,steeringScale,finalLean=32,pitchCorrectionDeg=0,ankleFit={},kneeGlide={},distributedLumbar=false}=profile;
    if(progress===0)return {p:standingPose,root:start.clone(),knee:frozen.knee,lean:frozen.lean,pelvisPitchDeg:0};
    const late=recoveryRamp(progress,.72),ankleProgress=recoveryRamp(progress,.03);
    const pelvisPitchDeg=12*progress+pitchCorrectionDeg*late;
    const rotation=new THREE.Matrix4().makeRotationZ(-pelvisPitchDeg*rad);
    const pelvisAtZero=translatedRoot(0,0,0,0,rotation).moves.get("pelvis");
    const knee=Object.fromEntries(sideNames.map(side=>[side,frozen.knee[side]+depth*progress]));
    const chains=support.map(s=>{
     const pivotAtZero=s.hipCenter.clone().applyMatrix4(pelvisAtZero);
     const kneeMatrix=axisAround(s.knee.geom.center,s.knee.ctAxis,knee[s.side]*rad);
     const glide=(kneeGlide[s.side]??0)*recoveryRamp(progress,.2);
     if(glide)kneeMatrix.multiply(new THREE.Matrix4().makeTranslation(0,glide,0));
     const sourceChord=s.ankleInTibia.clone().applyMatrix4(kneeMatrix).sub(s.hipCenter);
     return {...s,kneeMatrix,sourceChord,length:sourceChord.length(),center:s.ankle.clone().sub(pivotAtZero)};
    });
    const root=plantedPelvisTranslation(THREE,chains,start.clone().add(new THREE.Vector3(-back*progress,0,0)),previous);
    if(!root)return null;
    const lean=frozen.lean+(finalLean-frozen.lean)*progress-pitchCorrectionDeg*late;
    const base=translatedRoot(root.x,root.y,distributedLumbar?frozen.lean:lean,root.z,rotation);
    const r=distributedLumbar?applyVisualLumbarFlexion(THREE,base,model.order,(lean-frozen.lean)*rad):base;
    const pelvis=r.moves.get("pelvis");
    const parentRotation=new THREE.Matrix4().extractRotation(pelvis);
    const legs={},steering=visualSquatSteering(progress)*steeringScale;
    r.lowerExtras=new Map();
    for(const s of chains){
     const side=s.side,hipPoint=s.hipCenter.clone().applyMatrix4(pelvis);
     const targetChord=s.ankle.clone().sub(hipPoint);
     const worldRotation=plantedFemurRotation(THREE,s.sourceChord,s.knee.ctAxis,targetChord,s.standingAxis);
     if(!worldRotation)return null;
     if(steering>0){
      const sourceKnee=s.knee.geom.center.clone().sub(s.hipCenter);
      const steered=plantedFemurRotation(THREE,s.sourceChord,sourceKnee,targetChord,s.forward);
      if(!steered)return null;
      // Both rotations map the same chord, so steering preserves the ankle.
      const q=new THREE.Quaternion().setFromRotationMatrix(worldRotation);
      q.slerp(new THREE.Quaternion().setFromRotationMatrix(steered),steering);
      worldRotation.makeRotationFromQuaternion(q);
     }
     const {subtalarShift=0,roll=0,fibularGlide=false,talusGlide,fibulaResidual,talarGuide}=ankleFit[side]??{};
     const standingRig=standingPose.r;
     const subAngle=standingPose.legs[side][5]+subtalarShift*ankleProgress;
     const talus=subtalarShift?s.context.talusForPlantedCalcaneus(standingRig.moves.get("calcn_"+side),subAngle):
      standingRig.moves.get("talus_"+side).clone();
     if(talusGlide)talus.premultiply(new THREE.Matrix4().makeTranslation(...talusGlide.map(v=>v*ankleProgress)));
     const parentInverse=parentRotation.clone().transpose();
     const toHipQuaternion=()=>new THREE.Quaternion().setFromRotationMatrix(parentInverse.clone().multiply(worldRotation)).normalize();
     let hipQ=toHipQuaternion(),femur=hipMotion(THREE,pelvis,s.hipCenter,hipQ);
     let tibia=femur.clone().multiply(s.kneeMatrix);
     if(roll){
      const correction=visualAnkleRoll(THREE,{hip:hipPoint,ankle:s.ankle,
       knee:s.knee.geom.center.clone().applyMatrix4(femur),tibia,talus,axis:s.context.ax,
       maxKneeShiftM:.015*roll*ankleProgress,maxRollRad:5*rad*roll*ankleProgress});
      worldRotation.premultiply(new THREE.Matrix4().extractRotation(correction.rotation));
      hipQ=toHipQuaternion();femur=hipMotion(THREE,pelvis,s.hipCenter,hipQ);
      tibia=femur.clone().multiply(s.kneeMatrix);
     }
     const euler=new THREE.Euler().setFromQuaternion(hipQ,"ZXY");
     r.moves.set("femur_"+side,femur);
     r.moves.set("tibia_"+side,tibia);
     r.moves.set("patella_"+side,tetherPatella(side,r,axisModel,knee[side]*rad));
     for(const body of ["talus_","calcn_","toes_"].map(prefix=>prefix+side)){
      r.moves.set(body,body.startsWith("talus_")?talus:standingRig.moves.get(body).clone());
      const joint=s.joints[body];
      if(joint)r.joints.set(joint,standingRig.joints.get(joint).clone());
     }
     const oldExtras=standingRig.lowerExtras.get(side);
     const tibiaDelta=tibia.clone().multiply(s.standingTibiaInverse);
     const ankleRelative=tibia.clone().invert().multiply(talus);
     let ankleTwist=twist(ankleRelative,s.context.ax)/rad;
     const fibDelta=fibularGlide?s.context.visualFibularOffset(tibia,ankleTwist):
      tibiaDelta.clone().multiply(oldExtras.fibDelta).multiply(tibiaDelta.clone().invert());
     if(talarGuide){
      const standingTwist=twist(s.standingAnkleRelative,s.context.ax)/rad;
      const upper=s.context.range[1];
      const travel=ankleTwist-standingTwist;
      const window=talarGuide.window;
      const taper=window?recoveryRamp(1-Math.abs(travel-window.centerDeg)/window.halfWidthDeg,0):1;
      const weight=talarGuide.blend*taper*recoveryRamp(travel/.25,0)*recoveryRamp((upper-ankleTwist)/.5,0);
      if(weight>0){
       const atAngle=ctTalocruralMotion(THREE,side,ankleTwist);
       const atStanding=ctTalocruralMotion(THREE,side,standingTwist);
       const center=s.context.ac.clone().applyMatrix4(ankleRelative);
       const standingCenter=s.context.ac.clone().applyMatrix4(s.standingAnkleRelative);
       // Transfer the calibrated glide relative to the planted standing talus.
       const drift=atAngle.talarPivot.clone().sub(atStanding.talarPivot).add(standingCenter).sub(center);
       center.addScaledVector(drift.clampLength(0,.001),weight).applyMatrix4(tibia);
       const rotation=new THREE.Quaternion().setFromRotationMatrix(talus);
       if(talarGuide.alignAxis)rotation.slerp(new THREE.Quaternion().setFromRotationMatrix(tibia.clone().multiply(atAngle.delta)),weight);
       talus.makeRotationFromQuaternion(rotation).setPosition(center.sub(s.context.ac.clone().applyQuaternion(rotation)));
       ankleTwist=twist(tibia.clone().invert().multiply(talus),s.context.ax)/rad;
      }
     }
     if(fibulaResidual){
      const {head,tip,anterior,lateral}=s.context.fibularAnchors;
      const already=tibia.clone().invert().multiply(fibDelta).multiply(tibia);
      const distalShift=anterior.clone().multiplyScalar(fibulaResidual[0]*ankleProgress)
       .addScaledVector(lateral,fibulaResidual[1]*ankleProgress);
      const adjust=ctFibulaResidual(THREE,{head,tip:tip.clone().applyMatrix4(already),distalShift});
      fibDelta.premultiply(tibia.clone().multiply(adjust).multiply(tibia.clone().invert()));
     }
     r.lowerExtras.set(side,{fibDelta,midDelta:oldExtras.midDelta.clone()});
     if(s.joints["femur_"+side])r.joints.set(s.joints["femur_"+side],hipPoint);
     if(s.joints["tibia_"+side])r.joints.set(s.joints["tibia_"+side],s.knee.geom.center.clone().applyMatrix4(femur));
     if(s.joints["patella_"+side])r.joints.set(s.joints["patella_"+side],
      s.knee.geom.patCenter.clone().applyMatrix4(r.moves.get("patella_"+side)));
     legs[side]=[euler.z/rad,euler.x/rad,euler.y/rad,knee[side],ankleTwist,subAngle];
    }
    return {p:{r,legs},root,knee,lean,pelvisPitchDeg};
   }

   function ankleEvidence(leg,r){
    const {side,context,standingAnkleRelative,ankleContact}=leg;
    const transforms=name=>world(context.os.get(name),r);
    return {...visualAnkleOrientation(THREE,r.moves.get("tibia_"+side),r.moves.get("talus_"+side),
      context.ax,standingAnkleRelative),...ankleContact(transforms),
     tibiofibular:leg.tibiofibularCheck(transforms)};

   }

   function ankleMortiseSections(context,r,hits){
    return hits.filter(pair=>/^TALUS–(?:TIBIA|FIBULA)$/.test(pair)).map(pair=>{
     const [a,b]=pair.split("–"),wa=world(context.os.get(a),r),wb=world(context.os.get(b),r);
     return {pair,...depthLines(context.gs.get(a),context.gs.get(b),wa.clone().invert().multiply(wb),wa)};
    });
   }

   function kneeEvidence(leg,r){
    return leg.kneeContact(name=>world(leg.context.os.get(name),r));
   }

   function inspectVisualPose(state){
    const {p,root,lean,pelvisPitchDeg,knee}=state,checks=inspect(p.r,p.legs);
    const footErrorMm=Math.max(...sideNames.map(side=>checks.legs[side].maxLandmarkErrorMm));
    const patellaHits=sideNames.filter(side=>{
     const {os,gs}=contexts[side];
     return collisionHit(gs.get("FEMUR"),gs.get("PATELLA"),world(os.get("FEMUR"),p.r),world(os.get("PATELLA"),p.r));
    }).map(side=>side+":FEMUR–PATELLA");
    const intersectionPairs=[...checks.crossHits,...sideNames.flatMap(side=>checks.legs[side].hits.map(pair=>side+":"+pair)),...patellaHits];
    const hipsOutsideEnvelope=sideNames.filter(side=>!checks.legs[side].hipAllowed);
    const fixedMarginMm=Math.min(...fixedProxyMargins(footprint,checks.balance.proxies).map(proxy=>proxy.marginMm));
    const ankleAnchorErrorMm=Math.max(...support.map(({side,ankle,ankleInTibia})=>
     ankleInTibia.clone().applyMatrix4(p.r.moves.get("tibia_"+side)).distanceTo(ankle)*1000));
    const anklesOutsideEnvelope=sideNames.filter(side=>{
     const [lo,hi]=contexts[side].range;
     return p.legs[side][4]<lo-1e-6||p.legs[side][4]>hi+1e-6;
    });
    const legSilhouette=Object.fromEntries(support.map(({side,hipCenter,knee,ankle})=>{
     const h=hipCenter.clone().applyMatrix4(p.r.moves.get("pelvis"));
     const k=knee.geom.center.clone().applyMatrix4(p.r.moves.get("femur_"+side));
     return [side,{thighRiseDeg:Math.atan2(k.y-h.y,k.x-h.x)/rad,
      shinForwardDeg:Math.atan2(k.x-ankle.x,k.y-ankle.y)/rad,
      kneeOutMm:(k.z-ankle.z)*(side==="r"?1000:-1000)}];
    }));
    const ankleFit=Object.fromEntries(support.map(leg=>[leg.side,ankleEvidence(leg,p.r)]));
    const kneeFit=Object.fromEntries(support.map(leg=>[leg.side,kneeEvidence(leg,p.r)]));
    return {depthMm:(start.y-root.y)*1000,kneeDeg:knee,pelvisBackMm:(start.x-root.x)*1000,legSilhouette,ankleFit,kneeFit,
     trunkLeanDeg:lean+pelvisPitchDeg,footErrorMm,ankleAnchorErrorMm,intersectionPairs,
     hipsOutsideEnvelope,anklesOutsideEnvelope,fixedMarginMm,movingMarginMm:checks.balance.worstMarginMm,
     checks};
   }

   const leftOnsetS=8/visualSquatFps;
   const lowerJoints=new Set(support.flatMap(({joints})=>Object.values(joints)));
   function applyOnsetClosure(state,sample,profile,kneeGlide){
    const distance=Math.abs(Math.min(sample.t,visualSquatDuration-sample.t)-leftOnsetS);
    if(distance>=profile.widthS)return {state,closure:null};
    const weight=profile.strength*recoveryRamp(1-distance/profile.widthS,0);
    const {p}=state,originalRig=p.r;
    const left=contexts.l,tibia=originalRig.moves.get("tibia_l"),talus=originalRig.moves.get("talus_l");
    const heel=originalRig.moves.get("calcn_l");
    const ankleBase=tibia.clone().invert().multiply(talus),subtalarBase=talus.clone().invert().multiply(heel);
    const ankleDeg=clamp(p.legs.l[4]+profile.ankleDeltaDeg,...left.range);
    const subtalarDeg=clamp(p.legs.l[5]+profile.subtalarDeltaDeg,...left.subRange);
    const blendRigid=(before,after)=>{
     const rotation=new THREE.Quaternion().setFromRotationMatrix(before)
      .slerp(new THREE.Quaternion().setFromRotationMatrix(after),weight);
     const position=new THREE.Vector3().setFromMatrixPosition(before).lerp(new THREE.Vector3().setFromMatrixPosition(after),weight);
     return new THREE.Matrix4().makeRotationFromQuaternion(rotation).setPosition(position);
    };
    const hindfoot=blendRigid(subtalarBase,left.calibratedSubtalarAt(subtalarDeg));
    const ankle=blendRigid(ankleBase,ctTalocruralMotion(THREE,"l",ankleDeg).delta);
    const fittedTalus=heel.clone().multiply(hindfoot.invert());
    const leftShin=fittedTalus.clone().multiply(ankle.invert());
    const oldPelvis=originalRig.moves.get("pelvis");
    const previousHips=support.map(({hipCenter})=>hipCenter.clone().applyMatrix4(oldPelvis));
    const legs=support.map(({side,hipCenter,knee,context})=>({
     tibia:side==="l"?leftShin:originalRig.moves.get("tibia_"+side),hip:hipCenter,kneeDeg:state.knee[side],limits:context.limits[3],
     kneeAt(angle){
      const local=axisAround(knee.geom.center,knee.ctAxis,angle*rad);
      const glide=(kneeGlide[side]??0)*recoveryRamp(sample.progress,.2);
      return glide?local.multiply(new THREE.Matrix4().makeTranslation(0,glide,0)):local;
     },
    }));
    const fit=closePlantedKnees(THREE,{previousHips,legs});
    if(!fit)return {state,closure:{weight,rejected:"hip span could not close"}};
    const r={...originalRig,moves:new Map(originalRig.moves),joints:new Map(originalRig.joints),
     upper:originalRig.upper.clone().premultiply(fit.pelvis),lowerExtras:new Map(originalRig.lowerExtras)};
    for(const [body,motion] of r.moves)if(!/^(femur|tibia|patella|talus|calcn|toes)_[rl]$/.test(body))
     r.moves.set(body,motion.clone().premultiply(fit.pelvis));
    for(const [joint,position] of r.joints)if(!lowerJoints.has(joint))r.joints.set(joint,position.clone().applyMatrix4(fit.pelvis));
    r.moves.set("talus_l",fittedTalus);
    const fittedKnees={},parameters={},kneeAnchors={},patellarTendonErrors={};
    const parentInverse=new THREE.Matrix4().extractRotation(r.moves.get("pelvis")).transpose();
    for(const [i,{side,joints,knee,context}] of support.entries()){
     const femur=fit.femurs[i],shin=legs[i].tibia,angle=fit.angles[i];
     fittedKnees[side]=angle;
     r.moves.set("femur_"+side,femur);
     r.moves.set("tibia_"+side,shin);
     const patella=tetherPatella(side,r,axisModel,angle*rad);
     r.moves.set("patella_"+side,patella);
     if(joints["femur_"+side])r.joints.set(joints["femur_"+side],fit.hips[i]);
     if(joints["tibia_"+side])r.joints.set(joints["tibia_"+side],knee.geom.center.clone().applyMatrix4(femur));
     if(joints["patella_"+side])r.joints.set(joints["patella_"+side],knee.geom.patCenter.clone().applyMatrix4(patella));
     if(side==="l"&&joints.talus_l)r.joints.set(joints.talus_l,context.ac.clone().applyMatrix4(fittedTalus));
     const hip=new THREE.Euler().setFromRotationMatrix(parentInverse.clone().multiply(new THREE.Matrix4().extractRotation(femur)),"ZXY");
     const measured=twist(shin.clone().invert().multiply(r.moves.get("talus_"+side)),context.ax)/rad,sub=p.legs[side][5];
     const measuredSubtalar=side==="l"?twist(fittedTalus.clone().invert().multiply(heel),left.k.axis)/rad:sub;
     parameters[side]=[hip.z/rad,hip.x/rad,hip.y/rad,angle,measured,measuredSubtalar];
     const axisPoints=knee.geom.fits.map(item=>item.center);
     kneeAnchors[side]=Math.max(...axisPoints.map(point=>point.clone().applyMatrix4(femur).distanceTo(point.clone().applyMatrix4(shin))))*1000;
     const {inf,tub}=tetherProfile[side],a=vec(inf),b=vec(tub);
     patellarTendonErrors[side]=Math.abs(a.clone().applyMatrix4(patella).distanceTo(b.clone().applyMatrix4(shin))-a.distanceTo(b))*1000;
    }
    const oldFib=originalRig.lowerExtras.get("l");
    const targetFib=left.visualFibularOffset(leftShin,parameters.l[4]);
    r.lowerExtras.set("l",{...oldFib,fibDelta:blendRigid(oldFib.fibDelta,targetFib)});
    const root=state.root.clone().add(fit.midpointDelta);
    const kneeChanges=Object.fromEntries(sideNames.map(side=>[side,fittedKnees[side]-state.knee[side]]));
    return {state:{...state,p:{r,legs:parameters},root,knee:fittedKnees},closure:{weight,
     hipAnchorErrorMm:fit.maxHipAnchorErrorM*1000,kneeAnchorErrorMm:kneeAnchors,patellarTendonErrorMm:patellarTendonErrors,
     pelvisTurnDeg:fit.pelvisTurnDeg,pelvisDeltaMm:fit.midpointDelta.clone().multiplyScalar(1000).toArray(),
     kneeChanges,requestedAnkleDeg:ankleDeg,requestedSubtalarDeg:subtalarDeg}};
   }

   // Keep the planted stance and accepted depth. Compare modest posterior
   // alternatives to reduce how far the tibia needs to travel over the foot.
   const sampleProgress=[.18,.35,.55,.72,.8,.86,.92,.96,.98,.99,1];
   const samplePose=(p,profile)=>visualPose(p,profile,start);
   function compareHipPitch(baseProfile){
    return [0,-2,-3,-4,-5,-6,-7,-8,-9,-10].map(pitchCorrectionDeg=>{
    const profile={...baseProfile,pitchCorrectionDeg};
    const rows=sampleProgress.map(p=>{
     const angles=samplePose(p,profile).p.legs.l;
     return hipQueries.l.classify(new THREE.Quaternion().setFromEuler(
      new THREE.Euler(angles[1]*rad,angles[2]*rad,angles[0]*rad,"ZXY")));
    });
    return {pitchCorrectionDeg,failedSamples:rows.filter(row=>!row.allowed).length,
     maxHeadRadiusMm:Math.max(0,...rows.map(row=>row.maxRadiusMm??0))};
    }).sort((a,b)=>a.failedSamples-b.failedSamples||
     (a.failedSamples?a.maxHeadRadiusMm-b.maxHeadRadiusMm:0)||
     Math.abs(a.pitchCorrectionDeg)-Math.abs(b.pitchCorrectionDeg));
   }
   const movementTrials=[accepted,{...accepted,depth:122,back:.143,finalLean:36},
    {...accepted,depth:120,back:.170,finalLean:39}].map(profile=>{
    const rows=sampleProgress.map(p=>inspectVisualPose(samplePose(p,profile)));
    const peakExcess=Math.max(...rows.flatMap(row=>support.map(({side,context})=>
     row.ankleFit[side].ct.twistDeg-context.range[1])));
    const contactHits=rows.reduce((sum,row)=>sum+row.intersectionPairs.length,0);
    const minSupportMm=Math.min(...rows.map(row=>row.fixedMarginMm));
    return {profile,peakExcess,contactHits,minSupportMm,depthMm:rows.at(-1).depthMm,
     score:peakExcess+.25*Math.max(0,-minSupportMm)};
   }).sort((a,b)=>a.contactHits-b.contactHits||a.score-b.score);
   // The hip search retains the same registered surfaces and head radius.
   const chosenMovement=movementTrials.find(row=>Math.abs(row.depthMm-498)<8).profile;
   const hipTrials=compareHipPitch(chosenMovement);
   const hipProfile={...chosenMovement,pitchCorrectionDeg:hipTrials[0].pitchCorrectionDeg};
   const chosen={...hipProfile,ankleFit:{},kneeGlide:{},distributedLumbar:true};
   const kneeTrials={};
   for(const leg of support){
    const {side}=leg;
    const variants=[0,.002,.004,.006,.008].map(glide=>{
     const profile={...chosen,kneeGlide:{...chosen.kneeGlide,[side]:glide}};
     const poses=sampleProgress.map(p=>samplePose(p,profile));
     const rows=poses.map(({p})=>kneeEvidence(leg,p.r));
     const depthMm=(start.y-poses.at(-1).root.y)*1000;
     return {glide,depthMm,hits:rows.reduce((sum,row)=>sum+row.intersections,0),
      gap:rows.reduce((sum,row)=>sum+row.excessGapMm,0)/rows.length};
    }).sort((a,b)=>a.hits-b.hits||a.gap-b.gap||a.glide-b.glide);
    const selected=variants.find(row=>Math.abs(row.depthMm-498)<8);
    chosen.kneeGlide[side]=selected?.glide??0;
    kneeTrials[side]=variants;
   }
   const ankleTrials={};
   const talusTrials={};
   for(const leg of support){
    const {side,context}=leg,standingSub=standingPose.legs[side][5];
    const variants=[];
    for(const subtalarShift of [0,-3,3,6,9]){
     if(standingSub+subtalarShift<context.subRange[0]||standingSub+subtalarShift>context.subRange[1])continue;
     for(const roll of [0,1])for(const fibularGlide of [false,true]){
      const option={subtalarShift,roll,fibularGlide};
      const profile={...chosen,ankleFit:{...chosen.ankleFit,[side]:option}};
      const rows=sampleProgress.map(p=>ankleEvidence(leg,samplePose(p,profile).p.r));
      const hits=rows.reduce((sum,row)=>sum+row.hits.length,0);
      const gap=rows.reduce((sum,row)=>sum+row.gapErrorMm,0)/rows.length;
      const swing=rows.reduce((sum,row)=>sum+row.ct.swingDeg,0)/rows.length;
      variants.push({...option,hits,gap,swing,score:gap+.35*swing});
     }
    }
    variants.sort((a,b)=>a.hits-b.hits||a.score-b.score);
    [chosen.ankleFit[side]]=variants;
    ankleTrials[side]=variants;
    const baseline=sampleProgress.map(p=>ankleEvidence(leg,samplePose(p,chosen).p.r));
    const trials=[[0,0,0],[.001,0,0],[-.001,0,0],[.002,0,0],[-.002,0,0],
     [0,-.001,0],[0,-.002,0],[.001,-.001,0],[-.001,-.001,0]].map(talusGlide=>{
     const option={...chosen.ankleFit[side],talusGlide};
     const profile={...chosen,ankleFit:{...chosen.ankleFit,[side]:option}};
     const rows=sampleProgress.map(p=>ankleEvidence(leg,samplePose(p,profile).p.r));
     const hits=rows.reduce((sum,row)=>sum+row.hits.length,0);
     const newHits=rows.reduce((sum,row,i)=>sum+row.hits.filter(hit=>!baseline[i].hits.includes(hit)).length,0);
     const gap=rows.reduce((sum,row)=>sum+row.gapErrorMm,0)/rows.length;
     return {talusGlide,hits,newHits,gap};
    }).sort((a,b)=>a.newHits-b.newHits||a.hits-b.hits||a.gap-b.gap);
    const best=trials[0];
    if(best.talusGlide.some(v=>v))chosen.ankleFit[side].talusGlide=best.talusGlide;
    talusTrials[side]=trials;
   }
   const combinedHipTrials=compareHipPitch(chosen);
   chosen.pitchCorrectionDeg=combinedHipTrials[0].pitchCorrectionDeg;
   // Verify the fixed-support fit at every unique sample, including onset
   // and the peak before the bottom. Only accept motions that add no hit
   // to a previously clear pair and respect the original tibiofibular bounds.
   const sampledMotion=[...new Set(Array.from({length:visualSquatDuration*visualSquatFps/2+1},
    (_,i)=>visualSquatSample(i/visualSquatFps).progress.toFixed(10)))].map(Number);
   const closedAnkleTrials={};
   for(const leg of support){
    const {side}=leg;
    const before=sampledMotion.map(p=>ankleEvidence(leg,samplePose(p,beforeProfile).p.r));
    const options=[];
    const original=beforeProfile.ankleFit[side];
    const staged=chosen.ankleFit[side];
    for(const ankleFit of [original,staged]){
     for(const fibulaResidual of [[0,0],[.0006,0],[-.0006,0],[0,.0006],[0,-.0006],
      [.0004,.0004],[-.0004,.0004],[.0004,-.0004],[-.0004,-.0004]]){
      const candidate={...ankleFit,fibulaResidual};
      const profile={...chosen,ankleFit:{...chosen.ankleFit,[side]:candidate}};
      const rows=sampledMotion.map(p=>ankleEvidence(leg,samplePose(p,profile).p.r));
      const newHits=rows.reduce((v,row,i)=>v+row.hits.filter(pair=>!before[i].hits.includes(pair)).length,0);
      const totalHits=rows.reduce((v,row)=>v+row.hits.length,0);
      const fibulaHits=rows.filter(row=>row.hits.includes("TALUS–FIBULA")).length;
      const exceedsFit=rows.some(({tibiofibular:t})=>Math.abs(t.proximal.medianChangeMm)>.25||
       t.proximal.p95IncreaseMm>1||t.distal.p95IncreaseMm>1);
      options.push({candidate,newHits,totalHits,fibulaHits,exceedsFit});
     }
    }
    options.sort((a,b)=>a.newHits-b.newHits||a.totalHits-b.totalHits||a.fibulaHits-b.fibulaHits);
    const selected=options.find(row=>!row.exceedsFit&&row.newHits===0);
    chosen.ankleFit[side]=selected?.candidate??original;
    closedAnkleTrials[side]=options;
   }
   const finalHipTrials=compareHipPitch(chosen);
   chosen.pitchCorrectionDeg=finalHipTrials[0].pitchCorrectionDeg;
   const visibleMotion=new Set(sampledMotion);
   const fineEarlyMotion=[...new Set(Array.from({length:visualSquatDuration*visualSquatFps+1},
    (_,i)=>visualSquatSample(i/(2*visualSquatFps)).progress.toFixed(10)))].map(Number);
   const talarGuideTrials={};
   for(const leg of support){
    const {side,context,standingAnkleRelative}=leg;
    const startAngle=twist(standingAnkleRelative,context.ax)/rad;
    const baseline=fineEarlyMotion.map(p=>({p,row:ankleEvidence(leg,samplePose(p,chosen).p.r)}))
     .filter(({row})=>row.ct.twistDeg>startAngle&&row.ct.twistDeg<context.range[1]);
    const variants=[false,true].flatMap(alignAxis=>[.33,.67,1].map(blend=>({alignAxis,blend})));
    const evaluateGuide=talarGuide=>{
     const option={...chosen.ankleFit[side],talarGuide};
     const profile={...chosen,ankleFit:{...chosen.ankleFit,[side]:option}};
     let newHits=0,removed=0,visibleRemoved=0,exceedsFit=false;
     const helpfulAt=[];
     for(const {p,row:before} of baseline){
      const travel=before.ct.twistDeg-startAngle;
      if(talarGuide.window&&Math.abs(travel-talarGuide.window.centerDeg)>=talarGuide.window.halfWidthDeg)continue;
      const after=ankleEvidence(leg,samplePose(p,profile).p.r);
      const gained=after.hits.filter(pair=>!before.hits.includes(pair)).length;
      const cleared=before.hits.filter(pair=>!after.hits.includes(pair)).length;
      newHits+=gained;
      removed+=cleared;
      if(visibleMotion.has(p))visibleRemoved+=cleared;
      if(cleared&&!gained)helpfulAt.push(travel);
      // Protect the same downstream contact patches while keeping the foot fixed.
      exceedsFit||=["CALCANEUS","NAVICULAR"].some(bone=>
       after.gaps[bone].medianMm-before.gaps[bone].medianMm>.25||
       after.gaps[bone].p90Mm-before.gaps[bone].p90Mm>.5);
     }
     return {talarGuide,newHits,removed,visibleRemoved,exceedsFit,helpfulAt};
    };
    const trials=variants.map(evaluateGuide);
    const usefulProjections=trials.filter(row=>row.helpfulAt.length&&row.talarGuide.blend>=.67);
    for(const {talarGuide,helpfulAt} of usefulProjections){
     for(const centerDeg of helpfulAt)for(const halfWidthDeg of [.5,.85]){
      trials.push(evaluateGuide({...talarGuide,window:{centerDeg,halfWidthDeg}}));
     }
    }
    trials.sort((a,b)=>b.visibleRemoved-a.visibleRemoved||b.removed-a.removed||a.talarGuide.blend-b.talarGuide.blend);
    const selected=trials.find(row=>row.visibleRemoved>0&&row.newHits===0&&!row.exceedsFit);
    if(selected)chosen.ankleFit[side].talarGuide=selected.talarGuide;
    talarGuideTrials[side]=trials;
   }
   const baseOnset=samplePose(visualSquatSample(leftOnsetS).progress,chosen).p;
   const onsetTarget=fitPlantedCtAnkle(THREE,{side:"l",tibia:baseOnset.r.moves.get("tibia_l"),calcaneus:baseOnset.r.moves.get("calcn_l"),
    subtalarRange:contexts.l.subRange,subtalarAt:contexts.l.calibratedSubtalarAt});
   const onsetAngles={ankleDeltaDeg:onsetTarget.ankleDeg-baseOnset.legs.l[4],subtalarDeltaDeg:onsetTarget.subtalarDeg-baseOnset.legs.l[5]};
   const onsetBaseline=new Map();
   function qualifyOnset(profile,hz,fullCycle){
    const results=[];
    const cycleSamples=Math.round(visualSquatDuration*hz*(fullCycle?1:.5))+1;
    const labeledHits=row=>[...row.intersectionPairs,...sideNames.flatMap(side=>row.ankleFit[side].hits.map(pair=>side+":"+pair))];
    for(let i=0;i<cycleSamples;i++){
     const sample=visualSquatSample(i/hz),folded=Math.min(sample.t,visualSquatDuration-sample.t);
     if(Math.abs(folded-leftOnsetS)>=profile.widthS)continue;
     const key=sample.progress.toFixed(10);
     if(!onsetBaseline.has(key)){
      const state=samplePose(sample.progress,chosen);
      onsetBaseline.set(key,{state,report:inspectVisualPose(state)});
     }
     const base=onsetBaseline.get(key),applied=applyOnsetClosure(base.state,sample,profile,chosen.kneeGlide);
     const {closure}=applied;
     const faults=[];
     if(!closure||closure.rejected){results.push({t:sample.t,closure,faults:[closure?.rejected??"missing closure"]});continue;}
     const before=base.report,after=inspectVisualPose(applied.state);
     const oldHits=labeledHits(before),newHits=labeledHits(after).filter(hit=>!oldHits.includes(hit));
     if(newHits.length)faults.push("new crossing");
     if(after.footErrorMm>1e-8||after.hipsOutsideEnvelope.length||after.anklesOutsideEnvelope.length)faults.push("foot or joint envelope");
     if(closure.hipAnchorErrorMm>1e-6||Math.max(...Object.values(closure.kneeAnchorErrorMm),...Object.values(closure.patellarTendonErrorMm))>1e-6)
      faults.push("hip, knee or patellar attachment");
     if(closure.pelvisTurnDeg>.25||Math.hypot(...closure.pelvisDeltaMm)>1.5||Math.abs(closure.pelvisDeltaMm[1])>.10||
      Math.max(...Object.values(closure.kneeChanges).map(Math.abs))>.5)faults.push("outside local movement budget");
     const moreGap=sideNames.some(side=>{
      const row=after.ankleFit[side],gaps=before.ankleFit[side].gaps;
      return ["CALCANEUS","NAVICULAR"].some(bone=>row.gaps[bone].medianMm-gaps[bone].medianMm>.25||
       row.gaps[bone].p90Mm-gaps[bone].p90Mm>.5)||
       Math.abs(row.tibiofibular.proximal.medianChangeMm)>.25||row.tibiofibular.proximal.p95IncreaseMm>1||row.tibiofibular.distal.p95IncreaseMm>1;
     });
     if(moreGap)faults.push("contact gap increase");
     results.push({t:sample.t,closure,newHits,faults,before:before.ankleFit.l.hits,after:after.ankleFit.l.hits});
    }
    const target=results.find(row=>Math.abs(row.t-leftOnsetS)<1e-9);
    const clearsOnset=Boolean(target?.before?.includes("TALUS–TIBIA")&&!target?.after?.includes("TALUS–TIBIA")&&!target?.faults.length);
    return {hz,cycleSamples,activeSamples:results.length,clearsOnset,passed:clearsOnset&&results.every(row=>!row.faults.length),results};
   }
   const onsetTrials=[.055,.045,.035,.025,.016].flatMap(widthS=>[1,.8,.6].map(strength=>{
    const profile={...onsetAngles,widthS,strength};
    return {profile,training:qualifyOnset(profile,48,false)};
   }));
   const trained=onsetTrials.find(row=>row.training.passed);
   const onsetHoldout=trained?qualifyOnset(trained.profile,96,true):null;
   const onsetProfile=onsetHoldout?.passed?trained.profile:null;
   console.log("VISUAL SQUAT refinement "+JSON.stringify({hipTrials,finalHipTrials,closedAnkleTrials,talarGuideTrials,
    onsetTrials:onsetTrials.map(({profile,training})=>({profile,clears:training.clearsOnset,passed:training.passed})),onsetHoldout,chosen}));

   const timeline=[],memo=new Map();
   const comparison=[];
   let previous=start;
   for(let i=0;i<=visualSquatDuration*visualSquatFps;i++){
    const sample=visualSquatSample(i/visualSquatFps);
    const key=sample.progress.toFixed(10);
    if(!memo.has(key)){
     const baseline=visualPose(sample.progress,chosen,previous);
     if(!baseline)throw Error("No visual squat pose at "+sample.t.toFixed(3)+" s");
     const {state,closure}=onsetProfile?applyOnsetClosure(baseline,sample,onsetProfile,chosen.kneeGlide):{state:baseline,closure:null};
     const report=inspectVisualPose(state);
     if(closure)report.onsetClosure=closure;
     const before=samplePose(sample.progress,beforeProfile).p.r;
     report.ankleFitBefore=Object.fromEntries(support.map(leg=>[leg.side,ankleEvidence(leg,before)]));
     report.kneeFitBefore=Object.fromEntries(support.map(leg=>[leg.side,kneeEvidence(leg,before)]));
     memo.set(key,{state,report,baseline});
    }
    const {state,report,baseline}=memo.get(key);
    previous=baseline.root;
    timeline.push({state,baseline,report:{...sample,...report}});
   }

   const ankleCrossingCases={};
   const plantedAnkleCompatibility={};
   for(const leg of support){
    const {side,context}=leg;
    const onset=timeline.findIndex(({report})=>report.ankleFitBefore[side].hits.length);
    const maximum=timeline.reduce((best,item,i)=>item.report.ankleFitBefore[side].ct.twistDeg>
     timeline[best].report.ankleFitBefore[side].ct.twistDeg?i:best,0);
    const phases=[...new Set([0,onset,maximum,Math.round(timeline.length/2)-1])].filter(i=>i>=0);
    ankleCrossingCases[side]=phases.map(index=>{
     const {report,state}=timeline[index];
     function inspectCase(r){
      const tibia=r.moves.get("tibia_"+side),talus=r.moves.get("talus_"+side);
      const actual=tibia.clone().invert().multiply(talus);
      const motion=ctTalocruralMotion(THREE,side,context.range[1]);
      const expected=motion.delta;
      const offset=context.ac.clone().applyMatrix4(actual).sub(motion.talarPivot);
      const turn=new THREE.Quaternion().setFromRotationMatrix(actual).angleTo(
       new THREE.Quaternion().setFromRotationMatrix(expected))/rad;
      const contact=ankleEvidence(leg,r);
      const hotspot=ankleMortiseSections(context,r,contact.hits).map(({pair,segments,hits})=>{
       const center=segments.length?
        segments.reduce((v,p)=>v.add(p),new THREE.Vector3()).multiplyScalar(1/segments.length)
         .applyMatrix4(tibia.clone().invert()).sub(context.ac).multiplyScalar(1000):null;
       const {anterior,lateral}=context.fibularAnchors;
       return {pair,triangleHits:hits,sectionCount:segments.length,
        centroidFromPivotMm:center?{anterior:center.dot(anterior),lateral:center.dot(lateral),vertical:center.y}:null};
      });
      return {ct:contact.ct,hits:contact.hits,tibiofibular:contact.tibiofibular,
       relativeToQualifiedUpperBound:{angleDeg:context.range[1],orientationErrorDeg:turn,pivotErrorMm:offset.length()*1000},
       hotspot};
     }
     return {index,t:report.t,before:inspectCase(samplePose(report.progress,beforeProfile).p.r),after:inspectCase(state.p.r)};
    });
    const assess=(r,index,subtalarRange,subtalarAt)=>{
     const tibia=r.moves.get("tibia_"+side),calcaneus=r.moves.get("calcn_"+side);
     const result=fitPlantedCtAnkle(THREE,{side,tibia,calcaneus,subtalarRange,subtalarAt});
     const {ankleDeg,subtalarDeg,rotationErrorDeg,rotationLowerBoundDeg}=result;
     const knee=leg.knee.geom.center;
     const kneeShift=knee.clone().applyMatrix4(result.tibia).sub(knee.clone().applyMatrix4(tibia)).multiplyScalar(1000);
     const summary={ankleDeg,subtalarDeg,rotationErrorDeg,rotationLowerBoundDeg,
      kneeShiftMm:kneeShift.length(),kneeMotionMm:kneeShift.toArray()};
     if(phases.includes(index)){
      // Keep calcaneus and forefoot in place. This tests the ankle surfaces of
      // the fitted chain only. The knee has not yet been attached to this shin.
      const candidate={...r,moves:new Map(r.moves),lowerExtras:new Map(r.lowerExtras)};
      candidate.moves.set("tibia_"+side,result.tibia);
      candidate.moves.set("talus_"+side,result.talus);
      candidate.lowerExtras.set(side,{...r.lowerExtras.get(side),
       fibDelta:context.visualFibularOffset(result.tibia,ankleDeg)});
      const evidence=ankleEvidence(leg,candidate);
      summary.hits=evidence.hits;
      summary.gaps=evidence.gaps;
     }
     return summary;
    };
    plantedAnkleCompatibility[side]=timeline.map(({report,state},index)=>({index,t:report.t,
     isolatedSupport:assess(state.p.r,index),
     sampledStanceExtension:assess(state.p.r,index,context.subRange,context.calibratedSubtalarAt)}));
   }

   const visualFloorY=floorY+Math.min(...Object.values(standing.legs).map(
    leg=>leg.sampledBoneMinRelativeToLandmarkPlaneMm))/1000;
   track.floorY=visualFloorY;
   const overlay=new THREE.GridHelper(1.8,18,0x64748b,0x334155);
   overlay.position.set(0,visualFloorY,0);
   scene.add(overlay);
   const views=[["front","Спереди",[1,.04,0]],["side","Сбоку",[0,.04,1]],["oblique","Три четверти",[1,.08,1]]];
   const cameraDistance=Math.max(3.15,2/camera.aspect);
   const center=headRef.clone().applyMatrix4(standingPose.r.moves.get("skull"));
   center.y=(center.y+floorY)*.5+.075;
   center.x-=.055;
   center.z=start.z;
   const temporaryGeometry=new Map();
   window.__visualSquatCapturing=true;
   try{
    $("#sequence").value=model.reference;choose();$("#region").value="all";$("#links").checked=false;
    visibility();
    const lowerMeshes=meshes.filter(o=>o.isMesh&&o.userData.group==="CTLower");
    const girdleAxes=deriveVisualSquatGirdleAxes(THREE,headData);
    const jointsByName=new Map(top.joints.map(joint=>[joint.joint,joint]));
    const point=joint=>rigJointPoint(joint,ref,rigLastArms,rigLastFrame);
    const anchor=joint=>vec(point(joint));
    const meshByBody=(body,group)=>meshes.find(o=>o.isMesh&&o.userData.body===body&&o.userData.group===group);
    const scapularPairs=["R","L"].flatMap(side=>{
     const clav=meshByBody(side+"A_clavicle","CTShoulder"),scap=meshByBody(side+"A_scapula","CTShoulder");
     const sternum=meshByBody("sternum","CTThorax"),humerus=meshByBody(side+"A1H","AAH");
     const ribs=Array.from({length:6},(_,i)=>meshByBody("rib"+(i+2)+"_"+side,"CTThorax")).filter(Boolean);
     return [[sternum,clav],[clav,scap],[scap,humerus],...ribs.map(rib=>[scap,rib])];
    }).filter(pair=>pair.every(Boolean));
    const spinePairs=["sacrum","lumbar5","lumbar4","lumbar3","lumbar2","lumbar1","thoracic12"]
     .map(body=>meshes.find(o=>o.visible&&o.isMesh&&o.userData.body===body));
    const jointsToCheck=[...scapularPairs,...spinePairs.slice(1).map((mesh,i)=>[spinePairs[i],mesh]).filter(pair=>pair.every(Boolean))];
    const tree=o=>{
     if(!temporaryGeometry.has(o))temporaryGeometry.set(o,collisionTree(o,MeshBVH));
     return temporaryGeometry.get(o);
    };
    const testedHits=(pairs=jointsToCheck)=>pairs.filter(([a,b])=>{
     a.updateMatrix();b.updateMatrix();
     return collisionHit(tree(a),tree(b),a.matrix,b.matrix);
    }).map(([a,b])=>a.userData.body+"–"+b.userData.body);
    let solveUpper;
    function poseMeshes(state,progress,girdleAngles=[0,0]){
     const r=state.p.r;
     rigDeltaModel=(m,f,skipKnee=false,skipHip=false)=>m===model&&f===ref&&!skipKnee&&!skipHip?r:original(m,f,skipKnee,skipHip);
     apply(0);
     for(const o of lowerMeshes)world(o,r).decompose(o.position,o.quaternion,o.scale);
     const anchors=captureVisualSquatUpperAnchors(THREE,top.joints,point);
     const headRotation=r.moves.get("skull");
     solveUpper??=createVisualSquatUpper(THREE,anchors,neutral.moves.get("skull"),headRotation);
     let girdle;
     if(progress>0&&(girdleAngles[0]||girdleAngles[1])){
      const girdleAnchors=Object.fromEntries(["R","L"].map(side=>[side,{
       sc:anchor(jointsByName.get(side+"A_sternoclavicular")),
       ac:model.ac.get(side).point.clone().applyMatrix4(r.upper),
       gh:anchors.arms[side][0],
       sternumRotation:new THREE.Quaternion().setFromRotationMatrix(r.upper.clone().multiply(ctFrame(ref,"sternum"))),
       clavicleRotation:meshByBody(side+"A_clavicle","CTShoulder").quaternion.clone()
      }]));
      girdle=solveVisualSquatGirdle(THREE,{axes:girdleAxes,anchors:girdleAnchors,progress,
       clavicleDeg:girdleAngles[0],scapulaDeg:girdleAngles[1]});
      for(const o of meshes){
       if(!o.isMesh||!o.userData.body)continue;
       const {body,group}=o.userData,part=girdle[body[0]];
       if(!part)continue;
       const motion=group==="CTShoulder"&&body.endsWith("_clavicle")?part.clavicle:
        ((group==="CTShoulder"&&(/_scapula$|A1H$/.test(body)))||(group==="AAH"&&/^[RL]A[1-9]/.test(body)))?part.scapula:null;
       if(!motion)continue;
       o.updateMatrix();o.matrix.premultiply(motion).decompose(o.position,o.quaternion,o.scale);
      }
      for(const side of ["R","L"])for(const point of anchors.arms[side])point.applyMatrix4(girdle[side].scapula);
     }
     const {transforms,diagnostics}=solveUpper({anchors,headRotation,progress});
     if(progress>0)applyVisualSquatUpper(meshes,transforms);
     const shoulders=anchors.arms.R[0].clone().lerp(anchors.arms.L[0],.5);
     const torso=shoulders.clone().sub(pelvisCenter.clone().applyMatrix4(r.moves.get("pelvis")));
     return {shoulders,upperSilhouette:{...diagnostics,torsoForwardDeg:Math.atan2(torso.x,torso.y)/rad,
      girdle:girdle?Object.fromEntries(Object.entries(girdle).map(([side,pose])=>[side,pose.diagnostics])):null}};
    }
    poseMeshes(timeline[0].state,0);
    const shoulderTrials=[];
    for(const angles of [[8,25],[5,15],[3,8],[0,0]]){
     let newHits=0;
     for(const p of [.25,.5,.75,.9,1]){
      const state=samplePose(p,chosen);
      poseMeshes(state,p);
      const baseline=testedHits(scapularPairs);
      poseMeshes(state,p,angles);
      newHits+=testedHits(scapularPairs).filter(pair=>!baseline.includes(pair)).length;
     }
     shoulderTrials.push({angles,newHits});
    }
    // Compare distributed lumbar motion against the same frame in the accepted
    // demo. Joint hits are diagnostic, even when the mesh graft already intersects.
    const girdleAngles=shoulderTrials.find(trial=>trial.newHits===0).angles;
    const spineTrials=[];
    for(const p of [.25,.5,.75,.9,1]){
     poseMeshes(samplePose(p,beforeProfile),p,beforeGirdle);
     const before=testedHits();
     poseMeshes(samplePose(p,chosen),p,girdleAngles);
     const after=testedHits();
     spineTrials.push({progress:p,before,after});
    }
    chosen.girdleAngles=girdleAngles;
    chosen.shoulderTrials=shoulderTrials;
    chosen.spineTrials=spineTrials;

    const phaseLabel={standing:"Стойка","onset-left":"Первое пересечение слева",onset:"Начало спуска",descent:"Спуск",peak:"Максимальный поворот голеностопа",
     bottom:"Нижняя точка",ascent:"Подъём"};
    const bilateralAnkles=["ankle-r","ankle-l"];
    const comparisonFrames=new Map([[0,["standing"]],[8,["onset-left",["ankle-l"]]],[9,["onset",bilateralAnkles]],
     [24,["descent"]],[32,["peak",bilateralAnkles]],[48,["bottom"]],[72,["ascent"]]]);
    function captureComparison(i,report,state,posed){
     const [phase,diagnosticAnkles]=comparisonFrames.get(i)??[];
     if(!phase)return;
     const r=state.p.r;
     const allCenters=[
      ...support.flatMap(({side,ankle})=>{
       const knee=ctxPoint(side,r),direction=[.22,.08,side==="r"?1:-1];
       return [
        ["ankle-"+side,"Голеностоп "+(side==="r"?"справа":"слева"),ankle,.50,direction],
        ["knee-"+side,"Колено "+(side==="r"?"справа":"слева"),knee,.54,direction]
       ];
      }),
      ["hip-l","Левый тазобедренный",vec(hipCenterProfile.l).applyMatrix4(r.moves.get("pelvis")),.52,[.68,.15,-1]],
      ["lumbar","Крестец и поясница",r.joints.get(spineBaseJoint).clone().add(new THREE.Vector3(.02,.105,0)),.65,[-.40,.10,-1]],
      ["shoulders","Плечевой пояс",posed.shoulders,.72,[.76,.14,-1]],
     ];
     const centers=diagnosticAnkles?allCenters.filter(([name])=>diagnosticAnkles.includes(name)):allCenters;
     const draw=(version,rig,ankles)=>{
      for(const [name,label,target,distance,direction] of centers){
       orbit.target.copy(target);camera.position.copy(target).addScaledVector(vec(direction).normalize(),distance);orbit.update();
       const file="visual-squat-"+version+"-"+phase+"-"+name+".jpg";
       const side=name.startsWith("ankle-")&&name.at(-1);
       const marked=side&&diagnosticAnkles;
       const markers=marked?ankleMortiseSections(contexts[side],rig,ankles[side].hits).map(({pair,segments})=>{
        const geometry=new THREE.BufferGeometry().setFromPoints(segments);
        const color=pair.endsWith("TIBIA")?0xff656d:0xffc15a;
        const material=new THREE.LineBasicMaterial({color,depthTest:false,depthWrite:false});
        const mesh=new THREE.LineSegments(geometry,material);
        mesh.renderOrder=100;
        scene.add(mesh);
        return mesh;
       }):[];
       const note=marked?" · Красный: ББК · Жёлтый: МБК":"";
       try{
        pictures.push(reportImage(file,phaseLabel[phase]+" · "+label+" · "+(version==="before"?"До":"После")+note));
       }finally{
        for(const marker of markers){scene.remove(marker);marker.geometry.dispose();marker.material.dispose()}
       }
      }
     };
     draw("after",r,report.ankleFit);
      const onsetComparison=phase==="onset-left";
      const before=onsetComparison?timeline[i].baseline:samplePose(report.progress,beforeProfile);
     poseMeshes(before,report.progress,beforeGirdle);
      const beforeAnkles=onsetComparison?Object.fromEntries(support.map(leg=>[leg.side,ankleEvidence(leg,before.p.r)])):
       report.ankleFitBefore;
      draw("before",before.p.r,beforeAnkles);
     poseMeshes(state,report.progress,girdleAngles);
      comparison.push({phase,label:phaseLabel[phase],t:report.t,regions:centers.map(([name,label])=>({name,label})),
       ...(onsetComparison?{baseline:"b3b074a38cfdd0678d32f4465c4b356f6e0f8db8"}:{})});
    }
    function ctxPoint(side,r){
     return axisModel.sides[side].geom.center.clone().applyMatrix4(r.moves.get("femur_"+side));
    }
    // The ascent reuses the exact same poses. Render each unique pose once.
    const captured=new Map();
    for(const [i,{state,report}] of timeline.entries()){
     const key=report.progress.toFixed(10);
     const cached=captured.get(key);
     if(cached){
      report.upperSilhouette=cached.upperSilhouette;
      report.upperSurfaceHits=cached.upperSurfaceHits;
      track.frames.push({t:report.t,matrices:cached.matrices});
      for(const [name,data] of cached.views)pictures.push({name:visualSquatFramePrefix(i)+"-"+name+".jpg",data});
      if(comparisonFrames.has(i))captureComparison(i,report,state,poseMeshes(state,report.progress,girdleAngles));
      continue;
     }
     const posed=poseMeshes(state,report.progress,girdleAngles);
     report.upperSilhouette=posed.upperSilhouette;
     report.upperSurfaceHits=testedHits();
     const {meshKeys,matrices}=captureVisualSquatMeshTransforms(meshes);
     if(i===0)track.meshKeys=meshKeys;
     if(meshKeys.length!==track.meshKeys.length||meshKeys.some((key,j)=>key!==track.meshKeys[j]))
      throw Error("CT render meshes changed during the visual cycle");
     track.frames.push({t:report.t,matrices});
     const rendered=[];
     for(const [view,label,direction] of views){
      orbit.target.copy(center);camera.position.copy(center).addScaledVector(vec(direction).normalize(),cameraDistance);orbit.update();
      const image=reportImage(visualSquatFramePrefix(i)+"-"+view+".jpg","VISUAL-FIRST · "+label);
      pictures.push(image);rendered.push([view,image.data]);
     }
     captured.set(key,{matrices,views:rendered,upperSilhouette:report.upperSilhouette,upperSurfaceHits:report.upperSurfaceHits});
     if(report.progress===1){
      const priorView=view;
      for(const [name,label] of views.filter(([name])=>name!=="front")){
       view=name;fit();
       pictures.push(reportImage("visual-squat-bottom-"+name+".jpg","VISUAL-FIRST · Нижняя точка · "+label));
      }
      view=priorView;
     }
     captureComparison(i,report,state,posed);
     if(i%5===0)await new Promise(resolve=>setTimeout(resolve,0));
    }
   }finally{
    delete window.__visualSquatCapturing;
    for(const geometry of temporaryGeometry.values())geometry.dispose();
    rigDeltaModel=original;apply(0);
    scene.remove(overlay);overlay.geometry.dispose();overlay.material.dispose();
   }
   const frames=timeline.map(row=>row.report);
   const closureError=Math.max(...track.frames[0].matrices.flatMap((matrix,i)=>
    matrix.map((value,j)=>Math.abs(value-track.frames.at(-1).matrices[i][j]))));
   const bottom=frames[Math.round(visualSquatDuration*visualSquatFps/2)];
   const maxHipTurnDegPerFrame=Math.max(...sideNames.flatMap(side=>timeline.slice(1).map(({state},i)=>{
    const rotation=pose=>new THREE.Quaternion().setFromRotationMatrix(pose.p.r.moves.get("femur_"+side)).normalize();
    return rotation(timeline[i].state).angleTo(rotation(state))/rad;
   })));
   const visualSquat={
    kind:"procedural visual approximation",trialId:"CT-VISUAL-SQUAT",fps:visualSquatFps,durationS:visualSquatDuration,
    complete:frames.length===visualSquatDuration*visualSquatFps+1&&closureError<=1e-10,
    initialSource:frozen.source,standing,selectedProfile:chosen,profileDiagnostics:{movementTrials,hipTrials,combinedHipTrials,finalHipTrials,kneeTrials,ankleTrials,talusTrials,closedAnkleTrials,talarGuideTrials},
    comparison,comparisonBaseline:"02255510437bdbdbc0ac9f613621c789ac972320",ankleCrossingCases,plantedAnkleCompatibility,
    onsetClosureStudy:{baseline:"b3b074a38cfdd0678d32f4465c4b356f6e0f8db8",targetS:leftOnsetS,
     profiles:onsetTrials,holdout:onsetHoldout,accepted:onsetProfile},
    bottom:{t:bottom.t,legSilhouette:bottom.legSilhouette,upperSilhouette:bottom.upperSilhouette},
    closureError,maxHipTurnDegPerFrame,maxDepthMm:Math.max(...frames.map(row=>row.depthMm)),
    maxKneeDeg:Math.max(...frames.flatMap(row=>Object.values(row.kneeDeg))),
    maxFootErrorMm:Math.max(...frames.map(row=>row.footErrorMm)),
    maxAnkleAnchorErrorMm:Math.max(...frames.map(row=>row.ankleAnchorErrorMm)),
    intersectionFrames:frames.filter(row=>row.intersectionPairs.length).length,
    crossLegIntersectionFrames:frames.filter(row=>row.checks.crossHits.length).length,
    hipOutsideEnvelopeFrames:frames.filter(row=>row.hipsOutsideEnvelope.length).length,
    ankleOutsideEnvelopeFrames:frames.filter(row=>row.anklesOutsideEnvelope.length).length,
    frames
   };
   return {pictures,visualSquat,visualSquatTrack:track};
  }
  const kneeStart=5,levels={},diagnostics={};
  for(const s of sideNames){
   const c=contexts[s],cand=[],reject={bounds:0,hip:0,collision:0};
   // Diagnose the reference coordinate chain before rejecting stance widths.
   const native=original(model,ref),hipCenter=vec(hipCenterProfile[s]),kneeCenter=axisModel.sides[s].geom.center.clone();
   const summarize=(r,points)=>({
    pelvisMatrix:r.moves.get("pelvis").toArray(),
    femurMatrix:r.moves.get("femur_"+s).toArray(),
    tibiaMatrix:r.moves.get("tibia_"+s).toArray(),
    hip:hipCenter.clone().applyMatrix4(r.moves.get("pelvis")).toArray(),
    knee:kneeCenter.clone().applyMatrix4(r.moves.get("femur_"+s)).toArray(),
    heel:points[0].toArray(),
    heelPelvisLocal:points[0].clone().applyMatrix4(r.moves.get("pelvis").clone().invert()).toArray(),
    basis:basis(points).toArray()
   });
   const nativePoints=[c.heel,c.medHead,c.latHead].map(p=>p.clone());
   const zero=translatedRoot(0,0);leg(zero,s,[0,0,0,0,0,0]);
   const seed=translatedRoot(0,0);leg(seed,s,[0,0,0,kneeStart,12,0]);
   const leveled=levelLeg(s,kneeStart,12,0,0),levelPose=translatedRoot(0,0);leg(levelPose,s,leveled.p);
   const trace={
    native: summarize(native,nativePoints),
    zero:summarize(zero,c.contact(zero)),
    seed:summarize(seed,c.contact(seed)),
    leveled:summarize(levelPose,c.contact(levelPose)),
    targetBasis:basis(c.targets).toArray(),leveledAngles:leveled.p,
    nativeHeelToZeroMm:nativePoints[0].distanceTo(c.contact(zero)[0])*1000
   }; for(const [stage,data] of Object.entries(trace)){if(data&&data.heel){console.log("STANCE FRAME "+s+" "+stage+" "+JSON.stringify({hip:data.hip,knee:data.knee,heel:data.heel,basis:data.basis}));}else console.log("STANCE FRAME "+s+" "+stage+" "+JSON.stringify(data));}
   let attempted=0;
   // Keep reserve for ankle motion, favor near-vertical shank and a neutral
   // subtalar pose. Explore all allowed sides, not one fixed CT target.
   for(const ankle of [...new Set([8,12,15,18,c.range[1]-2,c.range[1]])].filter(x=>x>=c.range[0]&&x<=c.range[1]))for(const sub of [...new Set([c.subRange[0],Math.max(c.subRange[0],-25),Math.max(c.subRange[0],-20),-15,-8,0,8])].filter(x=>x>=c.subRange[0]&&x<=c.subRange[1]))for(const yaw of [-20,-10,0,10,20]){
    attempted++;const z=levelLeg(s,kneeStart,ankle,sub,yaw);
    if(z.p.some((x,i)=>x<c.limits[i][0]||x>c.limits[i][1])){reject.bounds++;continue}
    const hip=hipQueries[s].classify(new THREE.Quaternion().setFromEuler(new THREE.Euler(z.p[1]*rad,z.p[2]*rad,z.p[0]*rad,"ZXY")));if(!hip.allowed){reject.hip++;continue}
    const r=translatedRoot(0,0);leg(r,s,z.p);if(c.hitList(r).length){reject.collision++;continue}
    z.score=.6*z.shinTiltDeg+.35*Math.abs(z.p[0])+.3*Math.abs(sub)+.3*Math.max(0,5-(c.range[1]-ankle))+.05*Math.abs(yaw);
    cand.push(z);
   }
   diagnostics[s]={attempted,reject,accepted:cand.length,heelRangeMm:cand.length?[0,1,2].map(i=>[Math.min(...cand.map(x=>x.heel[i]))*1000,Math.max(...cand.map(x=>x.heel[i]))*1000]):null};console.log("STANCE UNILATERAL "+s+" "+JSON.stringify(diagnostics[s]));if(!cand.length)throw Error("No leveled standing candidates "+s);levels[s]=cand;
  }
  const pairStats={total:0,widthRejected:0,crossedRejected:0,minWidthMm:Infinity,maxWidthMm:-Infinity};
  for(const R of levels.r)for(const L of levels.l){
   const height=Math.abs(R.heel[1]-L.heel[1])*1000,forward=Math.abs(R.heel[0]-L.heel[0])*1000,width=Math.abs(R.heel[2]-L.heel[2])*1000;
   pairStats.total++;pairStats.minWidthMm=Math.min(pairStats.minWidthMm,width);pairStats.maxWidthMm=Math.max(pairStats.maxWidthMm,width);
   // Right and left heel positions must preserve the reference lateral ordering.
   if((R.heel[2]-L.heel[2])*(contexts.r.heel.z-contexts.l.heel.z)<=0){pairStats.crossedRejected++;continue}
   const targetWidth=clamp(width,160,480),adjust=targetWidth-width;
   if(adjust!==0)pairStats.widthRejected++;
   // Do not throw away all seeds merely because their unoptimized heel spacing
   // is out of range. Solve toward a sensible target width, moving targets,
   // never bone meshes independently. Reject if bilateral IK cannot attain it.
   if(Math.abs(adjust)>160)continue;
   groundCandidates.push({r:R,l:L,heelHeightMismatchMm:height,heelForwardMismatchMm:forward,widthMm:width,targetWidthMm:targetWidth,widthAdjustmentMm:adjust,score:R.score+L.score+height*1.2+forward*.12+Math.abs(adjust)*.5});
  }
  groundCandidates.sort((a,b)=>a.score-b.score);
  console.log("STANCE BILATERAL "+JSON.stringify({...pairStats,eligible:groundCandidates.length,best:groundCandidates.slice(0,3).map(x=>({widthMm:x.widthMm,targetWidthMm:x.targetWidthMm,height:x.heelHeightMismatchMm,score:x.score}))}));
  {
   // Native CT contact triangles provide fixed targets independently of the failed orientation-only seed heuristic.
   const fixed={};
   for(const s of sideNames){
    const c=contexts[s],pts=[c.heel,c.medHead,c.latHead],B=basis(pts);
    const normal=new THREE.Vector3().setFromMatrixColumn(B,1);
    const q=new THREE.Quaternion().setFromUnitVectors(normal,I);
    const H=c.heel.clone();H.y=floorY;
    fixed[s]=pts.map(p=>p.clone().sub(c.heel).applyQuaternion(q).add(H).toArray());
   }
   const width=Math.abs(fixed.r[0][2]-fixed.l[0][2])*1000;
   if(width<160||width>480)throw Error("Native target width outside existing bounds "+width);
   const nativeCandidates=[];
   for(const knee of [0,5,10,15])for(const ankle of [12,18]){
    const pair={fixed,widthMm:width,targetWidthMm:width,widthAdjustmentMm:0,score:0};
    for(const s of sideNames)pair[s]={p:[0,0,0,knee,clamp(ankle,...contexts[s].range),Math.max(contexts[s].subRange[0],-20)],heel:fixed[s][0],points:fixed[s]};
    nativeCandidates.push(pair);
   }
   groundCandidates=[...nativeCandidates,...groundCandidates.slice(0,4)];
   console.log("STANCE NATIVE FALLBACK "+JSON.stringify({widthMm:width,targets:fixed,seeds:nativeCandidates.map(p=>[p.r.p,p.l.p])}));
  }
  // Actual reachable level foot geometry defines the stance targets. Only a
  // shared pelvis translation is used in the subsequent joint solve.
  const attempts=[];
  for(const pair of groundCandidates.slice(0,12)){
   floorY=(pair.r.heel[1]+pair.l.heel[1])/2;
   const sign=Math.sign(contexts.r.heel.z-contexts.l.heel.z);for(const s of sideNames)contexts[s].targets=pair[s].points.map(v=>{const w=vec(v);w.y=floorY;w.z+=sign*(s==="r"?1:-1)*pair.widthAdjustmentMm/2000;return w});
   const knee=pair.r.p[3],seed=flatten([0,0,0],{r:pair.r.p,l:pair.l.p}),sol=solveBoth(knee,seed,seed,true),candidate=selectLean(sol.v,knee,0,true),pose=candidate.p,checks=inspect(pose.r,pose.legs);
   const ok=checks.crossHits.length===0&&sideNames.every(s=>{const v=checks.legs[s];return v.hipAllowed&&!v.hits.length&&v.maxLandmarkErrorMm<=5});
   console.log("STANCE IK "+JSON.stringify({nativeFallback:!!pair.fixed,knee,seed,solution:sol.v,maxMm:sol.max,ok,legs:Object.fromEntries(sideNames.map(s=>[s,{hipAllowed:checks.legs[s].hipAllowed,hits:checks.legs[s].hits,maxMm:checks.legs[s].maxLandmarkErrorMm}])),crossHits:checks.crossHits}));
   const balanceOK=checks.balance.nominal.marginMm>=0;console.log("STANCE BALANCE "+JSON.stringify({knee,native:!!pair.fixed,root:sol.v.slice(0,3),lean:candidate.lean,nominalMarginMm:checks.balance.nominal.marginMm,worstMarginMm:checks.balance.worstMarginMm,hipMarginMm:checks.balance.hipMarginMm,rank:candidate.score,ok,balanceOK}));
   attempts.push({pair,knee,sol,lean:candidate.lean,balanceOK,postureScore:candidate.score,floorY,targets:Object.fromEntries(sideNames.map(s=>[s,contexts[s].targets.map(v=>v.toArray())])),checks,ok});
  }
  // Preserve fixed-target baseline from #37; test free stance configurations.
  const fixedAttempts=attempts.slice(),jointAttempts=[];
  const preferred=fixedAttempts.filter(x=>!x.pair.fixed).sort((a,b)=>a.postureScore-b.postureScore).slice(0,2);
  const seeds=preferred.map(x=>[...x.sol.v.slice(3),x.knee,x.knee,5]);
  seeds.push([0,0,0,18,-20,0,0,0,18,-25,5,5,0]);
  for(const widthGoal of [300,380,450])for(const yawGoal of [5,15])for(const seed of seeds){
   const fit=fitStance(seed,widthGoal,yawGoal),w=fit.w,p=w.p;floorY=w.y;
   for(let i=0;i<2;i++){const s=sideNames[i];contexts[s].targets=w.pts.slice(i*3,i*3+3).map(v=>{const q=v.clone();q.y=floorY;return q})}
   const checks=inspect(p.r,p.legs),ok=w.width>=160&&w.width<=480&&checks.crossHits.length===0&&sideNames.every(s=>{const v=checks.legs[s];return v.hipAllowed&&!v.hits.length&&v.maxLandmarkErrorMm<=5});
   const balanceOK=checks.balance.nominal.marginMm>=0;
   const attempt={pair:{fixed:false,jointOptimized:true,widthMm:w.width,score:0},knee:p.knee,sol:{v:p.q,max:w.flatMaxMm,score:fit.score,iterations:fit.iterations},lean:p.lean,balanceOK,postureScore:postureRank(checks.balance,true),floorY,targets:Object.fromEntries(sideNames.map(s=>[s,contexts[s].targets.map(v=>v.toArray())])),checks,ok,widthGoal,yawGoal,forward:w.forward,variables:fit.v};
   jointAttempts.push(attempt);attempts.push(attempt);
   console.log("STANCE JOINT "+JSON.stringify({widthGoal,yawGoal,width:w.width,knee:p.knee,lean:p.lean,maxMm:w.flatMaxMm,marginMm:checks.balance.nominal.marginMm,worstMarginMm:checks.balance.worstMarginMm,ok,balanceOK,angles:p.legs}));
   await new Promise(r=>setTimeout(r,0));
  }
  attempts.sort((a,b)=>Number(b.ok&&b.balanceOK)-Number(a.ok&&a.balanceOK)||Number(b.ok)-Number(a.ok)||(a.postureScore+a.sol.max)-(b.postureScore+b.sol.max));


  // Isolate ankle reserve as a testable design variable, not an assertion
  // that a positive CT-relative ankle angle equals clinical dorsiflexion.
  const reserveAttempts=[];
  const bestOld=attempts.filter(x=>x.pair.jointOptimized).sort((a,b)=>Number(b.ok&&b.balanceOK)-Number(a.ok&&a.balanceOK)||a.sol.score-b.sol.score);
  const reserveSeed=bestOld[0]?.variables??[0,0,0,18,-20,0,0,0,18,-25,5,5,0];
  const reservePlans=[],leveledShankReach={};
  for(const reserve of [0,3,6,9]){
   // Use a seed already screened for joint bounds, unilateral mesh crossing and
   // hip clearance. The bilateral optimizer still has to pass all stance gates.
   const aligned=sideNames.map(s=>{
    const candidates=levels[s].filter(x=>contexts[s].range[1]-x.p[4]>=reserve-1e-8);
    return candidates.sort((a,b)=>Math.abs(a.shinForwardDeg)-Math.abs(b.shinForwardDeg)||a.score-b.score)[0];
   });
   leveledShankReach[reserve]=Object.fromEntries(sideNames.map((s,i)=>[s,aligned[i]?{
    forwardDeg:aligned[i].shinForwardDeg,ankle:aligned[i].p[4],subtalar:aligned[i].p[5]
   }:null]));
   // Report zero reserve for diagnosis only.
   if(reserve===0)continue;
   // In run #40 the 6-degree reserve stances passed contact and the
   // balance proxies but exceeded the 480 mm bilateral width limit.
   const widthGoals=reserve===6?[300,340,380,450]:[380,450];
   for(const widthGoal of widthGoals)for(const yawGoal of [15,25]){
    reservePlans.push({reserve,widthGoal,yawGoal,seed:reserveSeed,source:"reserve-"+reserve+"-"+widthGoal+"-"+yawGoal});
   }
   if(aligned.every(Boolean)){
    const seed=[...aligned.flatMap(({p})=>[...p.slice(0,3),p[4],p[5]]),...aligned.map(({p})=>p[3]),5];
    reservePlans.push({reserve,widthGoal:380,yawGoal:15,seed,source:"aligned-shank-"+reserve});
   }
  }
  for(const {reserve,widthGoal,yawGoal,seed,source,widthCapWeight=0,supportCapWeight=0} of reservePlans){
   const cfg={reserve,flatWeight:5,forwardWeight:.18,widthCapWeight,supportCapWeight},fit=fitStance(seed,widthGoal,yawGoal,cfg),w=fit.w,p=w.p;
   floorY=w.y;for(let j=0;j<2;j++)contexts[sideNames[j]].targets=w.pts.slice(3*j,3*j+3).map(x=>{const q=x.clone();q.y=floorY;return q});
   const checks=inspect(p.r,p.legs),ok=w.width>=160&&w.width<=480&&!checks.crossHits.length&&sideNames.every(s=>{const q=checks.legs[s];return q.hipAllowed&&!q.hits.length&&q.maxLandmarkErrorMm<=5});
   const candidate={source,reserve,widthGoal,yawGoal,widthMm:w.width,v:p.q,knee:p.knee,lean:p.lean,floorY,targets:Object.fromEntries(sideNames.map(s=>[s,contexts[s].targets.map(v=>v.toArray())])),checks,ok,balanceOK:checks.balance.worstMarginMm>=0,maxMm:w.flatMaxMm,score:fit.score,angles:p.legs};
   reserveAttempts.push(candidate);
   // Run #46's narrowest starts still missed the allowed width by 14–15 mm.
   // Retry those exact fits with a one-sided width objective. Its 10 mm
   // interior margin guides the soft solver; acceptance remains 480 mm.
   if(reserve===6&&widthGoal===300&&w.width>480&&widthCapWeight===0)
    reservePlans.push({reserve,widthGoal,yawGoal,seed:fit.v,source:source+"-width-cap",widthCapWeight:2});
   // Run #48 recovered width but moved one support landmark too far from
   // the floor. Search the same joint bounds with both constraints active.
   if(widthCapWeight&&supportCapWeight===0&&w.width<=480&&w.flatMaxMm>5)
    reservePlans.push({reserve,widthGoal,yawGoal,seed:fit.v,source:source+"-support-cap",widthCapWeight,supportCapWeight:12});
   console.log("STANCE RESERVE "+JSON.stringify({source:candidate.source,ok,balanceOK:candidate.balanceOK,maxMm:candidate.maxMm,margin:checks.balance.worstMarginMm,widthMm:w.width,angles:p.legs,kneeForwardMm:checks.balance.legs.map(l=>l.kneeForwardMm)}));
   await new Promise(r=>setTimeout(r,0));
  }
  // Reproduce the accepted #38 starting candidate exactly, using archived
  // report values; recalculated alternatives remain available for comparison.
  const baselineFrozen={v:[0,0,0,3.2313820620430644,-3.796441456214261,1.7460904667916544,23,-23,2.3059074133334847,3.837202427482215,-12.863641185631314,21,-33.64468346691952],knee:{r:0,l:0},lean:10,floorY:-0.9392648578945559,targets:{r:[[0.047558644812759815,-0.9392648578945559,0.23601935181670725],[0.1920929469434221,-0.9392648578945559,0.2592059564247957],[0.15355750582002384,-0.9392648578945559,0.31329477391680044]],l:[[0.04700629349020352,-0.9392648578945559,-0.21668745402059786],[0.19410775004635775,-0.9392648578945559,-0.23644744235416082],[0.15576744643237497,-0.9392648578945559,-0.29158601977213283]]}};

  // A good static fit is insufficient. Compare each feasible reserve stance
  // through the present motion plateau with its support targets fixed.
  const reserveProbes=[];
  const available=[...reserveAttempts.filter(x=>x.ok&&x.balanceOK),...bestOld.filter(x=>x.ok&&x.checks.balance.worstMarginMm>=0).map((x,j)=>({source:"previous-alternative-"+j,v:x.sol.v,knee:x.knee,lean:x.lean,floorY:x.floorY,targets:x.targets,checks:x.checks,reserve:0,maxMm:x.sol.max,score:x.sol.score}))];
  available.sort((a,b)=>b.reserve-a.reserve||a.maxMm-b.maxMm||b.checks.balance.worstMarginMm-a.checks.balance.worstMarginMm);
  const shortlist=[{...baselineFrozen,source:"run38-frozen-baseline",reserve:0},...available.filter(x=>x.reserve>0)];
  const previousAlternative=available.find(x=>x.reserve===0);
  if(previousAlternative)shortlist.push(previousAlternative);
  for(const q of shortlist){
   floorY=q.floorY;for(const s of sideNames)contexts[s].targets=q.targets[s].map(vec);
   const initial=[...q.v,q.lean],k0=typeof q.knee==="number"?{r:q.knee,l:q.knee}:q.knee;
   let v=initial.slice(),p=poseVector(q.v,k0,q.lean),checks=inspect(p.r,p.legs),b=checks.balance,last=0,depth=0,stop=null;
   const rows=[];
   const good=c=>!c.crossHits.length&&c.balance.worstMarginMm>=0&&sideNames.every(s=>{const l=c.legs[s];return l.hipAllowed&&!l.hits.length&&l.maxLandmarkErrorMm<=5});
   if(good(checks))while(last<20-1e-8){
    let advanced=false;
    for(const step of [2.5,1.25]){
     const target=Math.min(20,last+step),knee={r:k0.r+target,l:k0.l+target};
     const sol=solveMotion(knee,v,v,b,initial,target,target-last,1);
     if(!sol)continue;
     p=poseVector(sol.v.slice(0,13),knee,sol.v[13]);checks=inspect(p.r,p.legs);
     const nextDepth=q.v[1]-sol.v[1],pass=good(checks)&&nextDepth>=depth-1;
     rows.push({target,pass,maxMm:sol.max,worst:checks.balance.worstMarginMm,depthMm:nextDepth,lean:sol.v[13],ankles:sideNames.map(s=>p.legs[s][4]),subtalar:sideNames.map(s=>p.legs[s][5])});
     if(!pass)continue;
     v=sol.v;b=checks.balance;last=target;depth=nextDepth;advanced=true;break;
    }
    if(!advanced){stop="support/balance/geometry/progression or infeasible bounds";break}
   }else stop="invalid starting stance";
   const probe={source:q.source,reserve:q.reserve,acceptedKneeDeg:last,depthMm:depth,rows,stop};reserveProbes.push(probe);
   console.log("STANCE PROBE "+JSON.stringify(probe));
   await new Promise(r=>setTimeout(r,0));
  }
  const ranked=reserveProbes.slice().sort((a,b)=>b.acceptedKneeDeg-a.acceptedKneeDeg||b.depthMm-a.depthMm||b.reserve-a.reserve);
  const selectedSource=ranked[0].source,selected=shortlist.find(x=>x.source===selectedSource);
  const frozen={...selected,knee:typeof selected.knee==="number"?{r:selected.knee,l:selected.knee}:selected.knee};

  floorY=frozen.floorY;for(const s of sideNames)contexts[s].targets=frozen.targets[s].map(vec);
  const initial=[...frozen.v,frozen.lean],initialPose=poseVector(frozen.v,frozen.knee,frozen.lean),initialChecks=inspect(initialPose.r,initialPose.legs);
  // Compare sagittal orientation of alternative surface samples without moving
  // the skeleton or replacing any landmark in the solver or acceptance test.
  const solePlaneSensitivity=Object.fromEntries(sideNames.map(side=>{
   const c=contexts[side];
   const pitch=points=>{
    const [heel,medial,lateral]=points;
    const axis=medial.clone().add(lateral).multiplyScalar(.5).sub(heel);
    return Math.atan2(axis.y,Math.hypot(axis.x,axis.z))/rad;
   };
   const reference=pitch(c.contact(initialPose.r));
   const comparisons=[.05,.12,.25].map(fraction=>({fraction,
    pitchDeltaDeg:pitch(c.contact(initialPose.r,c.soleLandmarks(fraction)))-reference}));
   return [side,comparisons];
  }));
  const standing={knee:frozen.knee,lean:frozen.lean,pair:{jointOptimized:true},checks:initialChecks};
  const stand={x:initialPose.root[0],y:initialPose.root[1],z:initialPose.root[2],sol:{v:frozen.v},ok:sideNames.every(s=>initialChecks.legs[s].maxLandmarkErrorMm<=5&&initialChecks.legs[s].hipAllowed&&!initialChecks.legs[s].hits.length)&&!initialChecks.crossHits.length,balanceOK:initialChecks.balance.worstMarginMm>=0,lean:frozen.lean,balance:initialChecks.balance,targets:frozen.targets};
  const fixedSupportPolygon=hull(sideNames.flatMap(s=>contexts[s].targets));
  let retargetReport=null;
  const playback=reference?.capturePlayback?await import("/qa/ct-reference-playback.mjs"):null;
  const retargetStates=[];
  if(reference){
   const {createMotionTargets,motionResidual,shankInclinationChanges}=await import("/qa/exercise-reference.mjs");
   const standingRigPoints=retargetPoints(initialPose.r);
   const fixedParameters=[...initial,frozen.knee.r,frozen.knee.l];
   const trackPelvisOrientation=Boolean(reference.smoke||reference.trackPelvisOrientation);
   if(trackPelvisOrientation&&!spinePivot)throw Error("Missing CT L5–S1 joint anchor");
   const virtualMarkers=reference.smoke?{
    markerOrder:["LASI","RASI","LPSI","RPSI"],
    landmarkDefinition:"Synthetic points around the CT hip midpoint for the round trip",
    restPoints:[[.08,0,-.12],[.08,0,.12],[-.08,0,-.12],[-.08,0,.12]].map(offset=>
     pelvisCenter.clone().add(vec(offset)).toArray())
   }:reference.virtualPelvisMarkers;
   const virtualPositions=r=>virtualMarkers.restPoints.map(point=>
    vec(point).applyMatrix4(r.moves.get("pelvis")).toArray());
   const smokeFrame=(i,phase,rotation,knee,keepStandingSegments=false)=>{
    const pose=poseVector(initial.slice(0,13),knee,initial[13],rotation);
    const centres=keepStandingSegments?standingRigPoints:retargetPoints(pose.r);
    const markerPoints=virtualPositions(pose.r).map((point,j)=>[virtualMarkers.markerOrder[j],point]);
    return {t:i*reference.stepDurationS,phase,markers:Object.fromEntries(
     [...Object.entries(centres),...markerPoints].map(([role,position])=>[role,{position}])
    ),contacts:{left:{state:"contact"},right:{state:"contact"}}};
   };
   const smokeFrameCount=3,probeFrameCount=20;
   const smokeFrames=()=>{
    // Start with the established round trip, then probe a larger synthetic
    // pelvis excursion while asking the legs to stay near the standing pose.
    const identity=new THREE.Matrix4(), rotation=new THREE.Matrix4().makeRotationZ(.5*rad)
     .multiply(new THREE.Matrix4().makeRotationY(.25*rad));
    const knee={r:frozen.knee.r+1,l:frozen.knee.l+1};
    const probeAxis=new THREE.Vector3(.1,.15,1).normalize();
    return [
     smokeFrame(0,"standing",identity,frozen.knee),
     smokeFrame(1,"descent",rotation,knee),
     smokeFrame(2,"return",identity,frozen.knee),
     ...Array.from({length:probeFrameCount},(_,i)=>smokeFrame(i+smokeFrameCount,"pelvis-probe",
      new THREE.Matrix4().makeRotationAxis(probeAxis,(i+1)*rad),frozen.knee,true))
    ];
   };
   const sourceFrames=reference.smoke?smokeFrames():reference.frames;
   const pelvisRotations=trackPelvisOrientation?
    pelvisRotationTargets(THREE,sourceFrames,virtualMarkers.markerOrder,virtualPositions(initialPose.r)):null;
   const rotationQuaternion=rotation=>new THREE.Quaternion().setFromRotationMatrix(rotation).normalize();
   const targets=createMotionTargets(sourceFrames,{
    root:"pelvis",segments:referenceSegments,standingRigPoints,displacementScale:reference.displacementScale
   });
   const rows=[],rigFrames=[];
   const pelvisMarkerTrajectory=virtualMarkers&&{
    markerOrder:virtualMarkers.markerOrder,landmarkDefinition:virtualMarkers.landmarkDefinition,frames:[]
   };
   const asSide=(frames,side)=>frames.map(frame=>({...frame,markers:Object.fromEntries(
    referenceRoles[side].slice(1).map((role,i)=>[["knee","ankle","heel","toe"][i],frame.markers[role]])
   )}));
   const maxTrunkLean=v=>Math.min(45,initial[13]+.75*Math.max(0,(v[14]-fixedParameters[14]+v[15]-fixedParameters[15])/2));
   const recordFrame=async row=>{
    if(playback&&window.__writeCTReferenceCheckpoint)await window.__writeCTReferenceCheckpoint(row);
   };
   function inspectTrackedFit(fit,pelvisRotation,previous,direction){
    const v=fit.v.slice(),knee={r:v[14],l:v[15]};
    // Project soft trunk lean within the original continuity interval.
    const upperLean=Math.min(fit.bounds[13][1],maxTrunkLean(v));
    if(upperLean>=fit.bounds[13][0])v[13]=Math.min(v[13],upperLean);
    const pose=poseVector(v.slice(0,13),knee,v[13],pelvisRotation);
    const checks=inspect(pose.r,pose.legs);
    const fixedMargins=fixedProxyMargins(fixedSupportPolygon,checks.balance.proxies);
    const fixedMarginMm=Math.min(...fixedMargins.map(proxy=>proxy.marginMm));
    const movingMarginMm=checks.balance.worstMarginMm;
    const footErrorMm=Math.max(...sideNames.map(s=>checks.legs[s].maxLandmarkErrorMm));
    const gates={
     support:footErrorMm<=5,
     collisions:checks.crossHits.length===0&&sideNames.every(s=>!checks.legs[s].hits.length),
     hip:sideNames.every(s=>checks.legs[s].hipAllowed),
     balance:movingMarginMm>=0&&fixedMarginMm>=0,
     trunk:v[13]<=maxTrunkLean(v)+1e-6,
     progression:direction*(v[1]-previous[1])<=1
    };
    return {fit,v,knee,pose,checks,fixedMargins,fixedMarginMm,movingMarginMm,footErrorMm,gates,
     accepted:Object.values(gates).every(Boolean)};
   }
   let previous=fixedParameters,previousBalance=initialChecks.balance;
   for(const [i,target] of targets.entries()){
    const row={t:target.t,phase:target.phase,accepted:false};
    rows.push(row);
    if(target.contacts?.left?.state!=="contact"||target.contacts?.right?.state!=="contact"){
     row.reason="planted-foot mode requires both contacts";
     await recordFrame(row);
     break;
    }
    if(!target.rootTarget||target.segments.some(s=>!s.unit)){
     row.reason="missing or occluded root or segment landmarks";
     await recordFrame(row);
     break;
    }
    const pelvisRotation=pelvisRotations?.[i];
    if(pelvisRotations&&!pelvisRotation){
     row.reason="missing, occluded or degenerate pelvis orientation landmarks";
     await recordFrame(row);
     break;
    }
    const step=i===0?2.5:2.5*Math.min(1,(target.t-targets[i-1].t)/reference.stepDurationS);
    const direction=target.phase==="ascent"||target.phase==="return"?-1:target.phase==="descent"?1:0;
    const track={maxTrunkLean,pelvisRotation,fixedSupportPolygon,residual:points=>motionResidual(target,points).residual};
    const fit=solveMotion(null,previous,previous,previousBalance,fixedParameters,0,step,direction,32,track);
    if(!fit){
     row.reason="infeasible continuity bounds";
     await recordFrame(row);
     break;
    }
    let candidate=inspectTrackedFit(fit,pelvisRotation,previous,direction);
    if(!candidate.gates.balance&&Object.entries(candidate.gates).every(([name,pass])=>name==="balance"||pass)){
     const retry=solveMotion(null,candidate.v,previous,previousBalance,fixedParameters,0,step,direction,32,
      {...track,recoverBalance:true});
     if(retry){
      const recovered=inspectTrackedFit(retry,pelvisRotation,previous,direction);
      row.balanceRecovery={accepted:recovered.accepted,before:{
       fixedMarginMm:candidate.fixedMarginMm,movingMarginMm:candidate.movingMarginMm
      },retry:{
       fixedMarginMm:recovered.fixedMarginMm,movingMarginMm:recovered.movingMarginMm,gates:recovered.gates
      }};
      if(recovered.accepted)candidate=recovered;
     }
    }
    const {v,knee,pose,checks,fixedMargins,fixedMarginMm,movingMarginMm,footErrorMm,gates,accepted}=candidate;
    const points=retargetPoints(pose.r);
    const {rootMm,segments}=motionResidual(target,points);
    Object.assign(row,{accepted,gates,footErrorMm,rootMm,segments,points,knee,checks,fixedMarginMm,movingMarginMm,
     fixedProxyMargins:fixedMargins,activeBounds:candidate.fit.activeBounds,
     solver:{score:candidate.fit.score,iterations:candidate.fit.iterations,
      fixedMarginMm:candidate.fit.fixedMarginMm,movingMarginMm:candidate.fit.worst}});
    row.targetPelvisDepthMm=(targets[0].rootTarget[1]-target.rootTarget[1])*1000;
    row.rigPelvisDepthMm=(rows[0].points.pelvis[1]-points.pelvis[1])*1000;
    if(pelvisRotation){
     const orientation=rotationQuaternion(pelvisRotation);
     row.targetPelvisDeltaQuaternionXYZW=orientation.toArray();
     row.targetPelvisAngleDeg=orientation.angleTo(new THREE.Quaternion())/rad;
    }
    rigFrames.push({t:target.t,phase:target.phase,markers:Object.fromEntries(
     Object.entries(points).map(([role,position])=>[role,{position}])
    )});
    retargetStates.push({t:target.t,phase:target.phase,r:pose.r,accepted});
    if(!accepted)row.reason=Object.keys(gates).filter(name=>!gates[name]).join(", ");
    await recordFrame(row);
    if(!accepted)break;
    if(pelvisMarkerTrajectory){
     pelvisMarkerTrajectory.frames.push({t:target.t,markers:virtualPositions(pose.r)});
    }
    previous=v;previousBalance=checks.balance;
    await new Promise(resolve=>setTimeout(resolve,0));
   }
   if(pelvisRotations&&pelvisMarkerTrajectory.frames.length){
    const exported=pelvisMarkerTrajectory.frames.map(({markers})=>({markers:Object.fromEntries(
     virtualMarkers.markerOrder.map((name,i)=>[name,{position:markers[i]}])
    )}));
    const rotations=pelvisRotationTargets(THREE,exported,virtualMarkers.markerOrder,virtualPositions(initialPose.r));
    for(const [i,rotation] of rotations.entries()){
     const actual=rotationQuaternion(rotation),target=rotationQuaternion(pelvisRotations[i]);
     rows[i].actualPelvisDeltaQuaternionXYZW=actual.toArray();
     rows[i].pelvisOrientationErrorDeg=actual.angleTo(target)/rad;
    }
   }
   for(const side of sideNames){
    const source=shankInclinationChanges(asSide(sourceFrames,side)),rig=shankInclinationChanges(asSide(rigFrames,side));
    for(const [i,sample] of rig.entries()){
     const referenceDeg=source[i].changeDeg,rigDeg=sample.changeDeg;
     rows[i].shank??={};
     rows[i].shank[side]={referenceDeg,rigDeg,errorDeg:referenceDeg===null||rigDeg===null?null:rigDeg-referenceDeg};
    }
   }
   retargetReport={
    kind:reference.smoke?"synthetic CT round trip":reference.kind,
    trialId:reference.trialId,displacementScale:reference.displacementScale,stepDurationS:reference.stepDurationS,
    sourceFrameCount:targets.length,untestedTimestamps:targets.slice(rows.length).map(target=>target.t),rows,
    trackPelvisOrientation,pelvisMarkerTrajectory,
    cycle:playback?.summarizeReferenceCycle(sourceFrames,rows),
    balanceReserveObjective:{targetMm:balanceReserveTargetMm,weight:balanceReserveWeight,
     recovery:{targetMm:balanceRecoveryReserveMm,weight:balanceRecoveryWeight}},
    ...(reference.smoke?{smokeFrameCount,probeFrameCount}:null)
   };
  }
  const states=[],stepAttempts=[],motionSpec={targetKneeDeg:45,kneeStepDeg:2.5,retryStepDeg:1.25,leanStepMaxDeg:3,rootStepMaxMm:[20,18,5],maxLandmarkMm:5,allProxyMarginsNonnegative:true,standingSource:selectedSource,ascent:"independent return solve from last accepted descent pose with the same support targets; full cycle still requires the target knee excursion"};
  let prev=initial.slice(),previousBalance=initialChecks.balance,progress=0,acceptedProgressDeg=0;
  function checkPose(v,knee,sol,phase,delta,returnsToInitial=false){
   const p=poseVector(v.slice(0,13),knee,v[13]),checks=inspect(p.r,p.legs),depth=(stand.y-p.root[1])*1000;
   const landmarkPass=checks.crossHits.length===0&&sideNames.every(s=>{const l=checks.legs[s];return l.hipAllowed&&!l.hits.length&&l.maxLandmarkErrorMm<=5});
   const balanceOK=checks.balance.nominal.marginMm>=0,robustOK=checks.balance.worstMarginMm>=0;
   const fixedSupportMarginMm=Math.min(...checks.balance.proxies.map(proxy=>margin(fixedSupportPolygon,vec(proxy.point))));
   const prior=results.findLast(frame=>frame.diagnosticPass),dir=phase==="ascent"?-1:1,progression=!prior||dir*(depth-prior.depthMm)>=-1;
   const result={frame:results.length+1,phase,kneeTargetDeg:knee,depthMm:depth,pelvisBackMm:(stand.x-p.root[0])*1000,pelvisLateralMm:(p.root[2]-stand.z)*1000,trunkLeanDeg:v[13],parameters:p.legs,solver:sol,...checks,landmarkPass,balanceProxyPass:balanceOK,robustProxyPass:robustOK,fixedSupportMarginMm,progression,deltaKneeDeg:delta,returnsToInitial,deltaLeanDeg:prior?v[13]-prior.trunkLeanDeg:0,diagnosticPass:landmarkPass&&robustOK&&progression};
   return {p,result,v};
  }
  function append(c){results.push(c.result);states.push(c.p.r);if(c.result.diagnosticPass){prev=c.v.slice();previousBalance=c.result.balance}}
  append(checkPose(initial,frozen.knee,{v:frozen.v,max:Math.max(...sideNames.map(s=>initialChecks.legs[s].maxLandmarkErrorMm)),score:0},"standing",0));
  function leveledMotionSeed(knee,previous){
   const translation=new THREE.Vector3(),legs={};
   for(const [i,side] of sideNames.entries()){
    const offset=3+i*5;
    const solved=levelLeg(side,knee[side],previous[offset+3],previous[offset+4]);
    legs[side]=solved.p;
    for(const [j,point] of solved.points.entries())
     translation.add(contexts[side].targets[j].clone().sub(vec(point)));
   }
   // A shared root translation matches the mean of the planted targets.
   // solveMotion projects this seed into the existing per-step joint bounds.
   return [...flatten(translation.multiplyScalar(1000/6).toArray(),legs),previous[13]];
  }
  function tryStep(target,delta,phase){
   const knee={r:frozen.knee.r+target,l:frozen.knee.l+target},direction=phase==="ascent"?-1:1;
   const seeds=[prev.slice(),prev.slice(),prev.slice()];
   seeds[1][0]-=5*direction;seeds[1][1]-=3*direction;seeds[1][13]+=delta*direction*.45;
   for(const j of [3,8])seeds[2][j]+=delta*direction*.5;
   for(const j of [6,11])seeds[2][j]+=delta*direction*.4;
   const evaluateSeed=(seed,penalty)=>solveMotion(knee,seed,prev,previousBalance,initial,target,delta,direction,penalty);
   const toCandidate=s=>checkPose(s.v,knee,{...s,v:s.v.slice(0,13)},phase,delta);
   const candidates=seeds.map(seed=>evaluateSeed(seed,0)).filter(Boolean).map(toCandidate);
   // A least-squares fit can sacrifice one landmark while improving the other five.
   // Recover that step under the same geometry, progression and balance gates.
   // Target a 10% buffer inside the 5 mm limit so a soft penalty can cross the gate.
   // Use this only when the ordinary fit fails.
   if(!candidates.some(c=>c.result.diagnosticPass)){
    const eligible=candidates.filter(c=>c.result.robustProxyPass&&c.result.progression&&
     !c.result.crossHits.length&&sideNames.every(s=>c.result.legs[s].hipAllowed&&!c.result.legs[s].hits.length));
    let bestSupport=eligible.sort((a,b)=>a.result.solver.max-b.result.solver.max)[0];
    for(const penalty of [8,32,128]){
     if(!bestSupport)break;
     const next=evaluateSeed(bestSupport.v,penalty);
     if(!next)break;
     const candidate=toCandidate(next);
     candidates.push(candidate);
     if(candidate.result.diagnosticPass)break;
     if(candidate.result.solver.max<bestSupport.result.solver.max)bestSupport=candidate;
    }
    if(!candidates.some(c=>c.result.diagnosticPass)){
     const planted=evaluateSeed(leveledMotionSeed(knee,prev),32);
     if(planted)candidates.push(toCandidate({...planted,seedKind:"leveled-foot"}));
    }
   }
   const bounds=candidates[0]?.result.solver.bounds;
   if(phase==="ascent"&&Math.abs(target)<1e-8&&bounds?.every(([lo,hi],j)=>initial[j]>=lo-1e-8&&initial[j]<=hi+1e-8)){
    // Close the loop exactly only when the original standing pose is reachable
    // within this step's existing motion bounds and passes the same gates.
    const max=Math.max(...sideNames.map(s=>initialChecks.legs[s].maxLandmarkErrorMm));
    candidates.push(checkPose(initial,knee,{v:initial.slice(0,13),score:null,max,bounds},phase,delta,true));
   }
   candidates.sort((a,b)=>Number(b.result.diagnosticPass)-Number(a.result.diagnosticPass)||
    Number(b.result.returnsToInitial)-Number(a.result.returnsToInitial)||a.result.solver.score-b.result.solver.score);
   const best=candidates[0];
   stepAttempts.push({phase,target,delta,alternatives:candidates.map(c=>({pass:c.result.diagnosticPass,landmark:c.result.landmarkPass,robust:c.result.robustProxyPass,progression:c.result.progression,contactPenalty:c.result.solver.contactPenalty,seedKind:c.result.solver.seedKind,returnsToInitial:c.result.returnsToInitial,max:c.result.solver.max,worst:c.result.balance.worstMarginMm,lean:c.result.trunkLeanDeg,depth:c.result.depthMm,score:c.result.solver.score}))});
   console.log("SQUAT STEP "+JSON.stringify({phase,target,delta,best:stepAttempts.at(-1).alternatives[0]??null}));
   return best;
  }
  if(results[0].diagnosticPass){
   for(const phase of ["descent","ascent"]){
    if(phase==="ascent"&&progress<=1e-8)break;
    const direction=phase==="descent"?1:-1;
    while(direction*(progress-(phase==="descent"?45:0))<-1e-8){
     let delta=Math.min(2.5,Math.abs((phase==="descent"?45:0)-progress)),target=progress+direction*delta,c=tryStep(target,delta,phase);
     if(!c?.result.diagnosticPass&&delta>1.25+1e-8){delta=1.25;target=progress+direction*delta;c=tryStep(target,delta,phase)}
     if(!c)break;
     append(c);if(!c.result.diagnosticPass)break;
     progress=target;if(phase==="descent")acceptedProgressDeg=progress;
     await new Promise(r=>setTimeout(r,0));
    }
   }
  }
  const descentComplete=acceptedProgressDeg>=motionSpec.targetKneeDeg-1e-8;
  const returnedToStart=results.at(-1).returnsToInitial&&results.at(-1).diagnosticPass;
  const cycleComplete=descentComplete&&returnedToStart;
  const overlay=new THREE.GridHelper(1.4,14,0x64748b,0x334155);overlay.position.set(0,floorY,0);scene.add(overlay);
  try{
   $("#sequence").value=model.reference;choose();$("#region").value="all";$("#links").checked=false;
   function capturePose(r,prefix){
    rigDeltaModel=(m,f,skipKnee=false,skipHip=false)=>m===model&&f===ref&&!skipKnee&&!skipHip?r:original(m,f,skipKnee,skipHip);
    try{
     visibility();apply(0);
     for(const o of meshes.filter(o=>o.isMesh&&o.userData.group==="CTLower"))world(o,r).decompose(o.position,o.quaternion,o.scale);
     const views=playback?.referencePlaybackViews??[
      {name:"front",offset:[2.5,.10,0]},
      {name:"side",offset:[0,.10,2.5]},
      {name:"oblique",offset:[1.8,.15,1.8]}
     ];
     for(const {name,offset} of views){
      orbit.target.set(0,-.10+stand.y,0);camera.position.copy(orbit.target).add(vec(offset));orbit.update();
      pictures.push(reportImage(prefix+"-"+name+".jpg"));
     }
    }finally{rigDeltaModel=original;apply(0)}
   }
   const acceptedIndices=phase=>results.flatMap((frame,i)=>frame.phase===phase&&frame.diagnosticPass?[i]:[]);
   const descent=acceptedIndices("descent"),ascent=acceptedIndices("ascent");
   const selection=[0,descent[Math.floor(descent.length/2)],descent.at(-1),results.findIndex(x=>!x.diagnosticPass),
    ascent[Math.floor(ascent.length/2)],states.length-1];
   for(const i of [...new Set(selection.filter(i=>Number.isInteger(i)&&i>=0))].sort((a,b)=>a-b)){
    capturePose(states[i],"squat-"+String(i+1).padStart(2,"0"));
    captures.push({frame:i+1,phase:results[i].phase,depthMm:results[i].depthMm,diagnosticPass:results[i].diagnosticPass});
   }
   if(retargetReport)for(const i of new Set([
    0,reference.smoke?1:retargetStates.findIndex(item=>item.phase==="bottom"),
    retargetStates.findLastIndex(item=>item.accepted),retargetStates.length-1
   ])){
    if(retargetStates[i])capturePose(retargetStates[i].r,"reference-"+String(i+1).padStart(2,"0"));
   }
   if(retargetReport?.cycle?.complete)for(const [i,state] of retargetStates.entries()){
    capturePose(state.r,playback.referencePlaybackPrefix(i));
    await new Promise(resolve=>setTimeout(resolve,0));
   }
  }finally{scene.remove(overlay);overlay.geometry.dispose();overlay.material.dispose()}
  const prefix=results.findIndex(x=>!x.diagnosticPass),last=prefix<0?results.length-1:prefix-1;
  const summaries=Object.fromEntries(sideNames.map(s=>[s,{maxLandmarkErrorMm:Math.max(...results.map(x=>x.legs[s].maxLandmarkErrorMm)),maxSlideMm:Math.max(...results.flatMap(x=>x.legs[s].landmarkSlideMm)),hitFrames:results.filter(x=>x.legs[s].hits.length).length,hipBlockedFrames:results.filter(x=>!x.legs[s].hipAllowed).length,angles:Object.fromEntries(Object.keys(results[0].legs[s].angles).map(k=>[k,[Math.min(...results.map(x=>x.legs[s].angles[k])),Math.max(...results.map(x=>x.legs[s].angles[k]))]]))}]));
  visibility();fit();return {method:"Compare run #38 baseline with reserve-constrained stance variants using short fixed-target motion probes; coupled 14-variable lower-body and trunk optimizer, prescribed knee progression to 45 degrees in 2.5-degree steps with 1.25-degree retry, all three illustrative mass proxies inside support hull, explicit per-step continuity bounds, 5 mm landmark engineering criterion with per-point violation recovery after a failed motion fit. Return independently from the last accepted descent pose; a partial descent and return do not count as a full cycle. 102 same-leg and 441 cross-leg pairs, hip limits. No floor sole, balance or load proof, no production change.",floorY,standing:{...stand,knee:standing.knee,jointOptimized:true},motionSpec,stepAttempts,acceptedProgressDeg,descentComplete,returnedToStart,cycleComplete,reserveAttempts:reserveAttempts.map(x=>({source:x.source,reserve:x.reserve,widthMm:x.widthMm,ok:x.ok,balanceOK:x.balanceOK,maxMm:x.maxMm,worstMarginMm:x.checks.balance.worstMarginMm,geometryFailures:[...x.checks.crossHits,...sideNames.flatMap(side=>{const leg=x.checks.legs[side];return [...(leg.hipAllowed?[]:[side+" hip"]),...leg.hits]})],angles:x.angles,kneeForwardMm:x.checks.balance.legs.map(l=>l.kneeForwardMm)})),reserveProbes,selectedSource,leveledShankReach,solePlaneSensitivity,jointAttempts:jointAttempts.map(x=>({widthGoal:x.widthGoal,yawGoal:x.yawGoal,widthMm:x.pair.widthMm,ok:x.ok,balanceOK:x.balanceOK,marginMm:x.checks.balance.nominal.marginMm,worstMarginMm:x.checks.balance.worstMarginMm,maxMm:x.sol.max,knee:x.knee,lean:x.lean,variables:x.variables,angles:Object.fromEntries(sideNames.map(s=>[s,x.checks.legs[s].angles]))})),extensions:Object.fromEntries(sideNames.map(s=>[s,contexts[s].extension])),groundCandidates:groundCandidates.slice(0,12),diagnostics,pairStats,standingAttempts:attempts,frames:results,summaries,crossHitFrames:results.filter(x=>x.crossHits.length).length,acceptedPrefixFrames:last+1,acceptedDepthMm:last>=0?Math.max(...results.slice(0,last+1).map(x=>x.depthMm)):null,captures,pictures,retargetReport};
 }finally{
  for(const s of sideNames){hipQueries[s].dispose();for(const g of contexts[s].gs.values()){g.boundsTree=null;g.dispose()}}
 }
};
