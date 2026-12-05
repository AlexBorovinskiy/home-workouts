import {createHash} from 'node:crypto';
import {readFile, writeFile} from 'node:fs/promises';
import {join} from 'node:path';

const [folder] = process.argv.slice(2);
if (!folder) throw Error('Pass the extracted axial registration results folder');

const read = file => readFile(join(folder, file));
const bytes = await read('axial-registration.json');
const report = JSON.parse(bytes);
const reportSha256 = createHash('sha256').update(bytes).digest('hex');
const source = await read('source.json').then(JSON.parse, error => {
  if (error.code !== 'ENOENT') throw error;
  return {};
});
if (source.reportSha256 !== undefined && source.reportSha256 !== reportSha256) {
  throw Error('The axial registration report checksum does not match source.json');
}

const stageLabels = {
  donor: 'Донорское положение',
  registered: 'После регистрации',
  standing: 'Исходная стойка',
};
const viewLabels = {
  sagittal: 'Сбоку',
  posterior: 'Сзади',
  oblique: 'Три четверти',
  l2l1: 'L2–L1 крупным планом',
  l5s1: 'L5–S1 крупным планом',
};
const stages = Object.fromEntries(await Promise.all(Object.entries(stageLabels).map(async ([id, label]) => {
  const pairs = report.stages?.[id]?.pairs;
  if (!Array.isArray(pairs) || !pairs.length || new Set(pairs.map(row => row?.pair)).size !== pairs.length ||
      pairs.some(row => typeof row?.pair !== 'string' || !row.pair || typeof row.hit !== 'boolean' ||
        (row.triangleHits != null && (!Number.isSafeInteger(row.triangleHits) || row.triangleHits < 0)))) {
    throw Error('Invalid or ambiguous measured pairs for ' + id);
  }
  const images = await Promise.all(Object.keys(viewLabels).map(async view => {
    const file = 'registration-' + id + '-' + view + '.jpg';
    const jpeg = await read(file);
    if (jpeg[0] !== 0xff || jpeg[1] !== 0xd8 || jpeg.at(-2) !== 0xff || jpeg.at(-1) !== 0xd9) {
      throw Error('Invalid CT JPEG ' + file);
    }
    return [view, jpeg.toString('base64')];
  }));
  return [id, {
    label,
    pairs: pairs.map(({pair, hit, triangleHits, directionDisagrees, truncated, coplanarOrDegenerate}) =>
      ({pair, hit, triangleHits, directionDisagrees, truncated, coplanarOrDegenerate})),
    images: Object.fromEntries(images),
  }];
})));
const data = JSON.stringify({stages, views: viewLabels, reportSha256}).replaceAll('<', '\\u003c');

