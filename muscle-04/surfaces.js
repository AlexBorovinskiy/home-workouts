// Run inside the actual offline page. Uses the embedded mesh function and keys.
// The sweep is a geometry test, separate from the rendered UI inputs in check.py.
() => {
  const {layer,frames,bodies}=JSON.parse(document.getElementById('model').textContent);
  const T=window.THREE, ids=Object.keys(layer.profiles);
  const parts=ids.map(id=>makeSkin(T,layer,id));
  const start=[],prev=[],report=[];
  const check=(yes,reason)=>{if(!yes)throw Error(reason);};
  function topology(g) {
    const edges=new Map();
    const idx=g.index.array;
    for (let i=0; i<idx.length; i+=3) for(let j=0;j<3;j++) {
      const a=idx[i+j],b=idx[i+(j+1)%3];
      const key=Math.min(a,b)*100000+Math.max(a,b);
      const [n,sign]=edges.get(key) || [0,0];
      edges.set(key,[n+1,sign+Math.sign(a-b)]);
    }
    return [...edges.values()].every(([n,sign])=>n===2&&sign===0);
  }
  const m={},v=()=>new T.Vector3();
  const a=v(),b=v(),c=v(),origin=v(),cross=v(),offset=v();
  for (let i=0;i<frames.length;i++) {
    bodies.forEach((body,k)=>m[body]=new T.Matrix4().fromArray(frames[i].matrices[k]));
    for (let j=0;j<parts.length;j++) {
      const part=parts[j], g=part.geometry, name=ids[j];
      part.update(m);
      const pos=g.attributes.position.array,idx=g.index.array;
      if(i===0) {
        check(topology(g),'open or inconsistent winding '+name);
        start[j]=pos.slice();prev[j]=pos.slice();
        report.push({name,triangles:idx.length/3,peakStepMm:0,folded:0,zeroArea:0,minimumSignedVolumePositive:true});
      }
      check(pos.every(Number.isFinite) && g.attributes.normal.array.every(Number.isFinite), 'finite mesh '+name);
      const r=report[j];
      let volume6=0;
      origin.copy(part.controls[0]);
      for(let k=0;k<pos.length;k+=3) {
        a.fromArray(pos,k);b.fromArray(prev[j],k);
        r.peakStepMm=Math.max(r.peakStepMm,a.distanceTo(b)*1000);
      }
      const last=pos.length/3-1;
      const axis=n=>part.centers[n===0 ? 0 : n===last ? part.count : Math.floor((n-1)/32)+1];
      for(let k=0;k<idx.length;k+=3) {
        const x=idx[k],y=idx[k+1],z=idx[k+2];
        a.fromArray(pos,3*x);b.fromArray(pos,3*y);c.fromArray(pos,3*z);
        offset.copy(a).add(b).add(c).sub(axis(x)).sub(axis(y)).sub(axis(z));
        cross.crossVectors(b.sub(a),c.sub(a));
        if (cross.lengthSq()===0) r.zeroArea++;
        // The finite transition has planar cap triangles. Orient those using
        // an interior axial point, not a radial direction in the cap plane.
        const onCap=part.capIndex && (name==='achilles'?x===0:z===last);
        if(onCap) offset.subVectors(a,part.centers[name==='achilles'?2:part.count-2]);
        if (offset.dot(cross)<0) r.folded++;
        volume6+=a.sub(origin).dot(cross);
      }
      check(volume6>0,'nonpositive volume '+name);
      if (i===frames.length-1) check(pos.every((n,k)=>n===start[j][k]),'return '+name);
      prev[j].set(pos);
    }
    const ach=parts[ids.indexOf('achilles')];
    const [join]=ach.controls;
    function rim(part) {
      const points=part.geometry.attributes.position.array;
      const first=1+(part.capIndex-1)*32;
      return Array.from({length:32},(_,j)=>Array.from(points.slice((first+j)*3,(first+j+1)*3)).join('/'));
    }
    const ring=new Set(rim(ach));
    check(ring.size===32,'finite rim');
    const matched=new Set();
    for (const id of layer.shared.achilles.members) {
      const part=parts[ids.indexOf(id)];
      check(part.controls.at(-1).equals(join),'shared joint');
      const span=rim(part).filter(x=>ring.has(x));
      check(span.length===(id==='soleus'?17:9),'rim span '+id);
      span.forEach(x=>matched.add(x));
    }
    check(matched.size===32,'incomplete common interface');
  }
  return report;
}
