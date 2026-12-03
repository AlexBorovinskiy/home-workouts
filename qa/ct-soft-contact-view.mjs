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
  return captions[id] ?? id;
}

function hullIndices(vertices) {
  const points=vertices.map(([x,,z],i)=>({x,z,i})).sort((a,b)=>a.x-b.x||a.z-b.z);
  const cross=(a,b,c)=>(b.x-a.x)*(c.z-a.z)-(b.z-a.z)*(c.x-a.x);
  function chain(ordered) {
    const result=[];
    for (const point of ordered) {
      while (result.length>1&&cross(result.at(-2),result.at(-1),point)<=0) result.pop();
      result.push(point);
    }
    return result.slice(0,-1);
  }
  return [...chain(points),...chain(points.slice().reverse())].map(point=>point.i);
}

function patchGeometry(THREE,row) {
  const {boneVerticesM:bone,surfaceVerticesM:surface}=row;
  const hull=hullIndices(surface);
  if (hull.length<3) throw Error(`Degenerate plantar patch ${row.id}`);
  const ring=hull.flatMap(i=>[bone[i],surface[i]]);
  const count=hull.length, triangles=[];
  for (let i=0;i<count;i++) {
    const a=2*i,b=2*((i+1)%count);
    triangles.push(a,b,a+1,b,b+1,a+1);
  }
  for (let i=1;i<count-1;i++) triangles.push(1,2*i+1,2*i+3);
  const geometry=new THREE.BufferGeometry();
  geometry.setAttribute('position',new THREE.Float32BufferAttribute(ring.flat(),3));
  geometry.setIndex(triangles);
  geometry.computeVertexNormals();
  return geometry;
}

export function renderSoftContactComparison({THREE,scene,camera,orbit,meshes,reportImage,poses,restore}) {
  const renderables=meshes.filter(mesh=>mesh.isMesh||mesh.isLineSegments);
  const pictures=[],views=[];
  return import('./ct-visual-squat-orbit.mjs').then(({visualSquatMeshKey})=>{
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
            const pads=color?pose.modes[mode].map(row=>new THREE.Mesh(patchGeometry(THREE,row),material)):[];
            if (pads.length) scene.add(...pads);
            try {
              for (const [view,{direction,close}] of Object.entries(softContactViews)) {
                // Additional continuation frames use a single full-body comparison camera.
                if (pose.id.startsWith('motion-')&&view!=='side') continue;
                const target=center.clone();
                target.y=pose.floorY+(close?.075:.88);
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
  });
}
