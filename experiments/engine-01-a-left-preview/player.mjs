import {openDemo,openRecording} from './comparison.mjs';
import {projectProfile,size} from './profile.mjs';
import {audit} from './audit.mjs';
import {stage} from './stage.mjs';
import {identify} from '../engine-01-a-offline-player/archive.mjs';
import {need} from '../engine-01-a-left-hip/basis.mjs';

const el=id=>document.getElementById(id);
const label=(id,text)=>{el(id).textContent=text;};
const pressed=(id,value)=>el(id).setAttribute('aria-pressed',String(value));
const select=(name,value)=>document.querySelectorAll('[data-'+name+']').forEach(b=>
  b.setAttribute('aria-pressed',String(b.dataset[name]===String(value))));
const fmt=t=>t.toFixed(3).replace('.',',');
let view,pair=null,profile=null,report=null,busy=false,failure=null,reason=null;
let speed=1,playing=false,animation,offset,origin,opened=0;

function pause() {
  playing=false;
  cancelAnimationFrame(animation);
  el('playGlyph').setAttribute('href','#playIcon');
  el('play').setAttribute('aria-label','Воспроизвести');
}

function drop() {
  pause();
  view?.clear();
  pair?.dispose();
  pair=report=null;
  el('workspace').hidden=true;
  el('message').hidden=false;
}

function controls() {
  const demo=pair?.data.kind==='demo';
  el('demo').hidden=demo || !view;
  el('pickZip').disabled=busy || !profile;
  el('pickDrive').disabled=busy || !view;
  el('demo').disabled=busy;
  el('drive').disabled=busy || !view;
  el('zip').disabled=busy || !profile;
  label('driveCaption',profile?'Сменить профиль':'1. Профиль');
  el('pickDrive').classList.toggle('primary',!profile);
  el('pickZip').classList.toggle('primary',!!profile);
  el('mode').classList.toggle('live',!!profile);
  label('mode',busy?'Загрузка':failure?'Сравнение отключено':demo?'Синтетическое демо · не приёмка':
    pair?'seek2 B · не приёмка':profile?'Профиль проверен':'Нет профиля');
}

function message(title,hint,action) {
  label('status',title);
  label('hint',hint);
  el('spinner').hidden=!busy;
  el('action').hidden=!action;
  if (action) {
    label('action',action==='pickDrive'?'Выбрать профиль':'Выбрать архив B');
    el('action').onclick=()=>el(action).click();
  }
  controls();
}

function fail(code,err) {
  drop();
  busy=false;
  failure=code;
  reason=/^[a-z0-9-]{1,48}$/.test(err?.message||'')?err.message:code;
  if (code!=='archive') profile=null;
  if (code==='profile') {
    message('Профиль не прошёл проверку','Выберите неизменённый left.profile из этого комплекта. Архив B не открыт ('+reason+').','pickDrive');
  } else if (code==='archive') {
    message('Не удалось открыть B','Нужен исходный ZIP seek2 B целиком. Обе сцены отключены ('+reason+').','pickZip');
  } else if (code==='webgl') {
    message('Нужен WebGL 2','Откройте распакованный HTML в обновлённом настольном Chrome или Edge с WebGL 2.');
  } else {
    message('Сравнение остановлено','Не удалось проверить обе сцены. Перезагрузите страницу или укажите профиль ещё раз.','pickDrive');
  }
}

function begin(title) {
  drop();
  busy=true;
  failure=reason=null;
  message(title,'Проверка выполняется на этом устройстве.');
}

function update(t) {
  const hit=pair.seek(t);
  const phase=hit.time===0?'Старт':hit.time===4.5?'Возврат':hit.held?'Удержание':
    hit.time<2?'Спуск':'Подъём';
  label('now',fmt(hit.time));
  label('phase',phase);
  el('phase').classList.toggle('held',hit.held);
  label('sampling',(hit.u?'Между ключами':'Ключ '+(hit.index+1)+' / 571'));
  el('time').value=hit.time;
  el('time').setAttribute('aria-valuetext',fmt(hit.time)+' с · '+phase);
  el('rail').style.setProperty('--t',100*hit.time/4.5+'%');
  el('prev').disabled=!hit.time;
  el('next').disabled=hit.time===4.5;
  view.draw();
}

async function activate(session) {
  pair=session;
  report=await audit(pair);
  speed=1;
  select('speed',speed);
  const demo=pair.data.kind==='demo';
  label('leftTitle',demo?'Запись демо':'Запись B · seek2');
  label('sacrum',demo?'Основание':'Крестец');
  label('pelvis',demo?'Пояс':'Таз');
  label('note',demo?'Демо на роботе. Стопы следуют записи. Полной FK нет.':
    'Стопы и пол из записи. Полной FK нет. Эталон P0 — исходная B при 1×.');
  el('workspace').hidden=false;
  el('message').hidden=true;
  pressed('floor',true);
  pressed('highlight',true);
  document.querySelector('.parts').classList.remove('off');
  el('stage').classList.remove('off');
  view.attach(pair);
  update(demo?1.15:0);
  busy=false;
  controls();
}

async function demo() {
  if (busy) return;
  profile=null;
  begin('Готовим синтетическое демо…');
  try { await activate(await openDemo()); }
  catch (e) {fail('demo',e);}
}

