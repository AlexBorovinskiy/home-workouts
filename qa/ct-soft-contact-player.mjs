import {softContactModes,softContactPoseLabel,softContactViews} from './ct-soft-contact-view.mjs';

const escapeJson=value=>JSON.stringify(value).replaceAll('<','\\u003c');

export function createSoftContactPlayer(report) {
  const {views,replay,fit}=report;
  const compared=[...replay,fit.comparison,...(fit.motion?.poses??[])];
  const poses=[...new Set(views.map(view=>view.poseId))].map(id=>{
    const pose=compared.find(row=>row.id===id);
    if (!pose) throw Error(`Missing soft-contact player data ${id}`);
    const modes=Object.fromEntries(Object.entries(pose.modes).map(([mode,rows])=>[mode,rows.map(row=>({
      side:row.side,region:row.region,compression:row.compression,remainingThicknessMm:row.thicknessMm,
      gapMm:mode==='bone'?row.bone.minGapMm:row.soft.minGapMm,
      penetrationMm:mode==='bone'?row.bone.penetrationMm:row.soft.penetrationMm,
    }))]));
    return {id,label:softContactPoseLabel(id),modes};
  });
  const options={
    views:Object.fromEntries(Object.entries(softContactViews).map(([id,{label}])=>[id,label])),
    modes:Object.fromEntries(Object.entries(softContactModes).map(([id,{label}])=>[id,label])),
    files:views.map(({poseId,mode,view,file})=>({poseId,mode,view,file})),poses,
    motionReturned:fit.motion?.returnedToStanding === true,
    motionMethod:fit.motion?.returnMethod ?? null,
  };
  return `<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Мягкая опора стоп · КТ-риг</title>
<style>
:root{color-scheme:dark;font:16px/1.5 system-ui,sans-serif;background:#0c1320;color:#e5edf8;--panel:#131e30;--line:#34445f;--muted:#a9bace}
*{box-sizing:border-box}body{margin:0}main{width:min(1360px,100%);margin:auto;padding:clamp(16px,3vw,42px)}
h1{font-size:clamp(1.7rem,4vw,2.7rem);line-height:1.15;margin:0 0 .45rem}p{margin:.4rem 0 1rem;color:var(--muted)}
a{color:#8ed8f9}.toolbar{display:flex;gap:.8rem;flex-wrap:wrap;align-items:end;margin:1.2rem 0}
label{display:grid;grid-template-columns:minmax(0,1fr);gap:.25rem;color:var(--muted);max-width:100%}select,button{font:inherit;color:inherit;background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:.43rem .62rem;max-width:100%;min-width:0}
:focus-visible{outline:2px solid #8ed8f9;outline-offset:3px}button{cursor:pointer}button:disabled{opacity:.5}.pair{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
figure{margin:0;background:#0d1421;border:1px solid var(--line);border-radius:10px;overflow:hidden}figcaption{padding:.5rem .85rem;color:var(--muted);background:var(--panel)}picture,img{display:block;width:100%}
.panel{overflow:auto;margin-top:1rem}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}caption{text-align:left;font-weight:bold;margin-bottom:.35rem}thead th{color:var(--muted);font-weight:500}th,td{text-align:right;border-bottom:1px solid var(--line);padding:.35rem .65rem;white-space:nowrap}th:first-child{text-align:left}td.bad{color:#ffb3a5}
.legend{margin-top:.8rem}.legend span{display:inline-block;width:.78rem;height:.78rem;border-radius:4px;margin:0 .2rem 0 .5rem}.note{font-size:.92rem}
@media (max-width:660px){.pair{grid-template-columns:1fr}.toolbar{align-items:stretch}.toolbar label:first-child{width:100%}}
</style></head>
<body><main><h1>Мягкая опора стоп</h1>
<p>КТ-риг · сравнение на одинаковых позах костей. Серые линии показывают уровень пола.</p>
<div class="toolbar">
<label>Поза<select id="pose"></select></label>
<label>Ракурс<select id="view"></select></label>
<label>Правая панель<select id="mode"></select></label>
<button type="button" id="play">Показать фазы приседа</button>
<button type="button" id="motion" hidden>Показать пробный цикл</button></div>
<p id="motion-note" class="note" hidden></p>
<div class="pair">
<figure><figcaption>Кость</figcaption><img id="bone" alt="КТ-кости и пол"></figure>
<figure><figcaption id="shell-label"></figcaption><img id="shell" alt="КТ-кости, мягкая опора и пол"></figure>
</div>
<p class="legend"><span style="background:#50c9f6"></span>несжатая оболочка <span style="background:#8bef93"></span>сжатая оболочка</p>
<div class="panel"><table><caption>Расстояния до пола по зарегистрированным участкам</caption>
<thead><tr><th>Участок</th><th>Кость, мм</th><th>Оболочка, мм</th><th>Пересечение, мм</th><th>Сжатие</th><th>Толщина, мм</th></tr></thead><tbody id="values"></tbody></table></div>
<p class="note">Отрицательное расстояние указывает на пересечение пола оболочкой. Толщина и сжатие взяты из диапазонов популяционных исследований. Оболочки показывают геометрию контакта. Полный цикл исходной демонстрации доступен в отдельном <a href="https://github.com/AlexBorovinskiy/home-workouts/raw/f3a0694a55a4380742a4ca317df8c3c4feabed3c/visual-squat.zip">архиве приседа</a>.</p>
</main><script>
const data=${escapeJson(options)};
const get=id=>document.getElementById(id);
const pose=get('pose'),view=get('view'),mode=get('mode'),play=get('play'),motion=get('motion');
for(const row of data.poses)pose.add(new Option(row.label,row.id));
for(const [id,label] of Object.entries(data.views))view.add(new Option(label,id));
for(const [id,label] of Object.entries(data.modes))if(id!=='bone')mode.add(new Option(label,id));
mode.value='compressed';view.value='plantar';
pose.value=data.poses.some(row=>row.id==='soft-stance')?'soft-stance':data.poses[0].id;
const fmt=v=>typeof v==='number'&&Number.isFinite(v)?(Math.abs(v)<.005?0:v).toFixed(2).replace('.',','):'—';
let timer=null,playingButton=null;
function stop(){
 if(timer!==null)clearTimeout(timer);
 timer=null;playingButton=null;
 play.textContent='Показать фазы приседа';motion.textContent='Показать пробный цикл';
}
function show(){
 const entry=data.poses.find(row=>row.id===pose.value);
 for(const opt of view.options)opt.disabled=!data.files.some(file=>file.poseId===pose.value&&file.view===opt.value);
 if(view.selectedOptions[0].disabled)view.value=Array.from(view.options).find(opt=>!opt.disabled).value;
 const image=kind=>data.files.find(file=>file.poseId===pose.value&&file.mode===kind&&file.view===view.value).file;
 get('bone').src=image('bone');get('shell').src=image(mode.value);get('shell-label').textContent=data.modes[mode.value];
 const rows=entry.modes[mode.value].map((row,i)=>{
  const line=document.createElement('tr');
  const region={heel:'пятка',mt1:'I плюсневая',mt5:'V плюсневая'}[row.region]??row.region;
  const side={r:'П',l:'Л'}[row.side.toLowerCase()]??row.side;
  const values=[side+' · '+region,fmt(entry.modes.bone[i].gapMm),fmt(row.gapMm),fmt(row.penetrationMm),fmt(row.compression*100)+' %',fmt(row.remainingThicknessMm)];
  values.forEach((value,i)=>{const cell=document.createElement(i===0?'th':'td');if(i===0)cell.scope='row';
   cell.textContent=value;if((i===2&&row.gapMm<-.01)||(i===3&&row.penetrationMm>.01))cell.classList.add('bad');line.append(cell);});
  return line;
 });
 get('values').replaceChildren(...rows);
}
pose.onchange=()=>{stop();show();};view.onchange=mode.onchange=show;
function start(button,sequence,delay,loop){
 if(playingButton===button){stop();return;}
 stop();playingButton=button;button.textContent='Пауза';
 let index=0;
 function advance(){
  const {id}=sequence[index];pose.value=id;show();
  index+=1;
  if(index===sequence.length){
   if(!loop){stop();return;}
   index=0;
  }
  timer=setTimeout(advance,id==='motion-peak'?delay*2:delay);
 }
 advance();
}
const phases=data.poses.filter(row=>row.id.startsWith('squat-'));
const samples=data.poses.filter(row=>row.id.startsWith('motion-'));
play.disabled=phases.length<2;play.onclick=()=>start(play,phases,850,true);
if(data.motionReturned&&samples.length>2){
 motion.hidden=false;motion.onclick=()=>{view.value='side';start(motion,samples,230,false);};
 const note=get('motion-note');note.hidden=false;note.textContent=data.motionMethod==='checked-kinematic-retrace'?
  'Пробный подъём повторяет в обратном порядке заново проверенные позы спуска.' :
  'В пробном цикле показаны проверенные опорные кадры спуска и подъёма.';
}
show();
</script></body></html>`;
}
