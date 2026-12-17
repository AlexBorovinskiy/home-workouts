"""Package-only edits for a two-track comparison on the pinned par timebase."""
from pathlib import Path
import hashlib

import integrate as ig
from integrate import need, once, sha

INDEX = "81e29d86b4d6fa319622b3c280bafecb1bb6a485a283c994b6751ceaadb4062f"
SWITCH = "38d72c3cf2d9e1cd9a29e1fa0e9bc521d6bc401b"


def viewer(raw, expected):
    need(sha(raw) == expected, "par-viewer-pin")
    s = raw.decode()
    s = once(s, "const {geometry, meshes, frames,", "let {geometry, meshes, frames,")
    s = once(s, "const sameMatrices =", "let sameMatrices =")
    # Reuse the pinned tick's exact interval search, hold and alpha for backwards scrubbing.
    sample = s[s.index("      let next = index;"):s.index("      if (index < frames.length - 1) animation")]
    need("frames[next].holdUntil ?? frames[next].t" in sample, "tick-template")
    s = once(s, sample, "      applySample(index);\n")
    s = once(s, "    function tick(now) {", """    function applySample(startIndex) {
""" + once(sample, "let next = index;", "let next = startIndex;") + """      window.shoulderClock?.(playbackTime);
    }
    function tick(now) {""")
    s = once(s, "playbackTime = frames[i].t; show(i);",
             "playbackTime = frames[i].t; show(i); window.shoulderClock?.(playbackTime);")
    marker = "    new ResizeObserver(resize).observe(viewport);"
    s = once(s, marker, marker + """
    const baseEqual = sameMatrices;
    window.installShoulder(data, (track, flags) => {
      pause();
      frames = track;
      sameMatrices = flags ?? baseEqual;
      show(index, renderedAlpha);
    }, t => {
      if (!Number.isFinite(t) || t < 0 || t > frames.at(-1).t) throw Error('Время вне цикла');
      pause();
      playbackTime = t;
      applySample(0);
    });""")
    return s.encode()


def switch():
    raw = (Path(__file__).parent/"shoulder-switch.js").read_bytes()
    need(hashlib.sha1(b"blob %d\0" % len(raw)+raw).hexdigest() == SWITCH, "switch-pin")
    s = once(raw.decode(), "A.length === 481", "A.length === 571")
    s = once(s, "    window.shoulderClock(0);", """    window.shoulderClock(0);
    check(A[285].t === 2 && A[285].holdUntil === 2.5 && A[286].t > 2.5 && A[570].t === 4.5);
    byId('hold-middle').onclick = () => jump(2.25);
    byId('hold-middle').disabled = false;
    // Search each direction separately. Use the same interpolated depth as the viewer.
    document.querySelectorAll('[data-drop]').forEach(button => {
      const mm = Number(button.dataset.drop);
      const down = button.dataset.phase === 'descent';
      const matches = [];
      for (let i = down ? 0 : 285; i < (down ? 285 : 570); i++) {
        const a = A[i], b = A[i+1];
        const u = (mm - a.pelvisDropMm) / (b.pelvisDropMm - a.pelvisDropMm);
        if (u >= 0 && u < 1) {
          const start = a.holdUntil ?? a.t;
          matches.push(start + (b.t - start)*u);
        }
      }
      check(matches.length === 1);
      button.onclick = () => jump(matches[0]);
      button.disabled = false;
    });""")
    return s.encode()


