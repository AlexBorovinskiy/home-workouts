import {createHash} from 'node:crypto';
import {readFile, writeFile} from 'node:fs/promises';
import {join} from 'node:path';

const [folder, mode = 'rigid'] = process.argv.slice(2);
if (!['rigid', 'flexed'].includes(mode)) throw Error('Expected rigid or flexed gallery');
const trial = mode === 'flexed';
if (!folder) throw Error('Pass the extracted checked axial CT archive directory');
const read = file => readFile(join(folder, file));
const sha256 = bytes => createHash('sha256').update(bytes).digest('hex');
const [surfaceBytes, trackBytes, support, source] = await Promise.all([
  read('axial-surface.json'), read(trial ? 'ct-bilateral-lumbar-track.json' : 'ct-bilateral-axial-track.json'),
  read(trial ? 'bilateral-lumbar-support.json' : 'bilateral-axial-support.json').then(JSON.parse), read('source.json').then(JSON.parse),
]);
const surface = JSON.parse(surfaceBytes);
const track = JSON.parse(trackBytes);
if (surface.schema !== 'ct-bilateral-axial-surface-v1' || sha256(surfaceBytes) !== source.reportSha256 ||
    sha256(trackBytes) !== support.inputsSha256.wholeBodyTrack || track.rigReference !== surface.rigReference ||
    track.frames.length !== surface.tracks[mode]?.length || track.frames.length !== support.samples.length) {
  throw Error('The axial surface and support reports must describe the same checked track');
}
const views = new Map(surface.views.map(row => [row.view, row.label]));
const frames = await Promise.all(surface.tracks[mode].map(async (row, index) => {
  const match = surface.views.filter(view => view.index === index);
  const proof = support.samples[index];
  if (match.length !== 4 || new Set(match.map(view => view.view)).size !== 4 ||
      row.t !== track.frames[index].t || row.t !== proof.t ||
      row.ankleAdvanceDeg !== proof.ankleAdvanceDeg || !Number.isFinite(proof.worstCompressedShellMarginMm)) {
    throw Error('Axial frame, evidence or image mapping mismatch');
  }
  const images = await Promise.all(match.map(async ({view, file, ankleAdvanceDeg}) => {
    if (!/^axial-[0-9]{3}-(front|side|oblique|lumbar)\.jpg$/.test(file) || ankleAdvanceDeg !== row.ankleAdvanceDeg) {
      throw Error('Invalid matched axial CT picture');
    }
    const jpeg = await read(file);
    if (jpeg[0] !== 0xff || jpeg[1] !== 0xd8 || jpeg.at(-2) !== 0xff || jpeg.at(-1) !== 0xd9) {
      throw Error('Invalid axial JPEG ' + file);
    }
    return [view, jpeg.toString('base64')];
  }));
  return {
    t: row.t, angle: row.ankleAdvanceDeg, shellMarginMm: proof.worstCompressedShellMarginMm,
    addedCrossings: row.relativeToStanding.added, images: Object.fromEntries(images),
    ...(trial && {flexion: row.lumbarFlexDeg,
      countIncreases: row.relativeToRigid.changedIntersectingTriangleCounts
        .filter(({before, after}) => after > before).map(({pair}) => pair)}),
  };
}));
const baseline = surface.baseline.filter(pair => pair.hit).map(pair => pair.pair);
const data = JSON.stringify({frames, views: [...views], baseline, trial}).replaceAll('<', '\\u003c');

