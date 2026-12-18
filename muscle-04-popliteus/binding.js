// Build a separate, disposable instance. Real tibia/fibula matrices nearly
// coincide in c06. A distinct translation is needed to catch a wrong owner.
() => {
  const {layer,frames,bodies}=JSON.parse(document.getElementById('model').textContent);
  layer.profiles=JSON.parse(document.getElementById('popliteus').textContent).profiles;
  const T=window.THREE, part=makeSkin(T,layer,'popliteus');
  const m=Object.fromEntries(bodies.map((k,i)=>[k,new T.Matrix4().fromArray(frames[154].matrices[i])]));
  const run=()=>{
    part.update(m);
    if(!part.geometry.attributes.normal.array.every(Number.isFinite)) throw Error('nonfinite normal');
    return part.geometry.attributes.position.array.slice();
  };
  const ref=run();
  for (const [i,body] of bodies.entries()) {
    if(body==='tibia') continue;
    m[body].elements[12]+=.025*(1+i);
    if(!run().every((n,k)=>n===ref[k])) throw Error('POP depends on '+body);
  }
  m.tibia.elements[12]+=.010;
  const trial=run();
  let error=0;
  trial.forEach((v,k)=>{error=Math.max(error,Math.abs(v-ref[k]-(k%3===0?.01:0)));});
  if(error>1e-7) throw Error('POP did not follow the tibia');
  return {otherBodies:bodies.length-1,shiftedVertices:ref.length/3,maxErrorM:error};
}
