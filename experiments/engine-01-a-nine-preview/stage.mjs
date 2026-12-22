// One WebGL context and the same orthographic camera for both scissor passes.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {slots} from './nine.mjs';

const directions = {oblique:[1.08,.3,-1.45],front:[1,0,0],side:[0,0,-1],back:[-1,0,0],foot:[.53,.35,-1.5]};
function extent(data) {
  const full=new T.Box3(), box=new T.Box3(), m=new T.Matrix4();
  for (const f of data.frames) {
    for (const [i,o] of data.objects.entries()) {
      full.union(box.copy(o.geometry.boundingBox).applyMatrix4(m.fromArray(f.matrices[i])));
    }
  }
  return full;
}

// Separate, synthetic-only backdrop. The transparent spots are never included in a scene witness.
function shade() {
  const scene=new T.Scene(), canvas=document.createElement('canvas');
  canvas.width=canvas.height=128;
  const ctx=canvas.getContext('2d'), gradient=ctx.createRadialGradient(64,64,0,64,64,64);
  gradient.addColorStop(0,'#03121ed4');
  gradient.addColorStop(.56,'#03121e78');
  gradient.addColorStop(1,'#03121e00');
  ctx.fillStyle=gradient;
  ctx.fillRect(0,0,128,128);
  const material=new T.MeshBasicMaterial({transparent:true,map:new T.CanvasTexture(canvas),depthWrite:false});
  const geometry=new T.PlaneGeometry();
  for (const [x,z,w,d] of [[.02,0,1.55,.96],[.07,.151,.63,.33],[.07,-.151,.63,.33]]) {
    const o=new T.Mesh(geometry,material);
    o.position.set(x,-.001,z);
    o.rotation.x=-Math.PI/2;
    o.scale.set(w,d,1);
    scene.add(o);
  }
  scene.dispose=()=>{geometry.dispose();material.map.dispose();material.dispose();};
  return scene;
}

