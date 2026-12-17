// This local file runs after the second replay and before the pinned reference replay.
(() => {
  'use strict';
  const alternate = window.CT_REPLAY;
  delete window.CT_REPLAY;
  const byId = id => document.getElementById(id);
  window.installShoulder = (base, select, jump) => {
    const A = base.frames, B = alternate?.frames;
    const check = ok => { if (!ok) throw Error('Проверьте целостность файлов сравнения.'); };
    check(B && B !== A && A.length === 481 && B.length === A.length &&
          base.schema === alternate.schema && base.floorY === alternate.floorY &&
          JSON.stringify(base.meshes) === JSON.stringify(alternate.meshes));
    const equal = (x, y) => x.length === y.length && x.every((n, i) => n === y[i]);
    const neutral = byId('shoulder-pair').dataset.kind === 'neutral';
    for (let i = 0; i < A.length; i++) {
      const f = A[i], g = B[i];
      check(['t','phase','holdUntil','pelvisDropMm','kneeFlexDeg','patellaFlexDeg','pelvisPitchDeg']
        .every(key => f[key] === g[key]));
      check(['trunkDeg','lumbarFlexDeg'].every(key => Number.isFinite(g[key]) &&
            (!neutral || f[key] === g[key])));
      check(g.matrices.length === 160 && g.matrices.every((m, j) => {
        if (m.length !== 16 || !m.every(Number.isFinite)) return false;
        return !(neutral || j < 42 || j === 107 || j === 127 || j === 128) ||
               equal(m, f.matrices[j]);
      }));
    }
    check(B[0].matrices.every((row, i) => equal(row, B.at(-1).matrices[i])));
    // Per-track equality matters when only one track moves within an interval.
    const unchanged = B.slice(0, -1).map((f, i) =>
      f.matrices.map((row, j) => equal(row, B[i+1].matrices[j])));
    const buttons = [byId('shoulder-base'), byId('shoulder-other')];
    let selected = 0;
    buttons.forEach((b, index) => {
      b.disabled = false;
      b.onclick = () => {
        if (index === selected) return;
        select(index === 1 ? B : A, index === 1 ? unchanged : null);
        selected = index;
        buttons.forEach((el, k) => el.setAttribute('aria-pressed', String(k === selected)));
        byId('shoulder-current').textContent = b.textContent;
      };
    });
    const time = byId('shoulder-time');
    time.min = String(A[0].t);
    time.max = String(A.at(-1).t);
    time.disabled = false;
    time.oninput = () => jump(time.valueAsNumber);
    window.shoulderClock = t => {
      time.value = String(t);
      byId('shoulder-clock').textContent = t.toFixed(6) + ' с';
      time.setAttribute('aria-valuetext', byId('shoulder-clock').textContent);
    };
    window.shoulderClock(0);
    delete window.installShoulder;
  };
})();
