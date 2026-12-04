import {
  WebGLRenderer, Scene, OrthographicCamera, Color, HemisphereLight, DirectionalLight,
  Mesh, MeshStandardMaterial, MeshBasicMaterial, BufferAttribute, BufferGeometry,
  DoubleSide, Group, Vector3, Matrix4, CylinderGeometry, SphereGeometry,
} from '../opensim-lab/vendor/three-anatomy.mjs';

const boneColors={TIBIA:0xbca8f7,FIBULA:0x8fd4f5,TALUS:0xf5ba65,CALCANEUS:0xa6deb3};
const axisColors={ankle:0xf9dd79,subtalar:0x65e8c1};
const atlas=JSON.parse(document.getElementById('atlas-data').textContent);
const canvas=document.getElementById('model');
const renderer=new WebGLRenderer({canvas,antialias:true,powerPreference:'low-power'});
renderer.setSize(canvas.clientWidth,canvas.clientHeight,false);
const scene=new Scene();
scene.background=new Color(0x0b1524);
scene.add(new HemisphereLight(0xebf3ff,0x495771,2.1));
const light=new DirectionalLight(0xffeddb,2.2);
light.position.set(1,2,1.4);
scene.add(light);
const camera=new OrthographicCamera(-.098,.098,.098,-.098,.005,3);
const bones={};
const upward=new Vector3(0,1,0);

function asFloat32(text){
  const packed=atob(text);
  const bytes=new Uint8Array(packed.length);
  for(let i=0;i<packed.length;i++)bytes[i]=packed.charCodeAt(i);
  return new Float32Array(bytes.buffer);
}

function boneMesh(row){
  const geometry=new BufferGeometry();
  geometry.setAttribute('position',new BufferAttribute(asFloat32(row.positionsF32LE),3));
  geometry.computeVertexNormals();
  const material=new MeshStandardMaterial({color:boneColors[row.name],roughness:.72,side:DoubleSide});
  const mesh=new Mesh(geometry,material);
  mesh.name=row.id;
  mesh.matrixAutoUpdate=false;
  scene.add(mesh);
  return mesh;
}

function axisOverlay(color){
  const material=new MeshBasicMaterial({color,depthTest:false,depthWrite:false,transparent:true,opacity:.9});
  const group=new Group();
  const line=new Mesh(new CylinderGeometry(.00075,.00075,.135,9),material);
  const center=new Mesh(new SphereGeometry(.0025,16,12),material);
  line.renderOrder=center.renderOrder=10;
  group.add(line,center);
  scene.add(group);
  return group;
}

const overlay=Object.fromEntries(Object.entries(axisColors).map(([name,color])=>[name,axisOverlay(color)]));

window.renderCtAxisView=(side,joint,angle,view)=>{
  const row=atlas.sides[side];
  const frames=row.motions[joint].frames;
  const frame=frames.find(entry=>entry.angle===angle);
  const zero=frames.find(entry=>entry.angle===0);
  if(!frame||!zero)throw Error('Missing exact atlas sample');
  bones[side]??=row.meshes.map(boneMesh);
  for(const [which,meshes] of Object.entries(bones))for(const mesh of meshes)mesh.visible=which===side;
  for(const [index,mesh] of bones[side].entries()){
    mesh.matrix.fromArray(frame.matrices[index]);
    mesh.matrixWorldNeedsUpdate=true;
  }
  const talusIndex=row.meshes.findIndex(mesh=>mesh.name==='TALUS');
  const talusMotion=new Matrix4().fromArray(frame.matrices[talusIndex])
    .multiply(new Matrix4().fromArray(zero.matrices[talusIndex]).invert());
  const axes={};
  for(const [name,group] of Object.entries(overlay)){
    const axis=row.axes[name];
    const heading=new Vector3().fromArray(axis.axis);
    group.position.fromArray(axis.pivotM);
    if(name==='subtalar'){
      group.position.applyMatrix4(talusMotion);
      heading.transformDirection(talusMotion);
    }
    group.quaternion.setFromUnitVectors(upward,heading.normalize());
    axes[name]={pivotM:group.position.toArray(),direction:heading.toArray()};
  }

  const sign=side==='r'?1:-1;
  const directions={front:[1,0,0],side:[0,0,sign],inferior:[0,-1,0]};
  if(!directions[view])throw Error('Unknown orthogonal view');
  const target=new Vector3().fromArray(row.axes.ankle.pivotM).add(new Vector3(0,-.015,0));
  const direction=new Vector3(...directions[view]);
  camera.up.set(...(view==='inferior'?[1,0,0]:[0,1,0]));
  camera.position.copy(target).addScaledVector(direction,.65);
  camera.lookAt(target);
  camera.updateProjectionMatrix();
  renderer.render(scene,camera);
  return {axes,camera:{positionM:camera.position.toArray(),targetM:target.toArray(),up:camera.up.toArray(),directionFromTarget:direction.toArray()}};
};
