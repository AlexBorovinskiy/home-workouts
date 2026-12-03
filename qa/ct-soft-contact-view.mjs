import {visualSquatMeshKey} from './ct-visual-squat-orbit.mjs';

export const softContactModes = {
  bone: {label:'Кость', color:0},
  unloaded: {label:'Несжатая оболочка', color:0x50c9f6},
  compressed: {label:'Оболочка со сжатием', color:0x8bef93},
};

export const softContactViews = {
  front: {label:'Спереди', direction:[1,.025,0]},
  side: {label:'Сбоку', direction:[0,.025,1]},
  oblique: {label:'Три четверти', direction:[1,.08,1]},
  plantar: {label:'Стопы в профиль', direction:[.16,.13,1], close:true},
  sole: {label:'Подошвенные участки', direction:[.42,-.57,.82], close:true},
};

const captions = {
  'nominal-tangent-21':'Исходные диапазоны · 8,52 мм по кости',
  'coupled-tangent-12':'Стойка с историческим подтаранным диапазоном',
  'squat-standing':'Рабочий присед · стойка',
  'squat-mid-descent':'Рабочий присед · опускание',
  'squat-bottom':'Рабочий присед · нижняя точка',
  'squat-mid-ascent':'Рабочий присед · подъём',
  'soft-stance':'Стойка с мягкой опорой',
  'soft-stance-candidate':'Пробная стойка с мягкой опорой',
  'motion-standing':'Пробное движение · стойка',
  'motion-peak':'Пробное движение · максимальная глубина',
  'motion-return':'Пробное движение · возвращение в стойку',
};

export function softContactPoseLabel(id) {
  return captions[id] ?? (id.startsWith('motion-') ? 'Пробное движение · кадр '+Number(id.slice(7)) : id);
}

export function createSoftContactPatchGeometry(THREE,row,triangles) {
  const {boneVerticesM:bone,surfaceVerticesM:surface}=row;
  const count=bone.length;
  const indices=triangles.flatMap(triangle=>triangle.map(i=>i+count));
  const edges=new Map();
  for(const [a,b,c] of triangles){
    for(const [start,end] of [[a,b],[b,c],[c,a]]){
      const key=Math.min(start,end)+':'+Math.max(start,end);
      if(edges.has(key)) edges.get(key).uses++;
      else edges.set(key,{start,end,uses:1});
    }
  }
  for(const {start,end,uses} of edges.values()){
    if(uses===1)indices.push(start,end,start+count,end,end+count,start+count);
  }
  const geometry=new THREE.BufferGeometry();
  geometry.setAttribute('position',new THREE.Float32BufferAttribute([...bone,...surface].flat(),3));
  geometry.setIndex(indices);
  return geometry;
}

export function renderSoftContactComparison({THREE,scene,camera,orbit,meshes,reportImage,poses,regions,restore}) {
  const renderables=meshes.filter(mesh=>mesh.isMesh||mesh.isLineSegments);
  const pictures=[],views=[];
  const trianglesByRegion=new Map(regions.map(({id,triangles})=>[id,triangles]));
  const expected=new Set(poses.flatMap(pose=>pose.meshKeys));
  const byKey=new Map();
  for (const mesh of renderables) {
    const key=visualSquatMeshKey(mesh);
    if (!expected.has(key)) continue;
    if (byKey.has(key)) throw Error(`Ambiguous CT mesh ${key}`);
    byKey.set(key,mesh);
  }
  const savedCamera={position:camera.position.clone(),target:orbit.target.clone()};
  window.__visualSquatCapturing=true;
  try {
    for (const pose of poses) {
      if (!/^[a-z0-9-]+$/.test(pose.id)) throw Error(`Invalid soft-contact pose id ${pose.id}`);
      for (const mesh of renderables) mesh.visible=false;
      pose.meshKeys.forEach((key,i)=>{
        const mesh=byKey.get(key);
        if (!mesh) throw Error(`Missing CT mesh ${key}`);
        mesh.visible=true;
        mesh.matrix.fromArray(pose.matrices[i]).decompose(mesh.position,mesh.quaternion,mesh.scale);
        mesh.matrixWorldNeedsUpdate=true;
      });
      const sole=pose.modes.bone.flatMap(row=>row.boneVerticesM);
      const center=new THREE.Vector3();
      for(const [x,,z] of sole) {center.x+=x/sole.length;center.z+=z/sole.length;}
      const grid=new THREE.GridHelper(1.7,34,0x7183a3,0x354968);
      grid.position.set(center.x,pose.floorY,center.z);
      scene.add(grid);
      try {
        for (const [mode,{color,label}] of Object.entries(softContactModes)) {
          const material=new THREE.MeshBasicMaterial({color,transparent:true,opacity:.75,side:THREE.DoubleSide,depthWrite:false});
          const pads=color?pose.modes[mode].map(row=>
            new THREE.Mesh(createSoftContactPatchGeometry(THREE,row,trianglesByRegion.get(row.id)),material)):[];
          if (pads.length) scene.add(...pads);
          try {
            for (const [view,{direction,close}] of Object.entries(softContactViews)) {
              // Additional continuation frames use a single full-body comparison camera.
              if (pose.id.startsWith('motion-')&&view!=='side'&&!(pose.id==='motion-peak'&&(view==='plantar'||view==='oblique'))) continue;
              const target=center.clone();
              target.y=pose.floorY+(close ? .075 : .88);
              const distance=close?Math.max(.69,.49/camera.aspect):Math.max(3,2/camera.aspect);
              orbit.target.copy(target);
              camera.position.copy(target).addScaledVector(new THREE.Vector3(...direction).normalize(),distance);
              camera.lookAt(target);
              camera.updateMatrixWorld();
              const file=pose.id+'-'+mode+'-'+view+'.jpg';
              pictures.push(reportImage(file,softContactPoseLabel(pose.id)+' · '+label));
              views.push({poseId:pose.id,mode,view,file,targetM:target.toArray(),positionM:camera.position.toArray(),
                verticalFovDeg:camera.fov,floorYM:pose.floorY});
            }
          } finally {
            for(const pad of pads) {scene.remove(pad);pad.geometry.dispose();}
            material.dispose();
          }
        }
      } finally {
        scene.remove(grid);grid.geometry.dispose();grid.material.dispose();
      }
    }
  } finally {
    delete window.__visualSquatCapturing;
    restore();
    orbit.target.copy(savedCamera.target);camera.position.copy(savedCamera.position);orbit.update();
  }
  return {pictures,views};
}
