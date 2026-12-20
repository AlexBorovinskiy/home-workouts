// Loaded only by the private experiment entry, after the exact seek2 dependencies.
(() => {
  'use strict';
  const byId=id=>document.getElementById(id);
  // Keep the drawing component testable without a skeleton, replay or ZIP.
  window.createM05Display=(scene,fit,heads)=>{
    const model=M05Path.rig(fit);
    const ivory=new THREE.Color(0xf2d6ae);
    const parts=model.surfaces.map(({id,geometry:src})=>{
      const geo=new THREE.BufferGeometry();
      const p=new THREE.BufferAttribute(src.positions,3);
      p.setUsage(THREE.DynamicDrawUsage);
      geo.setAttribute('position',p);
      geo.setIndex(src.index);
      const color=new THREE.BufferAttribute(new Float32Array(src.tone.length*3),3);
      geo.setAttribute('color',color);
      const tint=new THREE.Color(heads.find(h=>h.id===id).color);
      const material=new THREE.MeshStandardMaterial({
        color:0xffffff,vertexColors:true,roughness:.72,metalness:0
      });
      const mesh=new THREE.Mesh(geo,material);
      mesh.name='M05/'+id;
      mesh.matrixAutoUpdate=false;
      mesh.frustumCulled=false;
      scene.add(mesh);
      return {id,mesh,p,color,tint,src};
    });
    let last=null;
    const focus=new THREE.Vector3(), frame=new THREE.Matrix4();
    const inset=new THREE.PerspectiveCamera();
    const v=new THREE.Color();
    return (camera,state,femur,patella)=>{
      if (!last || !femur.every((x,i)=>x===last[i]) || !patella.every((x,i)=>x===last[16+i])) {
        frame.fromArray(model.pose(femur,patella));
        for (const {mesh,p,color,tint,src} of parts) {
          if (!last) {
            // Fixed by station. Independent of clock, joint angle and any motion.
            for(let i=0;i<color.count;i++) {
              v.copy(tint).lerp(ivory,src.tone[i]);
              color.setXYZ(i,v.r,v.g,v.b);
            }
            color.needsUpdate=true;
          }
          p.needsUpdate=true;
          mesh.geometry.computeVertexNormals();
          mesh.matrix.copy(frame);
          mesh.matrixWorldNeedsUpdate=true;
        }
        last=[...femur,...patella];
      }
      for(const {id,mesh} of parts) mesh.visible=state.shown.includes(id);
      // Whole body uses the original seek2 camera unchanged. A detail view uses
      // an off-axis copy with a fixed magnification, so manual zoom still works.
      if (!state.detail) return camera;
      camera.updateMatrixWorld();
      focus.set(0,.43*fit.height,0).applyMatrix4(frame).project(camera);
      if (!Number.isFinite(focus.x+focus.y+focus.z) || Math.abs(focus.z)>1) return camera;
      const ratio=camera.aspect, zoom=2.5;
      inset.copy(camera);
      inset.setViewOffset(ratio,1,ratio*(1+focus.x-1/zoom)/2,
                          (1-focus.y-1/zoom)/2,ratio/zoom,1/zoom);
      return inset;
    };
  };
  window.mountM05=(scene,objects,render)=>{
    const data=window.M05_PRIVATE;
    if (!data || data.side!=='right' || objects.length!==160 ||
        objects[19].name!=='femur-r' || objects[20].name!=='patella-r' ||
        byId('shoulder-other').getAttribute('aria-pressed')!=='true')
      throw Error('Для слоя нужна исходная дорожка B и правая сторона.');
    const draw=window.createM05Display(scene,data.fit,data.legend.heads);
    const read=window.createM05Panel(byId('m05-panel'),data.legend.heads,render);
    const originalClock=window.shoulderClock;
    const badge=byId('m05-phase');
    window.shoulderClock=t=>{
      originalClock(t);
      const phase=t===0?'Стойка':t<2?'Спуск':t<=2.5?'Удержание':t<4.5?'Подъём':'Возврат';
      badge.textContent=phase+' · '+t.toFixed(3).replace('.',',')+' с · колено '+byId('knee').textContent;
    };
    window.shoulderClock(0);
    return camera=>draw(camera,read(),objects[19].matrix.elements,objects[20].matrix.elements);
  };
})();
