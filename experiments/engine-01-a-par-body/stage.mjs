// One orthographic camera, two equal scissor passes. Scene frames stay in
// the producer's world. Only the camera, lights and display materials change.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {need,lower} from './contract.mjs';

const directions={oblique:[1.08,.3,-1.45],front:[1,0,0],side:[0,0,-1],back:[-1,0,0]};
function extent(pair) {
  const full=new T.Box3(), box=new T.Box3(), m=new T.Matrix4();
  for (const f of pair.bank.frames) {
    for (const [k,o] of pair.right.entries())
      full.union(box.copy(o.geometry.boundingBox).applyMatrix4(m.fromArray(f.matrices[k])));
  }
  need(!full.isEmpty(),'empty-model');
  return full;
}

export function stage(pair,host,mark,stop) {
  const gl=new T.WebGLRenderer({alpha:true,antialias:true});
  gl.autoClear=false;
  gl.setClearColor(0x000000,0);
  gl.setPixelRatio(Math.min(window.devicePixelRatio,1.5));
  const canvas=gl.domElement;
  host.append(canvas);
  canvas.addEventListener('webglcontextlost',()=>stop('webgl-context'));
  const camera=new T.OrthographicCamera(-1,1,1,-1,.01,90);
  const orbit=new T.OrbitControls(camera,canvas);
  orbit.enablePan=false;
  orbit.minZoom=.55;
  orbit.maxZoom=5;
  const bounds=extent(pair), center=bounds.getCenter(new T.Vector3());
  const size=bounds.getSize(new T.Vector3());
  const palette=new Map(), colors=pair.right.map((o,k)=>{
    if (!palette.has(o.material)) palette.set(o.material,new Map());
    const map=palette.get(o.material), leg=lower(k);
    if (!map.has(leg)) {
      const m=o.material.clone();
      m.color.lerp(new T.Color(leg?0xf5ac5f:0x55d9c2),.92);
      m.emissive.copy(m.color); m.emissiveIntensity=.055;
      map.set(leg,m);
    }
    return map.get(leg);
  });
  let highlighted=true, updating=false, width=0, height=0, view='oblique';
  function paint(value) {
    highlighted=value;
    for (const [i,o] of pair.right.entries()) o.material=value?colors[i]:pair.left[i].material;
  }
  paint(true);
  const eyes=[], drawn=[new Set(),new Set()], grids=[];
  const scenes=[pair.leftScene,pair.scene].map((body,j)=>{
    const s=new T.Scene();
    const fill=new T.HemisphereLight(0xfffef6,0x7f9da5,1.5);
    const key=new T.DirectionalLight(0xfff4e4,2.05), rim=new T.DirectionalLight(0xb8e6fa,2.35);
    key.position.set(3,6,2);rim.position.set(-3,2,-3);
    const grid=new T.GridHelper(8,32,0x87bfbe,0x82a5b7);
    grid.position.set(center.x,pair.floorY,center.z);
    grid.material.transparent=true;
    grid.material.opacity=.18;
    grid.material.depthWrite=false;
    grids.push(grid);
    s.onBeforeRender=(_r,_s,cam)=>{eyes[j]=cam;};
    body.children.forEach((o,k)=>{o.onBeforeRender=()=>drawn[j].add(k);});
    s.add(fill,key,rim,grid,body);
    return s;
  });
  const eye=new T.Matrix4(), projection=new T.Matrix4();
  function draw() {
    if (updating || !width || !height) return;
    pair.verify(pair.pose);
    gl.setScissorTest(false);gl.clear();
    const half=Math.floor(width/2);
    for (const [j,s] of scenes.entries()) {
      eyes[j]=null;drawn[j].clear();
      const x=j?width-half:0;
      gl.setViewport(x,0,half,height);
      gl.setScissor(x,0,half,height);
      gl.setScissorTest(true);
      gl.render(s,camera);
      if (!j) {
        eye.copy(camera.matrixWorldInverse);
        projection.copy(camera.projectionMatrix);
      }
    }
    gl.setScissorTest(false);
    need(eyes.every(c=>c===camera) && eye.equals(camera.matrixWorldInverse) &&
      projection.equals(camera.projectionMatrix) && grids.every(g=>
        g.position.y===pair.floorY && g.visible===grids[0].visible),'camera-or-grid');
    need(pair.right.every((o,k)=>o.material===(highlighted?colors[k]:pair.left[k].material)),
      'display-material');
    pair.verify(pair.pose);
    Object.assign(canvas.dataset,{view,zoom:String(camera.zoom),linked:'true',grid:String(grids[0].visible),
      drawn:drawn.map(set=>set.size).join('/'),colored:highlighted?'160':'0',time:String(pair.pose.time)});
  }
  function select(next) {
    view=next;mark(view);
    updating=true;
    camera.position.copy(center).addScaledVector(new T.Vector3(...directions[next]).normalize(),6);
    camera.zoom=1;
    camera.updateProjectionMatrix();
    orbit.target.copy(center);
    orbit.update();
    updating=false;
    draw();
  }
  function resize() {
    if (width===host.clientWidth && height===host.clientHeight) return;
    width=host.clientWidth;height=host.clientHeight;
    if (!width || !height) return;
    const aspect=Math.floor(width/2)/height;
    const half=Math.max(size.y*.585,.52*Math.hypot(size.x,size.z)/aspect);
    Object.assign(camera,{left:-half*aspect,right:half*aspect,top:half,bottom:-half});
    camera.updateProjectionMatrix();
    gl.setSize(width,height,false);
    draw();
  }
  const safe=fn=>{try {fn();} catch (e){stop(e.message);}};
  orbit.addEventListener('change',()=>{
    if (!updating) safe(()=>{view='custom';mark(view);draw();});
  });
  select('oblique');
  resize();
  const observer=new ResizeObserver(()=>safe(resize));
  observer.observe(host);
  return {select,draw,zoom(factor) {
    camera.zoom=T.MathUtils.clamp(camera.zoom*factor,orbit.minZoom,orbit.maxZoom);
    camera.updateProjectionMatrix();draw();
  },grid(value){for (const g of grids) g.visible=value;draw();},
    tint(value){paint(value);draw();}};
}
