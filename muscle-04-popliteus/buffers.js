// Playwright probe, not included in the private player. Read the buffers from
// the unmodified source page and both tracks of the delivered page.
async ({action, time, source, first, meshes}) => {
  const button = id => document.getElementById(id);
  if (action === 'next') button('next').click();
  if (action === 'seek') {
    const slider = button('seek');
    slider.value = String(time);
    slider.dispatchEvent(new Event('input'));
  }
  const check = (v, msg) => { if (!v) throw Error(msg); };
  const enc = new TextEncoder();
  const base64 = bytes => {
    let binary = '';
    for (let i=0; i<bytes.length; i+=8192)
      binary += String.fromCharCode(...bytes.subarray(i,i+8192));
    return btoa(binary);
  };
  const bytes = a => new Uint8Array(a.buffer,a.byteOffset,a.byteLength);
  const digest = async arrays => {
    const dst = new Uint8Array(arrays.reduce((n,a)=>n+a.length,0));
    let offset = 0;
    for (const a of arrays) {
      dst.set(a,offset);
      offset += a.length;
    }
    return base64(new Uint8Array(await crypto.subtle.digest('SHA-256',dst)));
  };
  const pack = s => {
    const {meshIds,matrices,index,time,alpha,playing,holdUntil,shared,septum,keyCount,side}=s;
    const {camera,cameraTarget,cameraQuaternion,projection,zoom,nearJoin,full,showNames,ghost}=s;
    const common = {meshIds,matrices,index,time,alpha,playing,holdUntil,shared,septum,keyCount,side,
                    camera,cameraTarget,cameraQuaternion,projection,zoom,nearJoin,full,showNames,ghost};
    const arrays = [enc.encode(JSON.stringify(common))], indices = [], vertices = [];
    let baseline;
    for (const [i,part] of s.layers.entries()) {
      const {id,controls,status,capIndex,triangles,position,index,visible,opacity}=part;
      check(visible && opacity===1 && position.every(Number.isFinite),'unexpected layer '+id);
      check(index.every(n=>Number.isInteger(n) && n>=0 && n<65536 && 3*n<position.length),
            'triangle index '+id);
      const ix = bytes(new Uint16Array(index));
      const xyz = bytes(new Float32Array(position));
      const description = {id,controls,status,capIndex,triangles,n:position.length};
      indices.push(ix);
      vertices.push(xyz);
      arrays.push(enc.encode(JSON.stringify(description)),ix,xyz);
      if (i===11) baseline = digest(arrays);
    }
    return {common, baseline, indices, vertices};
  };
  let s = getMuscle04State(true);
  if (source) {
    check(s.version==='B+' && s.layers.length===12,'original B+');
    return await pack(s).baseline;
  }

  // Alternate which track advances the clock. Toggle once at every sample.
  button(s.version==='B+' ? 'after' : 'before').click();
  const other = getMuscle04State(true);
  for (const key of ['index','time','alpha','playing','matrices','meshIds','zoom','camera',
                     'cameraQuaternion','cameraTarget','projection','loop','speed','nearJoin','nearKnee',
                     'full','showNames','ghost','selected','septum','holdUntil'])
    check(JSON.stringify(s[key])===JSON.stringify(other[key]),'changed on switch: '+key);
  const [before,after] = s.version==='B+' ? [s,other] : [other,s];
  check(before.version==='B+' && after.version==='B+POP' &&
        before.layers.length===12 && after.layers.length===13 && after.layers[12].id==='popliteus','track composition');
  const b = pack(before), plus = pack(after);
  check(await b.baseline === await plus.baseline,'different B+ buffers in the two tracks');
  const names = after.layers.map(x=>x.id);
  check(after.triangles-before.triangles===after.layers[12].triangles,
        'unexpected drawn triangle delta');
  return {
    baseline: await b.baseline, ...plus.common, names,
    topology: await digest(plus.indices), positions: await digest(plus.vertices),
    faces: first ? plus.indices.map(base64) : null,
    xyz: plus.vertices.map((buf,i)=>(first || meshes || i===12) ? base64(buf) : null)
  };
}