await writeFile(join(folder, 'ct-axial-registration.html'), `<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Поясничный отдел на КТ</title>
<link rel="icon" href="data:,">
<style>
:root{color-scheme:dark;font:16px/1.5 system-ui,sans-serif;background:#0b1220;color:#e5edf8}
body{margin:0}main{max-width:76rem;margin:auto;padding:clamp(1rem,3vw,2rem)}
h1{font-size:clamp(1.7rem,4vw,2.6rem);line-height:1.13;margin:0 0 .45rem}
h2{font-size:1.12rem;line-height:1.25;margin:0 0 .2rem}
p{margin:.5rem 0;color:#b8c7dd}header>p{max-width:49rem}
.controls{display:flex;flex-wrap:wrap;gap:.7rem 1rem;margin:1.35rem 0 1rem}
label{display:grid;min-width:0;gap:.3rem;color:#c5d0e3}
select{max-width:100%;background:#131e30;color:inherit;padding:.45rem .6rem;border:1px solid #53627d;font:inherit;border-radius:.45rem}
select:focus-visible,summary:focus-visible{outline:2px solid #94d8fa;outline-offset:3px}
.layout{display:grid;grid-template-columns:minmax(0,1fr) minmax(16rem,20rem);align-items:start;gap:1rem}
figure{min-width:0;margin:0}.capture{overflow:hidden;background:#0f1829;border:1px solid #344360;border-radius:.55rem}
img{display:block;width:100%;height:auto}.close-up img{transform:scale(1.65);transform-origin:50% 46%}
figcaption{margin:.5rem 0;color:#becde3;font-size:.92rem}
.segment-swatch{display:inline-block;width:.9em;height:.16em;background:#ffc36f;margin-right:.45em;vertical-align:middle;border-radius:1em}
aside{min-width:0;background:#111b2d;padding:1rem;border:1px solid #344360;border-radius:.55rem}
output{color:#c3d4ed}ul{list-style:none;padding:0;margin:.6rem 0 .15rem}
li{display:flex;justify-content:space-between;align-items:baseline;gap:.6rem;border-top:1px solid #2d3b54;padding:.48rem 0;overflow-wrap:anywhere}
li strong{flex:none;color:#ffd69c;font-variant-numeric:tabular-nums}
details{margin-top:.65rem;color:#b8c7dd}summary{cursor:pointer;color:#d4e4fa}details p{font-size:.92rem;overflow-wrap:anywhere}
#flags{color:#ffd69c}
@media(max-width:50rem){.layout{grid-template-columns:minmax(0,1fr)}}
</style>
</head>
<body>
<main>
<header>
<h1>Поясничный отдел на КТ</h1>
<p>Сопоставление донорского положения, зарегистрированной модели и исходной стойки. Для каждой пары костей указано число пар пересекающихся треугольников.</p>
</header>
<div class="controls">
<label>Положение<select id="stage"></select></label>
<label>Ракурс<select id="view"></select></label>
</div>
<div class="layout">
<figure>
<div class="capture" id="capture"><img id="image" alt="КТ-рендер поясницы и таза"></div>
${report.overlays === 'triangle-intersection-segments'
  ? '<figcaption id="legend"><span class="segment-swatch" aria-hidden="true"></span>Янтарные линии показывают участки пересечения поверхностей.</figcaption>'
  : ''}
</figure>
<aside aria-labelledby="measure-heading">
<h2 id="measure-heading">Пересечения в выбранном положении</h2>
<p><output id="count" aria-live="polite"></output></p>
<ul id="crossings" aria-label="Пересекающиеся пары"></ul>
<p id="flags" hidden></p>
<details id="other-pairs" hidden><summary>Пары без пересечений поверхностей</summary><p id="separated"></p></details>
</aside>
</div>
<footer><p>КТ-поверхности BoneHub Visible Human Male · CC BY 4.0</p></footer>
</main>
<script type="application/json" id="gallery-data">${data}</script>
<script>
const byId=id=>document.getElementById(id);
const {stages,views}=JSON.parse(byId('gallery-data').textContent);
const stage=byId('stage'),view=byId('view'),image=byId('image'),count=byId('count');
const flags=byId('flags'),crossings=byId('crossings'),otherPairs=byId('other-pairs'),separated=byId('separated');
const boneLabels={sacrum:'Крестец',pelvis_r:'Правая тазовая кость',pelvis_l:'Левая тазовая кость'};
const bone=name=>boneLabels[name]??name.replace(/^lumbar(\\d+)$/,'L$1').replace(/^thoracic(\\d+)$/,'T$1');
const pairLabel=name=>name.split('–').map(bone).join(' — ');
for (const [id,{label}] of Object.entries(stages)) stage.add(new Option(label,id));
for (const [id,label] of Object.entries(views)) view.add(new Option(label,id));

function showView(){
 const current=stages[stage.value];
 image.src='data:image/jpeg;base64,'+current.images[view.value];
 image.alt='КТ-рендер. '+current.label+' · '+views[view.value];
 byId('capture').classList.toggle('close-up',view.value==='l2l1'||view.value==='l5s1');
}
function showStage(){
 const current=stages[stage.value];
 const hits=current.pairs.filter(row=>row.hit),clear=current.pairs.filter(row=>!row.hit);
 count.textContent='Пересекающиеся пары · '+hits.length+' из '+current.pairs.length;
 crossings.hidden=!hits.length;
 crossings.replaceChildren(...hits.map(row=>{
  const item=document.createElement('li'),label=document.createElement('span');
  item.dataset.pair=row.pair;
  label.textContent=pairLabel(row.pair);
  item.append(label);
  if(row.triangleHits!=null){
   const value=document.createElement('strong');
   value.textContent=row.triangleHits;
   value.setAttribute('aria-label','Пар пересекающихся треугольников · '+row.triangleHits);
   item.append(value);
  }
  return item;
 }));
 const warnings=current.pairs.flatMap(row=>{
  const names=[];
  if(row.directionDisagrees)names.push('расхождение направлений проверки');
  if(row.truncated)names.push('подсчёт ограничен');
  if(row.coplanarOrDegenerate)names.push('совпадающие или вырожденные треугольники');
  return names.length?[pairLabel(row.pair)+' · '+names.join(', ')]:[];
 });
 flags.hidden=!warnings.length;
 flags.textContent=warnings.join(' | ');
 otherPairs.hidden=!clear.length;
 separated.textContent=clear.map(row=>pairLabel(row.pair)).join(' · ');
 showView();
}
stage.onchange=showStage;
view.onchange=showView;
showStage();
</script>
</body>
</html>`);
