export function createCtAnklePlayer(report) {
  const data = JSON.stringify(Object.fromEntries(Object.entries(report.sides).map(([side, entry])=>[side,{
    talocrural:entry.talocrural,subtalar:entry.subtalar,axisAngleDeg:entry.axisAngleDeg,footPitchDeg:entry.footPitchDeg,
    motions:Object.fromEntries(Object.entries(entry.motions).map(([joint, motion])=>[joint,{
      range:motion.range,beforeHitFrames:motion.beforeHitFrames,afterHitFrames:motion.afterHitFrames,
      sampleCount:motion.sampleCount,rendered:motion.rendered.map(({angle,before,after})=>({angle,before,after})),
    }])),
  }]))).replaceAll('<','\\u003c');
  return `<!doctype html>
<html lang="ru">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Суставы стопы · КТ-риг</title>
<style>
  body{margin:0;padding:1rem;background:#111827;color:#f8fafc;font:1rem system-ui}
  main{max-width:72rem;margin:auto}
  h1{font-size:1.6rem;margin:0 0 .6rem}
  p{color:#cbd5e1}
  .controls{display:flex;gap:.8rem;flex-wrap:wrap;align-items:center}
  button,select{min-height:44px;font:inherit;padding:.45rem;background:#26374b;color:inherit;border:1px solid #718399;border-radius:.4rem}
  input[type=range]{display:block;width:100%;margin:.9rem 0;accent-color:#93c5fd}
  .pair{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.8rem}
  figure{margin:0}
  img{width:100%;display:block;aspect-ratio:2/1;object-fit:contain;background:#0b1220;border-radius:.4rem}
  figcaption{padding:.35rem 0;color:#dbeafe}
  #angle,#hits{font-variant-numeric:tabular-nums}
  .legend{font-size:.92rem}
  @media(max-width:39rem){.pair{grid-template-columns:1fr}}
</style>
<main>
  <h1>Голеностопный и подтаранный суставы</h1>
  <p>КТ-модель · 0° соответствует исходной позе донора. Диапазоны проверены на костных сетках.</p>
  <div class="controls">
    <label>Сторона <select id="side"><option value="r">Правая</option><option value="l">Левая</option></select></label>
    <label>Движение <select id="joint"><option value="ankle">Тыльное / подошвенное сгибание</option><option value="subtalar">Подтаранное вращение</option></select></label>
    <label>Ракурс <select id="view"><option value="side">Сбоку</option><option value="front">Спереди</option></select></label>
    <button id="play" type="button">Воспроизвести</button>
    <button id="zero" type="button">К 0°</button>
    <output id="angle" for="seek"></output>
  </div>
  <input id="seek" type="range" aria-label="Угол сустава" min="0" step="1">
  <div class="pair">
    <figure><img id="before" alt="КТ-сетки с одним шарниром"><figcaption>Только вращение</figcaption></figure>
    <figure><img id="after" alt="КТ-сетки с калиброванным движением"><figcaption>Калиброванное движение</figcaption></figure>
  </div>
  <p class="legend">Большеберцовая — сиреневая · малоберцовая — голубая · таранная — янтарная · пяточная — зелёная</p>
  <p id="hits" aria-live="polite"></p>
  <p id="range"></p>
</main>
<script type="application/json" id="data">${data}</script>
<script>
  const data=JSON.parse(document.querySelector('#data').textContent);
  const get=id=>document.getElementById(id);
  const side=get('side'),joint=get('joint'),view=get('view'),seek=get('seek'),play=get('play');
  const showHits=hits=>hits.map(pair=>pair.replace('TIBIA','Большеберцовая').replace('FIBULA','Малоберцовая')
    .replace('TALUS','Таранная').replace('CALCANEUS','Пяточная')).join(', ')||'0 пар';
  let index=0,timer=null,direction=1;
  const motion=()=>data[side.value].motions[joint.value];
  function show(){
    const item=motion().rendered[index];
    seek.value=index;
    seek.setAttribute('aria-valuetext',item.angle+'°');
    const d=item.angle===0?'КТ-поза':joint.value==='ankle'?(item.angle>0?'тыльное':'подошвенное'):(item.angle>0?'инверсия':'эверсия');
    get('angle').textContent=item.angle+'° · '+d;
    for(const version of ['before','after']){
      get(version).src=['ankle',side.value,joint.value,view.value,version,String(index).padStart(3,'0')].join('-')+'.jpg';
    }
    get('hits').textContent='Пересечения в этом кадре · только вращение — '+showHits(item.before)+' · калибровка — '+showHits(item.after);
    const m=motion();
    get('range').textContent='Проверено '+m.sampleCount+' положений с шагом 0,25° в диапазоне '+m.range[0]+'…'+m.range[1]+'°. Кадры с пересечениями '+m.beforeHitFrames+' → '+m.afterHitFrames+'.';
  }
  function stop(){clearInterval(timer);timer=null;play.textContent='Воспроизвести'}
  function reset(){stop();index=motion().rendered.findIndex(frame=>frame.angle===0);seek.max=motion().rendered.length-1;show()}
  play.onclick=()=>{
    if(timer!==null){stop();return}
    play.textContent='Пауза';
    timer=setInterval(()=>{
      if(index+direction<0||index+direction>Number(seek.max))direction*=-1;
      index+=direction;show();
    },150);
  };
  for(const control of [side,joint])control.onchange=reset;
  view.onchange=show;
  seek.oninput=()=>{stop();index=Number(seek.value);show()};
  get('zero').onclick=reset;
  reset();
</script>
</html>`;
}
