// Read the A/B panel on its own clock updates. No writes to viewer or timers.
({mode, action, edges}) => {
  const el = id => document.getElementById(id);
  const {frames} = window.CT_REPLAY;
  const [left, enter, leave, right] = edges;
  const keys = () => frames.length === 481 && frames[0].t === 0 && frames[480].t === 4.5 &&
    frames[239].t === left && frames[240].t === enter && frames[240].holdUntil === leave &&
    frames[241].t === right;
  const selected = () => (mode === 'A' || mode === 'B') && !el('ab-lock').checked &&
    el('ab-a').getAttribute('aria-pressed') === String(mode === 'A') &&
    el('ab-b').getAttribute('aria-pressed') === String(mode === 'B');
  const equal = (a,b) => a.length === b.length &&
    a.every((m,i) => m.length === b[i].length && m.every((v,k) => v === b[i][k]));
  function valid(s) {
    const t = s.playbackTime, i = s.index, f = frames[i], next = frames[i+1];
    if (!selected() || !keys() || !f || !Number.isFinite(t) || t < f.t || t > 4.5 ||
        (next && t >= next.t) || s.matrices.length !== 160) return false;
    const hold = t >= enter && t <= leave;
    let label = mode + ' · ' + t.toFixed(6) + ' с';
    if (hold) label += ' · удержание';
    else if (t >= left && t < right) {
      const incoming = t < enter;
      const u = incoming ? (t-left)/(enter-left) : (t-leave)/(right-leave);
      const a = mode === 'A' ? u : incoming ? u + u*u*(1-u) : u*u*(2-u);
      label += (incoming ? ' · вход' : ' · выход') + ' · u ' + u.toFixed(6) + ' · α ' + a.toFixed(6);
      if (s.depthMm !== f.pelvisDropMm + (next.pelvisDropMm-f.pelvisDropMm)*a) return false;
    }
    return el('ab-values').textContent === label &&
      (!(t === f.t || hold) || equal(s.matrices, f.matrices));
  }
  let last = getCtReplayState();
  let ok = valid(last);
  if (!action) return ok;
  const target = el(action), canvas = document.querySelector('canvas');
  const visible = () => !document.hidden && [canvas, target].every(node => {
    const r = node.getBoundingClientRect();
    return r.width > 0 && r.height > 0 && r.top >= 0 && r.left >= 0 &&
      r.bottom <= innerHeight && r.right <= innerWidth;
  });
  const marks = () => performance.getEntriesByName('pose-start', 'mark');
  const prior = marks().length, ticks = [];
  let clicks = 0, origin;
  const input = e => {
    if (e.type !== 'click' || e.target !== target || !e.isTrusted || ++clicks !== 1) ok = false;
  };
  const events = ['click', 'input', 'change', 'pointerdown', 'wheel', 'scroll'];
  const guard = e => {
    if (e.type === 'pointerdown' && e.target === target) return;
    input(e);
  };
  for (const name of events) document.addEventListener(name, guard, {capture:true, passive:true});
  const observer = new MutationObserver(records => {
    const wall = performance.now(), s = getCtReplayState();
    if (origin === undefined) origin = marks()[prior]?.startTime;
    if (records.length !== 1 || !Number.isFinite(origin) || clicks !== 1 || !valid(s)) ok = false;
    ticks.push([wall-origin, s.playbackTime, s.index, !equal(s.matrices, last.matrices)]);
    last = s;
  });
  observer.observe(el('ab-values'), {childList:true});
  const ready = ok && visible() && !last.playing && last.index === 0 && last.playbackTime === 0;
  return finish => {
    if (!finish) return ready;
    observer.disconnect();
    for (const name of events) document.removeEventListener(name, guard, true);
    return {ticks, ok:ready && ok && visible() && clicks === 1 && marks().length === prior+1 &&
                        valid(getCtReplayState())};
  };
}
