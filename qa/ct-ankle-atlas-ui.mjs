import {
  WebGLRenderer,Scene,PerspectiveCamera,Color,HemisphereLight,DirectionalLight,
  OrbitControls,Mesh,MeshStandardMaterial,BufferAttribute,BufferGeometry,
  DoubleSide,Group,Vector3,Matrix4,CylinderGeometry,SphereGeometry,MeshBasicMaterial,
} from '../opensim-lab/vendor/three-anatomy.mjs';

const boneColors={TIBIA:0xbca8f7,FIBULA:0x8fd4f5,TALUS:0xf5ba65,CALCANEUS:0xa6deb3};
const sideLabel={r:'Правая',l:'Левая'};
const jointLabel={ankle:'Голеностопный',subtalar:'Подтаранный'};
const axisColors={ankle:0xf9dd79,subtalar:0x65e8c1};
const get=id=>document.getElementById(id);
const degrees=value=>new Intl.NumberFormat('ru-RU',{maximumFractionDigits:2}).format(value)+'°';
const direction=(joint,angle)=>{
  if(angle===0)return 'Поза донора';
  if(joint==='ankle')return angle>0?'Тыльное сгибание':'Подошвенное сгибание';
  return angle>0?'Инверсия':'Эверсия';
};

function floatsFromBase64(text) {
  const values=atob(text);
  const bytes=new Uint8Array(values.length);
  for(let i=0;i<values.length;i++)bytes[i]=values.charCodeAt(i);
  return new Float32Array(bytes.buffer);
}

function boneMesh(row) {
  const geometry=new BufferGeometry();
  geometry.setAttribute('position',new BufferAttribute(floatsFromBase64(row.positionsF32LE),3));
  geometry.computeVertexNormals();
  geometry.computeBoundingSphere();
  const material=new MeshStandardMaterial({color:boneColors[row.name],roughness:.72,side:DoubleSide});
  const mesh=new Mesh(geometry,material);
  mesh.name=row.id;
  mesh.matrixAutoUpdate=false;
  return mesh;
}

function axisMesh(color) {
  const material=new MeshBasicMaterial({color,depthTest:false,depthWrite:false,transparent:true,opacity:.83});
  const group=new Group();
  const line=new Mesh(new CylinderGeometry(.0011,.0011,.15,9),material);
  const center=new Mesh(new SphereGeometry(.004,12,10),material);
  line.renderOrder=center.renderOrder=10;
  group.add(line,center);
  return group;
}

