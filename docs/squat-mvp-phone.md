# Приседание r5 на телефоне

Мобильный плеер использует те же 337 кадров и 160 сеток, что и
проверенный r5. Для просмотра упрощены поверхности. Пакет сохраняет
покадровые матрицы, положение камеры, три ракурса и шкалу времени.
Диагностика пересечений относится к исходному КТ-пакету.
[Исходная сборка](https://github.com/AlexBorovinskiy/home-workouts/tree/0cce18361fa9e7258fc23618ac71f047350869a9).

Три MP4 показывают один и тот же цикл сбоку, спереди и в три четверти.
Глубина и пауза воспроизводятся по тому же таймеру плеера. Дополнительные
полсекунды в стойке стоят по краям каждого ролика.

## Воспроизведение

Распакуйте исходный `squat-mvp-r5.zip` в `full`. Установите
`meshoptimizer@0.25.0`, `playwright@1.51.1` и FFmpeg с `libx264`.
Распакуйте `fflate@0.8.2` из npm, чтобы каталог `vendor/package`
содержал лицензию, `package.json` и `umd/index.js`.

```bash
node qa/build-squat-mvp-phone-geometry.mjs full reduced
node qa/pack-squat-mvp-phone.mjs reduced phone vendor/package
python3 -m http.server 39072 --bind 127.0.0.1 --directory phone
```

Во втором терминале проверьте просмотр и соберите три видео.

```bash
node qa/check-squat-mvp-phone.mjs http://127.0.0.1:39072/index.html chromium
node qa/render-squat-mvp-clips.mjs http://127.0.0.1:39072/index.html phone
```

Для веб-публикации передайте четвёртым аргументом сборщику HTTPS-адрес
каталога с MP4, если видео обслуживает отдельный сервер. Каталог должен
отвечать на запросы диапазонов с типом `video/mp4`.

При первом открытии публикации rawcdn.githack.com показывает экран
«External Content Notice». Кнопка «Open the page» открывает плеер.

КТ-поверхности предоставлены BoneHub по CC BY 4.0. Лицензии Three.js и
fflate входят в комплект.
