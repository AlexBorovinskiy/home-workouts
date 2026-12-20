// Test helper. Inject in Playwright only, never package with the experiment.
// Read all real seek2 matrices at native seeks. The CPU sweep omits rasterization.
// Actual SwiftShader draws are checked in a separate pass with no draw suppression.
async options => {
  'use strict';
  const {clock, mode, raster}=options;
  const need=(ok,code)=>{if(!ok) throw Error(code);};
  const get=id=>document.getElementById(id);
  const control=get('shoulder-time');
  need(['reference','off','all'].includes(mode),'mode');
  need(!!control && !control.disabled,'seek disabled');
  if (mode==='reference') get('shoulder-other').click();
  else {
    get('m05-whole').click();
    get('m05-'+mode).click();
  }
  const proto=THREE.Scene.prototype;
  const orig=proto.onAfterRender;
  let camera,renderer,scene,draws=0,native;
  function observe(s,c) {
    camera=[c.matrixWorld,c.matrixWorldInverse,c.projectionMatrix,c.projectionMatrixInverse]
           .flatMap(m=>m.toArray());
    scene=s;
  }
  proto.onAfterRender=function(r,s,c) {
    orig.apply(this,arguments);
    if(s===this) {
      draws++;
      renderer=r;
      observe(s,c);
    }
  };
  const b=160*16;
  const words=b+64+7;
  const buffer=new Float64Array(words*clock.length);
  const keyed=new Float64Array(b*clock.filter(row=>row[1]).length);
  const digest=async data=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',data)),
        x=>x.toString(16).padStart(2,'0')).join('');
  const held=[];
  const firstShape=new Map(), heldShape=new Map(), moved=new Set();
  function checkLayer(t,i) {
    const layer=scene.children.filter(m=>m.name.startsWith('M05/'));
    if(mode==='reference') return need(layer.length===0,'extra reference mesh');
    need(layer.length===3 && layer.every(o=>o.visible===(mode==='all')),'overlay '+i);
    for (const o of layer) {
      const id=o.name.slice(4);
      const spec=window.M05_PRIVATE.fit.members.find(r=>r.id===id);
      const arr=o.geometry.getAttribute('position').array;
      const normal=o.geometry.getAttribute('normal').array;
      need(spec && arr.length===4830 && normal.length===arr.length &&
           arr.every(Number.isFinite) && normal.every(Number.isFinite),'loft '+id+'/'+i);
      const target=new THREE.Vector3().fromArray(spec.cap)
        .applyMatrix4(scene.getObjectByName('patella-r').matrixWorld);
      const tip=new THREE.Vector3().fromArray(arr,arr.length-3).applyMatrix4(o.matrixWorld);
      need(tip.distanceTo(target)<1e-6,'patellar parent '+id+'/'+i);
      if(i===0) firstShape.set(id,arr.slice());
      const equal=(map)=>arr.every((v,k)=>v===map.get(id)[k]);
      if(t>=2 && t<=2.5) {
        if(!heldShape.has(id)) heldShape.set(id,arr.slice());
        need(equal(heldShape),'unstable layer '+id+'/'+i);
        if(!equal(firstShape)) moved.add(id);
      }
      if(t===4.5) need(equal(firstShape),'layer return '+id);
    }
  }
  let keyCount=0, measuredDraws=0;
  try {
    get('standing').click();
    need(renderer && camera && draws>0,'missing real scene');
    if (!raster) {
      native=renderer.render;
      renderer.render=(s,c)=>{
        s.updateMatrixWorld();
        c.updateMatrixWorld();
        observe(s,c);
      };
    }
    const before=draws;
    for(let i=0;i<clock.length;i++) {
      const [t,key,lower,deg]=clock[i];
      if(key) {
        const f=get('frame');
        f.value=String(lower);
        f.dispatchEvent(new Event('input',{bubbles:true}));
        keyCount++;
      } else {
        control.value=String(t);
        control.dispatchEvent(new Event('input',{bubbles:true}));
      }
      const s=getCtReplayState();
      need(!s.playing && s.meshCount===160 && s.matrices.length===160 &&
           s.frameCount===571 && s.bottomIndex===285 && s.index===lower &&
           Math.abs(s.playbackTime-t)<1e-12 && s.activeView==='oblique','pose '+i);
      need(get('shoulder-clock').textContent===s.playbackTime.toFixed(6)+' с','displayed time '+i);
      const knee=Number(get('knee').textContent.replace(',','.').replace('°','').trim());
      need(Number.isFinite(knee) && Math.abs(knee-deg)<.051,'displayed knee '+i);
      const phase=t===0?'Исходная стойка':t<2?'Спуск':t<=2.5?'Нижняя точка':
                  t<4.5?'Подъём':'Возврат в стойку';
      need(get('phase').textContent===phase,'displayed phase '+i);
      if(mode!=='reference') {
        const label=t===0?'Стойка':t<2?'Спуск':t<=2.5?'Удержание':t<4.5?'Подъём':'Возврат';
        need(get('m05-phase').textContent===label+' · '+s.playbackTime.toFixed(3).replace('.',',')+
             ' с · колено '+get('knee').textContent,'layer clock '+i);
      }
      checkLayer(t,i);
      let offset=i*words;
      for(const row of s.matrices) {
        need(row.length===16,'matrix width');
        buffer.set(row,offset);
        offset+=16;
      }
      if(key) {
        const rows=buffer.subarray(i*words,offset);
        for(let j=0;j<b;j++) keyed[(keyCount-1)*b+j]=rows[j]===0?0:rows[j];
      }
      buffer.set(camera,offset);
      buffer.set([s.playbackTime,s.depthMm,s.index,knee,...s.camera],offset+64);
      if(t>=2 && t<=2.5) held.push(i);
    }
    measuredDraws=draws-before;
    need(raster ? measuredDraws>0 : measuredDraws===0,'raster accounting');
    if(raster) {
      const gl=renderer.getContext();
      gl.finish();
      need(!gl.isContextLost() && gl.getError()===gl.NO_ERROR,'GL error');
    }
  } finally {
    if(native) renderer.render=native;
    proto.onAfterRender=orig;
  }
  const eq=(i,j)=>buffer.subarray(i*words,i*words+b)
                        .every((v,k)=>v===buffer[j*words+k]);
  need(buffer.every(Number.isFinite),'nonfinite observation');
  need(held.length>=3 && held.every(i=>eq(held[0],i)),'unstable hold');
  need(clock[0][0]===0 && clock.at(-1)[0]===4.5 && eq(0,clock.length-1)
       && !eq(0,held[0]),'missing motion or imperfect return');
  need(mode==='reference' || ['VL','VM','VI'].every(k=>moved.has(k)),'missing relative motion');
  return {mode,states:clock.length,keyCount,measuredDraws,held:held.length,
          nativeMatrixSha256:await digest(keyed.buffer),movingParts:[...moved].sort(),
          observed:await digest(buffer.buffer)};
}
