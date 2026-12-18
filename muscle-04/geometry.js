// Additional contours are generated once in a local bone frame by profiles.py.
// The same indexed positions drive the browser, sections and collision screen.
function makeLoft(T, sections) {
  const count=sections.length-1, tip=(count-1)*32+1;
  const positions=new Float32Array((tip+1)*3);
  const uv=new Float32Array((tip+1)*4);
  const local=new Float64Array(positions.length);
  const indices=[], geometry=new T.BufferGeometry();
  const at=(i,j)=>1+(i-1)*32+(j%32);
  for(let i=0;i<=count;i++) {
    const section=sections[i];
    if(!i||i===count) {
      const v=i?tip:0;
      local.set(section.local,3*v);
      uv.set([1,0,i/count,section.tint],4*v);
      continue;
    }
    for(let j=0;j<32;j++) {
      const a=at(i,j), b=at(i,j+1), theta=j*Math.PI/16;
      local.set(section.ring[j],3*a);
      uv.set([Math.cos(theta),Math.sin(theta),i/count,section.tint],4*a);
      if(i===1) indices.push(0,b,a);
      if(i===count-1) indices.push(a,b,tip);
      else {
        const c=at(i+1,j), d=at(i+1,j+1);
        indices.push(a,b,c,c,b,d);
      }
    }
  }
  const pos=new T.BufferAttribute(positions,3).setUsage(T.DynamicDrawUsage);
  geometry.setAttribute('position',pos);
  geometry.setAttribute('fibre',new T.BufferAttribute(uv,4));
  geometry.setIndex(indices);
  const centers=sections.map(()=>new T.Vector3()), work=new T.Vector3();
  function update(matrices) {
    const m=matrices[sections[0].body];
    for(let i=0;i<sections.length;i++) centers[i].fromArray(sections[i].local).applyMatrix4(m);
    for(let k=0;k<local.length;k+=3) work.fromArray(local,k).applyMatrix4(m).toArray(positions,k);
    pos.needsUpdate=true;
    geometry.computeVertexNormals();
    geometry.computeBoundingSphere();
  }
  return {geometry,update,centers,controls:centers,count};
}

// Coordinates on a common elliptical cap in lateral/posterior order.
// The three closing faces tile the proximal face of the display tendon.
// Their layout is a drawing convention, not subtendon anatomy or force shares.
function capPoints(id) {
  const ring=[];
  function arc(first,last) {
    for(let j=first;j<last;j++) {
      const clean=x=>Math.abs(x)<1e-12 ? 0:x;
      ring.push([clean(Math.cos(j*Math.PI/16)),clean(Math.sin(j*Math.PI/16))]);
    }
  }
  function edge(z,x,dz,dx,n) {
    for(let j=0;j<n;j++)ring.push([z+dz*j/n,x+dx*j/n]);
  }
  if(id==='achilles') arc(0,32);
  if(id==='gastroc_med') {arc(8,16);edge(-1,0,1,0,12);edge(0,0,0,1,12);}
  if(id==='gastroc_lat') {arc(0,8);edge(0,1,0,-1,12);edge(0,0,1,0,12);}
  if(id==='soleus') {arc(16,32);edge(1,0,-2,0,16);}
  const offset={gastroc_med:25,gastroc_lat:3,soleus:16,achilles:0}[id];
  return ring.slice(offset).concat(ring.slice(0,offset));
}

function withJunction(T,layer,id,part) {
  const {geometry,centers,count,controls}=part;
  const tendon=id==='achilles', baseUpdate=part.update;
  const coords=capPoints(id);
  const [width,depth]=layer.rimRadiiM; // v1 standing ring, semi-axes in metres
  const pos=geometry.attributes.position, buf=pos.array;
  const at=(i,j)=>3*(1+32*(i-1)+j);
  const lateral=new T.Vector3(), posterior=new T.Vector3(), p=new T.Vector3(), target=new T.Vector3();
  const center=new T.Vector3();
  const rim=coords.map(()=>new T.Vector3()), normal=new T.Vector3();
  const capIndex=tendon?1:count-1;
  function update(matrices) {
    baseUpdate(matrices);
    const join=controls[tendon?0:controls.length-1];
    lateral.fromArray(layer.lateralLocal).transformDirection(matrices.tibia).multiplyScalar(width);
    posterior.fromArray(layer.posteriorLocal).transformDirection(matrices.tibia).multiplyScalar(depth);
    center.set(0,0,0);
    for(let j=0;j<32;j++) {
      const [z,x]=coords[j];
      rim[j].copy(join).addScaledVector(lateral,z).addScaledVector(posterior,x);
      center.add(rim[j]);
    }
    if(tendon) center.copy(join);
    else center.multiplyScalar(1/32);
    // The label/control remains the common join. A cap centre is a mesh
    // vertex only, never a new path node. Use exactly the same rim on both sides.
    center.toArray(buf,tendon?0:buf.length-3);
    centers[tendon?0:count].copy(center);
    const start=tendon?7:count-9;
    for(let i=capIndex;i!==start;i+=tendon?1:-1) {
      const u=(i-start)/(capIndex-start);
      centers[i].lerpVectors(centers[start],center,u);
      for(let j=0;j<32;j++) {
        p.fromArray(buf,at(start,j));
        target.lerpVectors(p,rim[j],u);
        if(i===capIndex) target.copy(rim[j]);
        target.toArray(buf,at(i,j));
      }
    }
    pos.needsUpdate=true;
    geometry.computeVertexNormals();
    // Use one analytical side normal along the common exterior rim. The
    // closing caps belong to independent meshes and should not bevel the rim.
    const attr=geometry.attributes.normal;
    for(let j=0;j<32;j++) {
      const [z,x]=coords[j];
      if(z*z+x*x < .999999) continue;
      normal.copy(lateral).multiplyScalar(z/(width**2))
        .addScaledVector(posterior,x/(depth**2)).normalize();
      attr.setXYZ(at(capIndex,j)/3,normal.x,normal.y,normal.z);
    }
    attr.needsUpdate=true;
    geometry.computeBoundingSphere();
  }
  return {...part,update,capIndex};
}

function makeSkin(T,layer,id,baseline=false) {
  const sections=layer.profiles[id];
  if(sections[1].ring) {
    if(baseline) throw new Error('Layer absent from MUSCLE-03');
    return makeLoft(T,sections);
  }
  const base=makeLegacySkin(T,layer,id);
  const shared=id==='achilles'||layer.shared.achilles.members.includes(id);
  return shared && !baseline ? withJunction(T,layer,id,base) : base;
}
