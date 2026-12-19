// Playwright page function. Use the actual range/next controls and the public inspection API.
async ({time,action,first,reference}) => {
  const el = id => document.getElementById(id);
  const check = (b,msg) => { if(!b) throw Error(msg); };
  const same = (a,b) => JSON.stringify(a)===JSON.stringify(b);
  const bytes = x => new Uint8Array(x.buffer,x.byteOffset,x.byteLength);
  const b64 = x => {
    let s='';
    for(let i=0;i<x.length;i+=8192) s+=String.fromCharCode(...x.subarray(i,i+8192));
    return btoa(s);
  };
  const hash = async parts => {
    const dst=new Uint8Array(parts.reduce((n,v)=>n+v.byteLength,0));
    let n=0;
    for(const v of parts){dst.set(v,n);n+=v.byteLength;}
    return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',dst)),
                      x=>x.toString(16).padStart(2,'0')).join('');
  };
  const txt = v => new TextEncoder().encode(JSON.stringify(v));
  if(action==='next') el('next').click();
  if(action==='slider') {
    el('seek').value=String(time);
    el('seek').dispatchEvent(new Event('input'));
  }
  const a=getMuscle04State(true);
  check(!a.playing && a.time===time, 'clock mismatch '+a.time+' / '+time);
  const samples = {[a.version]:a};
  if(!reference) {
    for(const id of (a.version==='v5.3'?['before','deform']:['before','after'])) {
      el(id).click();
      const b=getMuscle04State(true);
      for(const key of ['time','index','alpha','matrices','meshIds','camera','projection','zoom','cameraTarget',
          'cameraQuaternion','selected','full','nearJoin','nearKnee','showNames','ghost','playing','loop',
          'speed','septum','triangles'])
        check(same(a[key],b[key]),'changed on switch '+key);
      samples[b.version]=b;
    }
    check(samples.C && samples['v5.3'] && samples['B+POP'],'three tracks');
  }
  const pop=samples['B+POP'];
  const {time:t,index,alpha,meshIds,matrices,camera,cameraTarget,cameraQuaternion,zoom,projection,triangles}=pop;
  const scene={time:t,index,alpha,meshIds,matrices,camera,cameraTarget,cameraQuaternion,zoom,projection,triangles};
  check(pop.layers.length===13 && meshIds.length===21 && triangles>0, 'scene');
  const topology=[],orig=[txt(scene)],extra={},faces={},raw={},final={},lock=[];
  for(let i=0;i<13;++i) {
    const p=pop.layers[i], k=p.id;
    check(p.visible && p.opacity===1 && p.position.every(Number.isFinite),'base '+k);
    const ix=bytes(new Int32Array(p.index)), v=bytes(new Float32Array(p.position));
    topology.push(ix);
    orig.push(txt([k,p.status,p.controls,p.capIndex]),ix,v);
    if(reference) continue;
    const c=samples.C.layers[i], out=samples['v5.3'].layers[i];
    for(const m of [c,out]) check(m.id===k && m.visible && m.opacity===1 &&
      m.position.every(Number.isFinite) && same(m.status,p.status) && m.capIndex===p.capIndex &&
      m.index.length===p.index.length && m.index.every((x,j)=>x===p.index[j]),'wiring '+k);
    if(first) faces[k]=b64(ix);
    check(same(c.controls,out.controls),'changed controls '+k);
    if (['soleus','achilles','gastroc_med','gastroc_lat'].includes(k)) {
      raw[k]=b64(bytes(new Float32Array(c.position)));
      if(k.startsWith('gastroc_')) {
        check(c.capNormals.length===99 && same(c.capNormals,out.capNormals),'rim normals');
        final[k]=b64(bytes(new Float32Array(out.position)));
      } else {
        check(out.position.every((x,j)=>Object.is(x,c.position[j])),'SOL/ACH');
      }
    } else {
      check(same(p.controls,c.controls) && p.position.every((x,j)=>Object.is(x,c.position[j]) &&
            Object.is(x,out.position[j])), 'changed old layer '+k);
      extra[k]=b64(v);
    }
  }
  const common={pop:await hash(orig), topology:await hash(topology), names:pop.layers.map(x=>x.id)};
  return reference ? common : {common,scene,faces,extra,raw,final};
}
