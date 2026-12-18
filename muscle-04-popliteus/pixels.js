// Compare actual WebGL colour buffers, excluding DOM annotations.
// Read immediately after each draw. Return checksums and counts only.
async ({time,source}) => {
  const el=id=>document.getElementById(id);
  const gl=document.querySelector('#stage canvas').getContext('webgl2');
  const w=gl.drawingBufferWidth,h=gl.drawingBufferHeight;
  const check=(ok,s)=>{if(!ok)throw Error(s);};
  function capture(){
    const s=getMuscle04State();
    const data=new Uint8Array(w*h*4);
    gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,data);
    check(gl.getError()===gl.NO_ERROR && data.some(x=>x!==0),'empty or invalid framebuffer');
    const {camera,cameraTarget,cameraQuaternion,zoom,projection,matrices,time,index,alpha}=s;
    return {data,pose:JSON.stringify({camera,cameraTarget,cameraQuaternion,zoom,projection,matrices,time,index,alpha})};
  }
  async function digest(s) {
    const bytes=new Uint8Array(await crypto.subtle.digest('SHA-256',s.data));
    return {pose:s.pose,hash:Array.from(bytes).join('-')};
  }
  check(getMuscle04State().version==='B+','expected original track');
  const slider=el('seek');
  slider.value=String(time);
  slider.dispatchEvent(new Event('input'));
  const original=capture();
  if(source)return await digest(original);
  el('after').click();
  const pop=capture();
  el('before').click();
  const again=capture();
  check(pop.pose===original.pose && again.pose===original.pose,'camera/pose mismatch');
  check(original.data.every((v,i)=>again.data[i]===v),'pixels changed after return to B+');
  const a=new Uint32Array(original.data.buffer),b=new Uint32Array(pop.data.buffer);
  let delta=0;
  for(let i=0;i<a.length;i++)if(a[i]!==b[i])delta++;
  check(delta>0,'POP is invisible');
  return {baseline:await digest(original),after:await digest(pop),delta};
}
