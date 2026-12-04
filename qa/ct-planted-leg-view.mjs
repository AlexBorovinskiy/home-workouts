import {createSoftContactPatchGeometry} from './ct-soft-contact-view.mjs';
import {visualSquatMeshKey} from './ct-visual-squat-orbit.mjs';

const poses = {
  standing:'Стойка', 'forward-half':'Вперёд на 0,5°', 'forward-one':'Вперёд на 1°',
  return:'Возврат в стойку', plantar:'Движение назад', dorsal:'Передняя граница',
  blocked:'Первый отказ',
};
const views = {
  front:{label:'Спереди', direction:[1,.025,0]},
  side:{label:'Сбоку', direction:[0,.035,1]},
  oblique:{label:'Три четверти', direction:[1,.11,1]},
  plantar:{label:'Опора стопы', direction:[.28,.13,1], close:true},
};

function line(THREE, {centerM,direction}, length, color) {
  const center=new THREE.Vector3(...centerM), axis=new THREE.Vector3(...direction);
  const ends=[center.clone().addScaledVector(axis,-length),center.clone().addScaledVector(axis,length)];
  return new THREE.Line(new THREE.BufferGeometry().setFromPoints(ends),
    new THREE.LineBasicMaterial({color,depthTest:false,transparent:true,opacity:.85}));
}

export function renderPlantedCtLegGallery({THREE,scene,camera,orbit,meshes,reportImage,side,trackRows,floorY,regions,modes}){
  const {meshKeys,samples,standingAnkleDeg}=trackRows;
  const byKey=new Map(meshes.map(mesh=>[visualSquatMeshKey(mesh),mesh]));
  const selected=meshKeys.map(key=>{
    const mesh=byKey.get(key);
    if(!mesh)throw Error('Missing planted CT leg mesh '+key);
    return mesh;
  });
  const visibility=meshes.map(mesh=>mesh.visible);
  const placement=selected.map(mesh=>[mesh.position.clone(),mesh.quaternion.clone(),mesh.scale.clone()]);
  const savedCamera={position:camera.position.clone(),target:orbit.target.clone()};
  const pictures=[],gallery=[];
  const lowest=samples.find(row=>row.accepted),highest=samples.findLast(row=>row.accepted);
  const standing=samples.find(row=>row.angleDeg===standingAnkleDeg);
  const forward=(offset)=>samples.find(row=>row.accepted&&row.angleDeg===standingAnkleDeg+offset);
  const closed=trackRows.track?.frames.at(-1);
  const returned=standing?.accepted&&closed?.angleDeg===standingAnkleDeg?
    {...standing,matrices:closed.matrices}:null;
  const wanted=[['standing',standing],['forward-half',forward(.5)],['forward-one',forward(1)],
    ['return',returned],['plantar',lowest],['dorsal',highest],
    ['blocked',samples.find(row=>!row.accepted&&row.angleDeg>standingAnkleDeg&&row.matrices)]];
  const sole=modes.bone.flatMap(row=>row.boneVerticesM);
  const center=new THREE.Vector3(0,floorY,0);
  for(const [x,,z] of sole){center.x+=x/sole.length;center.z+=z/sole.length;}
  const grid=new THREE.GridHelper(.9,18,0x8292ae,0x354968);
  grid.position.copy(center);
  const material=new THREE.MeshBasicMaterial({color:0x8bef93,transparent:true,opacity:.78,side:THREE.DoubleSide});
  const patches=modes.compressed.map(row=>new THREE.Mesh(createSoftContactPatchGeometry(
    THREE,row,regions.find(region=>region.id===row.id).triangles),material));
  const capturing=window.__visualSquatCapturing;
  window.__visualSquatCapturing=true;
  scene.add(grid,...patches);
  try{
    for(const mesh of meshes)mesh.visible=false;
    for(const [poseId,row] of wanted){
      if(!row?.matrices)continue;
      selected.forEach((mesh,i)=>{
        mesh.visible=true;
        new THREE.Matrix4().fromArray(row.matrices[i]).decompose(mesh.position,mesh.quaternion,mesh.scale);
        mesh.matrixWorldNeedsUpdate=true;
      });
      const axes=[line(THREE,row.ankleAxis,.058,0xf5c672),line(THREE,row.subtalarAxis,.05,0x7dbcf3),
        line(THREE,row.kneeAxis,.06,0xc3b3fa)];
      scene.add(...axes);
      try{
        for(const [view,{direction,close}] of Object.entries(views)){
          const sign=side==='r'?1:-1;
          const target=center.clone().setY(floorY+(close?.085:.42));
          const distance=close?Math.max(.63,.39/camera.aspect):Math.max(1.48,.93/camera.aspect);
          orbit.target.copy(target);
          camera.position.copy(target).addScaledVector(new THREE.Vector3(direction[0],direction[1],direction[2]*sign).normalize(),distance);
          camera.lookAt(target);
          camera.updateMatrixWorld();
          const name='planted-'+side+'-'+poseId+'-'+view+'.jpg';
          const suffix=' · '+row.angleDeg.toFixed(2)+'°';
          pictures.push(reportImage(name,(side==='r'?'Правая':'Левая')+' · '+poses[poseId]+' · '+views[view].label+suffix));
          gallery.push({pose:poseId,view,file:name,angleDeg:row.angleDeg,offsetFromStandingDeg:row.angleDeg-standingAnkleDeg,accepted:row.accepted});
        }
      }finally{
        for(const object of axes){scene.remove(object);object.geometry.dispose();object.material.dispose();}
      }
    }
  }finally{
    for(const object of [grid,...patches]){scene.remove(object);object.geometry.dispose();}
    material.dispose();grid.material.dispose();
    if(capturing===undefined)delete window.__visualSquatCapturing;else window.__visualSquatCapturing=capturing;
    meshes.forEach((mesh,i)=>{mesh.visible=visibility[i];});
    selected.forEach((mesh,i)=>{
      const [position,rotation,scale]=placement[i];
      mesh.position.copy(position);mesh.quaternion.copy(rotation);mesh.scale.copy(scale);mesh.matrixWorldNeedsUpdate=true;
    });
    orbit.target.copy(savedCamera.target);camera.position.copy(savedCamera.position);orbit.update();
  }
  return {pictures,views:gallery};
}