function mountAtlas(atlas) {
  const canvas=get('model');
  const stage=canvas.parentElement;
  const renderer=new WebGLRenderer({canvas,antialias:true,powerPreference:'low-power'});
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1,1.6));
  const scene=new Scene();
  scene.background=new Color(0x0a1321);
  scene.add(new HemisphereLight(0xebf3ff,0x495771,2.15));
  const light=new DirectionalLight(0xffeddb,2.25);
  light.position.set(1,2,1.4);
  scene.add(light);
  const camera=new PerspectiveCamera(38,1,.005,5);
  const orbit=new OrbitControls(camera,canvas);
  orbit.minDistance=.12;
  orbit.maxDistance=1.5;
  orbit.enablePan=false;
  const axisGroups=Object.fromEntries(Object.entries(axisColors).map(([joint,color])=>[joint,axisMesh(color)]));
  scene.add(...Object.values(axisGroups));
  const displayed={};
  const side=get('side'),joint=get('joint'),slider=get('seek'),play=get('play');
  const yUnit=new Vector3(0,1,0);
  let index=0, timer=null, sweep=1, activeView='oblique';
  const motion=()=>atlas.sides[side.value].motions[joint.value];
  const draw=()=>renderer.render(scene,camera);

  function resize() {
    const {clientWidth:w,clientHeight:h}=stage;
    if(!w||!h)return;
    renderer.setSize(w,h,false);
    camera.aspect=w/h;
    camera.updateProjectionMatrix();
    draw();
  }
  function preset(view) {
    activeView=view;
    const sign=side.value==='r'?1:-1;
    const directions={front:[1,.025,0],side:[0,.035,sign],oblique:[.65,.22,sign]};
    orbit.target.fromArray(atlas.sides[side.value].axes.ankle.pivotM).add(new Vector3(0,.108,0));
    const distance=Math.min(1.05,Math.max(.63,.53/camera.aspect));
    camera.position.copy(orbit.target).addScaledVector(new Vector3(...directions[view]).normalize(),distance);
    for(const button of document.querySelectorAll('[data-view]'))
      button.setAttribute('aria-pressed',String(button.dataset.view===view));
    orbit.update();
    draw();
  }
  function show() {
    const row=atlas.sides[side.value];
    const current=motion();
    const frame=current.frames[index];
    const zero=current.frames.find(sample=>sample.angle===0);
    for(const [boneIndex,mesh] of displayed[side.value].entries()) {
      mesh.matrix.fromArray(frame.matrices[boneIndex]);
      mesh.matrixWorldNeedsUpdate=true;
    }
    const talusIndex=row.meshes.findIndex(mesh=>mesh.name==='TALUS');
    const talusMotion=new Matrix4().fromArray(frame.matrices[talusIndex])
      .multiply(new Matrix4().fromArray(zero.matrices[talusIndex]).invert());
    for(const [axisName,overlay] of Object.entries(axisGroups)){
      const axis=row.axes[axisName];
      overlay.position.fromArray(axis.pivotM);
      const heading=new Vector3().fromArray(axis.axis);
      if(axisName==='subtalar'){
        overlay.position.applyMatrix4(talusMotion);
        heading.transformDirection(talusMotion);
      }
      overlay.quaternion.setFromUnitVectors(yUnit,heading.normalize());
      overlay.visible=get('axes').checked;
    }
    slider.value=index;
    slider.setAttribute('aria-valuetext',degrees(frame.angle));
    get('angle').textContent=degrees(frame.angle);
    get('caption').textContent=sideLabel[side.value]+' · '+direction(joint.value,frame.angle);
    get('min').textContent=degrees(current.range[0]);
    get('max').textContent=degrees(current.range[1]);
    get('samples').textContent=current.frames.length+' × '+degrees(atlas.stepDeg);
    get('hits').textContent=String(frame.intersections.length);
    get('hits').title=frame.intersections.join(', ');
    get('control').textContent=current.hingeHitFrames+' / '+current.frames.length;
    get('neutral').textContent='0° — регистрационная КТ-поза. В опорной пробе голеностоп '+
      degrees(atlas.standing.ankleDeg[side.value])+' при запасе '+degrees(atlas.standing.reserveDeg[side.value])+'.';
    draw();
  }
  function stop(){
    if(timer!==null)clearInterval(timer);
    timer=null;
    play.textContent='Воспроизвести';
  }
  function reset(){
    stop();
    sweep=1;
    if(!displayed[side.value]){
      displayed[side.value]=atlas.sides[side.value].meshes.map(boneMesh);
      scene.add(...displayed[side.value]);
    }
    for(const [id,meshes] of Object.entries(displayed))
      for(const mesh of meshes)mesh.visible=id===side.value;
    slider.max=motion().frames.length-1;
    index=motion().frames.findIndex(frame=>frame.angle===0);
    preset('oblique');
    show();
  }
  play.onclick=()=>{
    if(timer!==null){stop();return;}
    play.textContent='Пауза';
    timer=setInterval(()=>{
      if(index+sweep<0||index+sweep>=motion().frames.length)sweep*=-1;
      index+=sweep;
      show();
    },46);
  };
  side.onchange=joint.onchange=reset;
  get('reset').onclick=reset;
  slider.oninput=()=>{stop();index=Number(slider.value);show();};
  get('axes').onchange=show;
  for(const button of document.querySelectorAll('[data-view]'))button.onclick=()=>preset(button.dataset.view);
  orbit.addEventListener('change',draw);
  orbit.addEventListener('start',()=>{
    for(const button of document.querySelectorAll('[data-view]'))button.setAttribute('aria-pressed','false');
    activeView='free';
  });
  new ResizeObserver(resize).observe(stage);
  resize();
  reset();
  window.__ctAnkleAtlas={
    state:()=>({
      side:side.value,joint:joint.value,index,playing:timer!==null,view:activeView,
      axisVisible:Object.values(axisGroups).every(group=>group.visible),
      camera:camera.position.toArray(),meshCount:displayed[side.value].length,
      matrices:displayed[side.value].map(mesh=>mesh.matrix.toArray()),
    }),
  };
}

try {mountAtlas(JSON.parse(get('atlas-data').textContent));}
catch(error){
  get('error').hidden=false;
  get('error').textContent='Не удалось открыть КТ-модель. '+error.message;
  console.error(error);
}
