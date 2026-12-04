import {createHash} from 'node:crypto';
import {readFile, writeFile} from 'node:fs/promises';
import {join} from 'node:path';

const [folder] = process.argv.slice(2);
if (!folder) throw Error('Pass the extracted checked bilateral CT surface archive directory');
const read = name => readFile(join(folder, name));
const [bytes, metadata] = await Promise.all([read('bilateral-surface.json'), read('source.json')]);
const report = JSON.parse(bytes);
const {sourceCommit, reportSha256} = JSON.parse(metadata);
const digest = createHash('sha256').update(bytes).digest('hex');
if (report.schema !== 'ct-bilateral-surface-v1' || digest !== reportSha256 || !/^[a-f0-9]{40}$/.test(sourceCommit)) {
  throw Error('Bilateral surface report source or hash mismatch');
}

const views = new Map(report.gallery.map(row => [row.view, row.label]));
const files = await Promise.all(report.gallery.map(async row => {
  if (!/^bilateral-[0-9]{3}-(front|side|oblique|hips|knees)\.jpg$/.test(row.file)) {
    throw Error('Invalid matched CT render filename');
  }
  const image = await read(row.file);
  if (image[0] !== 0xff || image[1] !== 0xd8 || image.at(-2) !== 0xff || image.at(-1) !== 0xd9) {
    throw Error('Invalid matched CT JPEG ' + row.file);
  }
  return {...row, encoded: image.toString('base64')};
}));
const samples = report.samples.map(({ankleAdvanceDeg, accepted, legs, crossSideIntersections}) => {
  const renders = files.filter(row => row.ankleAdvanceDeg === ankleAdvanceDeg);
  if (renders.length !== views.size || new Set(renders.map(row => row.view)).size !== views.size ||
      renders.some(row => row.accepted !== accepted)) throw Error('Bilateral views do not match the audit result');
  return {
    angle: ankleAdvanceDeg,
    accepted,
    images: Object.fromEntries(renders.map(row => [row.view, row.encoded])),
    faults: [...crossSideIntersections, ...['r', 'l'].flatMap(side => [
      ...legs[side].intersections.map(pair => side.toUpperCase() + ' ' + pair),
      ...(!legs[side].hip.allowed ? [side.toUpperCase() + ' ' + legs[side].hip.reason] : []),
    ])],
  };
});

const data = JSON.stringify({sourceCommit, samples, views: [...views]}).replaceAll('<', '\\u003c');
const html = `<!doctype html>
<html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Таз и ноги с фиксированной опорой</title>
<style>
:root{color-scheme:dark;font:16px/1.5 system-ui,sans-serif;background:#0b1220;color:#e5edf8}
body{margin:0}main{max-width:62rem;margin:auto;padding:1.25rem}
h1{font-size:clamp(1.65rem,5vw,2.4rem);line-height:1.15;margin:0 0 .45rem}
p{color:#b4c3db}.controls{display:flex;flex-wrap:wrap;gap:.8rem;margin:1.1rem 0;align-items:end}
label{display:grid;min-width:0;gap:.25rem;color:#c5d0e3}
button,select{background:#131e30;color:inherit;padding:.45rem;border:1px solid #53627d;font:inherit;border-radius:.4rem}
button:focus-visible,select:focus-visible,input:focus-visible{outline:2px solid #94d8fa;outline-offset:3px}
button:disabled{opacity:.55}img{display:block;width:100%;height:auto;border-radius:.5rem}
output{color:#d2e4ff}output[data-rejected]{color:#ffcca7}
</style>
<main><h1>Таз и ноги с фиксированной опорой</h1>
<p>КТ-позы при движении обеих голеней вперёд. Отчёт проверяет костные поверхности, тазобедренные соединения и неподвижность стоп. Баланс всего тела требует отдельного прогона.</p>
<div class="controls">
<label>Ракурс<select id="view"></select></label>
<label>Поза<input id="pose" type="range" min="0" value="0"></label>
<button id="play" type="button">Воспроизвести</button>
</div>
<img id="image" alt="КТ-рендер таза, ног и плоскости опоры">
<p><output id="status" aria-live="polite"></output></p>
<p id="faults" hidden></p>
</main>
<script>
const data=${data};
const view=document.getElementById('view'),pose=document.getElementById('pose');
const play=document.getElementById('play'),image=document.getElementById('image');
const status=document.getElementById('status'),faults=document.getElementById('faults');
pose.max=data.samples.length-1;
for(const [id,label] of data.views)view.add(new Option(label,id));
view.value='oblique';
const rejected=data.samples.findIndex(sample=>!sample.accepted);
const prefix=rejected<0?data.samples.length:rejected;
const forward=Array.from({length:prefix},(_,i)=>i);
const path=[...forward,...forward.slice(0,-1).reverse()];
let interval,playIndex=0;
function draw(index){
 const sample=data.samples[index];
 pose.value=index;
 image.src='data:image/jpeg;base64,'+sample.images[view.value];
 const angle='Голени +'+sample.angle.toLocaleString('ru-RU',{maximumFractionDigits:2})+'°';
 pose.setAttribute('aria-valuetext',angle);
 status.textContent=angle+' · '+(sample.accepted?'проверки пройдены':'диагностический отказ');
 status.toggleAttribute('data-rejected',!sample.accepted);
 faults.textContent=sample.faults.join(' · ');
 faults.hidden=!sample.faults.length;
}
function stop(){
 clearInterval(interval);
 interval=undefined;
 play.textContent='Воспроизвести';
}
function start(){
 if(interval!==undefined){stop();return;}
 draw(path[0]);
 playIndex=1;
 play.textContent='Пауза';
 interval=setInterval(()=>{
  draw(path[playIndex++]);
  if(playIndex===path.length)stop();
 },250);
}
view.onchange=()=>draw(Number(pose.value));
pose.oninput=()=>{stop();draw(Number(pose.value));};
play.disabled=path.length<3;
play.onclick=start;
draw(0);
</script></html>`;
await writeFile(join(folder, 'ct-bilateral-gallery.html'), html);
