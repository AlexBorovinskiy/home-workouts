export const referencePlaybackViews = [
  {name: 'front', label: 'Спереди', offset: [2.5, .10, 0]},
  {name: 'side', label: 'Сбоку', offset: [0, .10, 2.5]},
  {name: 'oblique', label: 'Три четверти', offset: [1.8, .15, 1.8]}
];

const referencePrefix = 'reference-frame-';
const visualSquatPrefix = 'visual-squat-';

export function summarizeReferenceCycle(frames, rows) {
  const phases = frames.map(frame => frame.phase).filter((phase, i) => i === 0 || frames[i - 1].phase !== phase);
  const orderedCycle = [
    'standing,descent,bottom,ascent,standing',
    'standing,descent,bottom,ascent,return',
    'standing,descent,bottom,ascent,return,standing'
  ].includes(phases.join(','));
  const stop = frames.findIndex((frame, i) => rows[i]?.accepted !== true ||
    rows[i].t !== frame.t || rows[i].phase !== frame.phase);
  const acceptedFrames = stop === -1 ? frames.length : stop;
  const reportMatches = rows.length <= frames.length && (stop === -1 || rows.length <= stop + 1) &&
    rows.every((row, i) => row.t === frames[i]?.t && row.phase === frames[i]?.phase);
  const firstIncomplete = stop === -1 ? null : {
    t: frames[stop].t,
    reason: rows[stop]?.t === frames[stop].t && rows[stop]?.phase === frames[stop].phase ?
      (rows[stop].reason || 'Frame did not pass rig gates') : 'No matching evaluated frame'
  };
  return {
    complete: orderedCycle && reportMatches && stop === -1,
    orderedCycle, acceptedFrames, sourceFrames: frames.length, firstIncomplete
  };
}

export function referencePlaybackPrefix(index) {
  return referencePrefix + String(index).padStart(5, '0');
}

export function visualSquatPlaybackPrefix(index) {
  return visualSquatPrefix + String(index).padStart(5, '0');
}

export function createReferencePlaybackPage(trialId, frames) {
  return createPlaybackPage(trialId, frames, false);
}

export function createVisualSquatPlaybackPage(trialId, frames, comparison = []) {
  return createPlaybackPage(trialId, frames, true, comparison);
}

export function visualSquatComparisonFiles(comparison) {
  return comparison.flatMap(({phase, regions}) => regions.flatMap(({name}) =>
    ['before','after'].map(version => 'visual-squat-' + version + '-' + phase + '-' + name + '.jpg')));
}

