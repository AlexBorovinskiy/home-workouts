    // Local A/B only. Injected into mount(), before the original tick().
    function holdPhase(i, u, enabled) {
      if (!enabled || u === 0 || u === 1) return u;
      if (i === bottomIndex - 1) return u + u * u * (1 - u);
      if (i === bottomIndex) return u * u * (2 - u);
      return u;
    }

    const left = frames[bottomIndex - 1].t, enter = frames[bottomIndex].t;
    const leave = frames[bottomIndex].holdUntil, right = frames[bottomIndex + 1].t;
    if (bottomIndex !== 240 || enter !== 2 || leave !== 2.5) throw Error('Неверные границы паузы');
    let eased = false;
    const panel = document.createElement('section');
    panel.id = 'hold-ab';
    panel.setAttribute('aria-label', 'Сравнение переходов у паузы');
    panel.style.cssText = 'border-top:1px solid #344965;margin-top:.8rem;padding-top:.7rem';
    panel.innerHTML = [
      '<div class="actions"><button id="ab-a" type="button">A · исходный</button>',
      '<button id="ab-b" type="button">B · плавный край</button></div>',
      '<label><input id="ab-lock" type="checkbox"> Сохранять фазу при смене A/B</label>',
      '<p class="details">Смена варианта ставит плеер на паузу. Без флажка сохраняется время.</p>',
      '<div class="actions"><button id="ab-in" type="button">½ входа</button>',
      '<button id="ab-mid" type="button">В паузе</button>',
      '<button id="ab-out" type="button">½ выхода</button></div>',
      '<label class="scrub">Время у паузы<input id="ab-time" type="range" step="any"></label>',
      '<output id="ab-values" style="font-variant-numeric:tabular-nums"></output>'
    ].join('');
    document.querySelector('.timeline').append(panel);
    const lock = byId('ab-lock'), scrub = byId('ab-time');
    lock.checked = false;
    scrub.min = '0';
    scrub.max = '1';

    function updatePanel(i, u, alpha) {
      byId('ab-a').setAttribute('aria-pressed', String(!eased));
      byId('ab-b').setAttribute('aria-pressed', String(eased));
      const localTime = Math.max(left, Math.min(right, playbackTime));
      scrub.value = String((localTime - left) / (right - left));
      scrub.setAttribute('aria-valuetext', localTime.toFixed(6) + ' с');
      const inHold = playbackTime >= enter && playbackTime <= leave;
      const local = playbackTime >= left && playbackTime < right;
      const detail = inHold ? ' · удержание' : local ?
        (i === bottomIndex ? ' · выход' : ' · вход') + ' · u ' + u.toFixed(6) + ' · α ' + alpha.toFixed(6) : '';
      byId('ab-values').textContent = (eased ? 'B' : 'A') + ' · ' + playbackTime.toFixed(6) + ' с' + detail;
    }

    function jump(t) {
      pause();
      playbackTime = t;
      applySample(0);  // Also supports backwards scrubbing. Keep camera and OrbitControls.
    }
    function switchTo(mode) {
      if (mode === eased) return;
      let time = playbackTime;
      if (lock.checked && ((time > left && time < enter) || (time > leave && time < right))) {
        // Invert only for paused comparisons. Playback always evaluates the forward cubic.
        const phase = renderedAlpha;
        let lo = 0, hi = 1;
        if (mode) {
          for (let k = 0; k < 54; ++k) {
            const mid = (lo + hi) / 2;
            if (holdPhase(index, mid, true) < phase) lo = mid;
            else hi = mid;
          }
        }
        const start = frames[index].holdUntil ?? frames[index].t;
        time = start + (frames[index + 1].t - start) * (mode ? (lo + hi) / 2 : phase);
      }
      eased = mode;
      jump(time);
    }
    byId('ab-a').onclick = () => switchTo(false);
    byId('ab-b').onclick = () => switchTo(true);
    byId('ab-in').onclick = () => jump((left + enter) / 2);
    byId('ab-mid').onclick = () => jump((enter + leave) / 2);
    byId('ab-out').onclick = () => jump((leave + right) / 2);
    scrub.oninput = () => {
      // HTML range values can round long decimal timestamps, including Home and End.
      const u = scrub.valueAsNumber;
      jump(u === 0 ? left : u === 1 ? right : left + u * (right - left));
    };
    updatePanel(0, 0, 0);