def index(raw, title):
    need(sha(raw) == INDEX, "par-index-pin")
    s = raw.decode()
    old = "Приседание · КТ-скелет "+title
    need(s.count(old) == 2, "title")
    s = s.replace(old, "Приседание · плечевой пояс")
    s = once(s, "Расчётное движение всего скелета. Таз и корпус синхронизированы с симметричной моделью ног.",
             "B-s3soft-par + LP2 · Диагностика. Вариант B использует экспериментальные ориентиры.")
    marker = '<script defer src="replay-data.js"></script>'
    s = once(s, marker, '<script defer src="shoulder-replay.js"></script>\n'
             '<script defer src="shoulder-switch.js"></script>\n'+marker)
    s = once(s, 'src="viewer.js"', 'src="par-viewer.js"')
    s = once(s, "</style>", """
main{padding-top:clamp(.7rem,2vw,1.6rem)}header{margin-bottom:.9rem}
header h1{font-size:clamp(1.5rem,3vw,2.15rem);letter-spacing:-.025em}header p{max-width:none}
#shoulder-pair{display:flex;gap:.45rem;align-items:center;flex-wrap:wrap;margin-bottom:.55rem}
#shoulder-pair button{flex:1;font-weight:600;min-height:2.65rem}
#shoulder-pair button[aria-pressed=true]{background:#91ded0;color:#092527;border-color:#91ded0}
#shoulder-current{position:absolute;right:.75rem;bottom:.7rem;background:#0a1426;color:#91ded0;
  padding:.28rem .6rem;border-radius:.45rem;font-size:.9rem;pointer-events:none}
#shoulder-time{accent-color:#91ded0}.scrub{min-height:1.85rem}
#shoulder-clock{color:#b7eae1;font-variant-numeric:tabular-nums}
.marks{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:.35rem}
.marks span{grid-column:1/-1;font-size:.84rem;color:#b7cbe9;margin-top:.22rem}
.marks button{padding:.35rem .1rem;min-height:2rem;font-size:.92rem}
.marks button:hover{color:#a8f7e5;border-color:#77c6ba}#phase{font-weight:600}
@media(min-width:49rem){.viewport{height:clamp(300px,53vh,640px)}}
@media(max-width:26rem){#shoulder-pair button{font-size:.89rem;padding-inline:.3rem}}
</style>""")
    viewport = '<div id="viewport" class="viewport">'
    s = once(s, viewport, """<div id="shoulder-pair" role="group" aria-label="Вариант движения" data-kind="sensitivity">
      <button id="shoulder-base" type="button" aria-pressed="true" disabled>A · База</button>
      <button id="shoulder-other" type="button" aria-pressed="false" disabled>B · Связанное движение</button>
    </div>
    """+viewport+'<output id="shoulder-current" aria-live="polite">A · База</output>')
    marker = '<label class="scrub"><span>Кадр</span>'
    s = once(s, marker, """<label class="scrub"><span>Время</span>
        <input id="shoulder-time" type="range" step="any" value="0" disabled>
        <output id="shoulder-clock" for="shoulder-time">0.000000 с</output></label>
      """+marker)
    marker = '<button id="bottom" type="button" disabled>Нижняя точка</button>'
    s = once(s, marker, marker+'\n        <button id="hold-middle" type="button" disabled>Пауза · 2,25 с</button>')
    marks = '<h2>Сравнить на глубине, мм</h2><div class="marks">'
    for phase, label in (("descent", "Спуск"), ("ascent", "Подъём")):
        marks += "<span>"+label+"</span>"
        for mm in (250,310,325,425):
            marks += (f'<button type="button" data-drop="{mm}" data-phase="{phase}" '
                      f'aria-label="{label}, {mm} мм" disabled>{mm}</button>')
    marks += ('</div><p class="details">Смена A/B останавливает движение и сохраняет время, '
              'ракурс и масштаб. В обеих версиях одинаковая пауза.</p>')
    return once(s, "<h2>Ракурс</h2>", marks+"\n    <h2>Ракурс</h2>").encode()


START = """B-s3soft-par + LP2 · Диагностическое сравнение

Распакуйте весь архив в отдельную личную папку. Откройте index.html в разрешённом настольном
браузере. Для локального HTTP используйте только личный компьютер и адрес 127.0.0.1.
Файл base.html открывает исходный плеер без сравнения. Сохраните все файлы рядом.

A — исходная база par с подъёмом рук по ramp.
B — проба связанного движения ключиц, лопаток и рук с пересчитанным корпусом.
Переключение ставит движение на паузу. Время и камера сохраняются.
Обе дорожки используют исходное время, удержание с 2 до 2,5 с и возврат в 4,5 с.

Выберите глубину на спуске или подъёме, затем меняйте A и B.
Для точного сравнения есть ползунки времени и ключа. В списке кадры 1–571.
Перетаскивайте модель для вращения, колесо меняет масштаб. Кнопки ракурса возвращают автокадрирование.

Эксперимент чувствительности. Ориентиры и ритм условны. Анатомическая регистрация,
контакты, баланс и техника требуют отдельных проверок. Архив предназначен для частного просмотра.
""".encode()