await writeFile(join(folder, 'ct-bilateral-axial.html'), `<!doctype html>
<html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>${trial ? 'Пробный наклон поясницы' : 'КТ-модель с фиксированной опорой'}</title>
<style>
:root{color-scheme:dark;font:16px/1.5 system-ui,sans-serif;background:#0b1220;color:#e5edf8}
body{margin:0}main{max-width:60rem;margin:auto;padding:1.25rem}
h1{font-size:clamp(1.65rem,5vw,2.4rem);line-height:1.15;margin:0 0 .45rem}
p{color:#b4c3db}.controls{display:flex;flex-wrap:wrap;gap:.8rem;margin:1.1rem 0;align-items:end}
label{display:grid;min-width:0;gap:.25rem;color:#c5d0e3}
button,select{background:#131e30;color:inherit;padding:.45rem;border:1px solid #53627d;font:inherit;border-radius:.4rem}
button:focus-visible,select:focus-visible,input:focus-visible{outline:2px solid #94d8fa;outline-offset:3px}
img{display:block;width:100%;height:auto;border-radius:.5rem}output{color:#d2e4ff}
#crossings{color:#ffcca7}
</style>
<main><h1>${trial ? 'Пробный наклон поясницы' : 'КТ-модель с фиксированной опорой'}</h1>
<p>${trial
  ? 'Процедурный вариант со сгибанием поясницы до 2° при том же движении голени. Отмечены новые пересечения и увеличение числа пересекающихся треугольников относительно парных кадров контрольной записи.'
  : 'Голени наклоняются вперёд и возвращаются в стойку. Крестец, поясница и корпус сохраняют исходное положение относительно таза. Запас опоры показывает расстояние от расчётной проекции массы до края контура сжатой подошвы.'}</p>
<div class="controls">
<label>Ракурс<select id="view"></select></label>
<label>Кадр<input id="pose" type="range" min="0" value="0"></label>
<button id="play" type="button">Воспроизвести</button>
</div>
<img id="image" alt="Исходная КТ-геометрия в выбранном кадре">
<p><output id="status" aria-live="polite"></output></p>
<p id="crossings" hidden></p>
<details id="standing-crossings" hidden><summary id="standing-summary"></summary><p id="standing-pairs"></p></details>
</main>
<script>
const data=${data};
const get=id=>document.getElementById(id);
const view=get('view'),pose=get('pose'),play=get('play'),image=get('image');
const status=get('status'),crossings=get('crossings');
const format=new Intl.NumberFormat('ru-RU',{maximumFractionDigits:2});
let index=0, timer;
if(data.baseline.length){
 get('standing-crossings').hidden=false;
 get('standing-summary').textContent='Пересечения в исходной стойке · '+data.baseline.length+' пар';
 get('standing-pairs').textContent=data.baseline.join(' · ');
}
pose.max=data.frames.length-1;
for(const [id,label] of data.views)view.add(new Option(label,id));
view.value='oblique';
function draw(next){
 index=next;
 pose.value=index;
 const frame=data.frames[index];
 image.src='data:image/jpeg;base64,'+frame.images[view.value];
 const angle='Голени +'+format.format(frame.angle)+'°';
 pose.setAttribute('aria-valuetext',angle+' · кадр '+(index+1));
 status.textContent=angle+(data.trial?' · поясница +'+format.format(frame.flexion)+'°':'')
   +' · запас опоры '+format.format(frame.shellMarginMm)+' мм';
 const issues=[];
 if(frame.addedCrossings.length)issues.push('Новые пересечения · '+frame.addedCrossings.join(', '));
 if(frame.countIncreases?.length)issues.push('Больше пересекающихся треугольников · '+frame.countIncreases.join(', '));
 crossings.hidden=!issues.length;
 crossings.textContent=issues.join(' | ');
}
function pause(){
 clearTimeout(timer);
 timer=undefined;
 play.textContent='Воспроизвести';
}
function schedule(){
 const next=data.frames[index+1];
 if(!next){pause();return;}
 timer=setTimeout(()=>{draw(index+1);schedule();},1000*(next.t-data.frames[index].t));
}
function toggle(){
 if(timer!==undefined){pause();return;}
 if(index===data.frames.length-1)draw(0);
 play.textContent='Пауза';
 schedule();
}
view.onchange=()=>draw(index);
pose.oninput=()=>{pause();draw(Number(pose.value));};
play.onclick=toggle;
draw(0);
</script></html>`);
