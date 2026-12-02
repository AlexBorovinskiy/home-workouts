function contact(regions, matrices, compression, floorY=0) {
  if(!Number.isFinite(floorY)) throw Error("floor");
  const point=(m,p)=>[0,1,2].map(i=>m[i]*p[0]+m[i+4]*p[1]+m[i+8]*p[2]+m[i+12]);
  return regions.map(r=>{
    const m=matrices[r.bone], c=compression[r.id]??0;
    if(!m||m.length!==16||!m.every(Number.isFinite)||!Number.isFinite(c)||c<0||c>r.maxCompression||!Number.isFinite(r.thickness)||r.thickness<0||!Number.isFinite(r.maxCompression)||r.maxCompression<0||r.maxCompression>=1||!r.normal.every(Number.isFinite)||Math.abs(Math.hypot(...r.normal)-1)>1e-8||!r.vertices.length||r.vertices.some(p=>p.length!==3||!p.every(Number.isFinite))) throw Error("invalid region "+r.id);
    const bone=r.vertices.map(p=>point(m,p));
    const soft=r.vertices.map(p=>point(m,p.map((v,i)=>v+r.normal[i]*r.thickness*(1-c))));
    const stats=pts=>{const gaps=pts.map(p=>p[1]-floorY);return {gaps,min:Math.min(...gaps),penetrationCount:gaps.filter(g=>g< -1e-9).length,penetrationDepth:Math.max(0,-Math.min(...gaps))}};
    return {id:r.id,boneId:r.bone,compression:c,remainingThickness:r.thickness*(1-c),bone,soft,boneStats:stats(bone),softStats:stats(soft)};
  });
}

function fixture(){
 const regions=["heel","mt1","mt5"].map((id,i)=>({id,bone:id,normal:[0,-1,0],vertices:[[-.01,0,-.01],[.01,0,-.01],[.01,0,.01],[-.01,0,.01],[0,0,0]],thickness:.02,maxCompression:.5}));
 const poses=[0,.25,.5,.25,0].map((c,i)=>({id:i,time:i*.25,compression:Object.fromEntries(regions.map(r=>[r.id,c])),matrices:Object.fromEntries(regions.map((r,j)=>[r.bone,[0,0,-1,0,0,1,0,0,1,0,0,0,.1,.02*(1-c),j*.1,1]]))}));
 return {provenance:"SYNTHETIC ONLY; arbitrary dimensions, not donor or force data",units:"m",up:"Y",matrixConvention:"column-major local-to-world",floorY:0,regions,poses};
}

function verify(){
 const f=fixture(), before=JSON.stringify(f), rows=f.poses.map(p=>({...p,regions:contact(f.regions,p.matrices,p.compression)}));
 let n=0;const check=(v,msg)=>{if(!v)throw Error(msg);n++};
 for(const p of rows)for(const r of p.regions){check(Math.abs(r.softStats.min)<1e-9,"contact");check(r.softStats.penetrationCount===0,"penetration");check(r.remainingThickness>=.01&&r.remainingThickness<=.02,"bounds");check(Math.abs(r.boneStats.min-r.remainingThickness)<1e-9,"paired");}
 check(JSON.stringify(f)===before,"mutation");
 check(JSON.stringify(rows[0].regions)===JSON.stringify(rows.at(-1).regions),"closure");
 const p=f.poses[0], zero=f.regions.map(r=>({...r,thickness:0}));check(contact(zero,p.matrices,{}).every(r=>JSON.stringify(r.bone)===JSON.stringify(r.soft)),"zero");
 let rejected=false;try{contact(f.regions,p.matrices,{heel:.6})}catch{rejected=true}check(rejected,"reject");
 const shifted=JSON.parse(JSON.stringify(p.matrices));shifted.heel[13]-=.003;check(Math.abs(contact(f.regions,shifted,{} )[0].softStats.penetrationDepth-.003)<1e-9,"negative control");
 check(JSON.stringify(rows)===JSON.stringify(f.poses.map(p=>({...p,regions:contact(f.regions,p.matrices,p.compression)}))),"determinism");
 return {assertions:n,fixture:f,rows};
}

export {contact, fixture, verify};