async function chooseProfile(file) {
  if (busy) return;
  profile=null;
  begin('Рассчитываем и сверяем 571 ключ…');
  try {
    need(file?.size===size,'file-size');
    profile=await projectProfile(new Uint8Array(await file.arrayBuffer()));
    busy=false;
    message('Пять дорожек готовы','Профиль '+profile.sha.slice(0,12)+'… совпал. Проверены 571 ключ, 570 середин и 8 проб. Теперь выберите свой исходный ZIP seek2 B.','pickZip');
  } catch (e) {fail('profile',e);}
}

async function chooseArchive(file) {
  if (busy) return;
  if (!profile) return fail('profile');
  begin('Проверяем архив и обе сцены…');
  try {
    const session=await openRecording(profile,async()=>{
      need(identify(file.size)==='seek2','wrong-source');
      opened++;
      return new Uint8Array(await file.arrayBuffer());
    });
    await activate(session);
  } catch (e) {fail(pair?'comparison':'archive',e);}
}

function jump(t) {
  if (!pair || busy) return;
  pause();
  update(t);
}
function step(direction) {
  const {index,time}=pair.pose, keys=pair.drive.frames;
  const next=direction>0?index+1:index-Number(time===keys[index].t);
  jump(keys[Math.max(0,Math.min(next,570))].t);
}
function setSpeed(value) {
  speed=value;
  select('speed',speed);
  offset=pair.pose.time;
  origin=performance.now();
}
function tick() {
  if (!playing) return;
  try {
    const t=Math.min(4.5,offset+speed*(performance.now()-origin)/1000);
    update(t); // no last-key quantization in this view
    if (t===4.5) pause();
    else animation=requestAnimationFrame(tick);
  } catch {fail('desync');}
}
function play() {
  if (playing) return pause();
  if (pair.pose.time===4.5) update(0);
  setSpeed(speed);
  playing=true;
  el('playGlyph').setAttribute('href','#pauseIcon');
  el('play').setAttribute('aria-label','Пауза');
  animation=requestAnimationFrame(tick);
}

function guarded(fn) {
  return event=>{
    if (busy || !pair) return;
    try {fn(event);} catch {fail('desync');}
  };
}
function guide() {
  pause();
  label('details',pair?.data.kind==='demo'?
    'Сейчас показан программный робот. Его дорожки и опоры синтетические. Оригинал B не открыт.':
    profile?'Профиль '+profile.sha.slice(0,12)+'… проверен до открытия B.'+
      (report?' Сверены обе сцены на 571 ключе, 570 серединах и 8 пробах.':' Пять дорожек готовы.'):
      'Выберите локальный профиль этого комплекта.');
  el('guide').showModal();
}
for (const [key,field,handler] of [['pickDrive','drive',chooseProfile],['pickZip','zip',chooseArchive]]) {
  el(key).onclick=()=>{pause();el(field).click();};
  el(field).onchange=e=>{
    const file=e.target.files[0];
    e.target.value='';
    if (file) handler(file);
  };
}
el('help').onclick=guide;
el('about').onclick=guide;
el('demo').onclick=demo;
el('play').onclick=guarded(play);
el('start').onclick=guarded(()=>jump(0));
el('prev').onclick=guarded(()=>step(-1));
el('next').onclick=guarded(()=>step(1));
el('time').onpointerdown=pause;
el('time').oninput=guarded(e=>jump(Number(e.target.value)));
el('resetView').onclick=guarded(()=>view.select('oblique'));
el('floor').onclick=guarded(()=>{
  const on=!view.stats.grid;
  view.grid(on);
  pressed('floor',on);
});
el('highlight').onclick=guarded(()=>{
  pair.highlight(!pair.highlighted);
  el('stage').classList.toggle('off',!pair.highlighted);
  document.querySelector('.parts').classList.toggle('off',!pair.highlighted);
  pressed('highlight',pair.highlighted);
  view.draw();
});
for (const b of document.querySelectorAll('[data-view]')) b.onclick=guarded(()=>view.select(b.dataset.view));
for (const b of document.querySelectorAll('[data-t]')) b.onclick=guarded(()=>jump(Number(b.dataset.t)));
for (const b of document.querySelectorAll('[data-speed]')) b.onclick=guarded(()=>setSpeed(Number(b.dataset.speed)));
document.addEventListener('visibilitychange',()=>{if (document.hidden) pause();});
document.addEventListener('keydown',guarded(e=>{
  if (el('guide').open || e.altKey || e.ctrlKey || e.metaKey ||
    (e.code==='Space' && e.target.matches('button'))) return;
  const actions={Home:()=>jump(0),End:()=>jump(4.5),ArrowLeft:()=>step(-1),ArrowRight:()=>step(1),Space:play};
  if (actions[e.code]) {e.preventDefault(); actions[e.code]();}
}));

// Only aggregates are available to the browser test. No files or matrix arrays.
window.previewState=()=>({busy,failure,reason,kind:pair?.data.kind??null,playing,speed,opened,
  profile:profile?.sha??null,keys:profile?.keys??null,samples:profile?.samples??null,
  time:pair?.pose.time,index:pair?.pose.index,u:pair?.pose.u,held:pair?.pose.held,
  display:view?.stats??null,report});

try {
  view=stage(el('port'),fail,value=>select('view',value));
  await demo();
} catch {fail('webgl');}