function createPlaybackPage(trialId, frames, visual, comparison = []) {
  const framePrefix = visual ? visualSquatPrefix : referencePrefix;
  const title = visual ? 'Приседание · КТ-тренер' : 'Приседание на КТ-риге';
  const description = visual
    ? 'Модель 182 см · процедурная анимация, визуальная аппроксимация'
    : 'Запись <span id="trial"></span> · проверены покадровые ограничения рига';
  const additionalControls = visual
    ? '<button id="restart" type="button">Сначала</button><label class="repeat"><input id="repeat" type="checkbox"> Повтор</label>'
    : '';
  const comparisonControls = comparison.length ? `
    <details id="comparison">
      <summary>Суставы крупным планом · до и после</summary>
      <div class="controls">
        <label>Фаза <select id="compare-phase"></select></label>
        <label>Сустав <select id="compare-region"></select></label>
      </div>
      <div class="comparison-images">
        <figure><img id="compare-before" alt="Крупный план до коррекции"><figcaption>До</figcaption></figure>
        <figure><img id="compare-after" alt="Крупный план после коррекции"><figcaption>После</figcaption></figure>
      </div>
    </details>` : '';
  const data = JSON.stringify({
    trialId,
    views: referencePlaybackViews.map(({name, label}) => ({name, label})),
    timestamps: frames.map(frame => frame.t), comparison
  }).replaceAll('<', '\\u003c');
  return `<!doctype html>
<html lang="ru">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${title}</title>
<style>
  body{margin:0;padding:1rem;background:#111827;color:#f8fafc;font:1rem system-ui}
  main{max-width:65rem;margin:auto}
  h1{margin:0 0 .35rem;font-size:1.5rem}
  p{margin:0 0 .8rem;color:#cbd5e1}
  img{display:block;width:100%;max-height:65vh;aspect-ratio:11/9;object-fit:contain;background:#0b1220;border-radius:.5rem}
  .controls{display:flex;align-items:center;flex-wrap:wrap;gap:.75rem;padding-top:.75rem}
  button,select{min-height:44px;font:inherit;padding:.55rem;background:#26374b;color:inherit;border:1px solid #718399;border-radius:.4rem}
  .repeat{display:inline-flex;min-height:44px;align-items:center;gap:.35rem}
  input[type=range]{display:block;width:100%;margin:.8rem 0;accent-color:#7dd3fc}
  output{font-variant-numeric:tabular-nums}
  #comparison summary{cursor:pointer}
  .comparison-images{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.8rem;margin-top:.8rem}
  .comparison-images figure{margin:0}
  .comparison-images img{aspect-ratio:2/1}
  .comparison-images figcaption{padding:.3rem 0}
  @media(max-width:38rem){.comparison-images{grid-template-columns:1fr}}
</style>
<main>
  <h1>${title}</h1>
  <p>${description}</p>
  <img id="frame" alt="КТ-модель в выбранной позе">
  <div class="controls">
    <button id="toggle" type="button">Воспроизвести</button>
    ${additionalControls}
    <label>Ракурс <select id="view"></select></label>
    <output id="time" for="seek" aria-live="off"></output>
  </div>
  <input id="seek" type="range" min="0" step="1" value="0" aria-label="${visual ? 'Шкала времени' : 'Кадр исходной записи'}">
  ${comparisonControls}
</main>
<script type="application/json" id="track">${data}</script>
<script>
  const {trialId, views, timestamps, comparison} = JSON.parse(document.getElementById('track').textContent);
  const byId = id => document.getElementById(id);
  const seek = byId('seek'), view = byId('view'), toggle = byId('toggle');
  const frameImage = byId('frame'), repeat = byId('repeat'), restart = byId('restart');
  const timeOutput = byId('time'), trial = byId('trial');
  if (comparison.length) {
    const pane = byId('comparison'), phases = byId('compare-phase'), regions = byId('compare-region');
    phases.replaceChildren(...comparison.map(({phase,label}) => new Option(label,phase)));
    const refreshImages = () => {
      for (const version of ['before','after']) {
        byId('compare-' + version).src = 'visual-squat-' + version + '-' + phases.value + '-' + regions.value + '.jpg';
      }
    };
    const refreshRegions = () => {
      const old = regions.value;
      const current = comparison.find(({phase}) => phase === phases.value);
      regions.replaceChildren(...current.regions.map(({name,label}) => new Option(label,name)));
      if (current.regions.some(({name}) => name === old)) regions.value = old;
      if (pane.open) refreshImages();
    };
    pane.ontoggle = () => { if (pane.open) refreshRegions(); };
    phases.onchange = refreshRegions;
    regions.onchange = refreshImages;
  }
  const last = timestamps.length - 1;
  const startTime = timestamps[0];
  const duration = timestamps[last] - startTime;
  const framePrefix = ${JSON.stringify(framePrefix)};
  const prefetched = new Map();
  let index = 0, started = null, animation = 0;
  if (trial) trial.textContent = trialId;
  seek.max = last;
  view.replaceChildren(...views.map(({name, label}) => new Option(label, name)));
  function frameUrl(frame) {
    return framePrefix + String(frame).padStart(5, '0') + '-' + view.value + '.jpg';
  }
  function preloadNext(frame) {
    const upcoming = new Set();
    const steps = Math.min(last, 8);
    for (let step = 1; step <= steps; step += 1) {
      let next = frame + step;
      if (next > last && repeat.checked) next %= last + 1;
      if (next > last) break;
      const url = frameUrl(next);
      upcoming.add(url);
      if (prefetched.has(url)) continue;
      const image = new Image();
      image.src = url;
      prefetched.set(url, image);
    }
    for (const url of prefetched.keys()) if (!upcoming.has(url)) prefetched.delete(url);
  }
  function show(frame) {
    index = frame;
    seek.value = frame;
    frameImage.src = frameUrl(frame);
    const current = (timestamps[frame] - startTime).toFixed(2);
    timeOutput.textContent = current${visual ? " + ' / ' + duration.toFixed(2)" : ''} + ' с';
    seek.setAttribute('aria-valuetext', current + ' с');
    if (repeat) preloadNext(frame);
  }
  function stop() {
    cancelAnimationFrame(animation);
    started = null;
    toggle.textContent = 'Воспроизвести';
  }
  function tick(now) {
    const elapsed = (now - started) / 1000;
    if (elapsed >= duration) {
      if (!repeat?.checked || duration <= 0) {
        show(last);
        stop();
        return;
      }
      started += Math.floor(elapsed / duration) * duration * 1000;
      show(0);
    }
    const time = startTime + (now - started) / 1000;
    let next = index;
    while (next < last && timestamps[next + 1] <= time) next += 1;
    if (next !== index) show(next);
    if (index === last) stop();
    else animation = requestAnimationFrame(tick);
  }
  toggle.onclick = () => {
    if (started !== null) { stop(); return; }
    if (index === last) show(0);
    started = performance.now() - (timestamps[index] - startTime) * 1000;
    toggle.textContent = 'Пауза';
    animation = requestAnimationFrame(tick);
  };
  seek.oninput = () => { stop(); show(Number(seek.value)); };
  view.onchange = () => show(index);
  if (repeat) repeat.onchange = () => preloadNext(index);
  if (restart) restart.onclick = () => {
    show(0);
    if (started !== null) started = performance.now();
  };
  show(0);
</script>
</html>`;
}
