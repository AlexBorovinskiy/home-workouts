# Просмотр КТ-модели приседания v5d r3

Распакуйте архив в один каталог и откройте `index.html`. Плеер работает
без сети. В нём можно выбрать стойку или нижнюю точку, проиграть цикл,
перейти к отдельному кадру и повернуть камеру.

Плеер читает 85 готовых кадров v5d r3, включая матрицы обоих
надколенников. Глубина достигает 446,07 мм примерно на второй секунде
и удерживается до 2,5 с. Цикл заканчивается на 4,5 с точным возвратом
в стойку. Между ключевыми кадрами положение интерполируется линейно,
вращение — по кватернионам. [Исходные кадры r3](https://github.com/AlexBorovinskiy/home-workouts/blob/01717f7f568d9c03990b8d25de9eb3b5b095019c/experiments/ankle-recalibration/results/squat_frames_v5d_r3.json).

Левая нога построена отражением правой. Обе половины таза и крестец
используют исходные сетки донора. Таз следует верхней границе наклона
из r3, равной наклону расчётного корпуса. Голубая линия показывает
это направление для последующего подключения позвоночника. Сетка пола
служит визуальным ориентиром. Угол надколенника отображается в системе
механизма Claude. Значения и границы времени записаны в `replay-report.json`.
[Архив предыдущего плеера v5d](https://github.com/AlexBorovinskiy/home-workouts/raw/25d083bb5f2052af143901eda5b03d55eb38819f/claude-v5d-ct-replay.zip).

## Воспроизведение

Требуются Python с NumPy и SciPy, Node.js и Chromium для проверки.
Из корня репозитория выполните команды ниже. Сборка извлекает
зафиксированные КТ-материалы и готовые матрицы r3 с проверкой SHA-256.

```bash
pip install numpy==2.3.5 scipy==1.17.0
npm install --no-save --no-package-lock playwright@1.51.1
npx playwright install chromium
bash experiments/ankle-recalibration/replay/build.sh qa-results/claude-v5d
node experiments/ankle-recalibration/replay/check.mjs \
  qa-results/claude-v5d qa-results/claude-v5d/captures
```

КТ-сетки Visible Human Male предоставлены BoneHub по CC BY 4.0.
Лицензия Three.js входит в комплект. [Исходный набор](https://huggingface.co/datasets/BoneHub/visible-human-3d-models).
