// Test only, evaluated by Playwright. No replacement of playback, skeleton, clock or WebGL.
() => {
  const byId=id=>document.getElementById(id);
  const {bodies,meshes,frames,layer}=JSON.parse(byId('model').textContent);
  const T=window.THREE, names=layer.shared.achilles.members;
  const chain=new Set([...names,'achilles']);
  const stock=Object.fromEntries(Object.keys(layer.profiles).map(k=>[k,makeSkin(T,layer,k)]));
  const ok=(x,why)=>{if(!x) throw Error(why);};
  const same=(x,y)=>x.length===y.length && x.every((a,i)=>a===y[i]);
  const encode=values=>{
    const bytes=new Uint8Array(values.buffer,values.byteOffset,values.byteLength);
    let s='';
    for(let i=0;i<bytes.length;i+=8192) s+=String.fromCharCode(...bytes.subarray(i,i+8192));
    return btoa(s);
  };
  function seek(t) {
    const e=byId('seek');
    e.value=String(t);
    e.dispatchEvent(new Event('input',{bubbles:true}));
  }
  function volume(p,idx) {
    // Independent of profile areas. The first vertex is the recentering origin.
    const a=new T.Vector3(),b=a.clone(),c=a.clone(),o=a.clone().fromArray(p);
    let sum=0;
    for(let k=0;k<idx.length;k+=3) {
      a.fromArray(p,3*idx[k]).sub(o);
      b.fromArray(p,3*idx[k+1]).sub(o);
      c.fromArray(p,3*idx[k+2]).sub(o);
      sum+=a.dot(b.cross(c));
    }
    return sum/6;
  }
  function sample({t=null,key=null,pack=false,indices=false,freeze=false}={}) {
    if(key!==null && key>0) {
      // The HTML range may quantize long decimal times. Use the actual Next
      // button for an exact source key, from the preceding open interval.
      if(getMuscle04State().index!==key-1) {
        const prev=frames[key-1];
        seek(((prev.holdUntil??prev.t)+frames[key].t)/2);
      }
      byId('next').click();
    } else if(t!==null) seek(t);
    const s=getMuscle04State(true);
    const {profile,mode,source}=s.display;
    ok(mode==='C' && s.version==='v2-deform' && profile && s.layers.length===10,'mode C');
    ok(s.meshIds.every((id,k)=>id===meshes[k].id) && s.side==='R','mesh slots');
    ok(s.layers.every(p=>p.status.force==='none' && p.status.attachments==='synthetic' &&
       p.status.shape==='conditional_hull' && p.visible),'visible and conditional');
    ok(source===(s.alpha===0?'python-key':'interpolated-pose'),'profile source');
    const right=Object.fromEntries(bodies.map(b=>[b,s.matrices[meshes.findIndex(r=>r.body===b)]]));
    const matrices=Object.fromEntries(bodies.map(b=>[b,new T.Matrix4().fromArray(right[b])]));
    ok(meshes.every((m,i)=>same(s.matrices[i],right[m.body])),'body mapping');
    const result={t:s.time,index:s.index,alpha:s.alpha,source,profile,right,changed:{},positions:{},indices:{}};
    for(const part of s.layers) {
      const id=part.id, baseline=stock[id];
      baseline.update(matrices);
      ok(same(part.index,baseline.geometry.index.array),'topology '+id);
      if(pack) result.positions[id]=encode(new Float32Array(part.position));
      if(indices) result.indices[id]=encode(new Uint32Array(part.index));
      const original=baseline.geometry.attributes.position.array;
      if(!chain.has(id)){
        ok(same(part.position,original),'unexpected change outside chain '+id);
        continue;
      }
      const belly=profile.bellies[id];
      const points=belly ? belly.points : [profile.join,profile.heel];
      ok(part.controls.every((c,i)=>same(c,points[i])),'rendered controls '+id);
      ok(!belly || same(points.at(-1),profile.join),'shared joint '+id);
      const checkMesh=(frozen)=>{
        // Rebuild with actual world controls in the local tibia frame, as in
        // the interface proof. The negative control changes ONLY the radii.
        const inv=matrices.tibia.clone().invert();
        const guides=layer.profiles[id].map((g,i)=>({...g,body:'tibia',
          local:new T.Vector3(...points[i]).applyMatrix4(inv).toArray(),
          radii:belly && !frozen ? belly.radii[i] : g.radii}));
        const test=makeSkin(T,{...layer,profiles:{[id]:guides}},id,false);
        test.update(matrices);
        const p=test.geometry.attributes.position.array;
        const identical=same(part.position,p);
        const v=volume(p,part.index);
        test.geometry.dispose();
        return {identical,v};
      };
      const positive=checkMesh(false);
      ok(positive.identical,'live loft differs from refreshed radius reference '+id);
      const measurement={mesh:positive.v,baseline:volume(original,part.index),capIndex:part.capIndex};
      if(freeze && belly) {
        const bad=checkMesh(true);
        ok(!bad.identical,'frozen radii indistinguishable '+id);
        measurement.frozen=bad.v;
      }
      if(belly) {
        const label=byId('factor-'+id).value;
        ok(label===belly.scale.toFixed(4).replace('.',',')+'×','stale factor '+id);
      } else {
        const mm=1000*baseline.controls[0].distanceTo(baseline.controls[1]);
        measurement.rawMm=mm;
        ok(byId('ach-other').textContent==='B · '+mm.toFixed(2).replace('.',',')+' мм','comparison readout');
        const mmC=1000*new T.Vector3(...part.controls[0]).distanceTo(new T.Vector3(...part.controls[1]));
        ok(byId('ach-length').value===mmC.toFixed(2).replace('.',','),'tendon readout');
      }
      result.changed[id]=measurement;
    }
    return result;
  }
  function fingerprint() {
    // Runs unchanged on the original A/B ZIP too. Only local digests leave the page.
    const s=getMuscle04State(true);
    const bytes=s.layers.map(d=>new Uint8Array(new Float32Array([...d.position,...d.index]).buffer));
    const hashed=bytes.map(async b=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',b))));
    return Promise.all(hashed).then(hashes=>({hashes,version:s.version,matrices:s.matrices,
      ids:s.layers.map(d=>d.id),controls:s.layers.map(d=>d.controls),t:s.time,alpha:s.alpha}));
  }
  // Observe real requestAnimationFrame ticks. No stepping the browser clock.
  function watch() {
    window.playSamples=[];
    window.playError=null;
    function observe() {
      try {
        const {time,playing}=getMuscle04State();
        if(time>0 && time!==playSamples.at(-1)?.t) playSamples.push(sample());
        if(playing || time===0) requestAnimationFrame(observe);
      } catch(e) { window.playError=String(e); }
    }
    observe();
  }
  window.displayTest={seek,sample,watch,fingerprint};
}