export function stage(port,fail,markView) {
  const renderer=new T.WebGLRenderer({alpha:true,antialias:true});
  renderer.autoClear=false;
  renderer.setPixelRatio(Math.min(window.devicePixelRatio,1.5));
  port.appendChild(renderer.domElement);
  const camera=new T.OrthographicCamera(-1,1,1,-1,.01,90);
  const orbit=new T.OrbitControls(camera,renderer.domElement);
  orbit.enablePan=false;
  orbit.minZoom=.55;
  orbit.maxZoom=5;
  let pair,bounds,footBounds,grids,shadow,center,width,height,w,view='oblique',stats=null,updating=false;
  let cameraChanges=0;
  const cameras=[], drawn=[new Set(),new Set()];
  const eye=new T.Matrix4(), projection=new T.Matrix4();

  function draw() {
    if (!pair || !width || !height || updating) return;
    pair.verify(pair.pose);
    renderer.setScissorTest(false);
    renderer.setViewport(0,0,w,height);
    renderer.clear();
    const triangles=[];
    for (const [j,scene] of [pair.data.scene,pair.scene].entries()) {
      cameras[j]=null;
      drawn[j].clear();
      const x=j?w-width:0;
      renderer.setScissorTest(true);
      renderer.setViewport(x,0,width,height);
      renderer.setScissor(x,0,width,height);
      if (shadow) renderer.render(shadow,camera);
      renderer.render(scene,camera);
      triangles.push(renderer.info.render.triangles);
      if (!j) {
        eye.copy(camera.matrixWorldInverse);
        projection.copy(camera.projectionMatrix);
      }
    }
    renderer.setScissorTest(false);
    const linked=cameras[0]===camera && cameras[1]===camera && eye.equals(camera.matrixWorldInverse) &&
      projection.equals(camera.projectionMatrix);
    const floorMatched=grids.every(g=>g.position.y===pair.data.floorY && g.visible===grids[0].visible);
    need(linked && floorMatched,'camera-floor');
    pair.verify(pair.pose);
    stats={linked,view,zoom:camera.zoom,cameraChanges,leftDrawn:drawn[0].size,rightDrawn:drawn[1].size,
      highlighted:slots.filter(i=>pair.left[i].material!==pair.right[i].material).length,
      drawnNine:slots.every(i=>drawn[1].has(i)),
      drawnFoot:drawn.every(seen=>[23,24,25].every(i=>seen.has(i))),
      triangles,floorMatched,grid:grids[0].visible,
      time:pair.pose.time,panes:[width,height]};
  }

  function footZoom() {
    const span=footBounds.getSize(new T.Vector3()).length();
    return Math.min(5,1.35*Math.min(camera.top,-camera.left)/span);
  }

  function resize() {
    if (!pair) return;
    w=port.clientWidth; width=Math.floor(w/2); height=port.clientHeight;
    if (!width || !height) return;
    const aspect=width/height, size=bounds.getSize(new T.Vector3());
    const half=Math.max(size.y*(width<450 ? .69 : .60),.55*Math.hypot(size.x,size.z)/aspect);
    const offset=half*(width<450 ? .11 : .018);
    Object.assign(camera,{left:-aspect*half,right:aspect*half,top:half+offset,bottom:-half+offset});
    if (view==='foot') camera.zoom=footZoom();
    camera.updateProjectionMatrix();
    renderer.setSize(w,height,false);
    draw();
  }

  function select(next) {
    if (!pair) return;
    view=next;
    markView(view);
    if (view==='custom') return;
    updating=true;
    const focus=next==='foot'?footBounds.getCenter(new T.Vector3()):center;
    camera.position.copy(focus).addScaledVector(new T.Vector3(...directions[view]).normalize(),6);
    // One framing, measured once after pairing, for both panels. Never a pose input.
    camera.zoom=next==='foot'?footZoom():1;
    camera.updateProjectionMatrix();
    orbit.target.copy(focus);
    orbit.update();
    updating=false;
    draw();
  }

  function clear() {
    pair=null; stats=null; width=height=0;
    for (const grid of grids??[]) grid.dispose();
    grids=null;
    shadow?.dispose(); shadow=null;
    orbit.enabled=false;
    renderer.setScissorTest(false);
    renderer.clear();
    renderer.renderLists.dispose();
  }

  function attach(next) {
    pair=next;
    bounds=extent(pair.data);
    center=bounds.getCenter(new T.Vector3());
    footBounds=new T.Box3();
    for (const i of [23,24,...pair.distal]) {
      const o=pair.left[i];
      footBounds.union(o.geometry.boundingBox.clone().applyMatrix4(o.matrixWorld));
    }
    need(!footBounds.isEmpty(),'foot-extents');
    grids=[pair.data.scene,pair.scene].map((scene,j)=>{
      const fill=new T.HemisphereLight(0xfffef6,0x7f9da5,1.55);
      const key=new T.DirectionalLight(0xfff4e4,2.1), rim=new T.DirectionalLight(0xb8e6fa,2.65);
      key.position.set(3,6,2); rim.position.set(-3,2,-3);
      const grid=new T.GridHelper(8,32,0x87bfbe,0x82a5b7);
      grid.position.set(center.x,pair.data.floorY,center.z);
      grid.material.transparent=true;
      grid.material.opacity=.19;
      grid.material.depthWrite=false;
      scene.onBeforeRender=(_r,_s,cam)=>{cameras[j]=cam;};
      scene.children.forEach((obj,i)=>{obj.onBeforeRender=()=>drawn[j].add(i);});
      scene.add(fill,key,rim,grid);
      return grid;
    });
    shadow=pair.data.kind==='demo'?shade():null;
    orbit.enabled=true;
    select('oblique');
    resize();
  }

  const safe=fn=>()=>{try {fn();} catch {fail('view');}};
  orbit.addEventListener('start',()=>select('custom'));
  orbit.addEventListener('change',safe(()=>{cameraChanges++;draw();}));
  new ResizeObserver(safe(resize)).observe(port);
  renderer.domElement.addEventListener('webglcontextlost',()=>fail('webgl'));
  return {attach,clear,draw,select,grid(on){for (const g of grids) g.visible=on;draw();},
    get stats(){return stats;}};
}
