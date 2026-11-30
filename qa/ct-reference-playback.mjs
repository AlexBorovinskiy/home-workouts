export const referencePlaybackViews = [
  {name: 'front', label: 'Спереди', offset: [2.5, .10, 0]},
  {name: 'side', label: 'Сбоку', offset: [0, .10, 2.5]},
  {name: 'oblique', label: 'Три четверти', offset: [1.8, .15, 1.8]}
];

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
  return 'reference-frame-' + String(index).padStart(5, '0');
}

export function createReferencePlaybackPage(trialId, frames) {
  const data = JSON.stringify({
    trialId,
    views: referencePlaybackViews.map(({name, label}) => ({name, label})),
    timestamps: frames.map(frame => frame.t)
  }).replaceAll('<', '\\u003c');
  return `<!doctype html>
<html lang="ru">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Приседание на КТ-риге</title>
<style>
  body{margin:0;padding:1rem;background:#111827;color:#f8fafc;font:1rem system-ui}
  main{max-width:70rem;margin:auto}
  h1{margin-top:0;font-size:1.5rem}
  img{display:block;width:100%;aspect-ratio:11/9;object-fit:contain;background:#0b1220}
  .controls{display:flex;align-items:center;flex-wrap:wrap;gap:.75rem;padding-top:.75rem}
  button,select{font:inherit;padding:.55rem;background:#26374b;color:inherit;border:1px solid #718399;border-radius:.4rem}
  input{width:100%;margin:.8rem 0}
</style>
<main>
  <h1>Приседание на КТ-риге</h1>
  <p>Запись <span id="trial"></span> · проверены покадровые ограничения рига</p>
  <img id="frame" alt="КТ-модель в выбранной позе">
  <div class="controls">
    <button id="toggle" type="button">Воспроизвести</button>
    <label>Ракурс <select id="view"></select></label>
    <output id="time" for="seek"></output>
  </div>
  <input id="seek" type="range" min="0" step="1" value="0" aria-label="Кадр исходной записи">
</main>
<script type="application/json" id="track">${data}</script>
<script>
  const {trialId, views, timestamps} = JSON.parse(document.getElementById('track').textContent);
  const byId = id => document.getElementById(id);
  const seek = byId('seek'), view = byId('view'), toggle = byId('toggle');
  const last = timestamps.length - 1;
  const startTime = timestamps[0];
  let index = 0, started = null, animation = 0;
  byId('trial').textContent = trialId;
  seek.max = last;
  view.replaceChildren(...views.map(({name, label}) => new Option(label, name)));
  function show(frame) {
    index = frame;
    seek.value = frame;
    byId('frame').src = 'reference-frame-' + String(frame).padStart(5, '0') + '-' + view.value + '.jpg';
    byId('time').textContent = (timestamps[frame] - startTime).toFixed(2) + ' с';
  }
  function stop() {
    cancelAnimationFrame(animation);
    started = null;
    toggle.textContent = 'Воспроизвести';
  }
  function tick(now) {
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
  show(0);
</script>
</html>`;
}