export function createPlantedLegGallery(report) {
  const data=Object.fromEntries(Object.entries(report.sides).map(([side,row])=>[side,{
    images:row.views,
    support:row.support,
    standingAnkleDeg:row.standingAnkleDeg,
    standingSubtalarDeg:row.standingSubtalarDeg,
    accepted:row.acceptedRangeDeg,
    blocked:Object.fromEntries(Object.entries(row.firstBlocked).map(([direction,frame])=>
      [direction,frame&&{angle:frame.angleDeg,reason:frame.firstFailure,pairs:frame.intersectionPairs??[]}])),
  }]));
  const embedded=JSON.stringify({data,poses,views}).replaceAll('<','\\u003c');
  return `<!doctype html>
<html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Голеностоп с фиксированной стопой</title>
<style>
:root{color-scheme:dark;font:16px/1.5 system-ui,sans-serif;background:#0b1220;color:#e5edf8}
body{margin:0}main{max-width:65rem;margin:auto;padding:1.5rem}
h1{font-size:clamp(1.65rem,5vw,2.4rem);line-height:1.15;margin:0 0 .45rem}
p{color:#b4c3db}.controls{display:flex;flex-wrap:wrap;gap:.65rem;margin:1.1rem 0}
label{display:grid;min-width:0;gap:.2rem;color:#c5d0e3}
select{max-width:100%;min-width:0;background:#131e30;color:inherit;padding:.45rem;border:1px solid #53627d;font:inherit;border-radius:.4rem}
select:focus-visible{outline:2px solid #94d8fa;outline-offset:3px}
img{display:block;width:100%;height:auto;border-radius:.5rem}figure{margin:0;max-width:54rem}
th{text-align:left;font-weight:600}th,td{padding:.35rem .7rem .35rem 0}
a{color:#8ed8f9}
</style>
<main><h1>Голеностоп с фиксированной стопой</h1>
<p>КТ сустава и голени. Положение стопы сохранено по проверенной исходной стойке. Зелёные участки показывают расчётную опору мягкой оболочки.</p>
<div class="controls"><label>Сторона<select id="side"><option value="r">Правая</option><option value="l">Левая</option></select></label>
<label>Поза<select id="pose"></select></label><label>Ракурс<select id="view"></select></label></div>
<figure><img id="image" alt="КТ голени, стопы, оси суставов и опора"></figure>
<p id="angle"></p>
<table><tbody id="metrics"></tbody></table>
<p id="fail"></p>
<p>Положительное направление угла соответствует движению голени вперёд. Нулевое положение донорского сустава отличается от положения в исходной стойке. Посмотреть рассчитанные матрицы можно в <a href="planted-leg.json">отчёте</a>.</p>
<script>
const input=${embedded};
const byId=id=>document.getElementById(id);
const side=byId('side'),pose=byId('pose'),view=byId('view');
const fmt=x=>x.toFixed(2).replace('.',',');
const labels={standingReference:'совпадение с исходной стойкой',linkedAttachment:'суставная связь',exactPlantedFoot:'неподвижность стопы',boneClearance:'пересечение кости с полом',fixedSoftSupport:'мягкая опора',meshIntersections:'пересечение сеток','outside original joint range':'достигнут исходный предел сустава'};
for(const [id,entry]of Object.entries(input.views))view.add(new Option(entry.label,id));
view.value='side';
function syncPoses(){
 const value=pose.value;
 const options=[...new Set(input.data[side.value].images.map(image=>image.pose))];
 pose.replaceChildren(...options.map(id=>new Option(input.poses[id], id)));
 if(options.includes(value))pose.value=value;
 draw();
}
function draw(){
 const row=input.data[side.value];
 const image=row.images.find(item=>item.pose===pose.value&&item.view===view.value);
 if(image){
  byId('image').src=image.file;
  byId('angle').textContent='Голеностоп '+fmt(image.angleDeg)+'° · подтаранный '+fmt(row.standingSubtalarDeg)+'°';
 }
 const range=row.accepted;
 const metrics=[
  ['Проверенный проход',range?fmt(range[0])+'° … '+fmt(range[1])+'°':'стойка не прошла проверку'],
  ['Голеностоп в стойке',fmt(row.standingAnkleDeg)+'°'],
  ['Минимальный зазор кости над полом',fmt(row.support.rigidBoneGapMm)+' мм'],
  ['Сжатая оболочка',row.support.fixedSoftSupport?'опора пятки и переднего отдела':'проверка опоры не пройдена'],
 ];
 byId('metrics').replaceChildren(...metrics.map(([label,value])=>{
  const tr=document.createElement('tr'),th=document.createElement('th'),td=document.createElement('td');
  th.scope='row';th.textContent=label;td.textContent=value;tr.append(th,td);return tr;
 }));
 const failure=row.blocked.dorsal;
 byId('fail').textContent=failure?'Следующая проба '+fmt(failure.angle)+'° · '+(labels[failure.reason]??failure.reason)+(failure.pairs.length?' · '+failure.pairs.join(', '):''):'';
}
side.onchange=syncPoses;pose.onchange=view.onchange=draw;syncPoses();
</script></main></html>`;
}
